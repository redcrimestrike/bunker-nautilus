"""Lesbare Texte für Morgenbericht, Siri und Kurzbefehle."""
from datetime import datetime, timezone
from typing import List

from routers.battery import latest_per_device
from routers.notes import list_notes
from routers.tasks import open_tasks_text
from services import modules
import config
from services import battery_stats, budget, habits, rain, weather_alerts
from services.email_inbox import get_inbox, get_message
from services import power
from services.system import get_status
from services.weather import get_weather
from utils import duration, german_date, num, time_ago
from services import geraete
from services.i18n import t as _tr


def battery_text() -> str:
    devices = latest_per_device()
    if not devices:
        return _tr("Noch keine Akkustände gemeldet.")
    now = datetime.now(timezone.utc)
    lines = []
    for d in devices:
        state = battery_stats.live(d)
        if state["reported"] is None:
            lines.append(f"{geraete.name(d['device'])}: {d['battery']} ({time_ago(d['timestamp'], now)})")
            continue
        if state["estimated"]:
            line = _tr("{v0}: etwa {v1} % (gemeldet {v2} % {v3})", v0=geraete.name(d['device']), v1=state['now'], v2=state['reported'], v3=time_ago(d['timestamp'], now))
        else:
            line = f"{geraete.name(d['device'])}: {state['reported']} % ({time_ago(d['timestamp'], now)})"
        if state["text"]:
            line += f" – {state['text']}"
        if state.get("activity") == "ruhend":
            line += _tr(" · liegt")
        elif state.get("activity") == "eben":
            line += _tr(" · eben benutzt")
        if state.get("idle_hours") and state.get("state") == "discharging":
            from templating import hours_text
            line += _tr(" (liegend ≈ {v0})", v0=hours_text(state['idle_hours']))
        lines.append(line)
    return "\n".join(lines)


def health_text() -> str:
    rows = battery_stats.health()
    if not rows:
        return _tr("Noch zu wenig Akku-Daten.")
    return "\n".join(battery_stats.health_text_line(h) for h in rows)


def weather_text() -> str:
    weather = get_weather()
    if not weather["locations"]:
        return _tr("Wetter ist gerade nicht verfügbar.")
    lines = []
    for w in weather["locations"]:
        line = f"{w['location']}: {w['temperature']:.0f} °C, {w['description']}"
        if w["days"]:
            today = w["days"][0]
            line += _tr(" – heute {v0} bis {v1} °C", v0=format(today['temp_min'], '.0f'), v1=format(today['temp_max'], '.0f'))
            if today["precipitation_probability"] is not None:
                line += _tr(", Regen {v0} %", v0=today['precipitation_probability'])
        lines.append(line)
    warnings = weather_alerts.detect(weather)
    lines += [f"{w['icon']} {w['title']}: {w['text']}" for w in warnings]
    if rain.places():
        try:
            lines += [f"🌂 {r['location']}: {r['text']}" for r in rain.status() if r["state"] != "unknown"]
        except Exception:
            pass
    return "\n".join(lines)


def notes_text(limit: int = 10) -> str:
    notes = list_notes(limit)
    if not notes:
        return _tr("Keine Notizen.")
    return "\n".join(f"• {n['text']}" for n in notes)


def inbox_text() -> str:
    inbox = get_inbox()
    if not inbox["configured"]:
        return _tr("Kein Postfach eingerichtet.")
    lines = []
    for acc in inbox["accounts"]:
        if acc["unread"] is None:
            lines.append(_tr("{v0}: nicht abrufbar", v0=acc['name']))
        else:
            lines.append(_tr("{v0}: {v1} ungelesen", v0=acc['name'], v1=acc['unread']))
    return "\n".join(lines)


def system_text() -> str:
    s = get_status()
    lines: List[str] = [_tr("{v0} läuft seit {v1}.", v0=s['hostname'], v1=duration(s['uptime_seconds'] or 0, dative=True))]
    if s["cpu_temp"] is not None:
        lines.append(_tr("CPU-Temperatur: {v0} °C", v0=num(s['cpu_temp'])))
    p = power.status()
    lines.append(_tr("Betriebsmodus: {v0}", v0=p['mode_label']) + (_tr(" (gerade {v0})", v0=p['active_label']) if p["mode"] == "auto" and p["active"] else ""))
    lines.append(_tr("CPU-Auslastung: {v0} %", v0=s['load_percent']))
    from services.system import load_text
    lines.append(load_text())
    if s["memory"]:
        m = s["memory"]
        lines.append(_tr("Arbeitsspeicher: {v0} % belegt ({v1} von {v2} MB)", v0=m['percent'], v1=m['used_mb'], v2=m['total_mb']))
    d = s["disk"]
    lines.append(_tr("SD-Karte: {v0} GB frei von {v1} GB", v0=num(d['free_gb']), v1=num(d['total_gb'])))
    if s["power"] is not None:
        lines.append(_tr("Stromversorgung: ") + (", ".join(s["power"]["now"]) or _tr("in Ordnung")))
    lines.append(_tr("Alles in Ordnung.") if not s["warnings"] else "⚠️ " + "\n⚠️ ".join(s["warnings"]))
    return "\n".join(lines)


def habits_morning() -> str:
    """Für den Morgen: Serien statt „heute offen“ (der Tag hat ja erst begonnen) – plus Freezer und rettbare Serien."""
    st = habits.state(award=False)
    rows = st["habits"]
    if not rows:
        return _tr("Noch keine Gewohnheiten angelegt.")
    lines = [_tr("Heute {v0} geplant · 🧊 {v1}/{v2} Freezer", v0=st['planned'], v1=st['freezers'], v2=st['freezer_max']) if st["planned"] else _tr("Heute frei 💤")]
    for r in st["rescues"]:
        lines.append(_tr("⚠️ {v0} {v1}: {v2} verpasst – {v3}-Tage-Serie mit einem Freezer rettbar (BIG POST → 🧊)", v0=r['emoji'], v1=r['name'], v2=r['label'], v3=r['streak']))
    for h in rows:
        name = f"{h['emoji']} {h['name']}".strip()
        free = "" if h["planned"] else _tr(" · heute frei 💤")
        lines.append((f"{name}: 🔥 {h['streak']} {_tr('Tag') if h['streak'] == 1 else _tr('Tage')}" if h["streak"]
                      else _tr("{name}: heute neu starten 💪", name=name)) + free
                     + (_tr(" · noch {v0} bis Meilenstein {v1}", v0=h['to_next'], v1=h['next_milestone']) if h["next_milestone"] and h["to_next"] and h["to_next"] <= 3 else ""))
    return "\n".join(lines)


def morning_report() -> str:
    today = datetime.now()
    from services import birthday, dive, places

    def safe(fn, fallback=""):
        try:
            return fn()
        except Exception:
            return fallback
    sections = [
        (_tr("🌤️ WETTER"), weather_text()),
        (_tr("🔋 GERÄTE"), battery_text()),
        (_tr("📧 E-MAIL"), inbox_text()),
        (_tr("✅ AUFGABEN"), open_tasks_text()),
        (_tr("🎯 GEWOHNHEITEN"), habits_morning()),
        (_tr("⚓ AN BORD"), safe(dive.report_morning)),
        (_tr("💶 HAUSHALTSBUCH"), budget.summary_text()),
        (_tr("📍 GESTERN UNTERWEGS"), safe(places.report_line)),
        (_tr("📝 NOTIZEN"), notes_text()),
        (_tr("🖥️ PI-STATUS"), system_text()),
    ]
    sections = modules.keep_sections(sections)
    greet = safe(birthday.greeting)
    parts = [(config.hello(greet) + _tr("! 🎁 Im Dashboard warten Geschenke.\n") if greet else config.hello(_tr("Guten Morgen")) + "! ☀️\n") + german_date(today)]
    parts += [f"{title}\n{body}" for title, body in sections if body]
    parts.append(_tr("– Bunker: Nautilus"))
    return "\n\n".join(parts)


def latest_mail_text(max_chars: int = 1500) -> str:
    """Neueste ungelesene Mail (aller Postfächer) zum Vorlesen."""
    inbox = get_inbox()
    def when(m):
        try:
            return datetime.fromisoformat(m["date"]).timestamp()
        except (TypeError, ValueError):
            return 0

    newest = None
    for acc in inbox["accounts"]:
        for m in acc["latest"][:1]:
            if newest is None or when(m) > when(newest[1]):
                newest = (acc["index"], m)
    if newest is None:
        return _tr("Keine ungelesenen Mails.")
    msg = get_message(newest[0], newest[1]["uid"])
    body = msg["body"]
    if len(body) > max_chars:
        body = body[:max_chars].rsplit(" ", 1)[0] + " …"
    sender = msg["from_name"] or msg["from_address"]
    return _tr("Von {sender}\nBetreff: {v1}\n\n{body}", sender=sender, v1=msg['subject'], body=body)
