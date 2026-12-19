"""Module ein- und ausschalten oder entfernen: Seite /module und Schnittstelle /modules."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import modules
from templating import templates
from services.i18n import t as _tr

router = APIRouter(tags=["modules"], dependencies=[Depends(require_auth)])
CONFIRM_WORD = "ENTFERNEN"


class SwitchIn(BaseModel):
    on: bool


class RemoveIn(BaseModel):
    confirm: str = Field(default="", max_length=20)


def _from_app(request: Request) -> None:
    """Schalten und Löschen nur aus Bunker Nautilus heraus (nicht von fremden Seiten)."""
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))


@router.get("/module", response_class=HTMLResponse)
def module_page(request: Request):
    return templates.TemplateResponse(request, "module.html", {"mods": modules.state(), "confirm_word": _tr(CONFIRM_WORD)})


@router.get("/modules")
def module_list() -> Dict[str, Any]:
    return {"modules": modules.state()}


@router.put("/modules/{key}")
def module_switch(key: str, body: SwitchIn, request: Request) -> Dict[str, Any]:
    _from_app(request)
    try:
        return modules.set_on(key, body.on)
    except modules.ModuleError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/modules/{key}/remove")
def module_remove(key: str, body: RemoveIn, request: Request) -> Dict[str, Any]:
    _from_app(request)
    if body.confirm.strip().upper() not in (CONFIRM_WORD, _tr(CONFIRM_WORD).upper()):
        raise HTTPException(status_code=422, detail=_tr("Zur Sicherheit bitte „{v0}“ eintippen.", v0=_tr(CONFIRM_WORD)))
    try:
        return modules.remove(key)
    except modules.ModuleError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
