"""Wetter über Open-Meteo (kostenlos, kein API-Schlüssel nötig)."""
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List

import config
from services import met_no
from services.cache import TTLCache
from services.i18n import t as _tr

log = logging.getLogger("myweb")

# Orte kommen aus der .env (MYWEB_WEATHER_PLACES) – ohne Eintrag gibt es kein Wetter.
LOCATIONS = config.WEATHER_PLACES

API_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SECONDS = 15 * 60

# WMO-Wettercodes → (Beschreibung, Symbol)
WMO_CODES = {
    0: ("Klar", "☀️"), 1: ("Überwiegend klar", "🌤️"), 2: ("Teilweise bewölkt", "⛅"),
    3: ("Bedeckt", "☁️"), 45: ("Nebel", "🌫️"), 48: ("Nebel mit Reif", "🌫️"),
    51: ("Leichter Nieselregen", "🌦️"), 53: ("Nieselregen", "🌦️"), 55: ("Starker Nieselregen", "🌧️"),
    56: ("Gefrierender Nieselregen", "🌧️"), 57: ("Gefrierender Nieselregen", "🌧️"),
    61: ("Leichter Regen", "🌦️"), 63: ("Regen", "🌧️"), 65: ("Starker Regen", "🌧️"),
    66: ("Gefrierender Regen", "🌧️"), 67: ("Gefrierender Regen", "🌧️"),
    71: ("Leichter Schneefall", "🌨️"), 73: ("Schneefall", "🌨️"), 75: ("Starker Schneefall", "❄️"),
    77: ("Schneegriesel", "🌨️"), 80: ("Leichte Regenschauer", "🌦️"), 81: ("Regenschauer", "🌧️"),
    82: ("Heftige Regenschauer", "⛈️"), 85: ("Schneeschauer", "🌨️"), 86: ("Starke Schneeschauer", "❄️"),
    95: ("Gewitter", "⛈️"), 96: ("Gewitter mit Hagel", "⛈️"), 99: ("Schweres Gewitter mit Hagel", "⛈️"),
}


def kind(code: Any) -> str:
    """Wettercode → Symbol-Art für die Grafik im Dashboard."""
    if code in (0, 1):
        return "clear"
    if code == 2:
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "thunder"
    if isinstance(code, int) and 51 <= code <= 82:
        return "rain"
    return "cloudy"


def describe(code: Any) -> Dict[str, str]:
    text, icon = WMO_CODES.get(code, ("Unbekannt", "❔"))
    return {"description": _tr(text), "icon": icon, "kind": kind(code)}


def open_meteo(params: Dict[str, Any], timeout: int = 20) -> Any:
    """Abfrage bei Open-Meteo – mit einem zweiten Versuch bei Netz-Aussetzern.
    Fehler werden mit verständlichem Grund weitergegeben (erscheint klein in der Wetterkarte)."""
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": "BunkerNautilus/1.0 (Raspberry Pi)"})
    last = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = json.loads(exc.read().decode() or "{}").get("reason", "")
            except Exception:
                pass
            if exc.code == 429:
                raise RuntimeError(_tr("Open-Meteo: zu viele Anfragen (Tageslimit) – geht später von selbst wieder"))
            raise RuntimeError(_tr("Open-Meteo antwortet mit Fehler {v0}", v0=exc.code) + (f": {detail}" if detail else ""))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            time.sleep(3)
    reason = getattr(last, "reason", last)
    raise RuntimeError(_tr("Open-Meteo nicht erreichbar ({reason})", reason=reason))


def _fallback(exc: Exception, fetch) -> List[Dict[str, Any]]:
    """Open-Meteo streikt → MET Norway (yr.no) fragen. Scheitert auch das, beide Gründe melden."""
    log.warning("Open-Meteo: %s – weiche auf MET Norway aus", exc)
    try:
        return [fetch(loc) for loc in LOCATIONS]
    except RuntimeError as second:
        raise RuntimeError(_tr("{exc} · Ersatzquelle: {second}", exc=exc, second=second))


def _fetch() -> List[Dict[str, Any]]:
    if not LOCATIONS:
        return []
    params = {
        "latitude": ",".join(str(loc["lat"]) for loc in LOCATIONS),
        "longitude": ",".join(str(loc["lon"]) for loc in LOCATIONS),
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "precipitation,weather_code,wind_speed_10m,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        # Stundenwerte für die Wetterwarnungen (services/weather_alerts.py)
        "hourly": "weather_code,temperature_2m,precipitation,snowfall,wind_gusts_10m",
        "timezone": config.TIMEZONE,
        "forecast_days": 2,
    }
    source = "open-meteo"
    try:
        data = open_meteo(params)
        # Bei mehreren Orten liefert Open-Meteo eine Liste, bei einem Ort ein einzelnes Objekt.
        results = data if isinstance(data, list) else [data]
    except RuntimeError as exc:
        results = _fallback(exc, lambda loc: met_no.forecast(loc["lat"], loc["lon"], 2))
        source = "met"

    weather = []
    for loc, item in zip(LOCATIONS, results):
        current, daily = item["current"], item["daily"]
        days = []
        for i, date in enumerate(daily["time"]):
            days.append({
                "date": date,
                "temp_max": daily["temperature_2m_max"][i],
                "temp_min": daily["temperature_2m_min"][i],
                "precipitation_probability": daily["precipitation_probability_max"][i],
                **describe(daily["weather_code"][i]),
            })
        weather.append({
            "location": loc["name"],
            "time": current["time"],
            "temperature": current["temperature_2m"],
            "feels_like": current["apparent_temperature"],
            "humidity": current["relative_humidity_2m"],
            "precipitation": current["precipitation"],
            "wind_speed": current["wind_speed_10m"],
            "is_day": bool(current.get("is_day", 1)),
            **describe(current["weather_code"]),
            "days": days,
            "hourly": item.get("hourly") or {},
            "source": source,
        })
    return weather


_cache = TTLCache(CACHE_SECONDS, _fetch)


def get_weather() -> Dict[str, Any]:
    locations = _cache.get()
    return {"locations": locations or [], "error": _cache.error}



def _fetch_week() -> List[Dict[str, Any]]:
    """7-Tage-Vorschau (nur für den Wochenrückblick – eigene, seltene Abfrage)."""
    if not LOCATIONS:
        return []
    params = {
        "latitude": ",".join(str(loc["lat"]) for loc in LOCATIONS),
        "longitude": ",".join(str(loc["lon"]) for loc in LOCATIONS),
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": config.TIMEZONE,
        "forecast_days": 8,
    }
    try:
        data = open_meteo(params)
        results = data if isinstance(data, list) else [data]
    except RuntimeError as exc:
        results = _fallback(exc, lambda loc: met_no.forecast(loc["lat"], loc["lon"], 8))
    out = []
    for loc, item in zip(LOCATIONS, results):
        daily = item["daily"]
        out.append({"location": loc["name"], "days": [{
            "date": d, "temp_max": daily["temperature_2m_max"][i], "temp_min": daily["temperature_2m_min"][i],
            "precipitation_probability": daily["precipitation_probability_max"][i], **describe(daily["weather_code"][i]),
        } for i, d in enumerate(daily["time"])]})
    return out


_week_cache = TTLCache(3 * 3600, _fetch_week, "Wetter-Woche")


def week_outlook() -> List[Dict[str, Any]]:
    return _week_cache.get() or []
