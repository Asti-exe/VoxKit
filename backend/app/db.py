from datetime import datetime
from sqlalchemy import (create_engine, Column, Integer, String, Float, Boolean,
                        DateTime, ForeignKey, Text, Index)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from .config import DB_URL

connect_args = {"check_same_thread": False} if DB_URL.startswith("sqlite") else {}
engine = create_engine(DB_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(120))
    plan = Column(String(32), default="free", nullable=False)
    provider = Column(String(32), default="email")  # email|google|github
    created_at = Column(DateTime, default=datetime.utcnow)
    projects = relationship("Project", back_populates="owner", cascade="all, delete")
    voices = relationship("VoiceModel", back_populates="owner", cascade="all, delete")


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    kind = Column(String(32), default="upload")  # upload|realtime|tts|clone
    preset_id = Column(String(64))
    created_at = Column(DateTime, default=datetime.utcnow)
    owner = relationship("User", back_populates="projects")
    files = relationship("AudioFile", back_populates="project", cascade="all, delete")


class AudioFile(Base):
    __tablename__ = "audio_files"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(16), default="output")  # input|output
    path = Column(String(500), nullable=False)
    filename = Column(String(300))
    size_bytes = Column(Integer, default=0)
    duration_sec = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    project = relationship("Project", back_populates="files")


class VoiceModel(Base):
    __tablename__ = "voice_models"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(64), default="custom")
    is_builtin = Column(Boolean, default=False)
    preset_id = Column(String(64))          # for builtin DSP presets
    sample_path = Column(String(500))       # for cloned voices
    consent_confirmed = Column(Boolean, default=False)  # deepfake safeguard
    created_at = Column(DateTime, default=datetime.utcnow)
    owner = relationship("User", back_populates="voices")


class Subscription(Base):
    __tablename__ = "subscriptions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    plan = Column(String(32), default="free")
    status = Column(String(32), default="active")
    renews_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)


class UsageLog(Base):
    __tablename__ = "usage_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    action = Column(String(64))            # convert|tts|clone|realtime
    seconds = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class ApiKey(Base):
    __tablename__ = "api_keys"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    key_hash = Column(String(255), nullable=False, index=True)
    label = Column(String(120))
    revoked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


Index("ix_usage_user_time", UsageLog.user_id, UsageLog.created_at)


def init_db():
    Base.metadata.create_all(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
