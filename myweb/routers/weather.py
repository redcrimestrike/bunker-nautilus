"""Wetter für die konfigurierten Orte."""
from typing import Any, Dict

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from auth import require_auth
from services import weather_alerts
from services.weather import get_weather

router = APIRouter(prefix="/weather", tags=["weather"], dependencies=[Depends(require_auth)])


@router.get("")
def weather() -> Dict[str, Any]:
    return get_weather()


@router.get("/warnings")
def warnings() -> Dict[str, Any]:
    return {"warnings": weather_alerts.detect()}


@router.get("/warnings/text", response_class=PlainTextResponse)
def warnings_text() -> str:
    return weather_alerts.warnings_text()
