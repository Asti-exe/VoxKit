# VoxKit — open-source, self-hostable AI voice changer

A zero-cost voice platform you run entirely on your own PC. No paid APIs, no
cloud bill, no licensing. FastAPI + SQLite backend, React + Vite + Tailwind
frontend, real neural text-to-speech (Piper), real neural voice cloning
(XTTS-v2), and a low-latency DSP engine for live mic conversion.

## Features

| Feature | Engine | Speed | Quality |
|---|---|---|---|
| **Text-to-speech** | [Piper](https://github.com/rhasspy/piper) neural TTS, 5 US-English voices | ~1–5s per sentence on CPU | Natural human speech |
| **Character TTS** | Piper + effect chain (robot, cartoon, monster, radio, …) | same | Stylized on purpose |
| **Voice cloning** | [Coqui XTTS-v2](https://github.com/idiap/coqui-ai-TTS) zero-shot | 10–50s per sentence (GPU helps a lot) | Speaks anything in the cloned voice |
| **Real-time mic conversion** | Classical DSP (pitch/formant/effects) | ~50–150ms round trip | Subtle natural shifts + character effects¹ |
| **Upload conversion** | Same DSP presets | seconds | same¹ |

¹ **Honest limits:** CPU DSP shifts and colors your voice; it cannot make you
sound like a fully different human in real time. That requires a neural VC
model (Seed-VC/RVC) on an NVIDIA GPU — VoxKit ships a documented seam for it
(`backend/app/engine/neural.py`), off by default.

Also included: email+JWT auth, per-plan quotas, project history/downloads
dashboard, rate limiting, file validation, and a mandatory consent gate on
voice cloning (deepfake safeguard).

## Quick start (Windows 11 · 16GB RAM · GPU optional)

### 1. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # then edit VOXKIT_JWT_SECRET
python run.py                 # http://localhost:8000  (API docs at /docs)
```

> GPU owners: for CUDA torch (faster voice cloning), install torch first:
> `pip install --index-url https://download.pytorch.org/whl/cu121 torch torchaudio`

### 2. Download the Piper TTS voices (~900MB, one time)

13 voices: 10 natural US (5 female, 5 male) + 3 UK accents (British, Scottish,
Northern English).

```powershell
cd backend\app\models\tts   # create it if missing
$base = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en"
foreach ($v in @("en_US/amy/medium/en_US-amy-medium", "en_US/lessac/medium/en_US-lessac-medium",
                 "en_US/ryan/high/en_US-ryan-high", "en_US/hfc_female/medium/en_US-hfc_female-medium",
                 "en_US/hfc_male/medium/en_US-hfc_male-medium", "en_US/joe/medium/en_US-joe-medium",
                 "en_US/john/medium/en_US-john-medium", "en_US/kristin/medium/en_US-kristin-medium",
                 "en_US/bryce/medium/en_US-bryce-medium", "en_US/ljspeech/high/en_US-ljspeech-high",
                 "en_GB/alan/medium/en_GB-alan-medium", "en_GB/alba/medium/en_GB-alba-medium",
                 "en_GB/northern_english_male/medium/en_GB-northern_english_male-medium")) {
  $name = Split-Path $v -Leaf
  curl.exe -sL -o "$name.onnx" "$base/$v.onnx"
  curl.exe -sL -o "$name.onnx.json" "$base/$v.onnx.json"
}
```

(Voice cloning's XTTS model, ~2GB, downloads itself on first clone use and is
cached under `%LOCALAPPDATA%\tts`.)

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev                   # http://localhost:5173  (proxies /api and /ws)
```

Open http://localhost:5173, register an account, and go.

### Or with Docker

```powershell
docker compose up --build     # backend only; run the frontend via npm
```

## How the pieces fit

```
Text ──► Piper TTS (natural US voice) ──► [character effect chain]* ──► WAV
Text ──► XTTS-v2 + your uploaded sample (clone_*) ─────────────────► WAV
Mic  ──► AudioWorklet ──► WebSocket (browser's real sample rate) ──► DSP chunk
         convert (no per-chunk normalize, gated AGC) ──► WebSocket ──► playback
Upload ► decode ► DSP preset convert ► WAV download
```

\* Natural voices are served **clean** — no pitch/formant post-processing.
Character presets (robot, cartoon, chipmunk, monster, goblin, android, radio,
anime) apply a small shift and/or effect on top.

### Real-time design notes
- The browser sends its **actual** `AudioContext.sampleRate` (usually 48000 on
  Windows/Chrome) as `?sr=`; the server runs the whole DSP chain at that rate.
  No resampling, no rate mismatch, no chipmunk artifacts.
- Mic capture uses an **AudioWorklet** (not the deprecated ScriptProcessorNode).
- Chunks are **not** peak-normalized (that amplified silence into noise
  blasts); a gated, slew-limited AGC keeps speech at a steady audible level.
- The UI shows connection status plus live mic/output level meters, and
  auto-reconnects up to 5 times.

## Project layout

```
voxkit/
├── backend/
│   └── app/
│       ├── engine/
│       │   ├── dsp.py        # presets + pitch/formant/effects (CPU, realtime)
│       │   ├── tts_piper.py  # Piper neural TTS (natural US voices)
│       │   ├── neural.py     # XTTS cloning + optional Seed-VC/RVC seam
│       │   └── audio_io.py   # decode/encode, PCM16 helpers
│       ├── routers/          # auth · voices · convert · tts · dashboard · realtime(ws)
│       ├── models/tts/       # downloaded Piper .onnx voices (gitignored)
│       ├── db.py             # users, projects, files, voices, subs, usage, api_keys
│       ├── auth.py           # JWT + PBKDF2 + quotas
│       └── main.py
├── frontend/                 # React + Vite + Tailwind + Zustand
├── docs/                     # PRD, architecture, DB, API, roadmap, costs
└── docker-compose.yml
```

## API sketch

- `POST /api/auth/register` · `POST /api/auth/login` · `GET /api/auth/me`
- `GET /api/voices` → `{builtin, custom, tts}` voice lists
- `POST /api/tts` `{text, preset_id}` → `{file_id, download_url}`
- `POST /api/convert` (multipart) → converted WAV
- `POST /api/voices/clone` (multipart + consent) → `clone_<id>` voice
- `GET /api/convert/download/{id}?token=JWT`
- `WS /ws/realtime?token=JWT&preset=male_warm&sr=48000` (PCM16 in/out)
- `GET /api/projects` · `GET /api/dashboard`

Interactive docs at `http://localhost:8000/docs`.

## Verification checklist

1. **TTS is natural:** Studio → Text to speech → pick "Amy (US)" → type a
   sentence → Convert. You should hear clear, pleasant US-English speech
   within a few seconds. Try "Hudson (US)" for male.
2. **Characters are separate:** pick "Robot" or "Cartoon" in the same picker —
   stylized on purpose; the natural voices stay clean.
3. **Cloning:** clone a voice (consent required), then select it in the TTS
   picker. First use downloads ~2GB (XTTS) and each sentence takes a while —
   that's the quality/speed tradeoff, not a bug.
4. **Real-time:** Real-Time tab → Start microphone (allow mic, wear
   headphones). The status dot turns green, the mic meter moves as you speak,
   the out meter moves as audio returns, and you hear your converted voice in
   ~0.1s. Quiet pauses stay quiet.
5. **Upload:** drop a WAV/MP3, pick a preset, convert, play + download.

## Security & ethics

- Voice cloning requires an explicit consent confirmation and is tied to your
  account.
- Do not clone or imitate a real person's voice without their permission.
- Rate limiting (120 req/min/IP), upload size/type validation, per-plan quotas.

MIT licensed. Everything self-hostable.
