"""
Real-time streaming voice conversion over WebSocket.

Protocol (binary + JSON control):
  1. Client connects: ws://host/ws/realtime?token=JWT&preset=male_warm&sr=48000
     `sr` is the browser AudioContext's REAL sample rate. Browsers (especially
     Chrome on Windows) typically run the audio stack at 48000 Hz no matter
     what rate you request — a hard-coded 22050 on either side plays audio at
     the wrong speed/pitch or breaks entirely. The engine is sample-rate
     agnostic, so we simply run the whole conversion at the client's rate:
     no resampling, no mismatch, lowest latency.
  2. Client streams raw PCM16 mono binary frames (~20-50ms chunks).
  3. Server converts each chunk and streams PCM16 back (binary frames).
  4. Control JSON frames may change preset live: {"preset":"robot"}
     Server acks with {"ok":true,"preset":...}.

Loudness: chunks are NOT peak-normalized (normalizing near-silent gaps would
blast noise to full volume — the old "bombarding" bug). Instead a gentle
slew-limited AGC nudges speech toward a comfortable level, gated so silence
is never amplified.

Honest quality note: this CPU DSP path (pitch/formant/effects) is low-latency
but cannot make you sound like a fully different human being. For that,
install the optional GPU neural path (Seed-VC/RVC) — see engine/neural.py.
"""
import json
import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from ..auth import decode_token
from ..db import SessionLocal, User
from ..engine.dsp import convert_chunk as dsp_convert_chunk, PRESETS
from ..engine.audio_io import pcm16_to_float, float_to_pcm16
from ..engine import neural

router = APIRouter()

FADE = 128            # samples cross-faded between chunks to avoid clicks
MAX_CHUNK = 1 << 17   # 128k samples (~2.7s @48k) — reject absurd frames


class _Agc:
    """Slew-limited automatic gain: keep speech near a comfortable RMS.

    - Gated: chunks below the noise floor never update or receive extra gain,
      so silence stays silent (no pumping, no noise blasts).
    - Slew-limited: gain moves gradually toward the target, so word-to-word
      loudness is steady instead of jumpy.
    """

    def __init__(self, target_rms: float = 0.09, max_gain: float = 6.0,
                 floor: float = 0.004, slew: float = 0.25):
        self.target, self.max_gain, self.floor, self.slew = target_rms, max_gain, floor, slew
        self.gain = 1.0

    def __call__(self, y: np.ndarray) -> np.ndarray:
        rms = float(np.sqrt(np.mean(y * y)) + 1e-12)
        if rms > self.floor:
            want = min(self.target / rms, self.max_gain)
            self.gain += (want - self.gain) * self.slew
        return np.clip(y * self.gain, -1.0, 1.0).astype(np.float32)


@router.websocket("/ws/realtime")
async def realtime(ws: WebSocket, token: str = Query(...),
                   preset: str = Query("male_warm"),
                   sr: int = Query(48000, ge=8000, le=96000)):
    uid = decode_token(token)
    if uid is None:
        await ws.close(code=4401); return
    db = SessionLocal()
    user = db.get(User, uid); db.close()
    if not user:
        await ws.close(code=4401); return

    await ws.accept()
    if preset not in PRESETS:
        preset = "male_warm"
    # Optional GPU neural VC (Seed-VC/RVC) if installed; DSP otherwise.
    use_neural = neural.realtime_available()
    await ws.send_text(json.dumps({"ok": True, "preset": preset, "sr": sr,
                                   "engine": "neural" if use_neural else "dsp"}))

    tail = np.zeros(FADE, dtype=np.float32)
    agc = _Agc()
    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if "text" in msg and msg["text"]:
                try:
                    ctrl = json.loads(msg["text"])
                    if ctrl.get("preset") in PRESETS:
                        preset = ctrl["preset"]
                        await ws.send_text(json.dumps({"ok": True, "preset": preset}))
                except Exception:
                    pass
                continue
            if "bytes" not in msg or msg["bytes"] is None:
                continue

            x = pcm16_to_float(msg["bytes"])
            if x.size == 0 or x.size > MAX_CHUNK:
                continue
            # convert_chunk skips per-chunk peak normalization; AGC below
            # handles audibility without amplifying silence.
            if use_neural:
                y = neural.convert_realtime(x, sr, preset)
            else:
                y = dsp_convert_chunk(x, sr, preset)
            y = agc(y)

            # cross-fade with previous tail to avoid clicks at chunk seams
            n = min(FADE, len(y))
            ramp = np.linspace(0, 1, n, dtype=np.float32)
            y[:n] = y[:n] * ramp + tail[:n] * (1 - ramp)
            tail = y[-FADE:].copy() if len(y) >= FADE else np.zeros(FADE, dtype=np.float32)

            await ws.send_bytes(float_to_pcm16(y))
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await ws.close(code=1011)
        except Exception:
            pass
