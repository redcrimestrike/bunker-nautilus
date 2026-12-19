"""Web-Terminal: Steuerung des Pi direkt aus dem Browser."""
import asyncio
import getpass
import json
import os
import shutil
import socket
import tempfile
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlparse

from fastapi import APIRouter, Body, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

import config
from auth import require_auth
from templating import templates
from services import modules
from services.terminal import new_token, session, use_token
from services.i18n import t as _tr

router = APIRouter(tags=["terminal"])

# Schnellbefehle: (Beschriftung, Befehl, Rückfrage vor dem Ausführen)
QUICK_COMMANDS = {
    "status": ("Nautilus-Status", "systemctl status myweb --no-pager", None),
    "logs": ("Nautilus-Logs", "journalctl -u myweb -n 40 --no-pager", None),
    "temp": ("Temperatur & Strom", "vcgencmd measure_temp; vcgencmd get_throttled", None),
    "speicher": ("Speicher", "free -h; df -h /", None),
    "prozesse": ("Prozesse", "top -bn1 | head -n 20", None),
    "waerme": ("Wärme-Check", "vcgencmd measure_temp; uptime; ps -eo pid,pcpu,pmem,etime,comm --sort=-pcpu | head -n 12", None),
    "tailscale": ("Tailscale", "tailscale status", None),
    "update": ("System aktualisieren", "sudo apt update && sudo apt full-upgrade -y",
               "Systempakete jetzt aktualisieren? Das kann am Pi 3 einige Minuten dauern."),
    "restart": ("Nautilus neu starten", "sudo systemctl restart myweb",
                "Nautilus neu starten? Das Terminal wird dabei kurz getrennt."),
    "reboot": ("Pi neu starten", "sudo reboot",
               "Den Pi wirklich neu starten? Bunker: Nautilus ist etwa eine Minute nicht erreichbar."),
    "shutdown": ("Pi ausschalten", "sudo shutdown -h now",
                 "Den Pi wirklich ausschalten? Danach musst Du ihn per Stromstecker wieder einschalten."),
}


def _require_enabled() -> None:
    if not modules.terminal_on():
        raise HTTPException(status_code=404, detail=_tr("Terminal ist abgeschaltet (MYWEB_TERMINAL)"))


@router.get("/terminal", response_class=HTMLResponse,
            dependencies=[Depends(require_auth), Depends(_require_enabled)])
def terminal_page(request: Request):
    return templates.TemplateResponse(request, "terminal.html", {
        "commands": QUICK_COMMANDS,
        "suggest": EDIT_SUGGEST,
        "host": f"{getpass.getuser()}@{socket.gethostname()}",
    })


@router.get("/terminal/token", dependencies=[Depends(require_auth), Depends(_require_enabled)])
def terminal_token() -> Dict[str, str]:
    return {"token": new_token()}


@router.post("/terminal/restart", dependencies=[Depends(require_auth), Depends(_require_enabled)])
async def terminal_restart(request: Request) -> Dict[str, str]:
    """Laufende Shell beenden – beim nächsten Verbinden startet eine neue."""
    # Eigener Header erzwingt eine CORS-Vorabprüfung → fremde Seiten können das nicht auslösen.
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    session.stop()
    return {"status": "ok"}


# ---------- Datei-Editor (für das Handy: normales Textfeld statt nano) ----------
# Nur Textdateien im Home-Verzeichnis des Pi-Benutzers, höchstens 512 KB. Vor dem Speichern
# wird die alte Fassung als „datei.bak“ gesichert; gespeichert wird in einem Schritt (keine halben Dateien).
EDIT_MAX = 512 * 1024
def _env_path() -> str:
    from services.sicherung import app_dir
    return app_dir() + "/.env"


EDIT_SUGGEST = [("Einstellungen von Nautilus", _env_path()), ("Shell-Einstellungen", "~/.bashrc")]


def _edit_path(raw: str) -> Path:
    raw = (raw or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail=_tr("Bitte einen Dateipfad angeben"))
    home = Path.home().resolve()
    path = Path(os.path.expanduser(raw))
    if not path.is_absolute():
        path = home / path
    path = path.resolve()
    if path != home and home not in path.parents:
        raise HTTPException(status_code=403, detail=_tr("Nur Dateien in {home} lassen sich hier bearbeiten", home=home))
    if path.exists() and not path.is_file():
        raise HTTPException(status_code=400, detail=_tr("Das ist keine Datei"))
    return path


def _shown(path: Path) -> str:
    home = str(Path.home().resolve())
    return "~" + str(path)[len(home):] if str(path).startswith(home) else str(path)


@router.get("/terminal/file", dependencies=[Depends(require_auth), Depends(_require_enabled)])
def terminal_file(path: str = "") -> Dict[str, Any]:
    target = _edit_path(path)
    if not target.exists():
        if not target.parent.is_dir():
            raise HTTPException(status_code=404, detail=_tr("Ordner gibt es nicht"))
        return {"path": _shown(target), "content": "", "mtime": 0, "new": True}
    if target.stat().st_size > EDIT_MAX:
        raise HTTPException(status_code=413, detail=_tr("Datei ist zu groß für den Editor (über 512 KB)"))
    try:
        content = target.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=415, detail=_tr("Keine Textdatei"))
    except PermissionError:
        raise HTTPException(status_code=403, detail=_tr("Keine Berechtigung zum Lesen"))
    return {"path": _shown(target), "content": content, "mtime": target.stat().st_mtime, "new": False}


@router.post("/terminal/file", dependencies=[Depends(require_auth), Depends(_require_enabled)])
def terminal_file_save(request: Request, data: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    if request.headers.get("x-myweb") != "1":                  # nur aus Bunker Nautilus heraus
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    target = _edit_path(str(data.get("path", "")))
    content = str(data.get("content", ""))
    if len(content.encode("utf-8")) > EDIT_MAX:
        raise HTTPException(status_code=413, detail=_tr("Text ist zu lang (über 512 KB)"))
    if target.exists() and not data.get("force"):
        known = float(data.get("mtime") or 0)
        if known and abs(target.stat().st_mtime - known) > 0.001:
            raise HTTPException(status_code=409, detail=_tr("Die Datei wurde inzwischen woanders geändert"))
    if not target.parent.is_dir():
        raise HTTPException(status_code=404, detail=_tr("Ordner gibt es nicht"))
    mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
    try:
        if target.exists():
            shutil.copy2(target, target.with_name(target.name + ".bak"))
        fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except PermissionError:
        raise HTTPException(status_code=403, detail=_tr("Keine Berechtigung zum Schreiben"))
    return {"path": _shown(target), "mtime": target.stat().st_mtime,
            "restart": target == (config.BASE_DIR / ".env").resolve()}


@router.post("/terminal/restart-nautilus", dependencies=[Depends(require_auth), Depends(_require_enabled)])
def terminal_restart_nautilus(request: Request) -> Dict[str, str]:
    """Nach einer Änderung an der .env: Nautilus neu starten (systemd startet ihn sofort wieder)."""
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    import signal
    import threading
    threading.Timer(1.5, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
    return {"status": "ok"}


def _same_origin(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    if not origin:  # z. B. Kommandozeilen-Werkzeuge – Token reicht
        return True
    return urlparse(origin).netloc == websocket.headers.get("host")


@router.websocket("/terminal/ws")
async def terminal_ws(websocket: WebSocket, token: str = ""):
    if not modules.terminal_on() or not use_token(token) or not _same_origin(websocket):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    if not session.alive:
        session.start(asyncio.get_running_loop())
    queue = session.attach()

    async def pump_output():
        while True:
            data = await queue.get()
            if data is None:
                await websocket.close()
                return
            await websocket.send_bytes(data)

    sender = asyncio.create_task(pump_output())
    try:
        while True:
            message = json.loads(await websocket.receive_text())
            kind = message.get("type")
            if kind == "input":
                session.write(str(message.get("data", "")))
            elif kind == "resize":
                session.resize(int(message.get("cols", 0)), int(message.get("rows", 0)))
            elif kind == "command" and message.get("key") in QUICK_COMMANDS:
                session.write(QUICK_COMMANDS[message["key"]][1] + "\r")
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        sender.cancel()
        session.detach(queue)
