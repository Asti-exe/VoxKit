from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from ..db import get_db, User, Subscription
from ..auth import hash_password, verify_password, create_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    display_name: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/register", response_model=TokenOut)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(400, "Email already registered")
    user = User(email=body.email, password_hash=hash_password(body.password),
                display_name=body.display_name or body.email.split("@")[0])
    db.add(user)
    db.flush()
    db.add(Subscription(user_id=user.id, plan="free"))
    db.commit()
    return TokenOut(access_token=create_token(user.id))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    return TokenOut(access_token=create_token(user.id))


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email,
            "display_name": user.display_name, "plan": user.plan}


# OAuth (Google / GitHub) is wired via Supabase or Better Auth in production.
# See docs — the frontend redirects to the provider and posts the returned
# identity here; this endpoint upserts the user and issues our own JWT.
@router.post("/oauth", response_model=TokenOut)
def oauth(email: EmailStr, provider: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(email=email, password_hash="oauth", provider=provider,
                    display_name=email.split("@")[0])
        db.add(user); db.flush()
        db.add(Subscription(user_id=user.id, plan="free"))
        db.commit()
    return TokenOut(access_token=create_token(user.id))
