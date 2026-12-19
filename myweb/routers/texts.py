"""Reiner Text für Kurzbefehle und Siri ("Inhalte von URL abrufen" → "Text sprechen")."""
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse

from auth import require_auth
from services import evening, rain, report, watch, weekly
from services.scheduler import send_report
from services.i18n import t as _tr

router = APIRouter(tags=["text"], dependencies=[Depends(require_auth)])


@router.get("/system/text", response_class=PlainTextResponse)
def system_text() -> str:
    return report.system_text()


@router.get("/battery/text", response_class=PlainTextResponse)
def battery_text() -> str:
    return report.battery_text()


@router.get("/battery/health/text", response_class=PlainTextResponse)
def health_text() -> str:
    return report.health_text()


@router.get("/weather/text", response_class=PlainTextResponse)
def weather_text() -> str:
    return report.weather_text()


@router.get("/notes/text", response_class=PlainTextResponse)
def notes_text() -> str:
    return report.notes_text(limit=50)


@router.get("/email/text", response_class=PlainTextResponse)
def email_text() -> str:
    return report.inbox_text()


@router.get("/email/latest/text", response_class=PlainTextResponse)
def latest_mail_text() -> str:
    """Neueste ungelesene Mail als Text – z. B. für Siri „Lies meine neueste Mail“."""
    try:
        return report.latest_mail_text()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=_tr("Postfach nicht erreichbar: {exc}", exc=exc))


@router.get("/report/text", response_class=PlainTextResponse)
def report_text() -> str:
    """Der Morgenbericht – jederzeit abrufbar."""
    return report.morning_report()


@router.get("/report/evening/text", response_class=PlainTextResponse)
def evening_text() -> str:
    """Der Abendbericht (Tagesabschluss) – jederzeit abrufbar."""
    return evening.evening_report()


@router.post("/report/evening/send")
def evening_send() -> Dict[str, str]:
    try:
        evening.send()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=_tr("Senden fehlgeschlagen: {exc}", exc=exc))
    return {"status": "ok", "message": _tr("Abendbericht ist unterwegs ins Postfach.")}


@router.get("/report/weekly/text", response_class=PlainTextResponse)
def weekly_text() -> str:
    """Der Wochenrückblick (Montag bis heute) – jederzeit abrufbar."""
    return weekly.weekly_report()


@router.post("/report/weekly/send")
def weekly_send() -> Dict[str, str]:
    try:
        weekly.send()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=_tr("Senden fehlgeschlagen: {exc}", exc=exc))
    return {"status": "ok", "message": _tr("Wochenrückblick ist unterwegs ins Postfach.")}


@router.get("/rain/text", response_class=PlainTextResponse)
def rain_text() -> str:
    return rain.status_text()




@router.get("/watch/text", response_class=PlainTextResponse)
def watch_text() -> str:
    return watch.summary_text()


@router.post("/report/send")
def report_send() -> Dict[str, str]:
    """Morgenbericht sofort per Mail verschicken (zum Testen)."""
    try:
        send_report()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=_tr("Senden fehlgeschlagen: {exc}", exc=exc))
    return {"status": "ok", "message": _tr("Morgenbericht ist unterwegs ins Postfach.")}
