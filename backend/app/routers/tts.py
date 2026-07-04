import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db, User, Project, AudioFile, UsageLog, VoiceModel
from ..auth import get_current_user, check_quota
from ..config import STORAGE_DIR
from ..engine.audio_io import save_wav
from ..engine.dsp import style as dsp_style, PRESETS
from ..engine import tts_piper
from ..engine.tts_piper import PIPER_VOICES, PRESET_TO_PIPER, CHARACTER_BASE
from ..engine import neural

router = APIRouter(prefix="/api/tts", tags=["tts"])

# Character presets get a SMALL pitch/formant shift plus their effect chain
# on top of Piper speech. These are deliberately far below the raw PRESETS
# values (tuned for arbitrary uploaded audio): heavy phase-vocoder shifting
# of already-natural speech is what used to make TTS sound robotic. Natural
# voices get NO processing at all — the Piper voice IS the output.
_CHARACTER_STYLE: dict[str, tuple[float, float]] = {
    "cartoon":    (2.5,  1.10),
    "chipmunk":   (4.0,  1.12),
    "anime_girl": (2.0,  1.08),
    "monster":    (-3.0, 0.93),
    "goblin":     (-1.5, 1.05),
    "robot":      (0.0,  1.00),   # character comes from ring-mod effect
    "android":    (0.0,  1.00),   # character comes from bitcrush effect
    "radio":      (0.0,  1.00),   # character comes from bandpass effect
}


class TTSIn(BaseModel):
    text: str
    preset_id: str = "piper_amy"


def _clone_sample_path(preset_id: str, db: Session, user: User) -> str:
    vm_id = int(preset_id.removeprefix("clone_"))
    vm = db.get(VoiceModel, vm_id)
    if not vm or vm.user_id != user.id:
        raise HTTPException(404, "Voice clone not found")
    return vm.sample_path


@router.post("")
def tts(body: TTSIn, db: Session = Depends(get_db),
        user: User = Depends(get_current_user)):
    if not body.text.strip():
        raise HTTPException(400, "Text is empty")
    pid = body.preset_id
    known = (pid in PIPER_VOICES or pid in PRESET_TO_PIPER
             or pid in CHARACTER_BASE or pid.startswith("clone_"))
    if not known:
        pid = "piper_amy"
    check_quota(db, user)

    sr = 22050
    if pid.startswith("clone_"):
        # Voice cloning stays on XTTS (Piper cannot clone). Slow but real.
        speaker_wav = _clone_sample_path(pid, db, user)
        styled, sr = neural.synthesize(body.text, sr_out=sr, speaker_wav=speaker_wav)
    elif pid in CHARACTER_BASE:
        speech, sr = tts_piper.synthesize(body.text, CHARACTER_BASE[pid], sr_out=sr)
        pitch, formant = _CHARACTER_STYLE.get(pid, (0.0, 1.0))
        effect = PRESETS[pid].effect if pid in PRESETS else None
        styled = dsp_style(speech, sr, pitch, formant, effect)
    else:
        # Natural voice: pure Piper output, no DSP of any kind.
        voice_id = pid if pid in PIPER_VOICES else PRESET_TO_PIPER[pid]
        styled, sr = tts_piper.synthesize(body.text, voice_id, sr_out=sr)
    if len(styled) == 0:
        raise HTTPException(422, "Nothing to synthesize")
    out_bytes = save_wav(styled, sr)

    proj = Project(user_id=user.id, name=f"TTS: {body.text[:30]}",
                   kind="tts", preset_id=body.preset_id)
    db.add(proj); db.flush()
    out_name = f"tts_{user.id}_{uuid.uuid4().hex}.wav"
    (STORAGE_DIR / out_name).write_bytes(out_bytes)
    af = AudioFile(project_id=proj.id, user_id=user.id, role="output",
                   path=str(STORAGE_DIR / out_name), filename=out_name,
                   size_bytes=len(out_bytes), duration_sec=len(styled) / sr)
    db.add(af)
    db.add(UsageLog(user_id=user.id, action="tts", seconds=len(styled) / sr))
    db.commit(); db.refresh(af)
    return {"file_id": af.id, "download_url": f"/api/convert/download/{af.id}"}
