"""Highscore-Checker: Seite /highscores und Schnittstellen."""
from datetime import date
from typing import Any, Callable, Dict, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import highscores
from services.i18n import t as _tr

router = APIRouter(prefix="/highscores", tags=["highscores"], dependencies=[Depends(require_auth)])


class BoardIn(BaseModel):
    name: str = Field(max_length=200)
    parent: Optional[int] = None
    unit: str = Field(default="", max_length=60)
    better: str = Field(default="", max_length=10)          # mehr / weniger
    kind: str = Field(default="", max_length=10)            # zahl / zeit


class EntryIn(BaseModel):
    board: int
    value: Union[str, int, float]
    note: str = Field(default="", max_length=500)
    day: Optional[str] = Field(default=None, max_length=10)


def _call(fn: Callable, *args) -> Dict[str, Any]:
    try:
        return fn(*args)
    except highscores.ScoreError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("", response_class=HTMLResponse)
def page(request: Request):
    from templating import templates
    return templates.TemplateResponse(request, "highscores.html", {"hs": highscores.state(), "hs_today": date.today().isoformat()})


@router.get("/state")
def state() -> Dict[str, Any]:
    return highscores.state()


@router.get("/text", response_class=PlainTextResponse)
def text() -> str:
    return highscores.text()


@router.post("/board")
def board_new(body: BoardIn) -> Dict[str, Any]:
    return _call(highscores.create, body.name, body.parent, body.unit, body.better, body.kind)


@router.put("/board/{board_id}")
def board_edit(board_id: int, body: BoardIn) -> Dict[str, Any]:
    return _call(highscores.edit, board_id, body.name, body.unit, body.better)


@router.delete("/board/{board_id}")
def board_delete(board_id: int) -> Dict[str, Any]:
    return _call(highscores.delete_board, board_id)


@router.post("/entry")
def entry_new(body: EntryIn) -> Dict[str, Any]:
    return _call(highscores.add, body.board, body.value, body.note, body.day)


@router.delete("/entry/{entry_id}")
def entry_delete(entry_id: int) -> Dict[str, str]:
    if not highscores.delete_entry(entry_id):
        raise HTTPException(status_code=404, detail=_tr("Eintrag nicht gefunden"))
    return {"status": "ok"}
