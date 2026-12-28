"""Einrichtungs-Assistent: Seite /einrichtung und die Schritte dahinter (/setup/...)."""
import os
import signal
import threading
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

import config
from auth import require_auth
from services import api_tokens, envfile, modules, setup
from templating import templates
from services.i18n import t as _tr

router = APIRouter(tags=["setup"], dependencies=[Depends(require_auth)])


def _from_app(request: Request) -> None:
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))


def _do(fn, *args):
    try:
        return fn(*args)
    except (setup.SetupError, modules.ModuleError, envfile.EnvError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))


class BasicsIn(BaseModel):
    name: str = Field(default="", max_length=30)
    timezone: str = Field(default="Europe/Berlin", max_length=40)
    mottos: Optional[List[str]] = Field(default=None, max_length=3)


class ModulesIn(BaseModel):
    values: Dict[str, bool]


class PlacesIn(BaseModel):
    places: List[Dict[str, Any]]


class TopicIn(BaseModel):
    topic: str = Field(max_length=64)


class MailIn(BaseModel):
    slot: int = Field(default=1, ge=1, le=2)
    preset: str = Field(default="", max_length=20)
    host: str = Field(default="", max_length=120)
    user: str = Field(max_length=120)
    password: str = Field(max_length=200)


class PiholeIn(BaseModel):
    url: str = Field(default="http://127.0.0.1", max_length=120)
    password: str = Field(max_length=200)


@router.get("/einrichtung", response_class=HTMLResponse)
def wizard(request: Request):
    return templates.TemplateResponse(request, "einrichtung.html", {
        "st": setup.status(), "mods": modules.MODULES, "port": config.PORT})


@router.get("/setup/status")
def setup_status() -> Dict[str, Any]:
    return setup.status()


@router.post("/setup/basics")
def setup_basics(body: BasicsIn, request: Request):
    _from_app(request)
    return _do(setup.save_basics, body.name, body.timezone, body.mottos)


@router.post("/setup/modules")
def setup_modules(body: ModulesIn, request: Request):
    _from_app(request)
    return _do(modules.set_many, body.values)


@router.get("/setup/places")
def setup_places(q: str = ""):
    return _do(setup.search_place, q)


@router.post("/setup/weather")
def setup_weather(body: PlacesIn, request: Request):
    _from_app(request)
    return _do(setup.save_weather, body.places)


@router.get("/setup/ntfy/topic")
def setup_new_topic():
    return {"topic": setup.new_ntfy_topic()}


@router.post("/setup/ntfy")
def setup_ntfy(body: TopicIn, request: Request):
    _from_app(request)
    return _do(setup.save_ntfy, body.topic)


@router.post("/setup/mail")
def setup_mail(body: MailIn, request: Request):
    _from_app(request)
    return _do(setup.save_mail, body.slot, body.preset, body.host, body.user, body.password)


@router.post("/setup/pihole")
def setup_pihole(body: PiholeIn, request: Request):
    _from_app(request)
    return _do(setup.save_pihole, body.url, body.password)


@router.post("/setup/token")
def setup_token(request: Request):
    """Neuer Kurzbefehl-Schlüssel (wird genau einmal angezeigt)."""
    _from_app(request)
    return api_tokens.create(_tr("iPhone-Kurzbefehle"))


@router.post("/setup/tailscale")
def setup_tailscale(request: Request):
    _from_app(request)
    return _do(setup.lock_to_tailscale)


@router.post("/setup/finish")
def setup_finish(request: Request):
    _from_app(request)
    result = setup.finish()
    if result["restart"]:
        # systemd startet Nautilus nach dem Beenden automatisch wieder (Restart=always) – dann gelten die neuen Werte
        threading.Timer(2.0, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
    return result
