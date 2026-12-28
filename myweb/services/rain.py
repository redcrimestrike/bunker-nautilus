"""Regen-Radar: Push kurz bevor es zu regnen beginnt ("Regen in Berlin in etwa 20 Minuten").

Grundlage ist die Kurzfrist-Vorhersage von Open-Meteo in 15-Minuten-Schritten (für Mitteleuropa
aus dem hochauflösenden Wettermodell des DWD). Kein echtes Radarbild – aber für "Schirm mitnehmen?"
genau richtig.
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import config
from database import meta_get, meta_set
from services import met_no
from services.cache import TTLCache
from services.notify import NORMAL, notify
from services.weather import LOCATIONS, open_meteo
from services.i18n import t as _tr
from services import myway

log = logging.getLogger("myweb")

CACHE_SECONDS = 10 * 60
LOOKAHEAD = 60        # so weit voraus wird gewarnt (Minuten)
WET = 0.2             # mm je 15 Minuten → zählt als Regen
DRY_REARM = 60        # nach so vielen trockenen Minuten wird wieder gewarnt


def places() -> List[Dict[str, Any]]:
    wanted = [p.lower() for p in config.RAIN_PLACES]
    if not wanted or wanted[0] in ("aus", "off", "nein"):
        return []
    if wanted[0] in ("alle", "all"):
        return list(LOCATIONS)
    return [loc for loc in LOCATIONS if loc["name"].lower() in wanted]


def _fetch() -> List[Dict[str, Any]]:
    locs = places()
    if not locs:
        return []
    params = {
        "latitude": ",".join(str(l["lat"]) for l in locs),
        "longitude": ",".join(str(l["lon"]) for l in locs),
        "minutely_15": "precipitation",
        "forecast_minutely_15": 12,   # 3 Stunden
        "past_minutely_15": 1,
        "timezone": config.TIMEZONE,
    }
    try:
        data = open_meteo(params)
    except RuntimeError as exc:
        # Ersatz: MET Norway, nur stundengenau
        log.warning("Regen-Radar: %s – weiche auf MET Norway aus", exc)
        try:
            return [{"location": loc["name"], "slots": met_no.rain_slots(loc["lat"], loc["lon"])} for loc in locs]
        except RuntimeError as second:
            raise RuntimeError(_tr("{exc} · Ersatzquelle: {second}", exc=exc, second=second))
    results = data if isinstance(data, list) else [data]
    out = []
    for loc, item in zip(locs, results):
        m = item.get("minutely_15") or {}
        slots = [{"time": datetime.fromisoformat(t), "mm": v or 0}
                 for t, v in zip(m.get("time") or [], m.get("precipitation") or [])]
        out.append({"location": loc["name"], "slots": slots})
    return out


_cache = TTLCache(CACHE_SECONDS, _fetch, name="Regen-Radar")


def _intensity(mm15: float) -> str:
    per_hour = mm15 * 4
    return _tr("leichter Regen") if per_hour < 1.5 else _tr("Regen") if per_hour < 5 else _tr("starker Regen")


def analyse(place: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
    """Regnet es gerade? Wann fängt es an / hört es auf?"""
    now = now or datetime.now()
    slots = [s for s in place["slots"] if s["time"] + timedelta(minutes=15) > now]
    if not slots:
        return {"location": place["location"], "state": "unknown", "text": _tr("keine Daten")}
    current = slots[0]
    raining = current["mm"] >= WET
    if raining:
        rest = next((s for s in slots if s["mm"] < WET), None)
        run = slots[:slots.index(rest)] if rest else slots
        peak = max(s["mm"] for s in run)
        end = _tr("hört etwa um {v0} auf", v0=format(rest['time'], '%H:%M')) if rest else _tr("hält länger an")
        return {"location": place["location"], "state": "raining", "start": None,
                "text": _tr("Es regnet ({v0}), {end}.", v0=_intensity(peak), end=end)}
    upcoming = next((s for s in slots if s["mm"] >= WET), None)
    if upcoming is None:
        return {"location": place["location"], "state": "dry", "start": None,
                "text": _tr("Die nächsten {v0} Stunden trocken.", v0=len(slots) * 15 // 60)}
    wet = []
    for s in slots[slots.index(upcoming):]:
        if s["mm"] < WET:
            break
        wet.append(s)
    minutes = max(0, round((upcoming["time"] - now).total_seconds() / 60))
    length = len(wet) * 15
    kind = _intensity(max(s['mm'] for s in wet))
    text = _tr("{v0}{v1} ab etwa {v2} (in {minutes} min), dauert etwa {v4} Minuten.", v0=kind[:1].upper(), v1=kind[1:], v2=format(upcoming['time'], '%H:%M'), minutes=minutes, v4=length if length < 180 else _tr('über 180'))
    return {"location": place["location"], "state": "coming", "minutes": minutes, "start": upcoming["time"],
            "length": length, "text": text, "intensity": _intensity(max(s["mm"] for s in wet))}


def status() -> List[Dict[str, Any]]:
    return [analyse(p) for p in (_cache.get() or [])]


def status_text() -> str:
    if not places():
        return _tr("Regen-Radar ist abgeschaltet.")
    rows = status()
    if not rows:
        return _tr("Regen-Radar: keine Daten.") + (f" ({_cache.error})" if _cache.error else "")
    return "\n".join(f"🌂 {r['location']}: {r['text']}" for r in rows)


def _quiet(now: datetime) -> bool:
    try:
        start, end = (int(x) for x in myway.get("RAIN_HOURS").split("-"))
    except ValueError:
        return False
    if start == end:                    # z. B. 0-0: rund um die Uhr
        return False
    return not (start <= now.hour < end) if start < end else end <= now.hour < start    # auch über Mitternacht (20-8)


def check(now: Optional[datetime] = None) -> List[str]:
    """Push, wenn es in der nächsten Stunde zu regnen beginnt – einmal pro Regenschauer."""
    now = now or datetime.now()
    if not places():
        return []
    try:
        state = json.loads(meta_get("rain_state") or "{}")
    except ValueError:
        state = {}
    sent = []
    for r in status():
        place = r["location"]
        info = state.setdefault(place, {"armed": True, "dry_since": None})
        if r["state"] == "dry":
            info["dry_since"] = info["dry_since"] or now.isoformat(timespec="minutes")
            if (now - datetime.fromisoformat(info["dry_since"])).total_seconds() >= DRY_REARM * 60:
                info["armed"] = True
            continue
        info["dry_since"] = None
        if r["state"] == "raining":
            info["armed"] = False        # regnet schon – keine Vorwarnung mehr nötig
            continue
        if r["state"] == "coming" and info["armed"] and r["minutes"] <= LOOKAHEAD and not _quiet(now):
            minutes = r["minutes"]
            when = "gleich" if minutes <= 5 else _tr("in etwa {minutes} Minuten", minutes=minutes)
            if notify(_tr("🌂 Regen in {place} {when}", place=place, when=when), r["text"], priority=NORMAL, tags=["umbrella"], kind="wetter"):
                info["armed"] = False
                sent.append(place)
    meta_set("rain_state", json.dumps(state))
    return sent
