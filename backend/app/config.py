import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.getenv("VOXKIT_STORAGE", BASE_DIR / "storage"))
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

DB_URL = os.getenv("VOXKIT_DB_URL", f"sqlite:///{BASE_DIR / 'voxkit.db'}")
JWT_SECRET = os.getenv("VOXKIT_JWT_SECRET", "dev-secret-change-me")
JWT_ALG = "HS256"
JWT_EXPIRE_HOURS = 24 * 7

# Free-tier plan limits (conversions/month, storage MB, cloned voices)
PLANS = {
    "free":    {"conversions": 30,   "storage_mb": 100,   "clones": 1,  "api": False, "max_seconds": 60},
    "creator": {"conversions": 500,  "storage_mb": 2000,  "clones": 5,  "api": False, "max_seconds": 300},
    "pro":     {"conversions": 5000, "storage_mb": 20000, "clones": 25, "api": True,  "max_seconds": 900},
    "enterprise": {"conversions": -1, "storage_mb": -1,   "clones": -1, "api": True,  "max_seconds": -1},
}
ALLOWED_AUDIO = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".webm"}
MAX_UPLOAD_MB = 25
