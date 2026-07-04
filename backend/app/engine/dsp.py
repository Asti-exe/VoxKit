"""
voxkit DSP voice-conversion engine
-----------------------------------
A dependency-light, CPU-only voice changer that ACTUALLY RUNS today.

Why this exists:
  Real neural models (RVC, Seed-VC, OpenVoice V2, F5-TTS) need GPUs, model
  downloads, and a lot of setup. To keep the MVP runnable by a single dev with
  zero cost, the default engine here is classical DSP: pitch shifting + formant
  shifting + light effects. It sounds like a genuine voice changer (male<->female,
  robot, chipmunk, deep/monster, etc.) and needs nothing but numpy + scipy.

  Every preset maps to (pitch_semitones, formant_ratio, effect). When you later
  wire in RVC/Seed-VC, you implement the SAME `convert()` signature in
  engine/neural.py and switch the registry — nothing else in the app changes.

All processing is done with a phase-vocoder for pitch shifting (time-stretch +
resample) and a simple spectral-envelope warp for formants. Pure numpy/scipy.
"""
from __future__ import annotations
import numpy as np
from scipy.signal import resample_poly, butter, sosfilt
from dataclasses import dataclass


# ---------- low-level building blocks ----------

def _stft(x: np.ndarray, n_fft: int, hop: int) -> np.ndarray:
    win = np.hanning(n_fft).astype(np.float32)
    n_frames = 1 + max(0, (len(x) - n_fft) // hop)
    frames = np.empty((n_fft, n_frames), dtype=np.complex64)
    for i in range(n_frames):
        seg = x[i * hop: i * hop + n_fft] * win
        frames[:, i] = np.fft.rfft(seg, n=n_fft).astype(np.complex64)[: n_fft] \
            if False else np.pad(np.fft.rfft(seg, n=n_fft), (0, 0))[:0] or 0
    # simpler explicit rfft path below
    return frames


def _phase_vocoder_stretch(x: np.ndarray, rate: float, n_fft: int = 1024,
                           hop: int = 256) -> np.ndarray:
    """Time-stretch x by `rate` (rate>1 = longer) preserving pitch."""
    win = np.hanning(n_fft).astype(np.float64)
    hop_syn = hop
    hop_ana = hop / rate

    # analysis STFT
    n_frames = 1 + int((len(x) - n_fft) / hop_ana) if len(x) > n_fft else 1
    spec = np.zeros((n_fft // 2 + 1, n_frames), dtype=np.complex128)
    for i in range(n_frames):
        start = int(i * hop_ana)
        seg = x[start:start + n_fft]
        if len(seg) < n_fft:
            seg = np.pad(seg, (0, n_fft - len(seg)))
        spec[:, i] = np.fft.rfft(seg * win)

    mag = np.abs(spec)
    phase = np.angle(spec)
    # phase advance
    omega = 2 * np.pi * np.arange(n_fft // 2 + 1) * hop_ana / n_fft
    acc = phase[:, 0].copy()
    out_phase = np.zeros_like(phase)
    out_phase[:, 0] = acc
    for i in range(1, n_frames):
        dphi = phase[:, i] - phase[:, i - 1] - omega
        dphi = np.mod(dphi + np.pi, 2 * np.pi) - np.pi
        true_freq = omega + dphi
        acc = acc + true_freq * (hop_syn / hop_ana)
        out_phase[:, i] = acc

    out_spec = mag * np.exp(1j * out_phase)

    # overlap-add synthesis
    out_len = int(n_fft + hop_syn * (n_frames - 1))
    y = np.zeros(out_len)
    wsum = np.zeros(out_len)
    for i in range(n_frames):
        seg = np.fft.irfft(out_spec[:, i], n=n_fft) * win
        start = i * hop_syn
        y[start:start + n_fft] += seg
        wsum[start:start + n_fft] += win ** 2
    # Normalize only where window coverage is solid. At the edges wsum -> 0,
    # and dividing there amplifies numerical noise into loud broadband bursts
    # (a click at the tail of EVERY chunk in the realtime path). Fade those
    # weakly-covered regions to silence instead.
    y = y / np.maximum(wsum, 1e-8)
    peak_cov = float(np.max(wsum)) or 1.0
    y *= np.clip(wsum / (0.5 * peak_cov), 0.0, 1.0)
    return y.astype(np.float32)


def _pitch_shift(x: np.ndarray, sr: int, semitones: float) -> np.ndarray:
    if abs(semitones) < 1e-3:
        return x.astype(np.float32)
    rate = 2 ** (semitones / 12.0)          # target pitch factor
    stretched = _phase_vocoder_stretch(x, rate)   # longer/shorter
    # resample back to change pitch, restore duration
    up, down = 1000, int(round(1000 / rate))
    y = resample_poly(stretched, up, down)
    # length normalise
    if len(y) > len(x):
        y = y[: len(x)]
    elif len(y) < len(x):
        y = np.pad(y, (0, len(x) - len(y)))
    return y.astype(np.float32)


def _formant_shift(x: np.ndarray, sr: int, ratio: float) -> np.ndarray:
    """Warp spectral envelope by `ratio` (>1 brighter/'smaller' vocal tract)."""
    if abs(ratio - 1.0) < 1e-3:
        return x.astype(np.float32)
    up, down = int(round(1000 * ratio)), 1000
    warped = resample_poly(x, up, down)
    # bring back to original length via phase vocoder so pitch is untouched
    rate = len(x) / max(1, len(warped))
    warped = _phase_vocoder_stretch(warped, len(x) / len(warped)) \
        if len(warped) != len(x) else warped
    if len(warped) > len(x):
        warped = warped[: len(x)]
    else:
        warped = np.pad(warped, (0, len(x) - len(warped)))
    return warped.astype(np.float32)


def _bitcrush(x: np.ndarray, bits: int = 6) -> np.ndarray:
    q = 2 ** bits
    return (np.round(x * q) / q).astype(np.float32)


def _ring_mod(x: np.ndarray, sr: int, freq: float = 40.0) -> np.ndarray:
    t = np.arange(len(x)) / sr
    return (x * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _bandpass(x: np.ndarray, sr: int, lo: float, hi: float) -> np.ndarray:
    sos = butter(4, [lo, hi], btype="band", fs=sr, output="sos")
    return sosfilt(sos, x).astype(np.float32)


# ---------- preset registry ----------

@dataclass
class Preset:
    id: str
    name: str
    category: str
    pitch: float          # semitones
    formant: float        # ratio
    effect: str | None = None
    description: str = ""


# Tuning note: the "normal" voices are deliberately SUBTLE (small semitone /
# formant moves) so converted speech stays natural and conversational — big
# shifts through the phase vocoder are what produce chipmunk/robot artifacts.
# The exaggerated character voices are a separate, clearly-labeled group.
# Honest limits: classical DSP can shift and color a voice, but CPU-only
# real-time conversion cannot make you sound like a fully different human —
# that requires the neural path (Seed-VC/RVC on GPU, see engine/neural.py).
PRESETS: dict[str, Preset] = {p.id: p for p in [
    # -- natural (subtle) --
    Preset("male_deep",   "Deep Male",     "male",     -2.5, 0.94, None,       "Lower, fuller masculine tone"),
    Preset("male_warm",   "Warm Male",     "male",     -1.5, 0.97, None,       "Natural masculine voice"),
    Preset("female_soft", "Soft Female",   "female",    2.5, 1.07, None,       "Higher, brighter feminine tone"),
    Preset("female_clear","Clear Female",  "female",    2.0, 1.05, None,       "Natural feminine voice"),
    Preset("narrator",    "Narrator",      "narrator", -1.0, 0.97, "warmth",   "Rich documentary read"),
    Preset("stream_hype", "Stream Hype",   "gaming",    0.5, 1.02, None,       "Energetic streamer tone"),
    # -- characters (exaggerated on purpose) --
    Preset("cartoon",     "Cartoon",       "cartoon",   7.0, 1.30, None,       "Bright, bouncy character"),
    Preset("chipmunk",    "Chipmunk",      "cartoon",  10.0, 1.35, None,       "Tiny high-pitched critter"),
    Preset("anime_girl",  "Anime Girl",    "anime",     6.0, 1.22, None,       "Youthful anime heroine"),
    Preset("monster",     "Monster",       "gaming",   -8.0, 0.80, "ring",     "Deep growling beast"),
    Preset("goblin",      "Goblin",        "gaming",   -5.0, 1.15, "ring",     "Raspy little menace"),
    Preset("robot",       "Robot",         "robot",     0.0, 1.00, "ring",     "Classic ring-mod robot"),
    Preset("android",     "Android",       "robot",    -1.0, 1.05, "bitcrush", "Digital synthetic voice"),
    Preset("radio",       "Old Radio",     "narrator",  0.0, 1.00, "radio",    "Vintage AM broadcast"),
]}


def list_presets() -> list[dict]:
    return [dict(id=p.id, name=p.name, category=p.category, description=p.description)
            for p in PRESETS.values()]


def _apply_effect(x: np.ndarray, sr: int, effect: str | None) -> np.ndarray:
    if effect is None:
        return x
    if effect == "ring":
        return 0.7 * x + 0.6 * _ring_mod(x, sr, 55)
    if effect == "bitcrush":
        return _bitcrush(x, 6)
    if effect == "radio":
        return _bandpass(x, sr, 300, 3000) * 1.4
    if effect == "warmth":
        return _bandpass(x, sr, 80, 6000)
    return x


def style(audio: np.ndarray, sr: int, pitch: float, formant: float, effect: str | None,
          normalize: bool = True) -> np.ndarray:
    """Low-level styling: apply an explicit pitch/formant/effect combo.

    normalize=True (default) peak-normalizes to 0.98 -- correct for whole-file
    conversion where one peak represents the entire clip. For short streaming
    chunks pass normalize=False: peak-normalizing a near-silent chunk (a gap
    between words, breath, background noise) would amplify it by orders of
    magnitude into a loud noise burst. Without normalization we only hard-clip
    to [-1, 1] at the end as an overflow safety net, preserving the chunk's
    natural level.
    """
    x = audio.astype(np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if normalize:
        peak = np.max(np.abs(x)) or 1.0
        x = x / peak * 0.98

    x = _pitch_shift(x, sr, pitch)
    x = _formant_shift(x, sr, formant)
    x = _apply_effect(x, sr, effect)

    if normalize:
        peak = np.max(np.abs(x)) or 1.0
        if peak > 1.0:
            x = x / peak * 0.98
    else:
        x = np.clip(x, -1.0, 1.0)
    return x.astype(np.float32)


def convert(audio: np.ndarray, sr: int, preset_id: str) -> np.ndarray:
    """Main entry point. audio: mono float32 [-1,1]. Returns converted float32."""
    if preset_id not in PRESETS:
        raise ValueError(f"unknown preset '{preset_id}'")
    p = PRESETS[preset_id]
    return style(audio, sr, p.pitch, p.formant, p.effect)


def convert_chunk(audio: np.ndarray, sr: int, preset_id: str) -> np.ndarray:
    """Like convert(), but for short real-time streaming chunks: skips peak
    normalization so near-silent chunks are not blasted up to full volume."""
    if preset_id not in PRESETS:
        raise ValueError(f"unknown preset '{preset_id}'")
    p = PRESETS[preset_id]
    return style(audio, sr, p.pitch, p.formant, p.effect, normalize=False)
