from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from ..db import get_db, User, Project, AudioFile, UsageLog
from ..auth import get_current_user
from ..config import PLANS

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/projects")
def list_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    projs = db.query(Project).filter(Project.user_id == user.id) \
        .order_by(Project.created_at.desc()).all()
    out = []
    for p in projs:
        files = db.query(AudioFile).filter(AudioFile.project_id == p.id).all()
        out.append({
            "id": p.id, "name": p.name, "kind": p.kind, "preset_id": p.preset_id,
            "created_at": p.created_at.isoformat(),
            "files": [{"id": f.id, "role": f.role,
                       "download_url": f"/api/convert/download/{f.id}",
                       "duration_sec": round(f.duration_sec, 2)} for f in files],
        })
    return out


@router.delete("/projects/{pid}")
def delete_project(pid: int, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    p = db.get(Project, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(p); db.commit()
    return {"deleted": pid}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = db.query(UsageLog).filter(
        UsageLog.user_id == user.id, UsageLog.created_at >= month_start,
        UsageLog.action.in_(["convert", "tts", "realtime"])).count()
    seconds = db.query(func.coalesce(func.sum(UsageLog.seconds), 0.0)).filter(
        UsageLog.user_id == user.id, UsageLog.created_at >= month_start).scalar()
    storage = db.query(func.coalesce(func.sum(AudioFile.size_bytes), 0)).filter(
        AudioFile.user_id == user.id).scalar()
    plan = PLANS.get(user.plan, PLANS["free"])
    projects = db.query(Project).filter(Project.user_id == user.id).count()
    return {
        "plan": user.plan,
        "limits": plan,
        "usage": {
            "conversions_this_month": used,
            "seconds_this_month": round(float(seconds), 1),
            "storage_mb": round(storage / 1_000_000, 2),
            "projects": projects,
        },
    }
