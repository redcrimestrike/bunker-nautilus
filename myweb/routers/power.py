"""Temperatur & Betrieb – im Dashboard und per Kurzbefehl."""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from auth import require_auth
from services import power
from services.i18n import t as _tr

router = APIRouter(prefix="/power", tags=["power"], dependencies=[Depends(require_auth)])


class ModeIn(BaseModel):
    mode: str


@router.get("")
def get_power() -> Dict[str, Any]:
    return power.status()


@router.get("/text", response_class=PlainTextResponse)
def power_text() -> str:
    return power.status_text()


@router.post("")
def set_power(body: ModeIn) -> Dict[str, Any]:
    """Modus setzen: {"mode": "auto" | "leistung" | "ausgewogen" | "kuehl"}
    Notfall: {"mode": "brutal"} startet Brutales Kühlen, {"mode": "normal"} beendet es.
    (JSON-Pflicht schützt davor, dass fremde Webseiten das auslösen.)"""
    mode = body.mode.strip().lower().replace("ü", "ue")
    if mode == "brutal":
        if not power.emergency_active():
            power.start_emergency("manuell")
        return _with_message(power.status())
    if mode == "normal":
        power.end_emergency("manuell")
        return _with_message(power.status())
    if mode not in power.MODES:
        raise HTTPException(status_code=422, detail=_tr("Modus: auto, leistung, ausgewogen, kuehl, brutal oder normal"))
    if power.emergency_active():
        power.end_emergency(_tr("Modus gewechselt"))
    return _with_message(power.set_mode(mode))


def _with_message(result: Dict[str, Any]) -> Dict[str, Any]:
    """Kurze Bestätigung für Kurzbefehle/Siri."""
    return {**result, "message": power.status_text()}


@router.get("/history")
def temp_history(hours: int = Query(24, ge=1, le=24 * 7)) -> List[Dict[str, Any]]:
    return power.history(hours)
