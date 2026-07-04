import io
import numpy as np
import soundfile as sf

TARGET_SR = 22050


def load_audio(data: bytes) -> tuple[np.ndarray, int]:
    """Decode uploaded bytes to mono float32 at TARGET_SR."""
    x, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != TARGET_SR:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(sr, TARGET_SR)
        x = resample_poly(x, TARGET_SR // g, sr // g).astype(np.float32)
        sr = TARGET_SR
    return x.astype(np.float32), sr


def save_wav(x: np.ndarray, sr: int) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, x, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def pcm16_to_float(pcm: bytes) -> np.ndarray:
    return (np.frombuffer(pcm, dtype="<i2").astype(np.float32)) / 32768.0


def float_to_pcm16(x: np.ndarray) -> bytes:
    x = np.clip(x, -1.0, 1.0)
    return (x * 32767).astype("<i2").tobytes()
