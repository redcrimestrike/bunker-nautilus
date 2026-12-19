"""Statistik-Seite: Rückblick über die letzten Wochen – alles aus Daten, die Nautilus ohnehin sammelt."""
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from database import get_db
from services import budget
from services.alerts import battery_percent
from services.i18n import t as _tr

WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _days(n: int) -> List[date]:
    today = date.today()
    return [today - timedelta(days=i) for i in range(n - 1, -1, -1)]


def _label(d: date) -> str:
    return f"{_tr(WEEKDAYS[d.weekday()])} {d.day}.{d.month}."


def _series(days: List[date], values: Dict[str, Optional[float]]) -> List[Dict[str, Any]]:
    return [{"day": d.isoformat(), "label": _label(d), "short": str(d.day), "value": values.get(d.isoformat()),
             "weekend": d.weekday() >= 5} for d in days]


def money(n: int = 30) -> Dict[str, Any]:
    days = _days(n)
    with get_db() as conn:
        rows = conn.execute("SELECT day, kind, SUM(cents) AS c FROM expenses WHERE day >= ? GROUP BY day, kind",
                            (days[0].isoformat(),)).fetchall()
    spent = {r["day"]: r["c"] / 100 for r in rows if r["kind"] == "aus"}
    months = []
    first = date.today().replace(day=1)
    for i in range(5, -1, -1):
        m = first
        for _ in range(i):
            m = (m - timedelta(days=1)).replace(day=1)
        s = budget.summary(m.strftime("%Y-%m"))
        months.append({"label": s["label"].split()[0][:3], "value": s["spent"] / 100, "income": s["income"] / 100,
                       "full": s["label"]})
    cur = budget.summary()
    return {"daily": _series(days, spent), "total": sum(spent.values()), "months": months,
            "categories": cur["categories"], "month_label": cur["label"], "euro": budget.euro}


def habits(n: int = 30) -> Dict[str, Any]:
    days = _days(n)
    with get_db() as conn:
        hs = [dict(r) for r in conn.execute("SELECT id, name, emoji, created_at FROM habits ORDER BY id")]
        log = conn.execute("SELECT habit_id, day FROM habit_log WHERE day >= ? AND kind = 'done'", (days[0].isoformat(),)).fetchall()
    done = {(r["habit_id"], r["day"]) for r in log}
    per_day = {d.isoformat(): sum(1 for h in hs if (h["id"], d.isoformat()) in done) for d in days}
    rows = []
    for h in hs:
        start = max(days[-14], date.fromisoformat(h["created_at"][:10]))
        span = [d for d in days[-14:] if d >= start]
        hits = sum(1 for d in span if (h["id"], d.isoformat()) in done)
        streak = 0
        for d in reversed(days):
            if (h["id"], d.isoformat()) in done:
                streak += 1
            elif d != date.today():
                break
        rows.append({"name": h["name"], "emoji": h["emoji"], "percent": round(hits * 100 / len(span)) if span else 0,
                     "streak": streak, "cells": [(h["id"], d.isoformat()) in done for d in days[-14:]]})
    return {"habits": rows, "daily": _series(days, per_day), "count": len(hs),
            "labels14": [_tr(WEEKDAYS[d.weekday()])[0] for d in days[-14:]]}


def temperature(n: int = 30) -> Dict[str, Any]:
    days = _days(n)
    since = datetime.combine(days[0], datetime.min.time()).timestamp()
    with get_db() as conn:
        rows = conn.execute("SELECT date(ts, 'unixepoch', 'localtime') AS d, AVG(temp) AS a, MAX(temp) AS m "
                            "FROM temps WHERE ts >= ? GROUP BY d", (since,)).fetchall()
    avg = {r["d"]: round(r["a"], 1) for r in rows}
    peak = {r["d"]: round(r["m"], 1) for r in rows}
    return {"avg": _series(days, avg), "peak": _series(days, peak),
            "mean": round(sum(avg.values()) / len(avg), 1) if avg else None, "max": max(peak.values(), default=None)}


def internet(n: int = 14) -> Dict[str, Any]:
    days = _days(n)
    since = datetime.combine(days[0], datetime.min.time()).timestamp()
    with get_db() as conn:
        rows = conn.execute("SELECT date(ts, 'unixepoch', 'localtime') AS d, AVG(ok) AS up, AVG(ms) AS ms, COUNT(*) AS n "
                            "FROM net_checks WHERE ts >= ? GROUP BY d", (since,)).fetchall()
    up = {r["d"]: round(r["up"] * 100, 2) for r in rows}
    ms = {r["d"]: round(r["ms"]) if r["ms"] is not None else None for r in rows}
    total = sum(r["n"] for r in rows)
    return {"up": _series(days, up), "ms": _series(days, ms),
            "uptime": round(sum(r["up"] * r["n"] for r in rows) * 100 / total, 2) if total else None}


def battery(n: int = 30) -> List[Dict[str, Any]]:
    days = _days(n)
    since = datetime.combine(days[0], datetime.min.time()).timestamp()
    with get_db() as conn:
        rows = conn.execute("SELECT device, battery, ts, charging FROM device_status WHERE ts >= ? ORDER BY device, ts",
                            (since,)).fetchall()
    devices: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        p = battery_percent(r["battery"])
        if p is None:
            continue
        d = devices.setdefault(r["device"], {"low": {}, "reports": {}, "charges": 0, "prev": None})
        day = datetime.fromtimestamp(r["ts"]).date().isoformat()
        d["low"][day] = min(d["low"].get(day, 101), p)
        d["reports"][day] = d["reports"].get(day, 0) + 1
        if d["prev"] is not None and p >= d["prev"] + 15:
            d["charges"] += 1
        d["prev"] = p
    out = []
    for name, d in devices.items():
        lows = list(d["low"].values())
        out.append({"device": name, "low": _series(days, d["low"]), "reports": sum(d["reports"].values()),
                    "min": min(lows) if lows else None, "avg_low": round(sum(lows) / len(lows)) if lows else None,
                    "charges": d["charges"]})
    return out


def adblock(n: int = 30) -> Dict[str, Any]:
    days = _days(n)
    with get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS pihole_daily (day TEXT PRIMARY KEY, queries INTEGER, blocked INTEGER)")
        rows = conn.execute("SELECT day, queries, blocked FROM pihole_daily WHERE day >= ?", (days[0].isoformat(),)).fetchall()
    blocked = {r["day"]: r["blocked"] for r in rows}
    pct = {r["day"]: round(r["blocked"] * 100 / r["queries"], 1) if r["queries"] else None for r in rows}
    return {"blocked": _series(days, blocked), "percent": _series(days, pct), "total": sum(blocked.values()),
            "has": bool(rows)}


def record_adblock(queries: int, blocked: int) -> None:
    """Vom Werbeblocker-Wächter: Stand der letzten 24 Std für heute merken (der letzte des Tages bleibt)."""
    with get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS pihole_daily (day TEXT PRIMARY KEY, queries INTEGER, blocked INTEGER)")
        conn.execute("INSERT INTO pihole_daily (day, queries, blocked) VALUES (?, ?, ?) ON CONFLICT(day) DO UPDATE "
                     "SET queries = excluded.queries, blocked = excluded.blocked", (date.today().isoformat(), queries, blocked))


def overview() -> Dict[str, Any]:
    return {"money": money(), "habits": habits(), "temp": temperature(), "net": internet(), "battery": battery(),
            "adblock": adblock()}
