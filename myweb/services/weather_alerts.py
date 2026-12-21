"""Wetterwarnungen per Push: Gewitter, Sturm, Starkregen, Glatteis, Schnee, Frost und Hitze.

Grundlage sind die Stundenwerte von Open-Meteo (kommen mit der normalen Wetterabfrage).
Jede Warnung kommt einmal pro Wetterlage – nicht bei jeder Prüfung erneut.
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import config
from database import get_db
from services.notify import HIGH, NORMAL, notify
from services.weather import get_weather
from services.i18n import t as _tr

log = logging.getLogger("myweb")

CHECK_SECONDS = 30 * 60
ACUTE_HOURS = 12        # Gewitter, Sturm, Regen, Glatteis, Schnee: so weit vorausschauen
SLOW_HOURS = 24         # Frost, Hitze

GUST_STORM = 70         # km/h – Sturmböen
GUST_HEAVY = 90         # km/h – schwere Sturmböen
RAIN_HOUR = 10          # mm in einer Stunde
RAIN_6H = 25            # mm in sechs Stunden
SNOW_12H = 5            # cm
FROST_AT = 0            # °C
HEAT_AT = 30            # °C

THUNDER = {95, 96, 99}
HAIL = {96, 99}
FREEZING_RAIN = {56, 57, 66, 67}
HEAVY_SNOW = {75, 86}

# Wie lange nach einer Warnung dieselbe Warnung frühestens wieder kommt (Stunden)
COOLDOWN = {"gewitter": 6, "sturm": 8, "regen": 6, "glatteis": 12, "schnee": 12, "frost": 20, "hitze": 20}
# Nicht dringend → nur tagsüber melden (wartet sonst bis 7 Uhr)
DAYTIME_ONLY = {"schnee", "frost", "hitze"}
DAY_START, DAY_END = 7, 21


def _when(start: datetime, now: datetime) -> str:
    days = (start.date() - now.date()).days
    hour = _tr("{v0} Uhr", v0=start.hour)
    if start <= now + timedelta(minutes=59):
        return _tr("jetzt")
    if days == 0:
        return _tr("heute ab {hour}", hour=hour) if start.hour < 18 else _tr("heute Abend ab {hour}", hour=hour)
    if days == 1 and start.hour < 6:
        return _tr("heute Nacht ab {hour}", hour=hour)
    return _tr("morgen ab {hour}", hour=hour)


def _hours(w: Dict[str, Any], now: datetime, span: int) -> List[Dict[str, Any]]:
    """Stundenwerte von der aktuellen Stunde bis span Stunden voraus."""
    h = w.get("hourly") or {}
    times = h.get("time") or []
    first = now.replace(minute=0, second=0, microsecond=0)
    last = first + timedelta(hours=span)
    rows = []
    for i, stamp in enumerate(times):
        try:
            moment = datetime.fromisoformat(stamp)
        except ValueError:
            continue
        if not (first <= moment < last):
            continue

        def val(name):
            values = h.get(name) or []
            return values[i] if i < len(values) else None

        rows.append({"time": moment, "code": val("weather_code"), "temp": val("temperature_2m"),
                     "rain": val("precipitation") or 0, "snow": val("snowfall") or 0,
                     "gust": val(_tr("wind_gusts_10m")) or 0})
    return rows


def detect(weather: Optional[Dict[str, Any]] = None, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Alle aktuell vorhergesagten Warnlagen, nach Ort."""
    weather = weather if weather is not None else get_weather()
    now = now or datetime.now()
    warnings: List[Dict[str, Any]] = []

    for w in weather.get("locations") or []:
        place = w["location"]
        acute = _hours(w, now, ACUTE_HOURS)
        slow = _hours(w, now, SLOW_HOURS)

        def add(kind: str, icon: str, title: str, text: str, start: datetime, urgent: bool) -> None:
            warnings.append({"key": f"{place}|{kind}", "kind": kind, "location": place, "icon": icon,
                             "title": f"{title} – {place}", "short": title,
                             "text": f"{_when(start, now)[:1].upper()}{_when(start, now)[1:]}: {text}",
                             "start": start.isoformat(timespec="minutes"), "urgent": urgent})

        storm = [r for r in acute if r["code"] in THUNDER]
        if storm:
            hail = any(r["code"] in HAIL for r in storm)
            gust = max(r["gust"] for r in storm)
            rain = max(r["rain"] for r in storm)
            text = _tr("Gewitter") + (_tr(" mit Hagel") if hail else "")
            if gust >= GUST_STORM:
                text += _tr(", Sturmböen bis {v0} km/h", v0=format(gust, '.0f'))
            if rain >= RAIN_HOUR:
                text += _tr(", Starkregen bis {v0} mm pro Stunde", v0=format(rain, '.0f'))
            add("gewitter", "⛈️", _tr("Gewitter") + (_tr(" mit Hagel") if hail else ""), text + ".", storm[0]["time"], True)
        # Böen und Regen, die schon in der Gewitterwarnung stehen, nicht noch einmal extra melden
        storm_hours = {r["time"] for r in storm}
        calm = [r for r in acute if r["time"] not in storm_hours]

        windy = [r for r in calm if r["gust"] >= GUST_STORM]
        if windy:
            gust = max(r["gust"] for r in windy)
            label = _tr("Schwere Sturmböen") if gust >= GUST_HEAVY else _tr("Sturmböen")
            add("sturm", "💨", label, _tr("{label} bis {v1} km/h.", label=label, v1=format(gust, '.0f')), windy[0]["time"], True)

        if calm:
            hourly_max = max(r["rain"] for r in calm)
            six = max(sum(r["rain"] for r in calm[i:i + 6]) for i in range(len(calm)))
            if hourly_max >= RAIN_HOUR or six >= RAIN_6H:
                start = next((r["time"] for r in calm if r["rain"] >= 3), calm[0]["time"])
                add("regen", "🌧️", _tr("Starkregen"),
                    _tr("Starkregen, bis {v0} mm pro Stunde ({v1} mm in 6 Stunden).", v0=format(hourly_max, '.0f'), v1=format(six, '.0f')), start, True)

        ice = [r for r in acute if r["code"] in FREEZING_RAIN]
        if ice:
            add("glatteis", "🧊", _tr("Glatteisgefahr"), _tr("Gefrierender Regen – Straßen und Gehsteige können spiegelglatt werden."),
                ice[0]["time"], True)

        snow_total = sum(r["snow"] for r in acute)
        heavy = [r for r in acute if r["code"] in HEAVY_SNOW]
        if snow_total >= SNOW_12H or heavy:
            start = (heavy or [r for r in acute if r["snow"] > 0] or acute)[0]["time"]
            add("schnee", "❄️", _tr("Starker Schneefall"), _tr("Rund {v0} cm Neuschnee in den nächsten 12 Stunden.", v0=format(snow_total, '.0f')),
                start, False)

        temps = [r for r in slow if r["temp"] is not None]
        cold = [r for r in temps if r["temp"] <= FROST_AT]
        if cold:
            low = min(r["temp"] for r in cold)
            add("frost", "🥶", _tr("Frost"), _tr("Frost bis {v0} °C.", v0=format(low, '.0f')), cold[0]["time"], False)
        hot = [r for r in temps if r["temp"] >= HEAT_AT]
        if hot:
            high = max(r["temp"] for r in hot)
            add("hitze", "🥵", _tr("Hitze"), _tr("Bis {v0} °C – viel trinken, Pi und Akkus nicht in die Sonne.", v0=format(high, '.0f')),
                hot[0]["time"], False)

    return warnings


# ---------- Push, einmal pro Wetterlage ----------

def _state() -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'weather_alerts'").fetchone()
    try:
        state = json.loads(row["value"]) if row else {}
    except ValueError:
        state = {}
    state.setdefault("active", {})
    state.setdefault("sent", {})
    return state


def _save(state: Dict[str, Any]) -> None:
    with get_db() as conn:
        conn.execute("INSERT INTO meta (key, value) VALUES ('weather_alerts', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (json.dumps(state),))


def check(now: Optional[datetime] = None) -> List[str]:
    """Schickt neue Warnungen. Gibt die Titel der verschickten zurück."""
    if not config.WEATHER_ALERTS:
        return []
    weather = get_weather()
    if not weather["locations"] or weather.get("error"):
        return []        # keine frischen Daten → lieber nichts melden als Altes
    now = now or datetime.now()
    current = detect(weather, now)
    state = _state()
    active, sent = state["active"], state["sent"]
    daytime = DAY_START <= now.hour < DAY_END
    done = []

    for w in current:
        key, kind = w["key"], w["kind"]
        if key in active:
            active[key] = now.isoformat(timespec="minutes")
            continue
        if kind in DAYTIME_ONLY and not daytime:
            continue                     # nachts nicht wecken – um 7 Uhr ist sie noch da
        last = sent.get(key)
        if last and now - datetime.fromisoformat(last) < timedelta(hours=COOLDOWN[kind]):
            active[key] = now.isoformat(timespec="minutes")
            continue
        channels = notify(f"{w['icon']} {w['title']}", w["text"],
                          priority=HIGH if w["urgent"] else NORMAL, tags=["warning"], kind="wetter")
        if channels:
            sent[key] = now.isoformat(timespec="minutes")
            active[key] = sent[key]
            done.append(w["title"])

    # Vorbei → beim nächsten Mal wieder melden (sofern die Pause um ist)
    keys = {w["key"] for w in current}
    for key in list(active):
        if key not in keys:
            del active[key]
    for key in list(sent):
        if now - datetime.fromisoformat(sent[key]) > timedelta(days=3):
            del sent[key]
    _save(state)
    return done


def warnings_text(weather: Optional[Dict[str, Any]] = None) -> str:
    current = detect(weather)
    if not current:
        return _tr("Keine Wetterwarnungen.")
    return "\n".join(f"{w['icon']} {w['title']}: {w['text']}" for w in current)
