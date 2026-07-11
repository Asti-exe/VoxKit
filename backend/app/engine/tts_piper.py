"""
Piper TTS engine — real neural text-to-speech, CPU-fast, fully open source.
---------------------------------------------------------------------------
Uses rhasspy/piper (pip install piper-tts, ONNX runtime). Each voice is a
single .onnx + .onnx.json pair downloaded from Hugging Face
(rhasspy/piper-voices) into backend/app/models/tts/ — see README for the
download commands. Voices load lazily on first use and stay cached.

Why Piper for TTS (and not the DSP engine or XTTS):
  - It synthesizes a real recorded human's voice model directly — natural,
    US-English, pleasant. No pitch/formant post-processing is needed, and
    none is applied for "natural" voices: DSP mangling of already-natural
    speech is exactly what made earlier output sound robotic.
  - It runs in well under a second per sentence on CPU (XTTS takes 10-50s).
XTTS is still used for voice CLONING (Piper cannot clone; see neural.py).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from math import gcd
from pathlib import Path

import numpy as np

MODELS_DIR = Path(__file__).resolve().parent.parent / "models" / "tts"


@dataclass(frozen=True)
class PiperVoiceInfo:
    id: str            # API id, e.g. "piper_amy"
    file: str          # onnx filename stem in MODELS_DIR
    name: str          # display name
    category: str      # voice-library grouping
    description: str


PIPER_VOICES: dict[str, PiperVoiceInfo] = {v.id: v for v in [
    # -- US voices --
    PiperVoiceInfo("piper_amy",        "en_US-amy-medium",        "Amy (US)",      "female", "Warm, friendly US female"),
    PiperVoiceInfo("piper_hfc_female", "en_US-hfc_female-medium", "Harper (US)",   "female", "Clear, soothing US female"),
    PiperVoiceInfo("piper_lessac",     "en_US-lessac-medium",     "Lessac (US)",   "female", "Smooth US narrator (female)"),
    PiperVoiceInfo("piper_kristin",    "en_US-kristin-medium",    "Kristin (US)",  "female", "Bright, upbeat US female"),
    PiperVoiceInfo("piper_ljspeech",   "en_US-ljspeech-high",     "Linda (US)",    "female", "Classic audiobook US female"),
    PiperVoiceInfo("piper_ryan",       "en_US-ryan-high",         "Ryan (US)",     "male",   "Natural conversational US male"),
    PiperVoiceInfo("piper_hfc_male",   "en_US-hfc_male-medium",   "Hudson (US)",   "male",   "Deep, calm US male"),
    PiperVoiceInfo("piper_joe",        "en_US-joe-medium",        "Joe (US)",      "male",   "Easygoing everyday US male"),
    PiperVoiceInfo("piper_john",       "en_US-john-medium",       "John (US)",     "male",   "Mature, grounded US male"),
    PiperVoiceInfo("piper_bryce",      "en_US-bryce-medium",      "Bryce (US)",    "male",   "Youthful, energetic US male"),
    # -- accents --
    PiperVoiceInfo("piper_alan",       "en_GB-alan-medium",       "Alan (UK)",     "accent", "British English male"),
    PiperVoiceInfo("piper_alba",       "en_GB-alba-medium",       "Alba (Scottish)", "accent", "Scottish English female"),
    PiperVoiceInfo("piper_northern",   "en_GB-northern_english_male-medium", "Rowan (Northern UK)", "accent", "Northern English male"),
]}

# Old DSP preset ids keep working on /api/tts by mapping to the closest
# natural Piper voice (played CLEAN — no pitch/formant shift on top).
PRESET_TO_PIPER: dict[str, str] = {
    "male_deep":    "piper_hfc_male",
    "male_warm":    "piper_ryan",
    "female_soft":  "piper_amy",
    "female_clear": "piper_hfc_female",
    "narrator":     "piper_lessac",
    "stream_hype":  "piper_ryan",
}

# Character presets: Piper speaks first (gender-matched base voice), then the
# preset's EFFECT chain runs on top. Only these presets get any processing.
CHARACTER_BASE: dict[str, str] = {
    "robot":      "piper_hfc_male",
    "android":    "piper_hfc_male",
    "radio":      "piper_lessac",
    "monster":    "piper_hfc_male",
    "goblin":     "piper_ryan",
    "cartoon":    "piper_amy",
    "chipmunk":   "piper_amy",
    "anime_girl": "piper_hfc_female",
}

_lock = threading.Lock()
_cache: dict[str, object] = {}


def voice_available(voice_id: str) -> bool:
    info = PIPER_VOICES.get(voice_id)
    if not info:
        return False
    return (MODELS_DIR / f"{info.file}.onnx").exists()


def missing_voices() -> list[str]:
    return [v.id for v in PIPER_VOICES.values() if not voice_available(v.id)]


def _load(voice_id: str):
    if voice_id in _cache:
        return _cache[voice_id]
    with _lock:
        if voice_id not in _cache:
            from piper import PiperVoice
            info = PIPER_VOICES[voice_id]
            onnx = MODELS_DIR / f"{info.file}.onnx"
            if not onnx.exists():
                raise FileNotFoundError(
                    f"Piper voice '{voice_id}' not downloaded. Run the voice "
                    f"download step in the README to fetch {info.file}.onnx "
                    f"into {MODELS_DIR}."
                )
            _cache[voice_id] = PiperVoice.load(onnx, config_path=f"{onnx}.json")
    return _cache[voice_id]


def synthesize(text: str, voice_id: str, sr_out: int = 22050) -> tuple[np.ndarray, int]:
    """Synthesize natural US-English speech. Returns (float32 mono, sr_out).

    Output is peak-normalized to -1 dBFS so every voice is consistently and
    clearly audible.
    """
    if voice_id not in PIPER_VOICES:
        raise ValueError(f"unknown piper voice '{voice_id}'")
    voice = _load(voice_id)

    parts: list[np.ndarray] = []
    native_sr = sr_out
    for chunk in voice.synthesize(text):
        native_sr = chunk.sample_rate
        parts.append(chunk.audio_float_array.astype(np.float32))
    if not parts:
        return np.zeros(0, dtype=np.float32), sr_out
    audio = np.concatenate(parts)

    if native_sr != sr_out:
        from scipy.signal import resample_poly
        g = gcd(int(native_sr), int(sr_out))
        audio = resample_poly(audio, sr_out // g, int(native_sr) // g).astype(np.float32)

    peak = float(np.max(np.abs(audio))) or 1.0
    audio = (audio / peak * 0.891).astype(np.float32)   # -1 dBFS
    return audio, sr_out
