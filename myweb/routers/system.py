"""Zustand des Raspberry Pi als JSON."""
import os
from typing import Any, Dict

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from auth import require_auth
from services import notify
from services.system import get_status
from services.i18n import t as _tr

router = APIRouter(prefix="/system", tags=["system"], dependencies=[Depends(require_auth)])


@router.get("")
def system() -> Dict[str, Any]:
    return get_status()


@router.post("/lang")
async def set_lang(request: Request) -> Dict[str, Any]:
    """Sprache der Oberfläche umstellen ("de" oder "en") – gilt sofort für alle Geräte, Berichte und Mitteilungen."""
    from services import i18n
    try:
        data = await request.json()
    except ValueError:
        data = {}
    code = str((data or {}).get("lang", "")) if isinstance(data, dict) else ""
    try:
        return {"lang": i18n.set_lang(code)}
    except ValueError:
        raise HTTPException(status_code=422, detail=_tr("Sprache muss \"de\" oder \"en\" sein."))


@router.post("/startlog")
async def startlog(request: Request) -> Dict[str, Any]:
    """Startmessung der App (wann Kopf, Startbild, Seite, erstes Bild zu sehen waren) – die letzten 15 bleiben."""
    import json
    from datetime import datetime
    from database import meta_get, meta_set
    try:
        data = await request.json()
    except ValueError:
        raise HTTPException(status_code=422, detail=_tr("kein JSON"))
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail=_tr("kein Objekt"))
    keep = {k: data.get(k) for k in ("sw", "standalone", "ua", "response", "dom", "paint", "fcp", "css", "css_cached")}
    marks = data.get("marks") if isinstance(data.get("marks"), list) else []
    keep["marks"] = [[str(m[0])[:12], int(m[1])] for m in marks[:8] if isinstance(m, list) and len(m) == 2 and isinstance(m[1], (int, float))]
    keep["at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        log = json.loads(meta_get("startlog") or "[]")
    except ValueError:
        log = []
    log = ([keep] + [x for x in log if isinstance(x, dict)])[:15]
    meta_set("startlog", json.dumps(log, separators=(",", ":"))[:20000])
    return {"status": "ok"}


@router.get("/sicherung")
def sicherung(request: Request, background: BackgroundTasks) -> FileResponse:
    """Datenbank + Ablage als ZIP (Karte „Nautilus entfernen“). Nur mit Passwort-Anmeldung, nicht per Kurzbefehl-Schlüssel."""
    from services import sicherung as backup
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    if request.headers.get("authorization", "")[:7].lower() == "bearer ":
        raise HTTPException(status_code=403, detail=_tr("Die Sicherung gibt es nur mit Passwort, nicht mit einem Kurzbefehl-Schlüssel"))
    path = backup.build()
    background.add_task(path.unlink, missing_ok=True)
    return FileResponse(path, media_type="application/zip", filename=backup.filename(), background=background)


@router.get("/live")
def live() -> Dict[str, Any]:
    """Kleine Abfrage fürs Dashboard (alle paar Sekunden): Temperatur, Last, Takt."""
    from services import power
    load1, load5, _ = os.getloadavg()
    temp = power.cpu_temp()
    return {"temp": temp, "target": power.target(), "load_percent": round(load5 / (os.cpu_count() or 1) * 100),
            "clock_mhz": power.clock_mhz(), "resting": power.is_resting()}


@router.post("/auszeit")
def auszeit_set(an: bool = True) -> Dict[str, Any]:
    """„Pi wird abgedreht“ ansagen (an=true) oder zurücknehmen."""
    from services import auszeit
    return auszeit.announce(an)


@router.get("/ntfy")
def ntfy_channel(request: Request) -> Dict[str, Any]:
    """Zugang für ein neues Handy: Thema (geheim, daher erst auf Knopfdruck) und Server."""
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    if not notify.push_configured():
        raise HTTPException(status_code=409, detail=_tr("ntfy ist noch nicht eingerichtet (MYWEB_NTFY_TOPIC fehlt)."))
    import config
    return {"topic": config.NTFY_TOPIC, "server": config.NTFY_URL, "own_server": config.NTFY_URL != "https://ntfy.sh", "login": bool(config.NTFY_TOKEN)}


@router.post("/notify-test")
def notify_test(request: Request, variant: str = "") -> Dict[str, Any]:
    """Test-Mitteilung über ntfy (Knopf im Dashboard)."""
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    if not notify.push_configured():
        raise HTTPException(status_code=409, detail=_tr("ntfy ist noch nicht eingerichtet (MYWEB_NTFY_TOPIC fehlt)."))
    try:
        if variant == "probe":
            # genau so aufgebaut wie die Akkustandschätzung
            from datetime import datetime
            from services import battery_probe
            sample = {"now": 50, "reported": 62, "age_hours": 2.5, "rate": -4.8, "charging": False}
            notify.push(_tr("Akkustandschätzung (Test)"), battery_probe.probe_message("Testgerät", sample, datetime.now()),
                        tags=["battery"], click=battery_probe.shortcut_url())
        else:
            notify.push(_tr("🔔 Nautilus-Test"), _tr("Push-Mitteilungen funktionieren!"), tags=["tada"])
    except Exception as exc:
        raise HTTPException(status_code=502, detail=_tr("ntfy nicht erreichbar: {exc}", exc=exc))
    return {"status": "ok"}
