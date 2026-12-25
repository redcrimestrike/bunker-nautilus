"""Abendbericht: täglicher Tagesabschluss per Mail (plus Push-Hinweis) – was war heute, was kommt morgen?"""
import logging
import time
from datetime import date, datetime, timedelta
from typing import Optional

from services import modules
import config
from database import get_db, meta_get, meta_set
from services import battery_stats, budget, habits, watch
from services.mailer import is_configured
from services.weather import get_weather
from utils import german_date, num
from services import geraete
from services.i18n import t as _tr
from services import myway

log = logging.getLogger("myweb")

CATCH_UP_HOURS = 3


def _since_midnight() -> float:
    return datetime.combine(date.today(), datetime.min.time()).timestamp()


def _tasks() -> str:
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    with get_db() as conn:
        done = [r["text"] for r in conn.execute(
            "SELECT text FROM tasks WHERE done = 1 AND substr(done_at, 1, 10) = ? ORDER BY done_at", (today,))]
        open_n = conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE done = 0").fetchone()["n"]
        remind = conn.execute(
            "SELECT text, remind_at FROM tasks WHERE done = 0 AND remind_at IS NOT NULL "
            "AND substr(remind_at, 1, 10) <= ? ORDER BY remind_at", (tomorrow,)).fetchall()
    lines = [_tr("Heute erledigt: {v0} · noch offen: {open_n}", v0=len(done), open_n=open_n)]
    lines += [f"  ✓ {t}" for t in done[:10]]
    if len(done) > 10:
        lines.append(_tr("  … und {v0} weitere", v0=len(done) - 10))
    upcoming = [r for r in remind if r["remind_at"] >= datetime.now().isoformat(timespec="minutes")]
    if upcoming:
        lines.append(_tr("Erinnerungen bis morgen:"))
        lines += [f"  🔔 {r['remind_at'][11:16]}{' (morgen)' if r['remind_at'][:10] == tomorrow else ''} – {r['text']}"
                  for r in upcoming[:8]]
    return "\n".join(lines)


def _habits() -> str:
    st = habits.state(award=False)
    rows = st["habits"]
    if not rows:
        return _tr("Keine Gewohnheiten angelegt.")
    planned = [h for h in rows if h["planned"]]
    done = [h for h in planned if h["today"]]
    lines = [_tr("{v0} von {v1} geschafft", v0=len(done), v1=len(planned)) + (_tr(" – alles erledigt! 🎉") if planned and len(done) == len(planned) else "")
             + f" · 🌊 {st['depth_label']} ({st['rank']}) · 🧊 {st['freezers']}/{st['freezer_max']}"]
    for h in rows:
        mark = "💤" if not h["planned"] else ("✅" if h["today"] else ("⚠️" if h["at_risk"] else "⬜"))
        streak = f" · 🔥 {h['streak']}" if h["streak"] else ""
        lines.append(f"  {mark} {h['emoji'] + ' ' if h['emoji'] else ''}{h['name']}{streak}")
    return "\n".join(lines)


def _money() -> str:
    today = date.today().isoformat()
    with get_db() as conn:
        rows = conn.execute("SELECT cents, kind, category, note FROM expenses WHERE day = ? ORDER BY id",
                            (today,)).fetchall()
    month = budget.summary()
    spent = sum(r["cents"] for r in rows if r["kind"] == "aus")
    lines = [_tr("Heute ausgegeben: {v0}", v0=budget.euro(spent)) if rows else _tr("Heute nichts eingetragen.")]
    for r in rows[:10]:
        sign = "+" if r["kind"] == "ein" else "−"
        lines.append(f"  {budget.ICONS.get(r['category'], '🏷️')} {sign}{budget.euro(r['cents'])} {r['note'] or r['category']}")
    line = _tr("{v0} bisher: {v1}", v0=month['label'], v1=budget.euro(month['spent']))
    if month["limit"]:
        line += _tr(" · noch {v0} übrig", v0=budget.euro(max(month['left'], 0))) if month["left"] >= 0 else \
            _tr(" · Budget um {v0} überschritten", v0=budget.euro(-month['left']))
    lines.append(line)
    return "\n".join(lines)


def _batteries() -> str:
    from routers.battery import latest_per_device  # hier importiert: vermeidet Zirkelbezug

    lines = []
    for entry in latest_per_device():
        state = battery_stats.live(entry)
        if state["reported"] is None or state["age_hours"] > 48:
            continue
        value = f"≈ {state['now']} %" if state["estimated"] else f"{state['now']} %"
        line = f"{geraete.name(entry['device'])}: {value}"
        if state["text"]:
            line += f" – {state['text']}"
        if state["now"] is not None and state["now"] <= 30 and not state["charging"]:
            line += _tr(" → heute Nacht anstecken! 🔌")
        lines.append(line)
    return "\n".join(lines) or _tr("Heute keine Akku-Meldungen.")


def _tomorrow() -> str:
    weather = get_weather()
    lines = []
    for w in weather.get("locations") or []:
        if len(w["days"]) > 1:
            d = w["days"][1]
            line = _tr("{v0}: {v1}, {v2} bis {v3} °C", v0=w['location'], v1=d['description'], v2=format(d['temp_min'], '.0f'), v3=format(d['temp_max'], '.0f'))
            if d["precipitation_probability"] is not None:
                line += _tr(", Regen {v0} %", v0=d['precipitation_probability'])
            lines.append(line)
    try:
        from services import weather_alerts
        lines += [f"{w['icon']} {w['title']}: {w['text']}" for w in weather_alerts.detect(weather)]
    except Exception:
        pass
    return "\n".join(lines) or _tr("Wetter gerade nicht verfügbar.")


def _pi() -> str:
    hours = max(1, (time.time() - _since_midnight()) / 3600)
    with get_db() as conn:
        t = conn.execute("SELECT AVG(temp) AS avg, MAX(temp) AS max FROM temps WHERE ts >= ?",
                         (int(_since_midnight()),)).fetchone()
        files = conn.execute("SELECT COUNT(*) AS n FROM files WHERE substr(created_at, 1, 10) = ?",
                             (date.today().isoformat(),)).fetchone()["n"]
    lines = []
    if t["avg"] is not None:
        lines.append(_tr("Temperatur: Ø {v0} °C, höchstens {v1} °C", v0=num(t['avg'], 0), v1=num(t['max'], 0)))
    net = watch.net_summary(hours)
    if net["checks"]:
        n = len(net["outages"])
        lines.append(_tr("Internet: {v0} % erreichbar", v0=num(net['available']))
                     + (f", {n} {'Ausfall' if n == 1 else 'Ausfälle'}" if n else _tr(", keine Ausfälle")))
    st = watch.storage_level()
    lines.append(_tr("SD-Karte: {v0} GB frei", v0=num(st['free_gb'])))
    sec = watch.security_summary(hours)["counts"]
    parts = [f"{sec[k]} {label}" for k, label in (("login_fail", _tr("falsche Passwörter")), ("ssh_fail", _tr("SSH-Fehlversuche")),
                                                  ("ssh_ok", _tr("SSH-Anmeldungen")), ("new_device", _tr("neue Geräte"))) if sec.get(k)]
    lines.append(_tr("Sicherheit: ") + (", ".join(parts) if parts else _tr("alles ruhig")))
    if files:
        lines.append(_tr("Datei-Ablage: {files} neue Datei{v1}", files=files, v1='en' if files != 1 else ''))
    return "\n".join(lines)


def _safe_call(module: str, fn: str, *args) -> str:
    """Abschnitt aus einem anderen Bereich – ein Fehler dort darf den Abendbericht nicht verhindern."""
    try:
        import importlib
        return getattr(importlib.import_module(f"services.{module}"), fn)(*args) or ""
    except Exception:
        return ""


def evening_report() -> str:
    sections = [
        (_tr("✅ AUFGABEN"), _tasks()),
        (_tr("🎯 GEWOHNHEITEN"), _habits()),
        (_tr("⚓ AN BORD"), _safe_call("dive", "report_evening")),
        (_tr("💶 HAUSHALTSBUCH"), _money()),
        (_tr("🏆 HIGHSCORES"), _safe_call("highscores", "report", date.today(), date.today())),
        (_tr("📍 HEUTE UNTERWEGS"), _safe_call("places", "report_line", date.today())),
        (_tr("🔋 AKKUS"), _batteries()),
        (_tr("🌤️ MORGEN"), _tomorrow()),
        (_tr("🖥️ PI & WÄCHTER"), _pi()),
    ]
    sections = modules.keep_sections(sections)
    parts = [_tr("Guten Abend! 🌙\nTagesabschluss für {v0}", v0=german_date(datetime.now()))]
    parts += [f"{title}\n{body}" for title, body in sections if body]
    parts.append(_tr("Schönen Abend! – Bunker: Nautilus"))
    return "\n\n".join(parts)


def send() -> None:
    from services import scheduler
    from services.notify import report
    report(_tr("🌙 Abendbericht – {v0}", v0=german_date(datetime.now())), evening_report(),
           _tr("🌙 Dein Abendbericht ist da"), ["crescent_moon"], scheduler._teaser())


def due(now: Optional[datetime] = None) -> bool:
    """Täglich zur eingestellten Zeit (bis 3 Stunden später nachholen), einmal pro Tag."""
    value = myway.get("EVENING_TIME").lower()
    if not value or value in ("aus", "off", "nein") or not is_configured():
        return False
    now = now or datetime.now()
    try:
        hour, minute = (int(x) for x in value.split(":"))
    except ValueError:
        return False
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return at <= now < at + timedelta(hours=CATCH_UP_HOURS) and meta_get("evening_last_sent") != now.date().isoformat()


def run_if_due() -> None:
    if not due():
        return
    meta_set("evening_last_sent", date.today().isoformat())   # zuerst merken – kein Dauerfeuer bei Fehlern
    send()
