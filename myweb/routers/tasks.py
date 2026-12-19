"""Aufgabenliste zum Abhaken – im Dashboard, per Kurzbefehl oder Siri.
Jede Aufgabe kann eine Erinnerung haben: Zur eingestellten Zeit kommt ein Push aufs iPhone."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, field_validator

from auth import require_auth
from database import get_db
from services import funde, habits, when
from services.i18n import t as _tr

router = APIRouter(prefix="/tasks", tags=["tasks"], dependencies=[Depends(require_auth)])

# Erledigte Aufgaben bleiben so lange sichtbar, danach räumt Bunker Nautilus sie weg.
KEEP_DONE_DAYS = 7


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class TaskIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    # optional: "morgen 9", "in 30 min", "14.10. 18:00" oder ISO 8601 aus dem Kurzbefehl
    remind: Optional[str] = Field(default=None, max_length=100)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError(_tr("darf nicht leer sein"))
        return value.strip()


class DoneIn(BaseModel):
    done: bool = True


class RemindIn(BaseModel):
    remind: Optional[str] = Field(default=None, max_length=100)   # leer = Erinnerung entfernen


def _remind_value(raw: Optional[str]) -> Optional[str]:
    """Erinnerungstext → gespeicherter Wert ("2026-10-14T09:00"). Fehler → 422."""
    try:
        moment = when.parse(raw)
    except when.WhenError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if moment is None:
        return None
    if (datetime.now() - moment).total_seconds() > 300:   # knapp vorbei → kommt einfach sofort
        raise HTTPException(status_code=422, detail=_tr("Die Erinnerung ({v0}) liegt in der Vergangenheit.", v0=when.describe(moment)))
    return moment.isoformat(timespec="minutes")


def _decorate(task: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    task["done"] = bool(task["done"])
    task["reminded"] = bool(task["reminded"])
    task["remind_label"] = None
    task["overdue"] = False
    if task["remind_at"]:
        moment = datetime.fromisoformat(task["remind_at"])
        task["remind_label"] = when.describe(moment, now)
        task["overdue"] = not task["done"] and moment <= now
    return task


def list_tasks() -> List[Dict[str, Any]]:
    with get_db() as conn:
        conn.execute(
            "DELETE FROM tasks WHERE done = 1 AND julianday(done_at) < julianday('now', ?)",
            (f"-{KEEP_DONE_DAYS} days",),
        )
        rows = conn.execute(
            "SELECT id, text, done, created_at, done_at, remind_at, reminded FROM tasks "
            # offene zuerst; darunter die mit Erinnerung nach Zeit, dann der Rest in Eingabereihenfolge
            "ORDER BY done, CASE WHEN done = 1 THEN done_at END DESC, remind_at IS NULL, remind_at, id"
        ).fetchall()
    now = datetime.now()
    return [_decorate(dict(r), now) for r in rows]


def task_line(task: Dict[str, Any]) -> str:
    line = f"• {task['text']}"
    if task["remind_label"]:
        line += f" (🔔 {task['remind_label']})"
    return line


def open_tasks_text() -> str:
    tasks = [t for t in list_tasks() if not t["done"]]
    if not tasks:
        return _tr("Keine offenen Aufgaben. 🎉")
    return "\n".join(task_line(t) for t in tasks)


def reminders_text() -> str:
    tasks = [t for t in list_tasks() if not t["done"] and t["remind_at"]]
    if not tasks:
        return _tr("Keine Erinnerungen geplant.")
    return "\n".join(f"🔔 {t['remind_label']}: {t['text']}" for t in tasks)


def due_reminders() -> List[Dict[str, Any]]:
    """Offene Aufgaben, deren Erinnerung fällig und noch nicht verschickt ist."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, text, remind_at FROM tasks WHERE done = 0 AND reminded = 0 "
            "AND remind_at IS NOT NULL AND remind_at <= ? ORDER BY remind_at",
            (datetime.now().isoformat(timespec="minutes"),),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_reminded(task_id: int) -> None:
    with get_db() as conn:
        conn.execute("UPDATE tasks SET reminded = 1 WHERE id = ?", (task_id,))


@router.get("")
def get_tasks() -> List[Dict[str, Any]]:
    return list_tasks()


@router.get("/text", response_class=PlainTextResponse)
def tasks_text() -> str:
    return open_tasks_text()


@router.get("/reminders/text", response_class=PlainTextResponse)
def tasks_reminders_text() -> str:
    return reminders_text()


@router.post("")
def add_task(task: TaskIn) -> Dict[str, Any]:
    remind_at = _remind_value(task.remind)
    with get_db() as conn:
        cur = conn.execute("INSERT INTO tasks (text, created_at, remind_at) VALUES (?, ?, ?)",
                           (task.text, _now(), remind_at))
    result: Dict[str, Any] = {"status": "ok", "id": cur.lastrowid}
    if remind_at:
        result["remind_at"] = remind_at
        result["message"] = _tr("Erinnerung {v0}: {v1}", v0=when.describe(datetime.fromisoformat(remind_at)), v1=task.text)
    else:
        result["message"] = _tr("Aufgabe gespeichert: {v0}", v0=task.text)
    return result


@router.post("/{task_id}/remind")
def set_reminder(task_id: int, body: RemindIn) -> Dict[str, Any]:
    remind_at = _remind_value(body.remind)
    with get_db() as conn:
        cur = conn.execute("UPDATE tasks SET remind_at = ?, reminded = 0 WHERE id = ?", (remind_at, task_id))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail=_tr("Aufgabe nicht gefunden"))
    return {"status": "ok", "remind_at": remind_at}


@router.post("/{task_id}/done")
def set_done(task_id: int, body: DoneIn, request: Request) -> Dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE tasks SET done = ?, done_at = ? WHERE id = ?",
            (int(body.done), _now() if body.done else None, task_id),
        )
        row = conn.execute("SELECT text FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail=_tr("Aufgabe nicht gefunden"))
    out: Dict[str, Any] = {"status": "ok"}
    if body.done and cur.rowcount:
        # Geheime Abzeichen (versiegelt, services/funde.py) – nur beim Abhaken im Dashboard
        fund = funde.safely(funde.on_task_done, row["text"]) if row and request.headers.get("x-myweb") == "1" else None
        if fund:
            out["fund"] = fund
        found = habits.maybe_chest("aufgabe", str(task_id))
        if found:
            out.update(chest=True, message=found)
    return out


@router.delete("/done")
def clear_done() -> Dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE done = 1")
    return {"status": "ok", "deleted": cur.rowcount}


@router.delete("/{task_id}")
def delete_task(task_id: int) -> Dict[str, str]:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail=_tr("Aufgabe nicht gefunden"))
    return {"status": "ok"}
