"""Gewohnheiten-Tracker – im Dashboard und per Kurzbefehl ("Sport" → heute erledigt)."""
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import funde, habits
from services.i18n import t as _tr

router = APIRouter(prefix="/habits", tags=["habits"], dependencies=[Depends(require_auth)])


class HabitIn(BaseModel):
    text: str = Field(min_length=1, max_length=80)
    days: str = Field(default="", max_length=60)         # „Mo-Fr“, „Mo,Mi,Fr“, leer = täglich
    reminders: str = Field(default="", max_length=80)    # „07:30, 20:00“
    why: str = Field(default="", max_length=140)


class HabitEdit(BaseModel):
    name: Optional[str] = Field(default=None, max_length=80)
    days: Optional[str] = Field(default=None, max_length=60)
    reminders: Optional[str] = Field(default=None, max_length=80)
    why: Optional[str] = Field(default=None, max_length=140)


class FreezeIn(BaseModel):
    day: Optional[date] = None


class DayIn(BaseModel):
    day: Optional[date] = None       # Standard: heute
    done: bool = True


def _fail(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


@router.get("")
def get_habits() -> List[Dict[str, Any]]:
    return habits.list_habits()


@router.get("/state")
def get_state() -> Dict[str, Any]:
    """Spielstand: Tiefe, Rang, Freezer, Missionen, Abzeichen, Rettungen."""
    st = habits.state(award=False)
    return {k: v for k, v in st.items() if k != "habits"} | {"habits": st["habits"]}


@router.get("/text", response_class=PlainTextResponse)
def habits_text() -> str:
    return habits.habits_text()


@router.post("")
def create_habit(body: HabitIn, request: Request) -> Dict[str, Any]:
    """Neue Gewohnheit anlegen: {"text": "💧 Wasser trinken"}"""
    try:
        out = habits.create(body.text, body.days, body.reminders, body.why)
    except habits.HabitError as exc:
        raise _fail(exc)
    fund = funde.safely(funde.on_habit, body.text) if request.headers.get("x-myweb") == "1" else None
    return {**out, "fund": fund} if fund else out


@router.post("/check")
def check_habit(body: HabitIn) -> Dict[str, Any]:
    """Heute abhaken – nach Name: {"text": "Sport"}"""
    try:
        return habits.check_by_name(body.text)
    except habits.HabitError as exc:
        raise _fail(exc)


@router.post("/{habit_id}/day")
def set_day(habit_id: int, body: DayIn) -> Dict[str, Any]:
    """Abhaken/Rückgängig (heute oder gestern). Beim Abhaken heute kommt die Belohnungs-Nachricht mit."""
    try:
        if body.done and (body.day is None or body.day == date.today()):
            return habits.check(habit_id)
        news = habits.set_done(habit_id, body.day, body.done)
    except habits.HabitError as exc:
        raise _fail(exc)
    return {"status": "ok", "message": " ".join(news)}


@router.patch("/{habit_id}")
def edit_habit(habit_id: int, body: HabitEdit) -> Dict[str, Any]:
    """Tage, Erinnerungen, Warum oder Namen ändern."""
    try:
        return habits.update(habit_id, body.days, body.reminders, body.why, body.name)
    except habits.HabitError as exc:
        raise _fail(exc)


@router.post("/{habit_id}/freeze")
def freeze(habit_id: int, body: FreezeIn) -> Dict[str, Any]:
    """Streak-Freezer einsetzen (gestern/vorgestern)."""
    try:
        return habits.use_freezer(habit_id, body.day)
    except habits.HabitError as exc:
        raise _fail(exc)


@router.post("/chests/{chest_id}/open")
def open_chest(chest_id: int) -> Dict[str, Any]:
    """Schatzkiste öffnen – Ergebnis samt Tipp-Stufen für die Animation."""
    try:
        return habits.open_chest(chest_id)
    except habits.HabitError as exc:
        raise _fail(exc)


@router.delete("/{habit_id}")
def delete_habit(habit_id: int) -> Dict[str, str]:
    if not habits.delete(habit_id):
        raise HTTPException(status_code=404, detail=_tr("Gewohnheit nicht gefunden"))
    return {"status": "ok"}
