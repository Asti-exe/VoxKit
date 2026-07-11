"""
Neural voice-conversion / speech-synthesis seam.
------------------------------
The DSP engine (dsp.py) is the zero-cost default for changing an EXISTING
recording's voice (upload conversion, real-time mic conversion). This module
adds real neural speech SYNTHESIS via Coqui XTTS-v2 (open source, CPU/GPU),
used by the /api/tts endpoint:

  - Builtin voice presets (male_deep, robot, chipmunk, ...): XTTS speaks the
    text in a fixed reference voice, then the existing DSP `convert()` is
    applied on top for character styling -- exactly the same pitch/formant/
    effect pipeline already used for upload conversion, just fed synthesized
    speech instead of a user recording.
  - Cloned voices ("clone_<id>"): XTTS does zero-shot voice cloning from the
    user's uploaded sample (`speaker_wav=`), no DSP styling on top since the
    clone already carries its own identity.

Loading torch/TTS is lazy and thread-safe so the app still boots instantly
and works without a GPU (falls back to CPU automatically).
"""
from __future__ import annotations
import os
import threading
from math import gcd
from pathlib import Path
import numpy as np

os.environ.setdefault("COQUI_TOS_AGREED", "1")  # non-interactive CPML license accept

# Verified by measuring actual pitch (librosa.pyin) of synthesized samples --
# names alone are not reliable gender signals in the XTTS checkpoint.
# Damien Black ~78-83Hz median F0 (solidly male). Gracie Wise ~205-227Hz
# median across sentences (solidly female). Rejected after measurement:
# "Claribel Dervla" ~134Hz and "Sofia Hellen" ~154-170Hz on sentence-length
# text -- both too low/ambiguous for an unshifted female preset now that TTS
# applies no pitch shift on top (the speaker alone must carry gender).
FEMALE_SPEAKER = "Gracie Wise"
MALE_SPEAKER = "Damien Black"

_lock = threading.Lock()
_tts = None
_native_sr: int | None = None


def _get_tts():
    global _tts, _native_sr
    if _tts is not None:
        return _tts
    with _lock:
        if _tts is None:
            import torch
            from TTS.api import TTS
            device = "cuda" if torch.cuda.is_available() else "cpu"
            model = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
            try:
                model = model.to(device)
            except RuntimeError:
                # e.g. GPU out of memory -> fall back to CPU
                model = model.to("cpu")
            _native_sr = model.synthesizer.output_sample_rate
            _tts = model
    return _tts


def speakers() -> list[str]:
    """Built-in XTTS speaker names available in this checkpoint."""
    t = _get_tts()
    return list(t.speakers or [])


def synthesize(text: str, sr_out: int = 22050, speaker_wav: str | None = None,
               speaker: str | None = None) -> tuple[np.ndarray, int]:
    """Real TTS via XTTS-v2. Returns (mono float32 audio in [-1,1], sr_out)."""
    t = _get_tts()
    kwargs = dict(text=text, language="en")
    if speaker_wav:
        kwargs["speaker_wav"] = speaker_wav
    else:
        kwargs["speaker"] = speaker if speaker in (t.speakers or []) else FEMALE_SPEAKER
    wav = t.tts(**kwargs)
    audio = np.asarray(wav, dtype=np.float32)
    peak = np.max(np.abs(audio)) or 1.0
    audio = audio / peak * 0.98

    native_sr = _native_sr or 24000
    if native_sr != sr_out:
        from scipy.signal import resample_poly
        g = gcd(native_sr, sr_out)
        audio = resample_poly(audio, sr_out // g, native_sr // g).astype(np.float32)
    return audio, sr_out


# ---------------------------------------------------------------------------
# Optional GPU neural REAL-TIME voice conversion (Seed-VC / RVC) — honest seam
# ---------------------------------------------------------------------------
# The truth about real-time conversion quality:
#   - The CPU DSP path (engine/dsp.py) shifts pitch/formants and adds effects.
#     It is low-latency and free, but it can NOT make you sound like a fully
#     different human. That is a hard limit of classical DSP, not a bug.
#   - Human-quality real-time conversion needs a neural VC model (Seed-VC or
#     RVC) running on an NVIDIA GPU. Neither ships as a simple pip package:
#     you clone the project, download its checkpoints into
#     backend/app/models/seedvc/ (or rvc/), and implement _load_vc() below.
#     A 4GB-VRAM card (e.g. GTX 1650) is borderline for streaming inference;
#     6GB+ is recommended.
# realtime.py calls realtime_available() once per connection and falls back
# to the DSP path automatically, so this seam is always safe to leave empty.

VC_MODELS_DIR = Path(__file__).resolve().parent.parent / "models" / "seedvc"

_vc_lock = threading.Lock()
_vc_model = None
_vc_checked = False


def _load_vc():
    """Load a streaming VC model. Replace with real Seed-VC/RVC loading, e.g.

        import torch
        from seed_vc import StreamingVC   # from the cloned Seed-VC repo
        return StreamingVC.load(VC_MODELS_DIR, device="cuda")
    """
    raise NotImplementedError


def realtime_available() -> bool:
    """True only when torch+CUDA and a VC checkpoint are actually present."""
    global _vc_model, _vc_checked
    if _vc_checked:
        return _vc_model is not None
    with _vc_lock:
        if _vc_checked:
            return _vc_model is not None
        _vc_checked = True
        # Cheap filesystem check FIRST: importing torch takes several seconds
        # cold, which would stall the first realtime WebSocket handshake for
        # every user who hasn't installed a VC model (currently everyone).
        if not VC_MODELS_DIR.exists():
            return False
        try:
            import torch
            if not torch.cuda.is_available():
                return False
            _vc_model = _load_vc()
        except Exception:
            _vc_model = None
        return _vc_model is not None


def convert_realtime(audio: np.ndarray, sr: int, preset_id: str) -> np.ndarray:
    """Drop-in equivalent of dsp.convert_chunk for the neural path."""
    if _vc_model is None:
        raise RuntimeError("neural realtime VC not loaded — check realtime_available() first")
    return _vc_model.infer(audio, sr, preset_id)
