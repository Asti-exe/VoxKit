import hashlib, hmac, base64, json, time
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from .config import JWT_SECRET, JWT_EXPIRE_HOURS, PLANS
from .db import get_db, User, UsageLog

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


# --- password hashing (stdlib PBKDF2, no external deps) ---
def hash_password(pw: str) -> str:
    salt = hashlib.sha256(str(time.time()).encode()).digest()[:16]
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 100_000)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(pw: str, stored: str) -> bool:
    try:
        salt_b64, dk_b64 = stored.split("$")
        salt = base64.b64decode(salt_b64)
        dk = base64.b64decode(dk_b64)
        test = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 100_000)
        return hmac.compare_digest(dk, test)
    except Exception:
        return False


# --- minimal JWT (HS256) with stdlib only ---
def _b64(d: bytes) -> str:
    return base64.urlsafe_b64encode(d).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def create_token(user_id: int) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": user_id, "exp": int((datetime.utcnow() + timedelta(hours=JWT_EXPIRE_HOURS)).timestamp())}
    seg = _b64(json.dumps(header).encode()) + "." + _b64(json.dumps(payload).encode())
    sig = hmac.new(JWT_SECRET.encode(), seg.encode(), hashlib.sha256).digest()
    return seg + "." + _b64(sig)


def decode_token(token: str) -> int | None:
    try:
        seg, sig = token.rsplit(".", 1)
        expected = hmac.new(JWT_SECRET.encode(), seg.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64d(sig), expected):
            return None
        payload = json.loads(_b64d(seg.split(".")[1]))
        if payload["exp"] < time.time():
            return None
        return int(payload["sub"])
    except Exception:
        return None


def get_current_user(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    uid = decode_token(token)
    if uid is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user


def check_quota(db: Session, user: User, seconds: float = 0.0):
    """Enforce monthly conversion + duration limits per plan."""
    plan = PLANS.get(user.plan, PLANS["free"])
    if plan["max_seconds"] != -1 and seconds > plan["max_seconds"]:
        raise HTTPException(413, f"Clip too long for '{user.plan}' plan "
                                 f"(limit {plan['max_seconds']}s). Upgrade for more.")
    if plan["conversions"] == -1:
        return
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = db.query(UsageLog).filter(
        UsageLog.user_id == user.id,
        UsageLog.created_at >= month_start,
        UsageLog.action.in_(["convert", "tts", "realtime"]),
    ).count()
    if used >= plan["conversions"]:
        raise HTTPException(429, f"Monthly limit reached ({plan['conversions']} on "
                                 f"'{user.plan}'). Upgrade to continue.")
