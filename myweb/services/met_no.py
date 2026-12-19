"""Ersatz-Wetterquelle: MET Norway (die Daten hinter yr.no) – kostenlos, ohne API-Schlüssel.

Springt ein, wenn Open-Meteo streikt (z. B. "503 The service is overloaded"). Die Antworten werden
hier in dieselbe Form gebracht, die services/weather.py und services/rain.py von Open-Meteo kennen.
Einschränkungen gegenüber Open-Meteo: keine Regenwahrscheinlichkeit pro Tag (bleibt leer), keine
Windböen (Sturmwarnungen entfallen solange), Regen-Radar nur stundengenau statt 15-minütig.
"""
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
import config
from services.i18n import t as _tr

API_URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
# MET Norway verlangt eine Kennung mit Kontaktmöglichkeit im User-Agent.
USER_AGENT = "BunkerNautilus/1.0 github.com/redcrimestrike/bunker-nautilus"
TZ = ZoneInfo(config.TIMEZONE)
MEMO_SECONDS = 10 * 60

_memo: Dict[str, Any] = {}

# yr-Symbol (ohne _day/_night) → WMO-Wettercode, wie ihn Open-Meteo liefert
SYMBOLS = {
    "clearsky": 0, "fair": 1, "partlycloudy": 2, "cloudy": 3, "fog": 45,
    "lightrain": 61, "rain": 63, "heavyrain": 65,
    "lightrainshowers": 80, "rainshowers": 81, "heavyrainshowers": 82,
    "lightsleet": 61, "sleet": 63, "heavysleet": 65,
    "lightsleetshowers": 80, "sleetshowers": 81, "heavysleetshowers": 82,
    "lightsnow": 71, "snow": 73, "heavysnow": 75,
    "lightsnowshowers": 85, "snowshowers": 85, "heavysnowshowers": 86,
}


def code(symbol: Optional[str]) -> Optional[int]:
    if not symbol:
        return None
    base = symbol.split("_")[0]
    if "thunder" in base:
        return 95
    return SYMBOLS.get(base, 3)


def _snow_share(symbol: Optional[str]) -> float:
    base = (symbol or "").split("_")[0]
    return 1.0 if "snow" in base else 0.5 if "sleet" in base else 0.0


def _get(lat: float, lon: float) -> List[Dict[str, Any]]:
    key = f"{lat:.4f},{lon:.4f}"
    hit = _memo.get(key)
    if hit and time.time() - hit[0] < MEMO_SECONDS:
        return hit[1]
    url = f"{API_URL}?lat={lat:.4f}&lon={lon:.4f}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            series = json.load(response)["properties"]["timeseries"]
    except urllib.error.HTTPError as exc:
        raise RuntimeError(_tr("MET Norway antwortet mit Fehler {v0}", v0=exc.code))
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as exc:
        raise RuntimeError(_tr("MET Norway nicht erreichbar ({v0})", v0=getattr(exc, 'reason', exc)))
    _memo[key] = (time.time(), series)
    return series


def _local(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(TZ).replace(tzinfo=None)


def _rows(series: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Zeitreihe vereinfacht: Zeit (lokal), Werte, Symbol und Länge des Vorhersageschritts."""
    rows = []
    for entry in series:
        data = entry.get("data") or {}
        inst = (data.get("instant") or {}).get("details") or {}
        step = data.get("next_1_hours") and 1 or data.get("next_6_hours") and 6 or 12
        block = data.get(f"next_{step}_hours") or {}
        details = block.get("details") or {}
        rows.append({
            "time": _local(entry["time"]), "hours": step, "inst": inst, "details": details,
            "symbol": (block.get("summary") or {}).get("symbol_code"),
            "six": ((data.get("next_6_hours") or {}).get("details") or {}),
        })
    return rows


def _is_day(rows: List[Dict[str, Any]], i: int) -> bool:
    for row in rows[i:i + 12]:
        symbol = row["symbol"] or ""
        if symbol.endswith("_night"):
            return False
        if symbol.endswith("_day") or symbol.endswith("_polartwilight"):
            return True
    return 7 <= rows[i]["time"].hour < 17


def _days(rows: List[Dict[str, Any]], count: int) -> List[Dict[str, Any]]:
    today = datetime.now(TZ).date()
    days = []
    for n in range(count):
        date = today + timedelta(days=n)
        part = [r for r in rows if r["time"].date() == date]
        if not part:
            continue
        temps = [r["inst"].get("air_temperature") for r in part]
        temps += [r["six"].get("air_temperature_max") for r in part] + [r["six"].get("air_temperature_min") for r in part]
        temps = [t for t in temps if t is not None]
        codes = [c for c in (code(r["symbol"]) for r in part) if c is not None]
        probs = [r["details"].get("probability_of_precipitation") for r in part]
        probs = [p for p in probs if p is not None]
        days.append({
            "date": date.isoformat(),
            "temp_max": max(temps) if temps else None,
            "temp_min": min(temps) if temps else None,
            "precipitation_probability": round(max(probs)) if probs else None,
            "weather_code": max(codes) if codes else 3,
        })
    return days


def forecast(lat: float, lon: float, days: int = 2) -> Dict[str, Any]:
    """Wetter im Open-Meteo-Format (current/daily/hourly) – für services/weather.py."""
    rows = _rows(_get(lat, lon))
    if not rows:
        raise RuntimeError(_tr("MET Norway liefert keine Daten"))
    now = datetime.now(TZ).replace(tzinfo=None)
    i = min(range(len(rows)), key=lambda k: abs((rows[k]["time"] - now).total_seconds()))
    cur = rows[i]
    inst = cur["inst"]
    hourly = [r for r in rows if r["hours"] == 1]
    return {
        "current": {
            "time": cur["time"].strftime("%Y-%m-%dT%H:%M"),
            "temperature_2m": inst.get("air_temperature"),
            "apparent_temperature": inst.get("apparent_air_temperature", inst.get("air_temperature")),
            "relative_humidity_2m": round(inst["relative_humidity"]) if inst.get("relative_humidity") is not None else None,
            "precipitation": cur["details"].get("precipitation_amount", 0) if cur["hours"] == 1 else 0,
            "weather_code": code(cur["symbol"]),
            "wind_speed_10m": round(inst.get("wind_speed", 0) * 3.6, 1),
            "is_day": int(_is_day(rows, i)),
        },
        "daily": {key: [d[src] for d in _days(rows, days)] for key, src in (
            ("time", "date"), ("weather_code", "weather_code"), ("temperature_2m_max", "temp_max"),
            ("temperature_2m_min", "temp_min"), ("precipitation_probability_max", "precipitation_probability"))},
        "hourly": {
            "time": [r["time"].strftime("%Y-%m-%dT%H:%M") for r in hourly],
            "weather_code": [code(r["symbol"]) for r in hourly],
            "temperature_2m": [r["inst"].get("air_temperature") for r in hourly],
            "precipitation": [r["details"].get("precipitation_amount", 0) for r in hourly],
            "snowfall": [round(r["details"].get("precipitation_amount", 0) * _snow_share(r["symbol"]) * 0.7, 2)
                         for r in hourly],
            "wind_gusts_10m": [round(r["inst"]["wind_speed_of_gust"] * 3.6, 1)
                               if r["inst"].get("wind_speed_of_gust") is not None else None for r in hourly],
        },
    }


def rain_slots(lat: float, lon: float, hours: int = 3) -> List[Dict[str, Any]]:
    """Regen in 15-Minuten-Schritten – hier nur grob: Stundenmenge gleichmäßig auf 4 Viertel verteilt."""
    now = datetime.now(TZ).replace(tzinfo=None)
    start = now.replace(minute=0, second=0, microsecond=0)
    slots = []
    for r in _rows(_get(lat, lon)):
        if r["hours"] != 1 or not (start <= r["time"] < start + timedelta(hours=hours + 1)):
            continue
        mm = (r["details"].get("precipitation_amount") or 0) / 4
        slots += [{"time": r["time"] + timedelta(minutes=15 * q), "mm": mm} for q in range(4)]
    return slots
