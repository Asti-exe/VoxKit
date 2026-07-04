# voxkit — Technical PRD & Architecture

Open-source AI voice changer. Web-first, mobile later. **Constraint that shapes
every decision below: free and open-source only — no paid APIs, no proprietary
cloud, runnable by one developer at zero cost.** Where the original brief assumed
paid services (Stripe, AWS GPU, Clerk), this document gives the free equivalent
and notes the paid path only as an optional future.

---

## 1. Product Requirements (PRD)

### 1.1 Problem & positioning
Gamers, streamers, and creators want to change their voice in real time and on
recordings without paying per-minute for closed APIs. Existing consumer tools are
subscription-locked and cloud-dependent. voxkit is self-hostable: your machine,
your models, your data.

### 1.2 Feature set and MVP status
| # | Feature | MVP (built) | How it upgrades |
|---|---------|-------------|-----------------|
| 1 | Real-time conversion | DSP over WebSocket, <300ms | Seed-VC/RVC on GPU worker |
| 2 | Upload conversion | Full pipeline, downloadable WAV | swap engine only |
| 3 | Voice cloning | Consent-gated upload + profile | RVC training / OpenVoice V2 embed |
| 4 | Text-to-speech | Placeholder synth + styling | Coqui TTS / F5-TTS |
| 5 | Speech-to-speech | = upload/real-time path | neural SVC preserves words |
| 6 | Voice library | 14 presets across 8 categories | add trained models |
| 7 | Dashboard | auth, usage, projects, history | unchanged |

### 1.3 Non-goals for MVP
Celebrity impersonation, multi-region scaling, enterprise SSO, and pay-per-use
billing are explicitly out. Celebrity-*inspired* stylistic presets are allowed
only as generic archetypes (e.g. "deep narrator"), never named-person clones.

### 1.4 Success metrics
Time-to-first-conversion < 2 min after signup; real-time round-trip < 300ms on a
mid-range CPU; a single dev can stand up the whole stack in one evening.

---

## 2. Technology Recommendations (with the free lens)

### 2.1 Frontend — **Vite + React** for MVP, Next.js when SSR matters
| Option | Verdict for this project |
|--------|--------------------------|
| **Vite + React** | ✅ MVP pick. Fastest dev loop, tiny build (52KB gz here), deploys free to Cloudflare Pages / GitHub Pages as static files. No server needed. |
| Next.js | Great later — SSR/SEO for a marketing site, API routes, and it shares the most code with a future React Native app. Heavier; needs a Node host (Vercel free works). |
| Vue | Excellent DX but smaller component ecosystem for audio/shadcn-style kits. |
| Svelte | Smallest bundles, but fewer devs and libraries; riskier for a solo builder who wants help online. |

Chosen stack: **React + Vite + Tailwind + Zustand**, WebSocket via native
`WebSocket` + WebAudio. (shadcn/ui is React+Tailwind so it drops in directly when
you want richer primitives.) Zustand over Redux: less boilerplate for a solo dev.

### 2.2 Backend — **FastAPI**
| Option | Verdict |
|--------|---------|
| **FastAPI** | ✅ Python (same language as every voice model), native async + WebSockets, auto OpenAPI docs, tiny footprint. Best fit for local AI inference. |
| Node.js | Fine for I/O, but you'd bridge to Python for models anyway. |
| Django | Batteries-included but heavy for an inference-centric API. |
| Go | Fastest runtime, but no ML ecosystem — you'd still call out to Python. |

Architecture: single FastAPI process for MVP (routers + in-process DSP). At scale,
split inference into a separate GPU worker and connect via a queue (see §6).

### 2.3 Auth — **Better Auth (self-host) or Supabase free tier**
| Option | Verdict |
|--------|---------|
| **Supabase Auth (free)** | ✅ Recommended. Free tier includes email + Google + GitHub OAuth, JWTs, and a Postgres you can also use as your prod DB. Zero cost to start. |
| Better Auth | ✅ Fully self-hosted, open source, no vendor at all — best if you want zero external dependency. |
| Clerk / Auth0 | ❌ Paid beyond small tiers; excluded by the constraint. |
| Firebase Auth | Free but Google-proprietary; against the "no proprietary" rule. |

The MVP ships its own stdlib JWT + PBKDF2 so it runs with **zero** external auth
dependency; `/api/auth/oauth` is the seam where Supabase/Better Auth plug in for
Google/GitHub. Session management = stateless JWT (7-day expiry) + optional
refresh via the `sessions` table.

### 2.4 Database — SQLite (MVP) → Postgres (prod)
SQLite is a single file, zero-config, perfect for local dev and small self-hosts.
Move to Postgres (free on Supabase/Neon/Railway) only when you need concurrent
writers or the OAuth integration. SQLAlchemy models are DB-agnostic, so it's a
one-line `VOXKIT_DB_URL` change.

### 2.5 Storage — Local FS (MVP) → MinIO / Cloudflare R2 free tier
Local disk for MVP. MinIO (open source, S3-compatible) when self-hosting at scale;
Cloudflare R2 free tier (10GB, no egress fees) if you want off-box storage without
a cloud bill.

### 2.6 AI voice model comparison
| Model | Quality | Real-time | GPU need | Training | Prod-ready | Role |
|-------|---------|-----------|----------|----------|------------|------|
| **DSP (built-in)** | Basic/fun | ✅ excellent | none (CPU) | none | ✅ today | **MVP default** |
| **Seed-VC** | High | ✅ good (low-latency mode) | modest GPU | zero-shot | ✅ | **MVP+ real-time** |
| **RVC** | Very high | ⚠️ near-real-time | GPU (6GB+) | per-voice .pth | ✅ mature | **Scale-up library** |
| **OpenVoice V2** | High tone-clone | ❌ batch | GPU | few-sec ref | ✅ | **Cloning** |
| **F5-TTS** | Very high TTS | ❌ batch | GPU | zero-shot | ✅ | **TTS scale-up** |
| **Coqui TTS** | High TTS | ⚠️ | CPU-ok/GPU-better | multi-speaker | ✅ | **TTS MVP+** |
| **Fish Speech** | High TTS | ⚠️ | GPU | zero-shot | ✅ | TTS alt |
| **XTTS (Coqui)** | High multilingual TTS | ❌ | GPU | zero-shot | maintenance mode | multilingual |
| **So-VITS-SVC** | Very high singing | ❌ | GPU | per-voice | ⚠️ heavier setup | singing niche |

**Recommended model stack by phase**
- **MVP:** built-in DSP (works now, CPU-only) → add **Seed-VC** for real-time and **Coqui TTS** for speech.
- **Scale-up:** **RVC** library of trained voices + **OpenVoice V2** cloning + **F5-TTS** for premium TTS.
- **Enterprise:** RVC/Seed-VC fleet behind a GPU queue, per-tenant model isolation, batch + streaming workers.

All remain open source; the paid-API ban holds at every phase.

---

## 3. System Architecture (MVP, text diagram)

```
                         ┌──────────────────────────────┐
   Browser (React/Vite)  │  Studio · Real-time · Dash    │
   WebAudio + WebSocket  └───────┬───────────────┬───────┘
             REST /api            │ WS /ws         │ REST
                 ▼                ▼                ▼
        ┌───────────────────────────────────────────────┐
        │              FastAPI (single process)          │
        │  ┌─────────┐ ┌────────┐ ┌──────────┐ ┌───────┐ │
        │  │ auth    │ │convert │ │ realtime │ │ tts   │ │
        │  │ (JWT)   │ │ router │ │  (ws)    │ │router │ │
        │  └────┬────┘ └───┬────┘ └────┬─────┘ └──┬────┘ │
        │       │  rate-limit + quota middleware   │      │
        │       ▼          ▼           ▼           ▼      │
        │   ┌───────────────────────────────────────┐    │
        │   │       engine.convert(audio, preset)   │    │
        │   │   dsp.py  ── swap ──▶  neural.py (GPU) │    │
        │   └───────────────────────────────────────┘    │
        └───────┬────────────────────────┬───────────────┘
                ▼                         ▼
          SQLite / Postgres        Local FS / MinIO / R2
        (users, projects, …)        (audio in/out files)
```

### Scale-up architecture (when you outgrow one box, still free-tier-friendly)
```
 Browser ─▶ Cloudflare Pages (static FE, free)
         ─▶ Render/Railway free web service (FastAPI API + WS gateway)
              │  publishes jobs ▼
         Redis / Redpanda queue (free tier / self-host)
              │  consumed by ▼
         GPU inference worker (self-host on your own GPU box, or a
         spot/community GPU) running Seed-VC/RVC
              ▼
         Postgres (Supabase/Neon free) + R2/MinIO object store
         Prometheus + Grafana (self-host) for metrics/logs
```

---

## 4. Database Design

All tables in `backend/app/db.py`. Keys and indexes below.

| Table | PK | Key FKs | Indexes | Notes |
|-------|----|---------|---------|-------|
| `users` | id | — | `email` (unique) | plan, provider, password_hash |
| `projects` | id | user_id→users | user_id | kind: upload/realtime/tts/clone |
| `audio_files` | id | project_id→projects, user_id→users | project_id, user_id | role: input/output |
| `voice_models` | id | user_id→users | user_id | is_builtin, preset_id, **consent_confirmed** |
| `subscriptions` | id | user_id→users (unique) | — | plan, status, renews_at |
| `usage_logs` | id | user_id→users | (user_id, created_at) composite | action, seconds — powers quotas |
| `payments` | id | user_id→users | user_id | *free MVP has none;* schema reserved for future |
| `sessions` | id | user_id→users | token_hash | optional refresh/rotation |
| `api_keys` | id | user_id→users | user_id, key_hash | hashed, revocable; Pro+ only |

Design choices: usage is event-sourced in `usage_logs` (count + sum per month for
quota) rather than a mutable counter, so it's auditable. `consent_confirmed` on
`voice_models` is a hard gate — no clone row exists without it.

---

## 5. API Design (REST + WebSocket)

Base: `http://localhost:8000`. Full interactive docs auto-generated at `/docs`.

### Auth
```
POST /api/auth/register  {email, password}          → {access_token}
POST /api/auth/login     {email, password}          → {access_token}
GET  /api/auth/me        (Bearer)                    → {id, email, plan}
POST /api/auth/oauth     {email, provider}           → {access_token}   # Supabase/Better Auth seam
```

### Voices
```
GET  /api/voices         (Bearer)  → {builtin:[…], custom:[…]}
POST /api/voices/clone   multipart{name, consent, file} → {id, status}
     403 if consent != true   (deepfake safeguard)
```

### Convert / TTS
```
POST /api/convert        multipart{preset_id, project_name, file}
     → {project_id, file_id, download_url, duration_sec}
     413 if clip > plan limit · 429 if monthly quota hit
GET  /api/convert/download/{file_id}  → audio/wav
POST /api/tts            {text, preset_id} → {file_id, download_url}
```

### Projects / Dashboard
```
GET    /api/projects                → [{id, name, kind, files:[…]}]
DELETE /api/projects/{id}           → {deleted}
GET    /api/dashboard               → {plan, limits, usage:{…}}
```

### Real-time (WebSocket)
```
WS /ws/realtime?token=JWT&preset=male_deep
  → client sends binary PCM16 mono @22050 (≈40–80ms chunks)
  → server streams back converted PCM16
  → JSON control frame {"preset":"robot"} switches voice live
```

**Example — convert (request/response)**
```
curl -F preset_id=male_deep -F file=@clip.wav \
     -H "Authorization: Bearer $TOKEN" localhost:8000/api/convert
→ {"project_id":1,"file_id":1,"download_url":"/api/convert/download/1","duration_sec":4.2}
```

---

## 6. Real-time Streaming Pipeline

```
Mic ─▶ WebAudio ScriptProcessor (1024 frames ≈46ms)
    ─▶ Float32 → PCM16 → WebSocket (binary)
    ─▶ FastAPI ws handler → engine.convert(chunk, preset)
    ─▶ PCM16 back → WebAudio scheduled playback (20ms jitter buffer)
```
- **Chunking:** 40–80ms balances latency vs. per-chunk overhead. Smaller = lower latency, more CPU.
- **Buffering:** 20ms output jitter buffer (`playT` scheduler in `Realtime.jsx`) prevents gaps.
- **Seam smoothing:** 128-sample cross-fade between chunks removes clicks.
- **Compression:** raw PCM on LAN; add Opus (open source) for WAN to cut bandwidth ~10×.
- **Latency budget (DSP/CPU):** capture 46ms + convert 15–40ms + network (localhost ~0) + playout 20ms ≈ **80–110ms**, under the 150ms ideal. Neural models use 320–960ms chunks with overlap-add and target the 300ms ceiling on GPU.

---

## 7. Security, Safety & Compliance

- **Rate limiting:** in-memory sliding window (120 req/60s/IP) in `main.py`; move to Redis for multi-instance.
- **Abuse prevention:** per-plan monthly quotas + max clip length, enforced server-side in `check_quota`.
- **Deepfake safeguards:** cloning requires explicit `consent=true`; no clone stored otherwise. Recommend also watermarking output and blocking named-person targets.
- **Voice-cloning consent system:** `consent_confirmed` column is the record of attestation; surface consent text in UI before upload.
- **File validation:** extension allow-list + size cap + decode-or-reject in `load_audio`.
- **Data encryption:** TLS in transit (host provides it); encrypt object storage at rest (MinIO SSE / R2 default). Hash passwords (PBKDF2) and API keys (never store plaintext).
- **GDPR:** account + `DELETE /api/projects` give data portability/erasure; add a full-account delete cascade (models already `cascade="all, delete"`). Keep `usage_logs` minimal (no content, just action + seconds).

---

## 8. Subscription System (free-first)

MVP is **free-only** — the ban on paid APIs means no Stripe requirement to launch.
Plans still exist as **quota tiers** (enforced today) so you can monetize later:

| Plan | Conversions/mo | Storage | Clones | API | Max clip |
|------|----------------|---------|--------|-----|----------|
| Free | 30 | 100MB | 1 | ✗ | 60s |
| Creator | 500 | 2GB | 5 | ✗ | 5m |
| Pro | 5000 | 20GB | 25 | ✓ | 15m |
| Enterprise | ∞ | ∞ | ∞ | ✓ | ∞ |

**If/when you monetize:** Stripe is the usual choice but is a paid processor. The
architecture seam is a `payments` table + a `/api/billing/webhook` endpoint that
flips `subscriptions.plan`. Open-source alternative: **Lago** (self-host metering)
or **Kill Bill**. Keep this optional — it isn't needed for the zero-cost MVP.

---

## 9. Development Roadmap

### Phase 1 — MVP · 4 weeks · team 1 · cost ₹0
- **Features:** auth, upload convert, real-time DSP, voice library, TTS placeholder, dashboard, cloning-with-consent. *(all built in this repo)*
- **Stack:** FastAPI + SQLite + React/Vite. **Infra:** local Windows PC. **Cost:** $0.
- **Risks:** DSP quality is "fun" not "studio". **Mitigation:** ship it, gather users, then Phase 2. **Deliverables:** runnable self-hosted app (this codebase).

### Phase 2 — Neural quality · 8 weeks · team 1–2 · cost ₹0–low
- **Features:** Seed-VC real-time, RVC voice library, OpenVoice V2 cloning, Coqui/F5-TTS. Postgres + Supabase OAuth (Google/GitHub). Opus compression on WAN.
- **Stack:** + torch, GPU worker split behind Redis queue. **Infra:** your own NVIDIA GPU (or free HF Spaces GPU for demos). **Cost:** $0 self-hosted (electricity only).
- **Risks:** GPU memory limits, model licensing (verify each model's license). **Deliverables:** neural conversion, real cloning, OAuth.

### Phase 3 — Scale & mobile · 12 weeks · team 2–3 · cost low
- **Features:** React Native app (Android→iOS), R2/MinIO storage, Prometheus/Grafana, admin dashboard, optional billing seam.
- **Stack:** + React Native/Expo, Cloudflare Pages, Render/Railway free web tier. **Infra:** free tiers + your GPU box. **Cost:** near $0 until traffic forces paid tiers.
- **Risks:** free-tier limits (cold starts, quotas), iOS mic/background constraints. **Deliverables:** mobile apps, observability, admin tools.

---

## 10. Cost Estimation (honest, free-first)

The whole point is **$0 to run for yourself and small groups.** Costs only appear
if you *choose* to host publicly at scale. Numbers are rough monthly USD.

| Users | Self-host (your PC/GPU) | If you go public on free-ish tiers |
|-------|-------------------------|-----------------------------------|
| 100 | **$0** (electricity ~$5–10) | $0 — Cloudflare Pages + Render free + Supabase free |
| 1,000 | **$0** + your GPU | ~$0–20 — may exceed free DB/storage; Neon/R2 paid crumbs |
| 10,000 | needs a real GPU box | ~$150–400 — 1 GPU instance (community/spot) + Postgres + R2 egress |
| 100,000 | multi-GPU fleet | ~$2k–6k — GPU autoscaling dominates; storage/bandwidth secondary |

Cost drivers, in order: **GPU inference** (by far the largest at scale) ≫ bandwidth
(mitigate with Opus + CDN) > storage (R2 free 10GB, cheap after) > database
(free tiers cover thousands of users). At 100 and 1,000 users you genuinely pay
**nothing** by self-hosting — which is the target this brief set.

---

## 11. Mobile Expansion Path

```
React/Vite web  ──▶  React Native (Expo)  ──▶  Android  ──▶  iOS
```
- **Code reuse:** business logic (API client `lib.js`, Zustand store, types) is
  plain JS → moves as-is. Swap DOM components for RN components; WebAudio →
  `expo-av` / native audio. The FastAPI backend is unchanged.
- **Why RN over Flutter here:** you already have a React codebase and JS API layer;
  RN reuses the most. Flutter would mean rewriting the client in Dart.
- **iOS caveats:** background mic + real-time audio need native modules and
  App Store review of the voice-changer use case.

---

## 12. DevOps & Deployment (free)

- **Docker:** backend `Dockerfile` + `docker-compose.yml` provided. One command up.
- **CI/CD:** GitHub Actions — lint, run the backend test, `npm run build`, deploy FE to Cloudflare Pages / GitHub Pages on push. (Free for public repos.)
- **Kubernetes:** overkill for MVP. When needed, k3d/kind locally, then a managed free-ish cluster; keep the GPU worker as its own deployment.
- **Terraform:** optional — only once you provision real infra. For free tiers, their dashboards suffice.
- **Deployment targets (all free tier):** FE → Cloudflare Pages / GitHub Pages / Vercel free. API → Render / Railway free (mind cold starts + WS support) or self-host. GPU demos → Hugging Face Spaces. DB → Supabase / Neon. Storage → R2.

---

## 13. Folder Structure (as built)

```
voxkit/
├── backend/
│   ├── app/
│   │   ├── engine/    dsp.py · neural.py · audio_io.py
│   │   ├── routers/   auth.py · voices.py · convert.py · tts.py · dashboard.py · realtime.py
│   │   ├── db.py · auth.py · config.py · main.py
│   ├── requirements.txt · run.py · Dockerfile · .env.example
├── frontend/
│   ├── src/
│   │   ├── components/  Auth · Studio · Realtime · Dashboard · ui
│   │   ├── App.jsx · main.jsx · lib.js · index.css
│   ├── package.json · vite.config.js · tailwind.config.js
├── docs/   this file
└── docker-compose.yml · README.md
```

---

## 14. MVP Build Strategy (summary)

1. Run the provided backend + frontend locally — you have a working voice changer today.
2. Get 10–20 real users (Discord/streamers) on the DSP version; collect which voices they want.
3. Phase 2: drop **Seed-VC** into `neural.py`, switch the import — real-time neural quality, still free.
4. Add Supabase OAuth + Postgres when you need Google/GitHub login and concurrency.
5. Only introduce paid infra when self-hosting genuinely can't keep up — and even then, GPU is the one line item that matters.

Everything above honors the hard constraint: **open source, self-hostable, zero
API cost, zero licensing cost, runnable by a single developer.**
