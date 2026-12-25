"""Gerätenamen: Ein Gerät meldet sich mit dem Namen aus seinem Kurzbefehl („iPhone“), im Bunker heißt es, wie Du willst.

Der gemeldete Name bleibt der Schlüssel für alles Gespeicherte (Akku-Verlauf, Lernwerte, Schätzproben, Warnungen).
Der Anzeigename wird nur beim Anzeigen eingesetzt – so geht beim Umbenennen nichts verloren.
Dazu: Akkumeldungen, die unter dem falschen Gerät gelandet sind, umhängen oder löschen.
"""
import json
from typing import Any, Dict, List, Optional

from database import get_db, meta_get, meta_set
from services.i18n import t as _tr

META = "geraete_namen"
MAX_NAME = 40
SHOW = 200                  # so viele Meldungen zeigt das Fenster höchstens


class DeviceError(ValueError):
    pass


def names() -> Dict[str, str]:
    """Gemeldeter Name → Anzeigename (nur umbenannte Geräte)."""
    try:
        data = json.loads(meta_get(META) or "{}")
    except ValueError:
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def name(device: str) -> str:
    return names().get(device, device)


def known() -> List[str]:
    with get_db() as conn:
        return [r["device"] for r in conn.execute("SELECT DISTINCT device FROM device_status ORDER BY device COLLATE NOCASE")]


def _check(device: str) -> str:
    if device not in known():
        raise DeviceError(_tr("Dieses Gerät kenne ich nicht."))
    return device


def rename(device: str, new: str) -> Dict[str, Any]:
    """Anzeigenamen setzen; leer oder gleich dem gemeldeten Namen = wieder der gemeldete Name."""
    devices = known()
    _check(device)
    new = " ".join("".join(c if c.isprintable() or c == "\u200d" else " " for c in new).split())
    if len(new) > MAX_NAME:
        raise DeviceError(_tr("Der Name darf höchstens {n} Zeichen lang sein.", n=MAX_NAME))
    table = names()
    final = new or device
    for other in devices:
        if other != device and table.get(other, other).casefold() == final.casefold():
            raise DeviceError(_tr("„{name}“ heißt schon ein anderes Gerät (meldet sich als „{other}“).", name=final, other=other))
    if final == device:
        table.pop(device, None)
    else:
        table[device] = final
    meta_set(META, json.dumps(table, ensure_ascii=False) if table else None)
    return {"status": "ok", "device": device, "name": final}


def reports(device: str, limit: int = SHOW) -> Dict[str, Any]:
    """Die letzten Akkumeldungen eines Geräts, neueste zuerst."""
    _check(device)
    with get_db() as conn:
        rows = [dict(r) for r in conn.execute("SELECT id, battery, ts, charging, tag FROM device_status WHERE device = ? "
                                              "ORDER BY ts DESC, id DESC LIMIT ?", (device, limit))]
    return {"device": device, "name": name(device), "reports": rows,
            "others": [{"device": d, "name": name(d)} for d in known() if d != device]}


def sort_out(device: str, ids: List[int], target: Optional[str] = None) -> Dict[str, Any]:
    """Meldungen einem anderen Gerät zuordnen (target) oder löschen (ohne target). Danach wird neu gelernt."""
    from services import battery_probe, battery_stats
    _check(device)
    if target is not None:
        _check(target)
        if target == device:
            raise DeviceError(_tr("Die Meldungen gehören schon zu diesem Gerät."))
    ids = sorted(set(ids))
    if not ids:
        raise DeviceError(_tr("Es ist keine Meldung ausgewählt."))
    battery_probe._ensure()
    marks = ",".join("?" * len(ids))
    with get_db() as conn:
        times = [r["ts"] for r in conn.execute(f"SELECT ts FROM device_status WHERE device = ? AND id IN ({marks})", (device, *ids))]
        if not times:
            raise DeviceError(_tr("Diese Meldungen gibt es nicht mehr."))
        if target is None:
            conn.execute(f"DELETE FROM device_status WHERE device = ? AND id IN ({marks})", (device, *ids))
        else:
            conn.execute(f"UPDATE device_status SET device = ? WHERE device = ? AND id IN ({marks})", (target, device, *ids))
        # Schätzproben, die eine dieser Meldungen beantwortet hat, zählen nicht mehr
        conn.executemany("UPDATE battery_probes SET status = 'gestört', error = NULL WHERE device = ? AND answered_ts = ?",
                         [(device, t) for t in times])
    battery_probe.relearn(device)
    battery_stats.forget()
    n = len(times)
    return {"status": "ok", "count": n,
            "message": _tr("Meldungen gelöscht: {n}", n=n) if target is None else _tr("Meldungen zu „{name}“ verschoben: {n}", name=name(target), n=n)}
