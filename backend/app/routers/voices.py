import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.orm import Session
from ..db import get_db, User, VoiceModel
from ..auth import get_current_user
from ..config import STORAGE_DIR, PLANS, ALLOWED_AUDIO
from ..engine.dsp import list_presets, PRESETS
from ..engine.tts_piper import PIPER_VOICES, CHARACTER_BASE, voice_available

router = APIRouter(prefix="/api/voices", tags=["voices"])


@router.get("")
def all_voices(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    builtin = [{**p, "builtin": True} for p in list_presets()]
    custom = db.query(VoiceModel).filter(VoiceModel.user_id == user.id).all()
    cloned = [{"id": f"clone_{v.id}", "name": v.name, "category": "custom",
               "description": "Your cloned voice", "builtin": False} for v in custom]
    # TTS picker: natural Piper voices first (clean, no processing), then the
    # character presets (Piper speech + effect), then the user's clones.
    tts = [{"id": v.id, "name": f"{v.name} (US)", "category": v.category,
            "description": v.description, "builtin": True}
           for v in PIPER_VOICES.values() if voice_available(v.id)]
    tts += [{"id": pid, "name": PRESETS[pid].name, "category": "character",
             "description": PRESETS[pid].description, "builtin": True}
            for pid in CHARACTER_BASE if pid in PRESETS]
    return {"builtin": builtin, "custom": cloned, "tts": tts}


@router.post("/clone")
async def clone_voice(
    name: str = Form(...),
    consent: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Deepfake safeguard: explicit consent is mandatory before any cloning.
    if not consent:
        raise HTTPException(403, "You must confirm you have consent to clone "
                                 "this voice and will not impersonate anyone.")
    plan = PLANS.get(user.plan, PLANS["free"])
    count = db.query(VoiceModel).filter(VoiceModel.user_id == user.id).count()
    if plan["clones"] != -1 and count >= plan["clones"]:
        raise HTTPException(429, f"Voice-clone limit reached for '{user.plan}' plan.")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_AUDIO:
        raise HTTPException(415, f"Unsupported file type '{ext}'")

    fname = f"clone_{user.id}_{uuid.uuid4().hex}{ext}"
    dest = STORAGE_DIR / fname
    dest.write_bytes(await file.read())

    vm = VoiceModel(user_id=user.id, name=name, category="custom",
                    sample_path=str(dest), consent_confirmed=True)
    db.add(vm); db.commit(); db.refresh(vm)
    # NOTE: for the DSP MVP a clone maps to a nearest-preset heuristic.
    # Swap engine/neural.py to train a real RVC/Seed-VC embedding here.
    return {"id": f"clone_{vm.id}", "name": vm.name, "status": "ready"}
