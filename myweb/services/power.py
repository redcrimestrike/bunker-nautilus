"""Temperatur & Betrieb: Taktmodi des Pi, Automatik mit Zieltemperatur, Ruhemodus von Bunker Nautilus.

Taktmodi (CPU-Governor):
  leistung    → ondemand      springt sofort auf 1,4 GHz, wenn etwas zu tun ist
  ausgewogen  → conservative  steigt nur langsam hoch, bleibt meist niedrig
  kuehl       → powersave     fest 600 MHz mit niedrigerer Spannung – am kühlsten
  auto        → wechselt selbst zwischen ausgewogen und kühl, Ziel ≈ 50 °C

Umschalten darf nur root – dafür gibt es das Hilfsprogramm power/myweb-power
(einmalig installieren mit: sudo bash power/install.sh).
"""
import logging
import subprocess
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import config
from database import get_db

log = logging.getLogger("myweb")

HELPER = "/usr/local/sbin/myweb-power"
CPUFREQ = "/sys/devices/system/cpu/cpufreq/policy0"

MODES = {
    "auto":       {"label": "Auto",       "hint": "Ziel ≈ 50 °C (Heizsaison 55 °C), schaltet selbst um"},
    "leistung":   {"label": "Leistung",   "hint": "volle 1,4 GHz bei Bedarf"},
    "ausgewogen": {"label": "Ausgewogen", "hint": "taktet nur langsam hoch"},
    "kuehl":      {"label": "Kühl",       "hint": "fest 600 MHz – am kühlsten"},
}
GOVERNORS = {"leistung": "ondemand", "ausgewogen": "conservative", "kuehl": "powersave"}

TARGET = 50.0          # °C – Ziel der Automatik (Sommerhalbjahr)
AUTO_COOL_AT = 52.0    # ab hier schaltet Auto auf "kühl"
AUTO_RELAX_AT = 47.0   # darunter wieder auf "ausgewogen" (Abstand verhindert Hin-und-her)
# Heizsaison (Oktober bis April): im warmen Zimmer liegt der Pi schon im Leerlauf knapp unter 50 °C –
# daher gilt dann ein um 5 °C höheres Ziel (55 °C). Ab Mai automatisch wieder 50 °C.
WINTER_MONTHS = {10, 11, 12, 1, 2, 3, 4}
WINTER_PLUS = 5.0


def heating_season(now: Optional[datetime] = None) -> bool:
    return (now or datetime.now()).month in WINTER_MONTHS


def target() -> float:
    return TARGET + (WINTER_PLUS if heating_season() else 0.0)


def target_note() -> str:
    return _tr(" (Heizsaison)") if heating_season() else ""

# Brutales Kühlen (Notfall)
WARN_AT = 60.0         # Warnung ans iPhone
EMERGENCY_AT = 65.0    # Notfall springt automatisch an
CLEAR_AT = 55.0        # darunter …
CLEAR_FOR = 10 * 60    # … so lange am Stück → Entwarnung, alles wird wiederhergestellt
HELPER_VERSION = 2
# Laufen diese Programme, ist gerade ein Update o. Ä. im Gang → Notfall wartet
CRITICAL_PROCESSES = {"apt", "apt-get", "aptitude", "dpkg", "unattended-upgr", "pip", "pip3",
                      "rpi-eeprom-upda", "fwupd", "packagekitd"}

IDLE_AFTER = 10 * 60   # ohne Besuch/Meldung so lange → Ruhemodus von Bunker Nautilus
TEMP_LOG_EVERY = 5 * 60
TEMP_KEEP_DAYS = 35         # für die Statistik-Seite (Monatsrückblick)

_lock = threading.Lock()
_last_activity = time.monotonic()
_last_temp_log = 0.0
_last_error: Optional[str] = None


# ---------- Aktivität (für den Ruhemodus) ----------

def touch() -> None:
    """Bei jedem Aufruf (Seite, Kurzbefehl, Akku-Meldung) – Bunker: Nautilus ist wach."""
    global _last_activity
    _last_activity = time.monotonic()


def idle_seconds() -> float:
    return time.monotonic() - _last_activity


def is_resting() -> bool:
    return idle_seconds() > IDLE_AFTER


def tick_seconds() -> int:
    """Wie oft der Hintergrund-Zeitplan aufwacht: wach 30 s, Ruhemodus 2 min, Ruhe + kühl 5 min."""
    temp = cpu_temp()
    if not is_resting() or emergency_active() or (temp is not None and temp >= WARN_AT - 2):
        return 30   # wach, im Notfall oder wenn es warm wird: genau hinschauen
    return 300 if current_mode() == "kuehl" else 120


# ---------- Messwerte ----------

def _read(path: str) -> Optional[str]:
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


TEMP_TTL = 3.0              # so lange gilt eine Messung für alle Anzeigen (Pi-Status, Temperatur, BIGs)
_temp = {"at": -TEMP_TTL, "value": None}
_temp_lock = threading.Lock()


def _raw_temp() -> Optional[float]:
    raw = _read("/sys/class/thermal/thermal_zone0/temp")
    return int(raw) / 1000 if raw and raw.lstrip("-").isdigit() else None


def cpu_temp() -> Optional[float]:
    """EINE gemeinsame Messung für alle Anzeigen.

    Der Sensor im Pi springt von Ablesung zu Ablesung um bis zu ±1 °C. Früher las jede Anzeige selbst ab –
    darum stand bei „Pi-Status“ oft ein anderer Wert als bei „Temperatur & Betrieb“. Jetzt: Mittelwert aus
    drei schnellen Ablesungen (Ausreißer fliegen raus), für alle Anzeigen ein paar Sekunden lang derselbe Wert.
    """
    with _temp_lock:
        now = time.monotonic()
        if now - _temp["at"] < TEMP_TTL:
            return _temp["value"]
        samples = []
        for i in range(3):
            v = _raw_temp()
            if v is not None:
                samples.append(v)
            if i < 2:
                time.sleep(0.015)
        _temp["value"] = round(sorted(samples)[len(samples) // 2], 1) if samples else None
        _temp["at"] = now
        return _temp["value"]


def governor() -> Optional[str]:
    return _read(f"{CPUFREQ}/scaling_governor")


def clock_mhz() -> Optional[int]:
    raw = _read(f"{CPUFREQ}/scaling_cur_freq")
    return int(raw) // 1000 if raw and raw.isdigit() else None


# ---------- Modus speichern & anwenden ----------

def current_mode() -> str:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'power_mode'").fetchone()
    mode = row["value"] if row else "leistung"
    return mode if mode in MODES else "leistung"


def _save_mode(mode: str) -> None:
    with get_db() as conn:
        conn.execute("INSERT INTO meta (key, value) VALUES ('power_mode', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (mode,))


def helper_installed() -> bool:
    import os
    return os.path.exists(HELPER)


def _helper(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sudo", "-n", HELPER, *args], capture_output=True, text=True, timeout=60)


_helper_version_cache = {"at": 0.0, "value": 0}


def helper_version() -> int:
    """Version des installierten Hilfsprogramms (10 Minuten zwischengespeichert)."""
    if time.monotonic() - _helper_version_cache["at"] < 600:
        return _helper_version_cache["value"]
    try:
        result = _helper("version")
        value = int(result.stdout.strip()) if result.returncode == 0 else 0
    except Exception:
        value = 0
    _helper_version_cache.update(at=time.monotonic(), value=value)
    return value


def _set_governor(gov: str) -> bool:
    global _last_error
    if governor() == gov:
        return True
    try:
        result = _helper("governor", gov)
    except Exception as exc:
        _last_error = _tr("Umschalten nicht möglich ({v0})", v0=type(exc).__name__)
        return False
    if result.returncode != 0:
        _last_error = (_tr("Hilfsprogramm fehlt – einmalig im Nautilus-Terminal ausführen: sudo bash {v0}/power/install.sh", v0=config.BASE_DIR)
                       if not helper_installed() or "password" in result.stderr.lower()
                       else (result.stderr.strip() or _tr("Umschalten fehlgeschlagen")))
        log.warning("Taktmodus %s: %s", gov, _last_error)
        return False
    _last_error = None
    log.warning("Taktmodus: %s", gov)
    return True


def _effective(mode: str, temp: Optional[float]) -> str:
    """Welcher Taktmodus gilt jetzt? Bei Auto abhängig von der Temperatur (mit Abstand)."""
    if mode != "auto":
        return mode
    now = governor()
    if temp is None:
        return "ausgewogen"
    plus = target() - TARGET
    if temp >= AUTO_COOL_AT + plus:
        return "kuehl"
    if temp <= AUTO_RELAX_AT + plus:
        return "ausgewogen"
    return "kuehl" if now == GOVERNORS["kuehl"] else "ausgewogen"   # dazwischen: bleiben


def apply(mode: Optional[str] = None) -> bool:
    with _lock:
        if emergency_active():
            return _set_governor("powersave")
        mode = mode or current_mode()
        return _set_governor(GOVERNORS[_effective(mode, cpu_temp())])


def set_mode(mode: str) -> Dict[str, Any]:
    if mode not in MODES:
        raise ValueError(_tr("Unbekannter Modus: {mode}", mode=mode))
    _save_mode(mode)
    apply(mode)
    return status()


# ---------- Brutales Kühlen (Notfall) ----------

def _meta_json(key: str) -> Dict[str, Any]:
    import json
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    try:
        return json.loads(row["value"]) if row else {}
    except ValueError:
        return {}


def _meta_json_set(key: str, value: Dict[str, Any]) -> None:
    import json
    with get_db() as conn:
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))


def emergency() -> Dict[str, Any]:
    return _meta_json("power_emergency")


def emergency_active() -> bool:
    return bool(emergency().get("active"))


def critical_work() -> Optional[str]:
    """Läuft gerade ein Update o. Ä.? Dann darf der Notfall nicht dazwischenfunken."""
    from services import updater
    if updater.status().get("running"):
        return _tr("Nautilus-Update")
    import os
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                name = f.read().strip()
        except OSError:
            continue
        if name in CRITICAL_PROCESSES:
            return name
    return None


def _push(title: str, message: str, priority: int, tags: List[str]) -> None:
    from services.notify import notify
    notify(title, message, priority=priority, tags=tags, kind="system")


def _fmt(temp: Optional[float]) -> str:
    return (f"{temp:.1f}".replace(".", ",") + " °C") if temp is not None else "?"


def start_emergency(reason: str = "manuell") -> Dict[str, Any]:
    """Alles Entbehrliche aus: 1 Kern, 600 MHz, Dienste angehalten, Bunker Nautilus im Tiefschlaf."""
    global _last_error
    temp = cpu_temp()
    steps, problems = [], []
    if not _set_governor("powersave"):
        problems.append(_tr("Takt"))
    else:
        steps.append("600 MHz")
    try:
        r = _helper("cores", "1")
        steps.append(_tr("1 Kern")) if r.returncode == 0 else problems.append(_tr("Kerne"))
        r = _helper("services", "stop")
        stopped = [u for u in r.stdout.split() if u] if r.returncode == 0 else []
        if r.returncode != 0:
            problems.append(_tr("Dienste"))
    except Exception:
        stopped = []
        problems.append(_tr("Hilfsprogramm"))
    if problems and helper_version() < HELPER_VERSION:
        _last_error = (_tr("Hilfsprogramm veraltet – bitte einmal im Nautilus-Terminal ausführen: sudo bash {v0}/power/install.sh", v0=config.BASE_DIR))
    state = {"active": True, "reason": reason, "since": time.time(), "temp": temp,
             "steps": steps, "stopped": stopped, "problems": problems, "cool_since": None}
    _meta_json_set("power_emergency", state)
    log.warning("Brutales Kühlen AN (%s, %s): %s", reason, _fmt(temp), ", ".join(steps) or "-")
    return state


def end_emergency(note: str = "manuell") -> None:
    state = emergency()
    if not state.get("active"):
        return
    try:
        _helper("cores", "4")
        _helper("services", "start")
    except Exception as exc:
        log.warning("Wiederherstellen unvollständig: %s", exc)
    state.update(active=False, ended=time.time(), end_note=note)
    _meta_json_set("power_emergency", state)
    apply()   # normalen Modus wiederherstellen
    log.warning("Brutales Kühlen AUS (%s)", note)


def _watch(temp: Optional[float]) -> None:
    """Warnung bei 60 °C, Notfall bei 65 °C, Entwarnung nach 10 min unter 55 °C."""
    if temp is None:
        return
    alerts = _meta_json("power_alerts")
    state = emergency()

    # 60 °C – Warnung (einmal pro Wärmephase)
    if temp >= WARN_AT and not alerts.get("warned"):
        alerts["warned"] = True
        _push(_tr("🌡️ Pi wird warm"), _tr("CPU-Temperatur {v0} – ab {v1} °C startet Brutales Kühlen.", v0=_fmt(temp), v1=format(EMERGENCY_AT, '.0f')),
              priority=3, tags=["warning"])
    elif temp < CLEAR_AT and alerts.get("warned") and not state.get("active"):
        alerts["warned"] = False

    # 65 °C – Notfall (oder warten, falls gerade ein Update läuft)
    if temp >= EMERGENCY_AT and not state.get("active"):
        busy = critical_work()
        if busy:
            if alerts.get("waiting_for") != busy:
                alerts["waiting_for"] = busy
                _push(_tr("🔥 Pi bei ") + _fmt(temp), _tr("Brutales Kühlen wartet, bis „{busy}“ fertig ist.", busy=busy),
                      priority=5, tags=["rotating_light"])
        else:
            alerts["waiting_for"] = None
            st = start_emergency("automatisch")
            _push(_tr("🧊 Brutales Kühlen aktiv"), _tr("Der Pi hatte {v0}. Jetzt nur noch das Nötigste: ", v0=_fmt(temp))
                  + ", ".join(st["steps"] + (["Dienste angehalten"] if st["stopped"] else []))
                  + _tr(". SSH, Tailscale und Bunker: Nautilus bleiben erreichbar."), priority=4, tags=["rotating_light", "ice_cube"])
    elif temp < EMERGENCY_AT:
        alerts["waiting_for"] = None

    # Entwarnung (nur beim automatisch gestarteten Notfall)
    if state.get("active") and state.get("reason") == "automatisch":
        if temp <= CLEAR_AT:
            state.setdefault("cool_since", None)
            if not state["cool_since"]:
                state["cool_since"] = time.time()
                _meta_json_set("power_emergency", state)
            elif time.time() - state["cool_since"] >= CLEAR_FOR:
                end_emergency(_tr("Entwarnung"))
                alerts["warned"] = False
                _push(_tr("✅ Entwarnung"), _tr("Der Pi ist wieder bei {v0}. Normaler Betrieb läuft wieder.", v0=_fmt(temp)),
                      priority=2, tags=["white_check_mark"])
        elif state.get("cool_since"):
            state["cool_since"] = None
            _meta_json_set("power_emergency", state)

    _meta_json_set("power_alerts", alerts)


# ---------- Temperaturverlauf ----------

def _log_temp(temp: Optional[float]) -> None:
    global _last_temp_log
    if temp is None or time.monotonic() - _last_temp_log < TEMP_LOG_EVERY:
        return
    _last_temp_log = time.monotonic()
    with get_db() as conn:
        conn.execute("INSERT INTO temps (ts, temp, governor) VALUES (strftime('%s','now'), ?, ?)",
                     (temp, governor() or ""))
        conn.execute("DELETE FROM temps WHERE ts < strftime('%s','now') - ?", (TEMP_KEEP_DAYS * 86400,))


def history(hours: int = 24) -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT ts, temp, governor FROM temps WHERE ts >= strftime('%s','now') - ? ORDER BY ts",
            (hours * 3600,),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------- Hintergrund (vom Zeitplan aufgerufen) ----------

def tick() -> None:
    temp = cpu_temp()
    _log_temp(temp)
    _watch(temp)
    if current_mode() == "auto" and not emergency_active():
        apply("auto")


def startup() -> None:
    """Nach jedem Start den gespeicherten Modus wieder anwenden (der Pi vergisst ihn beim Neustart).
    Ein Notfall von vorhin läuft weiter, wenn es noch zu warm ist – sonst wird er beendet."""
    if emergency_active():
        temp = cpu_temp()
        if temp is not None and temp < CLEAR_AT:
            end_emergency(_tr("nach Neustart kühl genug"))
        else:
            start_emergency(emergency().get("reason", "automatisch"))
        return
    if current_mode() != "leistung" or governor() not in (None, "ondemand"):
        apply()


# ---------- Anzeige ----------

def status() -> Dict[str, Any]:
    mode = current_mode()
    temp = cpu_temp()
    gov = governor()
    active = next((name for name, g in GOVERNORS.items() if g == gov), None)
    return {
        "mode": mode,
        "mode_label": _tr(MODES[mode]["label"]),
        "active": active,
        "active_label": _tr(MODES[active]["label"]) if active else (gov or _tr("unbekannt")),
        "governor": gov,
        "clock_mhz": clock_mhz(),
        "temp": temp,
        "target": target(),
        "target_note": target_note(),
        "resting": is_resting(),
        "idle_minutes": int(idle_seconds() // 60),
        "helper_installed": helper_installed(),
        "helper_outdated": helper_installed() and helper_version() < HELPER_VERSION,
        "emergency": emergency() if emergency_active() else None,
        "online_cores": _read("/sys/devices/system/cpu/online"),
        "warn_at": WARN_AT, "emergency_at": EMERGENCY_AT, "clear_at": CLEAR_AT,
        "error": _last_error,
        "modes": MODES,
    }


def status_text() -> str:
    s = status()
    temp = f"{s['temp']:.1f}".replace(".", ",") + " °C" if s["temp"] is not None else "unbekannt"
    mode = s["mode_label"]
    if s["mode"] == "auto" and s["active"]:
        mode += _tr(" (gerade {v0})", v0=s['active_label'])
    lines = [_tr("Temperatur: {temp} (Ziel {v1} °C{v2})", temp=temp, v1=format(s['target'], '.0f'), v2=_tr(', Heizsaison') if s['target_note'] else ''), _tr("Modus: {mode}", mode=mode)]
    if s["clock_mhz"]:
        lines.append(_tr("Takt: {v0} MHz", v0=s['clock_mhz']))
    if s["emergency"]:
        lines.insert(0, _tr("🧊 BRUTALES KÜHLEN AKTIV"))
    lines.append(_tr("Nautilus: ") + (_tr("Ruhemodus") if s["resting"] else "aktiv"))
    if s["error"]:
        lines.append("⚠️ " + s["error"])
    return "\n".join(lines)


# Im Notfall laden Wetter & Mail nichts Neues (siehe services/cache.py)
from services import cache as _cache  # noqa: E402
from services.i18n import t as _tr
_cache.FREEZE_CHECK = emergency_active
