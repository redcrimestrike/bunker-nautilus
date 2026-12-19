"""Notizen – im Dashboard oder per Kurzbefehl anlegen."""
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from auth import require_auth
from services import funde, habits
from database import get_db
from services.i18n import t as _tr

router = APIRouter(prefix="/notes", tags=["notes"], dependencies=[Depends(require_auth)])


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError(_tr("darf nicht leer sein"))
        return value.strip()


def list_notes(limit: int = 100) -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, text, created_at FROM notes ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("")
def get_notes() -> List[Dict[str, Any]]:
    return list_notes()


@router.post("")
def add_note(note: NoteIn, request: Request) -> Dict[str, Any]:
    created_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO notes (text, created_at) VALUES (?, ?)", (note.text, created_at)
        )
    found = habits.maybe_chest("notiz", str(cur.lastrowid))
    out = {"status": "ok", "id": cur.lastrowid, "message": _tr("Notiz gespeichert.") + (" " + found if found else ""), "chest": bool(found)}
    fund = funde.safely(funde.on_note, note.text) if request.headers.get("x-myweb") == "1" else None
    if fund:
        out["fund"] = fund
    return out


@router.delete("/{note_id}")
def delete_note(note_id: int) -> Dict[str, str]:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail=_tr("Notiz nicht gefunden"))
    return {"status": "ok"}
