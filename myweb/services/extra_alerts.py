"""Zusätzliche Mitteilungen: Laden vergessen, Akku vermutlich niedrig, Update verfügbar, Pi neu gestartet.

Wird vom Hintergrund-Zeitplan aufgerufen; jede Prüfung bremst sich selbst (kein Dauerfeuer, kaum Last).
"""
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import config
from database import get_db, meta_get, meta_set
from services.notify import HIGH, LOW, NORMAL, channels, notify
from utils import time_ago
from services import geraete
from services.i18n import t as _tr
from services import myway

log = logging.getLogger("myweb")

_last = {"low": 0.0, "update": 0.0}
LOW_EVERY = 10 * 60
UPDATE_EVERY = 6 * 3600
FRESH_HOURS = 12            # ältere Meldungen sind zu unsicher für eine Warnung
_boot_checked = False
_planned: Optional[bool] = None


def _devices() -> List[dict]:
    """Geräte mit frischer Meldung samt Live-Schätzung."""
    from routers.battery import latest_per_device
    from services import battery_stats
    out = []
    for entry in latest_per_device():
        state = battery_stats.live(entry)
        if state["now"] is None or state["age_hours"] > FRESH_HOURS:
            continue
        out.append({"device": entry["device"], "timestamp": entry["timestamp"], **state})
    return out


def estimated_low() -> None:
    """Akku laut Schätzung unter der Warnschwelle, obwohl die letzte Meldung noch darüber lag."""
    if time.monotonic() - _last["low"] < LOW_EVERY or not channels():
        return
    _last["low"] = time.monotonic()
    threshold = myway.get("BATTERY_ALERT_THRESHOLD")
    now = datetime.now(timezone.utc)
    for d in _devices():
        if d["charging"] or not d["estimated"] or d["now"] > threshold or d["reported"] <= threshold:
            continue
        with get_db() as conn:
            row = conn.execute("SELECT low FROM battery_alerts WHERE device = ?", (d["device"],)).fetchone()
            if row and row["low"]:
                continue
            conn.execute("INSERT INTO battery_alerts (device, low) VALUES (?, 1) "
                         "ON CONFLICT(device) DO UPDATE SET low = 1", (d["device"],))
        sent = notify(_tr("🪫 {v0}: vermutlich nur noch ≈{v1} %", v0=geraete.name(d['device']), v1=d['now']),
                      _tr("Zuletzt gemeldet: {v0} % {v1} – seither geschätzt.", v0=d['reported'], v1=time_ago(d['timestamp'], now))
                      + (f"\n{d['text'][:1].upper()}{d['text'][1:]}." if d.get("text") else ""),
                      priority=HIGH, tags=["battery"], kind="akku")
        if not sent:
            with get_db() as conn:
                conn.execute("UPDATE battery_alerts SET low = 0 WHERE device = ?", (d["device"],))


def _routine(device: str, now: datetime):
    from services import battery_stats, charging
    return charging.routine(battery_stats.profile(device).get("charge_model"), now)


def _hours_until(clock_h: float, now: datetime) -> float:
    """Abstand zur Uhrzeit `clock_h` (Werte über 24 = nach Mitternacht) – die nächstgelegene, also −12 … +12 Std."""
    diff = (clock_h % 24) - (now.hour + now.minute / 60)
    while diff <= -12:
        diff += 24
    while diff > 12:
        diff -= 24
    return diff


def _hours_ahead(clock_h: float, now: datetime) -> float:
    """Stunden bis zur nächsten Uhrzeit `clock_h` (immer in der Zukunft, z. B. das nächste Aufstehen)."""
    return ((clock_h % 24) - (now.hour + now.minute / 60)) % 24


def charge_reminder(now: datetime = None) -> None:
    """Schlaue Lade-Erinnerung: kurz nach der gewohnten Schlafenszeit (gelernt aus dem Anstecken am Abend),
    aber nur, wenn das Gerät nicht lädt und der Akku bis zum Aufstehen voraussichtlich zu knapp wird.
    MYWEB_CHARGE_REMINDER=auto (Standard) · feste Uhrzeit wie 22:15 · aus."""
    value = myway.get("CHARGE_REMINDER").lower()
    if not value or value in ("aus", "off", "nein") or not channels():
        return
    from services import battery_stats
    now = now or datetime.now()
    today = (now if now.hour >= 12 else now - timedelta(days=1)).date().isoformat()
    if meta_get("charge_reminder") == today:
        return
    devices = _devices()
    for d in devices:
        if value == "auto":
            r = _routine(d["device"], now)
            due_in = _hours_until(r["bed"] + 0.5, now)          # eine halbe Stunde nach der gewohnten Zeit
            if not (-1.5 <= due_in <= 0):
                continue
        else:
            try:
                hour, minute = (int(x) for x in value.split(":"))
            except ValueError:
                return
            due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if not (due <= now < due + timedelta(hours=1)):
                continue
            r = _routine(d["device"], now)
        if d["charging"]:
            continue
        wake_in = _hours_ahead(r["wake"], now)
        morning = battery_stats.level_after(d["device"], d["now"], time.time(), max(0.0, wake_in))
        if morning is None:
            morning = d["now"]
        if morning >= myway.get("CHARGE_REMINDER_BELOW") and d["now"] >= myway.get("CHARGE_REMINDER_BELOW"):
            continue
        meta_set("charge_reminder", today)
        wake = f"{int(r['wake'])}:{int(r['wake'] % 1 * 60):02d}"
        notify(_tr("🔌 Laden nicht vergessen"),
               _tr("{v0} hat {v1}{v2} % und hängt nicht am Kabel. Bis zum Aufstehen (≈ {wake}) wären es nur noch ≈ {v4} %.", v0=geraete.name(d['device']), v1='≈' if d['estimated'] else '', v2=d['now'], wake=wake, v4=round(morning)),
               priority=NORMAL, tags=["electric_plug"], kind="akku")
        return


def day_forecast(now: datetime = None) -> None:
    """Vorausschauende Warnung tagsüber: Reicht der Akku bei gewohnter Nutzung bis zur Schlafenszeit?"""
    if not channels():
        return
    now = now or datetime.now()
    if not (9 <= now.hour < 21):
        return
    if time.monotonic() - _last.get("day", 0.0) < 15 * 60 and _last.get("day"):
        return
    _last["day"] = time.monotonic()
    for d in _devices():
        if d["charging"] or d.get("state") != "discharging" or d.get("eta_hours") is None:
            continue
        if d["now"] <= myway.get("BATTERY_ALERT_THRESHOLD"):
            continue                                   # dafür gibt es die normale Akku-Warnung
        key = f"day_forecast:{d['device']}"
        if meta_get(key) == now.date().isoformat():
            continue
        r = _routine(d["device"], now)
        to_bed = _hours_ahead(r["bed"], now)
        if to_bed <= 1 or d["eta_hours"] >= to_bed - 0.25:
            continue
        meta_set(key, now.date().isoformat())
        empty = now + timedelta(hours=d["eta_hours"])
        bed = f"{int(r['bed'] % 24)}:{int(r['bed'] % 1 * 60):02d}"
        notify(_tr("🔋 {v0} reicht heute wohl nicht", v0=geraete.name(d['device'])),
               _tr("Bei gewohnter Nutzung ist der Akku ({v0}{v1} %) gegen {v2} leer – Schlafenszeit ist meist ≈ {bed}. Lieber zwischendurch laden.", v0='≈' if d['estimated'] else '', v1=d['now'], v2=format(empty, '%H:%M'), bed=bed),
               priority=NORMAL, tags=["battery"], kind="akku")


def battery_age() -> None:
    """Einmal am Tag: Monatswerte für die Akku-Alterung festhalten."""
    today = datetime.now().date().isoformat()
    if meta_get("battery_age_day") == today:
        return
    meta_set("battery_age_day", today)
    from services import battery_age as age
    age.snapshot()


def update_available() -> None:
    """Neue Version auf GitHub? Einmal pro Version melden."""
    if time.monotonic() - _last["update"] < UPDATE_EVERY and _last["update"]:
        return
    _last["update"] = time.monotonic()
    if not channels():
        return
    from services import updater
    if updater.auto_enabled():
        return                      # wird ohnehin gleich automatisch eingespielt – Mitteilung kommt danach
    info = updater.check(force=True)
    latest = info.get("latest")
    if not info.get("update_available") or not latest or meta_get("update_announced") == latest["sha"]:
        return
    title = _tr("⬆️ BunkerOS {v0} verfügbar", v0=latest['os']) if latest.get("os") else _tr("⬆️ Update für Bunker: Nautilus")
    pending = info.get("os_pending") or []
    from services.shorttext import history_entry
    news = "\n".join(history_entry(h) for h in pending[:4]) if pending else f"Neu: {latest['message']}"
    if notify(title, _tr("{news}\nEinspielen: BIG Command → „Nautilus aktualisieren“ oder im Dashboard unter System.", news=news), priority=LOW, tags=["arrow_up"], kind="updates"):
        meta_set("update_announced", latest["sha"])


def boot_notice() -> None:
    """Der Pi ist frisch hochgefahren (Stromausfall? Neustart?) – einmal pro Start melden."""
    global _boot_checked, _planned
    if _boot_checked:
        return
    try:
        with open("/proc/uptime") as f:
            uptime = float(f.read().split()[0])
    except (OSError, ValueError):
        _boot_checked = True
        return
    booted = time.time() - uptime
    known = float(meta_get("boot_time") or 0)
    if abs(booted - known) < 180:
        _boot_checked = True                   # derselbe Start wie zuletzt (nur Nautilus neu gestartet)
        return
    if uptime > 20 * 60:
        meta_set("boot_time", str(booted))     # läuft schon lange (z. B. erstes Update mit dieser Funktion)
        _boot_checked = True
        return
    if not channels():
        return
    if _planned is None:
        from services import auszeit
        _planned = auszeit.was_planned(booted)   # nur einmal fragen – der Vermerk ist danach verbraucht
    if _planned:
        log.warning("Pi wieder an – war angesagt oder ordentlich heruntergefahren, keine Meldung")
        meta_set("boot_time", str(booted))
        _boot_checked = True
        return
    when = datetime.fromtimestamp(booted)
    if notify(_tr("🔄 Der Pi wurde neu gestartet"), _tr("Hochgefahren um {v0} Uhr – Bunker: Nautilus läuft wieder. War das kein geplanter Neustart, gab es vielleicht einen Stromausfall.", v0=format(when, '%H:%M')), priority=NORMAL, tags=["arrows_counterclockwise"], kind="updates"):
        meta_set("boot_time", str(booted))
        _boot_checked = True
    # sonst (noch kein Netz): beim nächsten Durchlauf erneut versuchen


def _update_done() -> None:
    from services import updater
    updater.announce_done()


def _auto_update() -> None:
    from services import updater
    updater.auto_tick()


def tick() -> None:
    for name, job in (("Update-Meldung", _update_done), ("Neustart-Meldung", boot_notice), ("Akku-Schätzwarnung", estimated_low),
                      ("Lade-Erinnerung", charge_reminder), ("Update-Hinweis", update_available),
                      (_tr("Automatisches Update"), _auto_update), ("Akku-Vorausschau", day_forecast),
                      ("Akku-Alterung", battery_age)):
        try:
            job()
        except Exception as exc:
            log.warning("%s: %s", name, exc)
