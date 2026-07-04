import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from ..db import get_db, User, Project, AudioFile, UsageLog
from ..auth import get_current_user, check_quota, decode_token
from ..config import STORAGE_DIR, ALLOWED_AUDIO, MAX_UPLOAD_MB
from ..engine.audio_io import load_audio, save_wav
from ..engine.dsp import convert as dsp_convert, PRESETS

router = APIRouter(prefix="/api/convert", tags=["convert"])


@router.post("")
async def convert_upload(
    preset_id: str = Form(...),
    project_name: str = Form("Untitled"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if preset_id not in PRESETS and not preset_id.startswith("clone_"):
        raise HTTPException(400, f"Unknown voice '{preset_id}'")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_AUDIO:
        raise HTTPException(415, f"Unsupported file type '{ext}'")

    raw = await file.read()
    if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {MAX_UPLOAD_MB}MB")

    try:
        x, sr = load_audio(raw)
    except Exception:
        raise HTTPException(422, "Could not decode audio file")

    duration = len(x) / sr
    check_quota(db, user, duration)

    # clone_* falls back to a preset mapping in the DSP MVP
    effective = preset_id if preset_id in PRESETS else "female_soft"
    y = dsp_convert(x, sr, effective)
    out_bytes = save_wav(y, sr)

    proj = Project(user_id=user.id, name=project_name, kind="upload", preset_id=preset_id)
    db.add(proj); db.flush()

    out_name = f"out_{user.id}_{uuid.uuid4().hex}.wav"
    out_path = STORAGE_DIR / out_name
    out_path.write_bytes(out_bytes)

    af = AudioFile(project_id=proj.id, user_id=user.id, role="output",
                   path=str(out_path), filename=out_name,
                   size_bytes=len(out_bytes), duration_sec=duration)
    db.add(af)
    db.add(UsageLog(user_id=user.id, action="convert", seconds=duration))
    db.commit(); db.refresh(af)

    return {"project_id": proj.id, "file_id": af.id,
            "download_url": f"/api/convert/download/{af.id}",
            "duration_sec": round(duration, 2)}


@router.get("/download/{file_id}")
def download(file_id: int, token: str | None = Query(None),
             authorization: str | None = Header(None),
             db: Session = Depends(get_db)):
    # <audio>/<a> tags can't send an Authorization header, so also accept
    # the JWT as a query param (same pattern as the /ws/realtime socket).
    bearer = authorization.split(" ", 1)[1] if authorization and authorization.lower().startswith("bearer ") else None
    uid = decode_token(token or bearer or "")
    if uid is None:
        raise HTTPException(401, "Not authenticated")
    af = db.get(AudioFile, file_id)
    if not af or af.user_id != uid:
        raise HTTPException(404, "Not found")
    return FileResponse(af.path, media_type="audio/wav", filename=af.filename)
