"""E-Mail als JSON: Übersicht, Liste, einzelne Mail, gelesen/ungelesen."""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from auth import require_auth
from services import email_inbox
from services.email_inbox import MailError
from services.i18n import t as _tr

router = APIRouter(prefix="/email", tags=["email"], dependencies=[Depends(require_auth)])


def _mail_call(func, *args):
    try:
        return func(*args)
    except MailError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:  # Netzwerk, Login …
        raise HTTPException(status_code=502, detail=_tr("Postfach nicht erreichbar: {exc}", exc=exc))


class SeenIn(BaseModel):
    seen: bool = True


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=50_000)
    quote: bool = True


@router.get("")
def inbox() -> Dict[str, Any]:
    return email_inbox.get_inbox()


@router.get("/messages")
def messages(account: int = 0, unread: bool = False,
             limit: int = Query(email_inbox.LIST_MESSAGES, ge=1, le=100)) -> List[Dict[str, Any]]:
    return _mail_call(email_inbox.list_messages, account, unread, limit)


@router.get("/{account}/{uid}")
def message(account: int, uid: str) -> Dict[str, Any]:
    return _mail_call(email_inbox.get_message, account, uid)


@router.post("/{account}/{uid}/seen")
def mark_seen(account: int, uid: str, body: SeenIn) -> Dict[str, str]:
    _mail_call(email_inbox.set_seen, account, uid, body.seen)
    return {"status": "ok"}


@router.post("/{account}/{uid}/reply")
def reply(account: int, uid: str, body: ReplyIn) -> Dict[str, str]:
    if not body.text.strip():
        raise HTTPException(status_code=422, detail=_tr("Die Antwort ist leer."))
    result = _mail_call(email_inbox.reply, account, uid, body.text, body.quote)
    return {"status": "ok", **result}
