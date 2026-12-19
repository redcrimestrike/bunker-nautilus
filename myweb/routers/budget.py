"""Haushaltsbuch – im Dashboard und per Kurzbefehl ("12,50 Mittagessen")."""
from typing import Any, Dict, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import budget, funde
from services.i18n import t as _tr

router = APIRouter(prefix="/budget", tags=["budget"], dependencies=[Depends(require_auth)])


class EntryIn(BaseModel):
    # Am einfachsten alles in einer Zeile: {"text": "12,50 Mittagessen"}
    text: str = Field(default="", max_length=300)
    # … oder einzeln:
    amount: Optional[Union[float, str]] = None
    category: str = Field(default="", max_length=40)
    note: str = Field(default="", max_length=200)
    kind: str = Field(default="", max_length=10)            # "aus" (Standard) oder "ein"
    day: Optional[str] = Field(default=None, max_length=10)  # JJJJ-MM-TT, Standard: heute


@router.get("")
def get_month(month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$")) -> Dict[str, Any]:
    try:
        return budget.summary(month)
    except budget.BudgetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/text", response_class=PlainTextResponse)
def month_text(month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$")) -> str:
    return budget.summary_text(month)


@router.post("")
def add_entry(body: EntryIn, request: Request) -> Dict[str, Any]:
    try:
        out = budget.add(body.text, body.amount, body.category, body.note, body.kind, body.day)
    except budget.BudgetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if request.headers.get("x-myweb") == "1":
        from database import get_db
        with get_db() as conn:
            last = conn.execute("SELECT cents, kind FROM expenses ORDER BY id DESC LIMIT 1").fetchone()
        fund = funde.safely(funde.on_expense, last["cents"]) if last and last["kind"] == "aus" else None
        if fund:
            out = {**out, "fund": fund}
    return out


@router.delete("/{entry_id}")
def delete_entry(entry_id: int) -> Dict[str, str]:
    if not budget.delete(entry_id):
        raise HTTPException(status_code=404, detail=_tr("Eintrag nicht gefunden"))
    return {"status": "ok"}
