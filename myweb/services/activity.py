"""Nutzungs-Signal aus dem Werbeblocker: Wie viele Internet-Anfragen hat ein Gerät gestellt?

Das iPhone schickt über Tailscale alle DNS-Anfragen an Pi-hole. Wird es benutzt, sind das viele pro Minute,
liegt es herum, kaum welche. Bunker Nautilus zählt sie je 10 Minuten und je Gerät – damit weiß die
Akkuschätzung zwischen zwei Meldungen, ob das Gerät gerade benutzt wurde, statt es raten zu müssen.

Welche IP-Adresse zu welchem Gerät gehört, lernt der Pi von selbst: Jede Akku-Meldung kommt von der
Tailscale-Adresse des Geräts. Inhalte der Anfragen werden nicht gespeichert – nur die Anzahl.
"""
import logging
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from database import get_db, meta_get, meta_set

log = logging.getLogger("myweb")

SLOT = 600                      # 10 Minuten
KEEP_DAYS = 35
CHECK_EVERY = 300
BACKFILL_PER_TICK = 12          # fehlende Zeitfenster nach und nach nachholen (Pi-hole hat ≈ 24 Std im Speicher)
BACKFILL_H = 24
_state = {"last": 0.0}


def _ensure(conn) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS activity (device TEXT NOT NULL, slot INTEGER NOT NULL, "
                 "queries INTEGER NOT NULL, PRIMARY KEY (device, slot))")


def remember_ip(device: str, ip: Optional[str]) -> None:
    """Bei jeder Akku-Meldung: von welcher Adresse kam sie? Nur Tailscale-Adressen (100.64–100.127)."""
    if not ip or not ip.startswith("100."):
        return
    try:
        second = int(ip.split(".")[1])
    except (IndexError, ValueError):
        return
    if 64 <= second <= 127 and meta_get(f"device_ip:{device}") != ip:
        meta_set(f"device_ip:{device}", ip)


def device_ips() -> Dict[str, str]:
    with get_db() as conn:
        rows = conn.execute("SELECT key, value FROM meta WHERE key LIKE 'device_ip:%'").fetchall()
    return {r["key"].split(":", 1)[1]: r["value"] for r in rows}


def store(device: str, slot: int, queries: int) -> None:
    with get_db() as conn:
        _ensure(conn)
        conn.execute("INSERT INTO activity (device, slot, queries) VALUES (?, ?, ?) "
                     "ON CONFLICT(device, slot) DO UPDATE SET queries = excluded.queries", (device, slot, queries))


def series(device: str, start: float, end: float) -> List[Tuple[int, int]]:
    with get_db() as conn:
        _ensure(conn)
        return [(r["slot"], r["queries"]) for r in conn.execute(
            "SELECT slot, queries FROM activity WHERE device = ? AND slot >= ? AND slot < ? ORDER BY slot",
            (device, int(start // SLOT * SLOT), int(end)))]


def window(device: str, start: float, end: float, slots: Optional[Dict[int, int]] = None) -> Optional[Tuple[float, float]]:
    """(Anfragen im Zeitraum, Anteil des Zeitraums mit Messwerten) – anteilig an den Rändern."""
    if end <= start:
        return None
    data = slots if slots is not None else dict(series(device, start - SLOT, end))
    total = covered = 0.0
    s = int(start // SLOT * SLOT)
    while s < end:
        part = (min(end, s + SLOT) - max(start, s)) / SLOT
        if s in data:
            total += data[s] * part
            covered += part * SLOT
        s += SLOT
    return total, covered / (end - start)


def tick() -> None:
    """Vom Hintergrund-Zeitplan: abgeschlossene 10-Minuten-Fenster bei Pi-hole abfragen."""
    from services import pihole
    if not pihole.configured() or time.monotonic() - _state["last"] < CHECK_EVERY:
        return
    _state["last"] = time.monotonic()
    ips = device_ips()
    if not ips:
        return
    now = time.time()
    newest = int(now // SLOT * SLOT) - SLOT          # letztes vollständig abgeschlossenes Fenster
    with get_db() as conn:
        _ensure(conn)
        conn.execute("DELETE FROM activity WHERE slot < ?", (int(now - KEEP_DAYS * 86400),))
    for device, ip in ips.items():
        have = {s for s, _ in series(device, now - BACKFILL_H * 3600, now)}
        todo = [s for s in range(newest, int(now - BACKFILL_H * 3600), -SLOT) if s not in have][:BACKFILL_PER_TICK]
        for s in todo:
            try:
                data = pihole._api("GET", f"/api/queries?from={s}&until={s + SLOT}&client_ip={ip}&length=1")
            except Exception as exc:
                log.warning("Nutzungs-Signal (%s): %s", device, exc)
                return
            count = data.get("recordsFiltered")
            if count is None:
                count = len(data.get("queries") or [])
            store(device, s, int(count))


def status() -> Dict[str, Dict[str, object]]:
    """Für die Anzeige: je Gerät Adresse, Abdeckung der letzten 24 Std und Anfragen in der letzten Stunde."""
    out = {}
    now = time.time()
    for device, ip in device_ips().items():
        day = window(device, now - 86400, now - SLOT)
        hour = window(device, now - 3600 - SLOT, now - SLOT)
        out[device] = {"ip": ip, "coverage": round(day[1] * 100) if day else 0,
                       "last_hour": round(hour[0]) if hour and hour[1] > 0.5 else None}
    return out


def utc_now() -> float:
    return datetime.now(timezone.utc).timestamp()
