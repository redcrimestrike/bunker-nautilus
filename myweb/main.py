"""Bunker Nautilus – Kontrollzentrale auf dem Raspberry Pi.

Start:  venv/bin/python main.py   (Host/Port kommen aus der .env)
"""
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

import config
from database import init_db
from routers import myway as myway_router
from routers import (battery, modules as modules_router, setup as setup_router, budget, clipboard, dashboard, email, files, fun, habits, highscores, places, login, mail, notes, pihole,
                     shortcuts, story, system, tasks, terminal, power as power_router, texts, updates, weather)
from services import auszeit, diagnose, modules, power, scheduler
from services.terminal import session as terminal_session
from services.i18n import t as _tr


@asynccontextmanager
async def lifespan(app: FastAPI):
    diagnose.setup_logging()
    init_db()
    power.startup()
    scheduler.start()
    yield
    auszeit.note_stop()
    scheduler.stop()
    terminal_session.stop()


# Swagger/OpenAPI sind deaktiviert, weil sie sonst ohne Login erreichbar wären.
app = FastAPI(title="Bunker Nautilus", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(OverflowError)
async def too_big(_request: Request, _exc: OverflowError) -> JSONResponse:
    """Riesige Zahl in Adresse oder Eingabe – passt nicht in die Datenbank. Klare Antwort statt „Internal Server Error“."""
    return JSONResponse({"detail": _tr("Diese Zahl ist zu groß.")}, status_code=422)


class SelectiveGZip(GZipMiddleware):
    """Seiten, Texte und Skripte komprimiert schicken (schneller am Handy) – Dateien aus der
    Ablage nicht: Fotos/Videos sind schon komprimiert und würden den Pi nur unnötig belasten."""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith(("/files", "/shortcuts/get")):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


app.add_middleware(SelectiveGZip, minimum_size=1024)


UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def block_foreign_sites(request: Request, call_next):
    """Schutz vor CSRF: Eine fremde Webseite darf über Deinen Browser nichts auslösen.

    Browser hängen gespeicherte Zugangsdaten (Basic-Anmeldung) auch an Anfragen fremder Seiten an.
    Ändernde Anfragen werden deshalb abgewiesen, wenn der Browser sie als seitenfremd kennzeichnet
    (Sec-Fetch-Site) oder die Herkunft (Origin) nicht Bunker Nautilus selbst ist. Kurzbefehle,
    curl & Co. schicken diese Header nicht und sind nicht betroffen.
    """
    if request.method in UNSAFE_METHODS:
        site = request.headers.get("sec-fetch-site", "").lower()
        origin = request.headers.get("origin")
        # Hinter Tailscale Serve (HTTPS) kann der ursprüngliche Name auch in X-Forwarded-Host stehen
        hosts = {request.headers.get("host", ""), request.headers.get("x-forwarded-host", "").split(",")[0].strip()} - {""}
        foreign_origin = origin not in (None, "null") and origin.split("://", 1)[-1].rstrip("/") not in hosts
        if site in ("cross-site", "same-site") or foreign_origin or origin == "null":
            return PlainTextResponse(_tr("Anfrage von einer fremden Seite abgewiesen."), status_code=403)
    return await call_next(request)


@app.middleware("http")
async def wake_up(request: Request, call_next):
    """Jeder Aufruf (Seite, Kurzbefehl, Akku-Meldung) weckt Bunker Nautilus aus dem Ruhemodus."""
    if not request.url.path.startswith("/static/"):
        power.touch()
    return await call_next(request)


def _mod(router_name: str):
    """Schnittstellen eines Moduls nur, solange das Modul eingeschaltet ist (sonst 404)."""
    key = modules.router_module(router_name)
    return [Depends(modules.require(key))] if key else []


app.include_router(dashboard.router)
app.include_router(modules_router.router)
app.include_router(myway_router.router, dependencies=_mod("myway"))
app.include_router(setup_router.router)
app.include_router(login.router)
# texts zuerst, damit /battery/text usw. nicht von anderen Routen verdeckt werden.
app.include_router(texts.router)
app.include_router(battery.router, dependencies=_mod("battery"))
app.include_router(weather.router, dependencies=_mod("weather"))
app.include_router(email.router, dependencies=_mod("email"))
app.include_router(mail.router, dependencies=_mod("mail"))
app.include_router(notes.router, dependencies=_mod("notes"))
app.include_router(tasks.router, dependencies=_mod("tasks"))
app.include_router(budget.router, dependencies=_mod("budget"))
app.include_router(highscores.router, dependencies=_mod("highscores"))
app.include_router(habits.router, dependencies=_mod("habits"))
app.include_router(fun.router)
app.include_router(story.router, dependencies=_mod("story"))
app.include_router(places.router, dependencies=_mod("places"))
app.include_router(files.router, dependencies=_mod("files"))
app.include_router(shortcuts.router)
app.include_router(clipboard.router, dependencies=_mod("clipboard"))
app.include_router(system.router)
app.include_router(terminal.router, dependencies=_mod("terminal"))
app.include_router(updates.router)
app.include_router(power_router.router)
app.include_router(pihole.router, dependencies=_mod("pihole"))

# xterm.js für das Terminal (öffentliche Bibliothek, enthält keine Daten)
# ---------- App am Home-Bildschirm (PWA) – ohne Anmeldung, enthält nichts Privates ----------
MANIFEST = {
    "name": "Bunker: Nautilus", "short_name": "Nautilus", "id": "/", "start_url": "/?app=1", "scope": "/",
    "display": "standalone", "orientation": "any", "background_color": "#0b1220", "theme_color": "#0b1220",
    "description": "Raspberry-Pi-Kontrollzentrum",
    "icons": [{"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "/static/icon-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    "shortcuts": [{"name": "Statistik", "url": "/statistik"}, {"name": "Terminal", "url": "/terminal"},
                  {"name": "Dateien", "url": "/#dateien"}],
}


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return JSONResponse(MANIFEST, media_type="application/manifest+json")


@app.get("/i18n.js", include_in_schema=False)
def i18n_js(l: str = ""):
    """Übersetzungen für die Skripte im Browser – enthält nichts Privates."""
    from services import i18n
    code = l if l in i18n.LANGS else i18n.lang()
    return Response(i18n.js_payload(code), media_type="text/javascript",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(config.BASE_DIR / "static" / "sw.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(config.BASE_DIR / "static" / "icon-192.png", media_type="image/png",
                        headers={"Cache-Control": "max-age=86400"})


@app.get("/offline", include_in_schema=False)
def offline():
    html = (config.BASE_DIR / "templates" / "offline.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("__ALTE_ADRESSE__", config.OLD_ADDRESS))


app.mount("/static", StaticFiles(directory=str(config.BASE_DIR / "static")), name="static")


def _sockets():
    """Lauscht auf der Tailscale-IP (wie bisher) und zusätzlich auf 127.0.0.1 – dorthin leitet Tailscale Serve die
    HTTPS-Aufrufe (https://<pi>.<tailnet>.ts.net). 127.0.0.1 ist nur am Pi selbst erreichbar, nicht im Heimnetz."""
    import socket
    hosts = [config.HOST]
    if config.LOCAL_LISTEN and config.HOST not in ("127.0.0.1", "0.0.0.0", "::", "localhost"):
        hosts.append("127.0.0.1")
    socks = []
    for host in hosts:
        try:
            s = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, config.PORT))
            s.set_inheritable(True)
            socks.append(s)
        except OSError as exc:
            if host == config.HOST:
                raise
            logging.getLogger("myweb").warning("Zusätzlicher Zugang %s:%s nicht möglich: %s", host, config.PORT, exc)
    return socks


if __name__ == "__main__":
    # proxy_headers: Hinter Tailscale Serve kommt jede Anfrage von 127.0.0.1 – die echte Geräte-Adresse steht in
    # X-Forwarded-For (wichtig für Wächter und Akkustandschätzung). Vertraut wird diesem Kopf nur von 127.0.0.1.
    server = uvicorn.Server(uvicorn.Config(app, host=config.HOST, port=config.PORT, workers=1, access_log=False,
                                           proxy_headers=True, forwarded_allow_ips="127.0.0.1,::1"))
    server.run(sockets=_sockets())
