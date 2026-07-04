import time
from collections import defaultdict, deque
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .db import init_db
from .routers import auth, voices, convert, tts, dashboard, realtime

app = FastAPI(title="voxkit API", version="0.1.0",
              description="Open-source, self-hostable AI voice changer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # tighten to your frontend origin in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- simple in-memory rate limiter (per IP, sliding window) ---
_WINDOW, _MAX = 60, 120          # 120 requests / 60s / IP
_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    ip = request.client.host if request.client else "?"
    now = time.time()
    q = _hits[ip]
    while q and q[0] < now - _WINDOW:
        q.popleft()
    if len(q) >= _MAX:
        return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
    q.append(now)
    return await call_next(request)


@app.on_event("startup")
def _startup():
    init_db()


@app.get("/api/health")
def health():
    return {"status": "ok", "engine": "dsp"}


app.include_router(auth.router)
app.include_router(voices.router)
app.include_router(convert.router)
app.include_router(tts.router)
app.include_router(dashboard.router)
app.include_router(realtime.router)
