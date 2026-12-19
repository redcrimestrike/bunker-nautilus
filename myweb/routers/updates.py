"""Nautilus aktualisieren (/update)."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from auth import require_auth
from services import updater
from services.i18n import t as _tr

router = APIRouter(prefix="/update", tags=["update"], dependencies=[Depends(require_auth)])


def _same_site(request: Request) -> None:
    # Eigener Header erzwingt eine CORS-Vorabprüfung → fremde Seiten können das nicht auslösen.
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))


@router.get("")
def update_status() -> Dict[str, Any]:
    return updater.check()


@router.post("/check", dependencies=[Depends(_same_site)])
def update_check() -> Dict[str, Any]:
    return updater.check(force=True)


@router.post("/run", dependencies=[Depends(_same_site)])
def update_run() -> Dict[str, Any]:
    try:
        return updater.start()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


class AutoIn(BaseModel):
    on: bool


@router.post("/auto", dependencies=[Depends(_same_site)])
def update_auto(body: AutoIn) -> Dict[str, Any]:
    updater.set_auto(body.on)
    return {"auto": body.on, "message": _tr("Automatische Updates sind an.") if body.on else _tr("Automatische Updates sind aus.")}
