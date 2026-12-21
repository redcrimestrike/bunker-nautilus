"""„My Own Way“: Seite /myway und Schnittstelle zum Speichern der eigenen Einstellungen."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import myway
from services.i18n import t as _tr
from templating import templates

router = APIRouter(tags=["myway"], dependencies=[Depends(require_auth)])


class SettingsIn(BaseModel):
    values: Dict[str, Any] = Field(default_factory=dict)
    levels: Dict[str, str] = Field(default_factory=dict)
    intro_off: bool = False


def _from_app(request: Request) -> None:
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))


@router.get("/myway", response_class=HTMLResponse)
def page(request: Request):
    return templates.TemplateResponse(request, "myway.html", {"mw": myway.view()})


@router.get("/myway/settings")
def settings() -> Dict[str, Any]:
    return myway.view()


@router.put("/myway")
def save(body: SettingsIn, request: Request) -> Dict[str, Any]:
    _from_app(request)
    try:
        return myway.save(body.values, body.levels, body.intro_off)
    except myway.MyWayError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/myway/reset")
def reset(request: Request) -> Dict[str, Any]:
    _from_app(request)
    return myway.reset()
