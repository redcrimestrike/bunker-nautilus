"""Fußstapfen: Standort vom iPhone empfangen, Orte, Weltkugel-Seite (/fussstapfen), gezielt löschen."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import places
from templating import templates
from services.i18n import t as _tr

router = APIRouter(tags=["places"], dependencies=[Depends(require_auth)])


class DeleteIn(BaseModel):
    ids: Optional[List[int]] = None
    day: Optional[str] = Field(default=None, max_length=10)
    place: Optional[str] = Field(default=None, max_length=40)


class NameIn(BaseModel):
    name: str = Field(default="", max_length=60)
    place: Optional[str] = Field(default=None, max_length=40)
    lat: Optional[float] = None
    lon: Optional[float] = None


def _fail(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


@router.post("/location")
async def add_location(request: Request) -> Dict[str, Any]:
    """Vom iPhone (Kurzbefehl): {"lat", "lon", "accuracy", "address", "city", "country"} – auch als Formular."""
    try:
        if "json" in request.headers.get("content-type", ""):
            data = await request.json()
        else:
            data = dict(await request.form())
    except Exception:
        raise HTTPException(status_code=422, detail=_tr("Bitte JSON oder Formular mit lat und lon schicken."))
    try:
        return places.add(data)
    except places.PlaceError as exc:
        raise _fail(exc)


@router.get("/location/state")
def location_state() -> Dict[str, Any]:
    return places.state()


@router.get("/location/globe")
def location_globe() -> Dict[str, Any]:
    return places.globe()


@router.get("/location/days")
def location_days() -> List[Dict[str, Any]]:
    return places.days(400)


@router.get("/location/points")
def location_points(day: Optional[str] = None, place: Optional[str] = None) -> List[Dict[str, Any]]:
    return places.points_of(day=day, place=place)


@router.get("/location/text", response_class=PlainTextResponse)
def location_text() -> str:
    return places.text()


@router.post("/location/delete")
def location_delete(body: DeleteIn) -> Dict[str, Any]:
    try:
        return places.delete(ids=body.ids, day=body.day, place=body.place)
    except places.PlaceError as exc:
        raise _fail(exc)


@router.post("/location/name")
def location_name(body: NameIn) -> Dict[str, Any]:
    try:
        return places.name_place(body.name, place=body.place, lat=body.lat, lon=body.lon)
    except places.PlaceError as exc:
        raise _fail(exc)


@router.post("/location/unname")
def location_unname(body: NameIn) -> Dict[str, Any]:
    try:
        return places.unname(body.place or "")
    except places.PlaceError as exc:
        raise _fail(exc)


@router.get("/fussstapfen", response_class=HTMLResponse)
def footprints(request: Request):
    return templates.TemplateResponse(request, "fussstapfen.html", {"st": places.state(), "days": places.days(400)})
