"""Gemeinsame Zwischenablage zwischen den Geräten."""
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from auth import require_auth
from database import get_db
from services.i18n import t as _tr

router = APIRouter(prefix="/clipboard", tags=["clipboard"], dependencies=[Depends(require_auth)])

# Ältere Einträge werden automatisch gelöscht.
KEEP_ENTRIES = 50


class ClipIn(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)
    device: str = Field(default="", max_length=100)


def recent_clips(limit: int = KEEP_ENTRIES) -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, text, device, created_at FROM clipboard ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("")
def get_clipboard() -> List[Dict[str, Any]]:
    """Verlauf, neuester Eintrag zuerst."""
    return recent_clips()


@router.get("/latest", response_class=PlainTextResponse)
def latest_clip() -> str:
    """Nur der neueste Text als reiner Text – ideal für einen iPhone-Kurzbefehl."""
    clips = recent_clips(1)
    if not clips:
        raise HTTPException(status_code=404, detail=_tr("Zwischenablage ist leer"))
    return clips[0]["text"]


@router.post("")
def add_clip(clip: ClipIn) -> Dict[str, Any]:
    created_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO clipboard (text, device, created_at) VALUES (?, ?, ?)",
            (clip.text, clip.device.strip(), created_at),
        )
        conn.execute(
            "DELETE FROM clipboard WHERE id NOT IN (SELECT id FROM clipboard ORDER BY id DESC LIMIT ?)",
            (KEEP_ENTRIES,),
        )
    return {"status": "ok", "id": cur.lastrowid, "message": _tr("Auf dem Pi-Clipboard abgelegt.")}


@router.delete("/{clip_id}")
def delete_clip(clip_id: int) -> Dict[str, str]:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM clipboard WHERE id = ?", (clip_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail=_tr("Eintrag nicht gefunden"))
    return {"status": "ok"}
