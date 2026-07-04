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


# ---------- streaming (real-time) engine ----------
#
# The phase vocoder above is fine for whole files (one head/tail edge per
# clip) but is the WRONG tool for a live stream: processing each ~43ms chunk
# independently resets vocoder phase and fades both chunk edges, which turns
# a large fraction of EVERY chunk into silence/garble — speech stutters in
# and out ~23 times a second. Streaming needs stateful processing that is
# continuous across chunk boundaries.
#
# StreamVoice below implements the classic dual-tap delay-line pitch shifter
# (the algorithm inside hardware harmonizers/voice changers): input goes into
# a ring buffer; two read taps sweep a sawtooth delay at the pitch ratio,
# cross-faded with sin^2/cos^2 weights that always sum to 1, so output is
# gap-free and continuous no matter how the input is chunked. Character
# effects keep their own state (ring-mod phase, bandpass filter memory) so
# they are also seamless across chunks.
#
# Honest trade-off: a delay-line shifter has a slight doubling/flutter at
# large shifts — the normal "voice changer" sound. Formant shaping is not
# applied in the realtime path (it would need the vocoder). Fully-human
# quality live conversion needs the GPU neural path (see engine/neural.py).


class _StreamPitchShifter:
    """Stateful, chunk-size-agnostic pitch shifter (dual-tap delay line)."""

    def __init__(self, sr: int, win_ms: float = 30.0):
        self.sr = sr
        self.win = max(256, int(sr * win_ms / 1000.0))
        self.size = 1 << 16                      # ring buffer (>1s @48k)
        self.buf = np.zeros(self.size, dtype=np.float32)
        self.t = 0                               # absolute write counter
        self.d = 0.0                             # tap delay phase in [0, win)
        self.guard = 4                           # samples behind write head

    def process(self, x: np.ndarray, ratio: float) -> np.ndarray:
        n = len(x)
        if n == 0:
            return x
        pos = (self.t + np.arange(n)) % self.size
        self.buf[pos] = x

        d1 = (self.d + (1.0 - ratio) * np.arange(1, n + 1)) % self.win
        self.d = float(d1[-1])
        t_abs = self.t + np.arange(n)
        out = np.zeros(n, dtype=np.float32)
        for dly in (d1, (d1 + self.win / 2.0) % self.win):
            p = t_abs - self.guard - dly         # fractional read position
            p0 = np.floor(p).astype(np.int64)
            frac = (p - p0).astype(np.float32)
            s0 = self.buf[p0 % self.size]
            s1 = self.buf[(p0 + 1) % self.size]
            w = np.sin(np.pi * dly / self.win).astype(np.float32) ** 2
            out += w * ((1.0 - frac) * s0 + frac * s1)
        self.t += n
        return out


class StreamVoice:
    """Per-connection streaming voice: stateful pitch shift + effects."""

    def __init__(self, sr: int, preset_id: str):
        self.sr = sr
        self.shifter = _StreamPitchShifter(sr)
        self.ring_phase = 0.0
        self.set_preset(preset_id)

    def set_preset(self, preset_id: str):
        if preset_id not in PRESETS:
            raise ValueError(f"unknown preset '{preset_id}'")
        p = PRESETS[preset_id]
        self.ratio = 2.0 ** (p.pitch / 12.0)
        self.effect = p.effect
        self._sos = None
        self._zi = None
        if p.effect == "radio":
            self._sos = butter(4, [300, 3000], btype="band", fs=self.sr, output="sos")
        elif p.effect == "warmth":
            self._sos = butter(4, [80, 6000], btype="band", fs=self.sr, output="sos")
        if self._sos is not None:
            self._zi = np.zeros((self._sos.shape[0], 2))

    def _effect(self, x: np.ndarray) -> np.ndarray:
        if self.effect is None:
            return x
        if self.effect == "ring":
            ph = self.ring_phase + 2 * np.pi * 55.0 * np.arange(1, len(x) + 1) / self.sr
            self.ring_phase = float(ph[-1] % (2 * np.pi))
            return (0.7 * x + 0.6 * x * np.sin(ph)).astype(np.float32)
        if self.effect == "bitcrush":
            return _bitcrush(x, 6)
        if self.effect in ("radio", "warmth"):
            y, self._zi = sosfilt(self._sos, x, zi=self._zi)
            gain = 1.4 if self.effect == "radio" else 1.0
            return (y * gain).astype(np.float32)
        return x

    def process(self, x: np.ndarray) -> np.ndarray:
        y = x.astype(np.float32)
        if abs(self.ratio - 1.0) > 1e-4:
            y = self.shifter.process(y, self.ratio)
        y = self._effect(y)
        return np.clip(y, -1.0, 1.0).astype(np.float32)
