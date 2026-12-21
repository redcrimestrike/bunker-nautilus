"""Haushaltsbuch – im Dashboard und per Kurzbefehl ("12,50 Mittagessen")."""
from typing import Any, Dict, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from auth import require_auth
from services import budget, budget_insights, funde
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


# ---------- Analyse & Details ----------

class EditIn(BaseModel):
    amount: Optional[Union[float, str]] = None
    category: str = Field(default="", max_length=40)
    note: Optional[str] = Field(default=None, max_length=200)
    day: Optional[str] = Field(default=None, max_length=10)
    kind: str = Field(default="", max_length=10)


@router.get("/analyse", response_class=HTMLResponse)
def analyse_page(request: Request, month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$")):
    from templating import templates
    try:
        data = budget_insights.insights(month)
    except budget.BudgetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return templates.TemplateResponse(request, "budget_analyse.html",
                                      {"a": data, "cats": budget_insights.categories(), "euro": budget.euro})


@router.get("/insights")
def insights(month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$")) -> Dict[str, Any]:
    try:
        return budget_insights.insights(month)
    except budget.BudgetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/search")
def search(q: str = Query("", max_length=80), category: str = Query("", max_length=40),
           month: str = Query("", pattern=r"^(\d{4}-\d{2})?$"), limit: int = Query(100, ge=1, le=500)) -> Dict[str, Any]:
    return {"entries": budget_insights.search(q, category, limit, month)}


@router.get("/export.csv")
def export(month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$")) -> Response:
    name = f"haushaltsbuch-{month or 'alles'}.csv"
    return Response(budget_insights.export_csv(month), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.put("/{entry_id}")
def edit_entry(entry_id: int, body: EditIn, request: Request) -> Dict[str, Any]:
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    try:
        return budget_insights.update(entry_id, body.amount, body.category, body.note, body.day, body.kind)
    except budget.BudgetError as exc:
        raise HTTPException(status_code=404 if "nicht gefunden" in str(exc) or "not found" in str(exc) else 422, detail=str(exc))
