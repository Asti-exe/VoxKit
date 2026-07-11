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
from ..engine.dsp import StreamVoice, PRESETS
from ..engine.audio_io import pcm16_to_float, float_to_pcm16
from ..engine import neural

router = APIRouter()

MAX_CHUNK = 1 << 15   # 32k samples (~0.7s @48k) — reject absurd frames


class _Agc:
    """Gated AGC with asymmetric slew and a peak limiter.

    - Gated: chunks below the noise floor never update the gain and are never
      boosted, so silence stays silent (no pumping, no noise blasts).
    - Asymmetric: gain RISES slowly (a quiet word can't wind the gain up fast
      enough to make the next loud word explode) but FALLS fast (loud input
      ducks immediately instead of distorting).
    - Peak limiter: gain is capped so no chunk can ever exceed -0.5 dBFS —
      without this, gain wound up during quiet speech hard-clipped the next
      loud onset into crunchy distortion.
    """

    def __init__(self, target_rms: float = 0.08, max_gain: float = 4.0,
                 floor: float = 0.004, up: float = 0.08, down: float = 0.5):
        self.target, self.max_gain, self.floor = target_rms, max_gain, floor
        self.up, self.down = up, down
        self.gain = 1.0

    def __call__(self, y: np.ndarray) -> np.ndarray:
        rms = float(np.sqrt(np.mean(y * y)) + 1e-12)
        if rms > self.floor:
            want = min(self.target / rms, self.max_gain)
            rate = self.down if want < self.gain else self.up
            self.gain += (want - self.gain) * rate
        peak = float(np.max(np.abs(y))) + 1e-9
        if peak * self.gain > 0.95:          # limiter: never clip
            self.gain = 0.95 / peak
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

    # StreamVoice is stateful: its pitch shifter and effects run continuously
    # across chunks, so output is seamless regardless of chunk boundaries.
    voice = StreamVoice(sr, preset)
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
                        voice.set_preset(preset)
                        await ws.send_text(json.dumps({"ok": True, "preset": preset}))
                except Exception:
                    pass
                continue
            if "bytes" not in msg or msg["bytes"] is None:
                continue

            x = pcm16_to_float(msg["bytes"])
            if x.size == 0 or x.size > MAX_CHUNK:
                continue
            if use_neural:
                y = neural.convert_realtime(x, sr, preset)
            else:
                y = voice.process(x)
            y = agc(y)
            await ws.send_bytes(float_to_pcm16(y))
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await ws.close(code=1011)
        except Exception:
            pass
