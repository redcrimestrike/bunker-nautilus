"""Akku-Alterung beobachten: Monatswerte festhalten und über Monate vergleichen.

Zwei Anzeichen, die kaum von der Nutzung abhängen:
  • Standby-Verbrauch (%/Std, wenn das Gerät nur herumliegt) – ein alternder Akku verliert schneller Prozente
  • Ladetempo unter 80 % (%/Std) – ein Akku mit weniger Kapazität füllt sich bei gleichem Netzteil schneller
Beides zusammen ergibt eine grobe Schätzung, wie viel Kapazität der Akku seit Beginn der Aufzeichnung verloren hat.
"""
import json
from datetime import date
from typing import Any, Dict, List, Optional

from database import get_db, meta_set
from services.i18n import t as _tr

MIN_MONTHS = 2


def snapshot() -> None:
    from services import battery_stats
    month = date.today().strftime("%Y-%m")
    for h in battery_stats.health():
        sil = h.get("silence") or {}
        curve = (h.get("charge_model") or {}).get("curve")
        cm = h.get("charge_model") or {}
        data = {"idle": sil.get("idle"), "rate": h.get("rate_month"),
                "charge": round(sum(curve[4:16]) / 12, 1) if curve and cm.get("pairs", 0) >= 5 else None}
        if any(v is not None for v in data.values()):
            meta_set(f"battery_age:{h['device']}:{month}", json.dumps(data))


def history(device: str) -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute("SELECT key, value FROM meta WHERE key LIKE ? ORDER BY key",
                            (f"battery_age:{device}:%",)).fetchall()
    out = []
    for r in rows:
        try:
            out.append({"month": r["key"].rsplit(":", 1)[1], **json.loads(r["value"])})
        except ValueError:
            continue
    return out


def _change(old: Optional[float], new: Optional[float]) -> Optional[int]:
    if not old or not new:
        return None
    return round((new - old) / old * 100)


def status(device: str) -> Dict[str, Any]:
    h = history(device)
    if len(h) < MIN_MONTHS:
        return {"ready": False, "since": h[0]["month"] if h else date.today().strftime("%Y-%m"), "months": len(h)}
    first, last = h[0], h[-1]
    idle, charge = _change(first.get("idle"), last.get("idle")), _change(first.get("charge"), last.get("charge"))
    signs = [x for x in (idle, charge) if x is not None]
    capacity = -round(sum(signs) / len(signs) * 0.8) if signs else None       # grob: beide Anzeichen gemittelt
    verdict = "unauffällig"
    if capacity is not None and capacity <= -8:
        verdict = _tr("deutlich gealtert") if capacity <= -15 else _tr("leicht gealtert")
    return {"ready": True, "since": first["month"], "months": len(h), "idle_change": idle, "charge_change": charge,
            "capacity_change": capacity, "verdict": verdict}


def text(device: str) -> str:
    s = status(device)
    if not s["ready"]:
        return _tr("Akku-Alterung: sammelt Daten seit {v0} (aussagekräftig ab 2 Monaten)", v0=s['since'])
    parts = []
    if s["idle_change"] is not None:
        parts.append(_tr("Standby {v0}{v1} %", v0='+' if s['idle_change'] > 0 else '', v1=s['idle_change']))
    if s["charge_change"] is not None:
        parts.append(_tr("Ladetempo {v0}{v1} %", v0='+' if s['charge_change'] > 0 else '', v1=s['charge_change']))
    cap = _tr(", Kapazität grob {v0} %", v0=format(s['capacity_change'], '+d')) if s["capacity_change"] is not None else ""
    return _tr("Akku-Alterung seit {v0}: {v1} ({v2}{cap})", v0=s['since'], v1=s['verdict'], v2=' · '.join(parts), cap=cap)
