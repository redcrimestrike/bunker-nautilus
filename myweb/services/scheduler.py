"""Hintergrund-Zeitplan: Morgenbericht, Aufgaben-Erinnerungen, Wetterwarnungen,
Gewohnheiten-Erinnerung am Abend und die Überwachung von Temperatur und Geräten.

Läuft als schlanker Thread im Server – kein cron und keine Zusatzpakete nötig.
"""
import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Optional

import config
from database import get_db
from services import modules, activity, diagnose, mail_watch, battery_probe, evening, extra_alerts, habits, pihole, power, rain, watch, weather_alerts, weekly, when
from services import system as system_load
from services.mailer import is_configured
from services.notify import HIGH, LOW, NORMAL, channels, notify
from services.notify import report as notify_report
from services.report import morning_report
from utils import duration, german_date, readable_time
from services import geraete
from services.i18n import t as _tr
from services import myway

log = logging.getLogger("myweb")

# War der Pi zur Berichtszeit aus, wird bis zu so viele Stunden später nachgeholt.
CATCH_UP_HOURS = 3

_stop = threading.Event()


def report_time() -> Optional[datetime]:
    """Heutige Berichtszeit oder None, wenn abgeschaltet/ungültig."""
    value = myway.get("REPORT_TIME").lower()
    if not value or value in ("aus", "off", "nein"):
        return None
    try:
        hour, minute = (int(x) for x in value.split(":"))
        return datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
    except ValueError:
        log.warning("MYWEB_REPORT_TIME=%r ist ungültig (Format HH:MM)", myway.get("REPORT_TIME"))
        return None


def send_report() -> None:
    """Bericht per Mail, dazu ein kurzer Push-Hinweis, dass er im Postfach liegt."""
    if not modules.is_on("berichte"):
        return
    notify_report(f"☀️ Morgenbericht – {german_date(datetime.now())}", morning_report(),
                  _tr("☀️ Guten Morgen – Dein Bericht ist da"), ["sunny"], _teaser())


def _teaser() -> str:
    """Das Wichtigste in ein paar Zeilen (ohne die Datumszeile) – für die Berichts-Mitteilungen."""
    try:
        from services import shorttext
        return "\n".join(shorttext.overview().splitlines()[1:7])
    except Exception:
        return ""


def _last_sent() -> str:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'report_last_sent'").fetchone()
    return row["value"] if row else ""


def _mark_sent(day: str) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES ('report_last_sent', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (day,),
        )


def _tick() -> None:
    global _last_silent_check, _last_weather_check
    # Jede Aufgabe einzeln abgesichert – ein Fehler (z. B. beim Temperatur-Auslesen) darf die anderen
    # (Erinnerungen, Berichte, Proben …) nicht jedes Mal mit abbrechen.
    _guard("Temperatur", power.tick)   # Temperatur mitschreiben, Automatik nachregeln
    _guard("Last-Messung", system_load.sample_load)
    _guard("Erinnerungen", send_reminders)
    _guard("Gewohnheiten", habit_reminder)
    _guard("Gewohnheits-Erinnerungen", habit_reminders)
    _guard("Gewohnheiten-Woche", habit_week_review)
    _guard("Tauchgang & Feste", fun_tick)
    _guard("Abendbericht", evening.run_if_due)
    _guard("Wochenrückblick", weekly.run_if_due)
    _guard("Aufräumen", daily_cleanup)
    _guard("Schätzproben", battery_probe.tick)
    _guard("Wächter", watch.tick)   # Internet, Speicher, SSH
    _guard("Werbeblocker", pihole.tick)
    _guard("Zusatz-Mitteilungen", extra_alerts.tick)
    _guard("Nutzungs-Signal", activity.tick)
    _guard("Mail-Wächter", mail_watch.tick)
    _guard("Diagnose-Brücke", diagnose.tick)
    _guard("Tailscale-Wächter", diagnose.watch_tailscale)
    if not power.emergency_active():
        _guard("Regen-Radar", rain.check)
    # Im Ruhemodus nur alle 30 Minuten nach stillen Geräten schauen
    silent_every = SILENT_CHECK_SECONDS * (6 if power.is_resting() else 1)
    if time.monotonic() - _last_silent_check >= silent_every:
        _last_silent_check = time.monotonic()
        _guard(_tr("Stille Geräte"), check_silent_devices)
    # Wetterwarnungen alle 30 Minuten – nicht während Brutalem Kühlen (dann bleibt das Wetter eingefroren)
    if time.monotonic() - _last_weather_check >= weather_alerts.CHECK_SECONDS and not power.emergency_active():
        _last_weather_check = time.monotonic()
        _guard("Wetterwarnungen", weather_alerts.check)

    if not is_configured():
        return
    due = report_time()
    now = datetime.now()
    if due is None or not (due <= now < due + timedelta(hours=CATCH_UP_HOURS)):
        return
    today = now.date().isoformat()
    if _last_sent() == today:
        return
    # Zuerst merken, damit bei einem Fehler nicht alle 30 Sekunden neu gesendet wird.
    _mark_sent(today)
    try:
        send_report()
    except Exception as exc:
        log.warning("Morgenbericht konnte nicht gesendet werden: %s", exc)


SILENT_CHECK_SECONDS = 300
_last_silent_check = 0.0
_last_weather_check = -1e9   # gleich beim ersten Durchlauf prüfen


def _guard(name: str, job) -> None:
    """Ein Fehler in einer Aufgabe soll die anderen nicht aufhalten. Aufgaben ausgeschalteter Module ruhen."""
    if not modules.job_on(name):
        return
    try:
        job()
    except Exception as exc:
        log.warning("%s: %s", name, exc)


def send_reminders() -> None:
    """Fällige Aufgaben-Erinnerungen als Push verschicken."""
    from routers.tasks import due_reminders, mark_reminded  # hier importiert: vermeidet Zirkelbezug

    for task in due_reminders():
        moment = datetime.fromisoformat(task["remind_at"])
        late = (datetime.now() - moment).total_seconds()
        text = task["text"]
        if late > 15 * 60:   # Pi war aus oder im Notfall → trotzdem nachholen, mit Hinweis
            text += _tr("\n(Erinnerung war für {v0} geplant.)", v0=when.describe(moment))
        if notify(f"🔔 {task['text']}", text, priority=HIGH, tags=["alarm_clock"],
                  click=config.DASHBOARD_URL.rstrip("/") + "/#aufgaben", kind="erinnerungen") or not channels():
            mark_reminded(task["id"])


def seconds_to_next_reminder() -> Optional[float]:
    with get_db() as conn:
        row = conn.execute("SELECT MIN(remind_at) AS t FROM tasks WHERE done = 0 AND reminded = 0 "
                           "AND remind_at IS NOT NULL").fetchone()
    if not row or not row["t"]:
        return None
    return (datetime.fromisoformat(row["t"]) - datetime.now()).total_seconds()


def habit_reminder() -> None:
    """Abends einmal erinnern, wenn heute noch Gewohnheiten offen sind."""
    value = myway.get("HABIT_REMINDER").lower()
    if not value or value in ("aus", "off", "nein"):
        return
    try:
        hour, minute = (int(x) for x in value.split(":"))
    except ValueError:
        return
    now = datetime.now()
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if not (due <= now < due + timedelta(hours=2)):
        return
    today = now.date().isoformat()
    if _meta_get("habit_reminder") == today:
        return
    _meta_set("habit_reminder", today)
    left = [h for h in habits.open_today() if not h.get("reminder_list")]   # die anderen haben eigene Erinnerungen
    if left:
        names = ", ".join(f"{h['emoji']} {h['name']}".strip() for h in left)
        streaks = [h for h in left if h["streak"] >= 2]
        text = _tr("Heute noch offen: {names}.", names=names)
        if streaks:
            best = max(streaks, key=lambda h: h["streak"])
            text += _tr(" Deine Serie bei „{v0}“ ({v1} Tage 🔥) wartet!", v0=best['name'], v1=best['streak'])
        notify("🎯 Gewohnheiten", text, priority=NORMAL, tags=["dart"],
               click=config.DASHBOARD_URL.rstrip("/") + "/#gewohnheiten", kind="gewohnheiten")


def habit_week_review() -> None:
    """Sonntag 19 Uhr (bis 22 Uhr nachholen): Wochenrückblick der Gewohnheiten als Mitteilung."""
    now = datetime.now()
    if now.weekday() != 6 or not (19 <= now.hour < 22):
        return
    today = now.date().isoformat()
    if _meta_get("habit_week_review") == today:
        return
    _meta_set("habit_week_review", today)
    msg = habits.week_review_text()
    if msg:
        notify(msg[0], msg[1], priority=NORMAL, tags=["bar_chart"],
               click=config.DASHBOARD_URL.rstrip("/") + "/#gewohnheiten", kind="gewohnheiten")


_last_dive_check = 0.0


def fun_tick() -> None:
    """Tauchgang-Boni nachtragen (alle 10 Min.), morgens das Adventstürchen und am Geburtstag die Glückwünsche."""
    global _last_dive_check
    from services import advent, birthday, dive
    now = datetime.now()
    today = now.date().isoformat()
    url = config.DASHBOARD_URL.rstrip("/")
    if time.monotonic() - _last_dive_check >= 600:
        _last_dive_check = time.monotonic()
        news = dive.award_and_news()
        if any(n.startswith("🤿") for n in news):
            notify(_tr("🤿 Tauchgang geschafft!"), " ".join(news), priority=LOW, tags=["diving_mask"], click=url + "/#gewohnheiten", kind="gewohnheiten")
    if 7 <= now.hour < 12 and birthday.is_today() and _meta_get("birthday_push") != today:
        _meta_set("birthday_push", today)
        g = birthday.greeting() or _tr("🎂 Alles Gute zum Geburtstag")
        notify(config.hello(g) + "!", _tr("Die ganze Mannschaft der Nautilus gratuliert! Im Dashboard warten Geschenke auf Dich: eine legendäre Schatzkiste, 500 m Geburtstags-Tiefe und mehr. 🎁"), priority=NORMAL, tags=["birthday"], click=url + "/#geburtstag", kind="feste")
    if now.month == 12 and now.day <= 24 and 8 <= now.hour < 12 and _meta_get("advent_push") != today:
        _meta_set("advent_push", today)
        if not advent.state().get("today_open"):
            n = now.day
            notify(_tr("🎄 Türchen {n} wartet", n=n), _tr("Heiligabend! Das letzte Türchen hat ein großes Geschenk.") if n == 24 else
                   _tr("Die Weihnachtsfahrt der Nautilus geht weiter – Türchen {n} hat eine Tiefsee-Geschichte", n=n)
                   + (_tr(" und eine Schatzkiste") if advent.DOORS[n - 1][3] is not None else "") + _tr(" für Dich."),
                   priority=LOW, tags=["christmas_tree"], click=url + "/#advent", kind="feste")


def habit_reminders() -> None:
    """Gewohnheiten 2.0: eigene Erinnerungszeiten je Gewohnheit (jede nur einmal am Tag) und morgens die
    Rettungs-Mitteilung, wenn gestern eine Serie gerissen ist und ein Freezer bereitliegt."""
    now = datetime.now()
    today = now.date().isoformat()
    due = habits.reminders_due(now)
    if due:
        st = habits.state(award=False)
        for item in due:
            h = item["habit"]
            key = f"habit_rem:{h['id']}:{today}:{item['time']}"
            if _meta_get(key):
                continue
            _meta_set(key, "1")
            title, text = habits.reminder_text(h, item["last"], st["freezers"])
            notify(title, text, priority=HIGH if item["last"] and h["streak"] >= 7 else NORMAL, tags=["dart"],
                   click=config.DASHBOARD_URL.rstrip("/") + "/#gewohnheiten", kind="gewohnheiten")
    if 8 <= now.hour < 11 and _meta_get("habit_rescue_push") != today:
        st = habits.state(award=False)
        if st["rescues"]:
            _meta_set("habit_rescue_push", today)
            r = max(st["rescues"], key=lambda r: r["streak"])
            notify(_tr("🧊 Serie retten?"), _tr("{v0} {v1}: {v2} verpasst – Deine {v3}-Tage-Serie ist gerissen. Du hast {v4} Freezer. Einer rettet sie (Dashboard oder BIG POST → 🧊). Geht nur bis übermorgen.",
                       v0=r['emoji'], v1=r['name'], v2=r['label'], v3=r['streak'], v4=st['freezers']).strip(), priority=NORMAL, tags=["ice_cube"],
                   click=config.DASHBOARD_URL.rstrip("/") + "/#gewohnheiten", kind="gewohnheiten")


def _meta_get(key: str) -> Optional[str]:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _meta_set(key: str, value: Optional[str]) -> None:
    with get_db() as conn:
        if value is None:
            conn.execute("DELETE FROM meta WHERE key = ?", (key,))
        else:
            conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def _uptime() -> float:
    """Sekunden seit dem Hochfahren des Pi (unbekannt = sehr lange)."""
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except (OSError, ValueError):
        return 1e12


def check_silent_devices() -> None:
    """Warnt einmal, wenn ein Gerät länger nichts gemeldet hat – und wenn es wieder da ist."""
    from routers.battery import latest_per_device  # hier importiert: vermeidet Zirkelbezug

    if myway.get("SILENT_HOURS") <= 0 or not channels():
        return
    now = datetime.now().astimezone()
    up = _uptime()
    for entry in latest_per_device():
        device = entry["device"]
        if {device.lower(), geraete.name(device).lower()} & set(config.SILENT_IGNORE):
            continue
        try:
            last = datetime.fromisoformat(entry["timestamp"])
        except ValueError:
            continue
        age = (now - last).total_seconds()
        key = f"silent:{device}"
        flagged = _meta_get(key) is not None
        if up < myway.get("SILENT_HOURS") * 3600 and age > up:
            continue                  # der Pi selbst war aus – das Gerät hatte noch keine Zeit, sich zu melden
        if age > 30 * 86400:          # uralte Testgeräte nicht ewig melden
            continue
        if age > myway.get("SILENT_HOURS") * 3600 and not flagged:
            _meta_set(key, "1")
            sent = notify(_tr("📵 {device} meldet sich nicht", device=geraete.name(device)),
                          _tr("Letzte Meldung: {v0} (vor {v1}), Akku damals {v2}.", v0=readable_time(entry['timestamp']), v1=duration(age, dative=True), v2=entry['battery']),
                          priority=NORMAL, tags=["warning"], kind="akku")
            if not sent:
                _meta_set(key, None)
        elif age <= myway.get("SILENT_HOURS") * 3600 and flagged:
            _meta_set(key, None)
            notify(_tr("✅ {device} ist wieder da", device=geraete.name(device)), _tr("Neue Meldung: Akku {v0}.", v0=entry['battery']),
                   priority=LOW, tags=["white_check_mark"], kind="akku")


def daily_cleanup() -> None:
    """Einmal am Tag alte Akku-Meldungen wegräumen."""
    from routers.battery import prune  # hier importiert: vermeidet Zirkelbezug

    today = datetime.now().date().isoformat()
    if _meta_get("cleanup_last") == today:
        return
    _meta_set("cleanup_last", today)
    removed = prune()
    if removed:
        log.warning("Aufgeräumt: %d alte Akku-Meldungen", removed)
    # Reste abgebrochener Uploads (älter als ein Tag) aus der Datei-Ablage entfernen
    from services import files
    try:
        for leftover in (files.folder() / ".tmp").iterdir():
            if time.time() - leftover.stat().st_mtime > 86400:
                leftover.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("Aufräumen der Ablage: %s", exc)


def _wait_seconds() -> float:
    """Normaler Takt – aber pünktlich aufwachen, wenn eine Erinnerung fällig wird."""
    wait = power.tick_seconds()
    try:
        upcoming = seconds_to_next_reminder()
    except Exception:
        upcoming = None
    if upcoming is not None:
        wait = min(wait, max(upcoming + 1, 5))
    return wait


def _loop() -> None:
    # Wach: alle 30 s. Ruhemodus (niemand da): alle 2 min, bei "Kühl" alle 5 min.
    while not _stop.wait(_wait_seconds()):
        try:
            _tick()
        except Exception as exc:  # der Thread darf nie sterben
            log.warning("Zeitplan-Fehler: %s", exc)


def start() -> None:
    if not is_configured():
        log.warning("Morgenbericht deaktiviert: E-Mail-Versand ist nicht eingerichtet.")
    _stop.clear()
    threading.Thread(target=_loop, name="myweb-scheduler", daemon=True).start()


def stop() -> None:
    _stop.set()
