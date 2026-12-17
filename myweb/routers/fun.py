"""Tauchgang, Logbuch, Adventkalender und Geburtstag – das Spiel rund um die Gewohnheiten."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import advent, birthday, dive, habits
from templating import templates

router = APIRouter(tags=["fun"], dependencies=[Depends(require_auth)])


class BirthdayIn(BaseModel):
    date: str = Field(default="", max_length=20)


def _fail(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


@router.get("/dive")
def dive_state() -> Dict[str, Any]:
    return dive.state(award=True)


@router.get("/dive/text", response_class=PlainTextResponse)
def dive_text() -> str:
    return dive.status_text()


@router.get("/logbuch", response_class=HTMLResponse)
def logbook_page(request: Request):
    dive.state(award=True)
    log = dive.logbook()
    return templates.TemplateResponse(request, "logbuch.html", {"log": log, "dive": log["dive"], "game": log["st"]})


@router.get("/advent")
def advent_state() -> Dict[str, Any]:
    return advent.state()


@router.post("/advent/{day}/open")
def advent_open(day: int) -> Dict[str, Any]:
    try:
        return advent.open_door(day)
    except habits.HabitError as exc:
        raise _fail(exc)


@router.get("/birthday")
def birthday_state() -> Dict[str, Any]:
    return birthday.state()


@router.post("/birthday")
def birthday_set(body: BirthdayIn) -> Dict[str, Any]:
    try:
        return birthday.set_birthday(body.date)
    except habits.HabitError as exc:
        raise _fail(exc)


@router.post("/birthday/open")
def birthday_open() -> Dict[str, Any]:
    try:
        return birthday.open_gifts()
    except habits.HabitError as exc:
        raise _fail(exc)
