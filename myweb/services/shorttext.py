"""Antworttexte für die Kurzbefehle (BIG GET / BIG Command): kompakt, gegliedert, gut vorlesbar.

Jede Antwort beginnt mit einer Überschrift; zusammengehörige Dinge stehen in EINER Antwort
(alles zum Akku, alles zum Wetter …), statt über viele Menüpunkte verteilt zu sein.
"""
from datetime import datetime, timezone
from typing import Callable, List

from utils import german_date, num, time_ago, thousands
from services import geraete
from services.i18n import t as _tr


def _safe(fn: Callable[[], str], fallback: str = "") -> str:
    """Ein Teil darf ausfallen, ohne dass die ganze Antwort scheitert."""
    fallback = fallback or _tr("gerade nicht verfügbar")
    try:
        return fn() or fallback
    except Exception as exc:        # z. B. Dienst nicht erreichbar
        return f"{fallback} ({type(exc).__name__})"


def block(title: str, *parts: str) -> str:
    """Überschrift + Inhalt; leere Teile fallen weg."""
    body = [p.strip("\n") for p in parts if p and p.strip()]
    title = _tr(title)
    return title + "\n" + "\n".join(body) if body else title


def _hours(hours: float) -> str:
    from templating import hours_text
    return hours_text(hours)


# ---------- Akku ----------

def battery() -> str:
    """Alles zum Akku in einer Antwort: Stand, Prognose, Zustand, Treffsicherheit."""
    from routers.battery import latest_per_device
    from services import battery_probe, battery_stats
    devices = latest_per_device()
    if not devices:
        return _tr("🔋 AKKU\nNoch keine Akkustände gemeldet.")
    now = datetime.now(timezone.utc)
    from routers.dashboard import _why
    from services import charging
    acc = {s["device"]: s for s in battery_probe.settings()}
    health = {h["device"]: h for h in battery_stats.health()}
    lines: List[str] = []
    for d in devices:
        st = battery_stats.live(d)
        if st["reported"] is None:
            lines.append(f"• {geraete.name(d['device'])}: {d['battery']} ({time_ago(d['timestamp'], now)})")
            continue
        head = f"• {geraete.name(d['device'])}: {'≈' if st['estimated'] else ''}{st['now']} %"
        if st["charging"]:
            head += " ⚡"
        if st["text"]:
            head += f" – {st['text']}"
        lines.append(head)
        detail = [_tr("gemeldet {v0} % {v1}", v0=st['reported'], v1=time_ago(d['timestamp'], now))
                  + (f" ({st['report_label']})" if st.get("report_label") else "")]
        if st.get("app") and st["age_hours"] < 4:
            detail.append(_tr("▶ {v0} läuft", v0=st['app']))
        elif st.get("activity") == "hand":
            detail.append(_tr("eben in der Hand"))
        elif st.get("activity") == "ruhend":
            detail.append(_tr("liegt"))
        elif st.get("activity") == "eben":
            detail.append(_tr("eben benutzt"))
        if st.get("idle_hours") and st.get("state") == "discharging":
            detail.append(_tr("liegend ≈ {v0}", v0=_hours(st['idle_hours'])))
        lines.append("   " + " · ".join(detail))
        extra = []
        h = health.get(d["device"]) or {}
        rate = h.get("rate_week") or h.get("rate_month")
        if rate:
            extra.append(f"Ø {num(rate)}" + _tr(" %/Std"))
        if h.get("range_hours"):
            extra.append(_tr("Ladung reicht ≈ {v0}", v0=_hours(h['range_hours'])))
        a = acc.get(d["device"]) or {}
        if a.get("mean_error") is not None:
            extra.append(_tr("Schätzung ±{v0} %", v0=num(a['mean_error'])))
        if extra:
            lines.append("   " + " · ".join(extra))
        cl = charging.summary_text(h.get("charge_model"))
        if cl:
            lines.append("   🔌 " + cl)
        why = _why(st, a)
        if why["lines"]:
            lines.append(_tr("   ℹ️ So rechnet der Pi:"))
            lines += [f"     – {x}" for x in why["lines"][1:]]
    return block(_tr("🔋 AKKU"), *lines)


# ---------- Wetter, Aufgaben, Mails ----------

def weather() -> str:
    from services import report
    return block(_tr("🌤️ WETTER"), _safe(report.weather_text))


def tasks() -> str:
    from routers import tasks as t
    rows = [x for x in t.list_tasks() if not x["done"]]
    if not rows:
        return _tr("✅ AUFGABEN\nNichts offen. 🎉")
    due = [x for x in rows if x["overdue"]]
    head = _tr("✅ AUFGABEN – {v0} offen", v0=len(rows)) + (_tr(", {v0} überfällig", v0=len(due)) if due else "")
    return block(head, *[t.task_line(x) for x in rows])


def mails() -> str:
    from services import report
    summary = _safe(report.inbox_text)
    if "Kein Postfach" in summary:
        return block(_tr("📬 MAILS"), summary)
    latest = _safe(lambda: report.latest_mail_text(max_chars=600), "")
    return block(_tr("📬 MAILS"), summary, (_tr("— Neueste —\n") + latest) if latest else "")


def daily_report() -> str:
    """Vormittags der Morgenbericht, ab 14 Uhr der Abendbericht."""
    from services import evening, report
    return evening.evening_report() if datetime.now().hour >= 14 else report.morning_report()


# ---------- Überblick: das Wichtigste in ein paar Zeilen ----------

def overview() -> str:
    from routers import tasks as t
    from routers.battery import latest_per_device
    from services import battery_stats, budget, habits, pihole, power, weather_alerts
    from services.email_inbox import get_inbox
    from services.weather import get_weather
    now = datetime.now()
    lines = [f"📅 {german_date(now)} · {now:%H:%M}"]

    def wx() -> str:
        data = get_weather()
        if not data["locations"]:
            return _tr("🌤️ Wetter gerade nicht verfügbar")
        w = data["locations"][0]
        line = f"🌤️ {w['location']} {w['temperature']:.0f}°, {w['description']}"
        if w["days"]:
            d = w["days"][0]
            line += f" ({d['temp_min']:.0f}–{d['temp_max']:.0f}°"
            line += _tr(", Regen {v0} %)", v0=d['precipitation_probability']) if d["precipitation_probability"] is not None else ")"
        warn = weather_alerts.detect(data)
        if warn:
            line += "\n" + "\n".join(f"{x['icon']} {x['short']} – {x['location']}" for x in warn[:2])
        return line

    def akku() -> str:
        parts = []
        for d in latest_per_device():
            st = battery_stats.live(d)
            if st["now"] is None:
                continue
            parts.append(f"{geraete.name(d['device'])} {'≈' if st['estimated'] else ''}{st['now']} %{' ⚡' if st['charging'] else ''}")
        return "🔋 " + " · ".join(parts) if parts else _tr("🔋 noch keine Meldungen")

    def aufgaben() -> str:
        rows = [x for x in t.list_tasks() if not x["done"]]
        if not rows:
            return _tr("✅ keine offenen Aufgaben")
        line = _tr("✅ {v0} {v1} offen", v0=len(rows), v1=_tr('Aufgabe') if len(rows) == 1 else _tr('Aufgaben'))
        nxt = next((x for x in rows if x["remind_at"] and not x["reminded"]), None)
        return line + (f" – 🔔 {nxt['remind_label']}: {nxt['text']}" if nxt else "")

    def gewohnheiten() -> str:
        st = habits.state(award=False)
        if not st["habits"]:
            return ""
        if not st["planned"]:
            return _tr("🎯 Gewohnheiten: heute frei 💤")
        risk = [h for h in st["habits"] if h["at_risk"]]
        return (f"🎯 Gewohnheiten {st['done']}/{st['planned']}" + (" 🎉" if st["done"] == st["planned"] else "")
                + (_tr(" · ⚠️ {v0} Serie{v1} in Gefahr", v0=len(risk), v1='n' if len(risk) > 1 else '') if risk else "")
                + (_tr(" · 🧊 {v0} rettbar", v0=len(st['rescues'])) if st["rescues"] else ""))

    def post() -> str:
        inbox = get_inbox()
        if not inbox["configured"]:
            return ""
        unread = sum(a["unread"] or 0 for a in inbox["accounts"])
        return _tr("📬 {unread} ungelesen", unread=unread) if unread else _tr("📬 keine neuen Mails")

    def geld() -> str:
        s = budget.summary()
        if not s["entries"]:
            return ""
        line = _tr("💶 {v0}: {v1} ausgegeben", v0=s['label'].split()[0], v1=budget.euro(s['spent']))
        if s["limit"]:
            line += _tr(", noch {v0}", v0=budget.euro(s['left'])) if s["left"] >= 0 else _tr(", {v0} über Budget", v0=budget.euro(-s['left']))
        return line

    def blocker() -> str:
        s = pihole.status()
        if not s.get("configured"):
            return ""
        if s["state"] == "fehler":
            return _tr("🛡️ Werbeblocker nicht erreichbar ⚠️")
        return f"🛡️ {s['blocked']:,} geblockt ({num(s['percent'])} %)".replace(",", ".", 1) + \
            ("" if s["state"] == "aktiv" else f" – {s['state']}")

    def pi() -> str:
        from services.system import get_status
        s = get_status()
        temp = f"{num(s['cpu_temp'])} °C" if s["cpu_temp"] is not None else "?"
        mode = power.status()["mode_label"]
        return f"🖥️ Pi {temp} · {mode} · " + (_tr("alles in Ordnung") if not s["warnings"] else "⚠️ " + "; ".join(s["warnings"]))

    def anbord() -> str:
        from services import dive
        return dive.overview_line()

    def rekorde() -> str:
        from services import highscores, modules
        return highscores.overview_line() if modules.is_on("highscores") else ""

    def standort() -> str:
        from services import places
        return places.last_line() or ""

    for part in (wx, akku, aufgaben, gewohnheiten, anbord, standort, post, geld, rekorde, blocker, pi):
        text = _safe(part, "")
        if text:
            lines.append(text)
    return "\n".join(lines)


# ---------- Pi (BIG Command) ----------

def pi_status() -> str:
    """Status, Temperatur/Last und Wächter in einer Antwort."""
    from services import power, report, watch
    return "\n\n".join([
        block(_tr("🖥️ PI-STATUS"), _safe(report.system_text)),
        block(_tr("🌡️ TEMPERATUR"), _safe(power.status_text)),
        block(_tr("🛡️ WÄCHTER"), _safe(watch.summary_text)),
    ])


# ---------- Tauchen & Advent ----------

def anbord() -> str:
    """BIG GET „⚓ An Bord“ (ersetzt „🤿 Taucher-Status“): Tiefe, Rang, Tauchgang, Ausrüstung, Expedition, Advent."""
    from services import dive
    return dive.status_text()


def story_progress() -> str:
    """BIG GET „📖 Story-Fortschritt“: Kapitel, Enden, Abzeichen und Kodex beider Teile."""
    from services import story

    def part(s) -> str:
        if not s["offen"]:
            return _tr("🔒 Öffnet sich mit Deinem ersten Ende in Teil 1.")
        if s["begonnen"]:
            stand = "▶️ " + (_tr("Prolog") if s["kapitel"] == 0 else _tr("Kapitel {n}", n=s["kapitel"]))
            if s["kapitel_titel"] and s["kapitel_titel"] != "Prolog":
                stand += f" · {s['kapitel_titel']}"
        else:
            stand = _tr("Noch nicht begonnen") if not s["enden_frei"] else _tr("Bereit für ein neues Spiel")
        lines = [stand]
        if s["begonnen"] or s["enden_frei"]:
            lines.append("🌑 " + (_tr("Alle Enden gefunden") if s["komplett"] else
                                  _tr("Enden: {a} von {b}", a=s["enden_frei"], b=len(s["enden"])) + (_tr(" (und versteckte)") if s["geheim"] else "")))
            namen = [e["name"] for e in s["enden"] if e["frei"]]
            if namen:
                lines.append("   " + ", ".join(namen))
            lines.append(_tr("🏅 {a} von {b} Abzeichen · 📜 {c} von {d} Kodex-Einträgen", a=len(s["abzeichen"]), b=s["abzeichen_gesamt"],
                             c=s["kodex"], d=s["kodex_gesamt"]))
        if s["begonnen"] and s["zuletzt"]:
            lines.append(_tr("🕐 Zuletzt gespielt {wann}", wann=time_ago(s["zuletzt"], datetime.now().astimezone())))
        return "\n".join(lines)

    out = [block(_tr("📖 STORY-FORTSCHRITT"))]
    for teil in story.PARTS:
        if story.has_part(teil):
            s = story.summary(teil)
            out.append(block(s["title"], part(s)))
    return "\n\n".join(out)


def adventkalender() -> str:
    """BIG GET „🎄 Adventkalender“: heutiges Türchen öffnen und vorlesen."""
    from services import advent
    return advent.today_text()


# ---------- Fallprotokoll ----------

def fehlerbericht() -> str:
    """Bereinigter Fehlerbericht: Zustand, Dienste, Wächter und die Warnungen/Fehler der letzten 24 Std."""
    from services import diagnose
    return _tr("🩺 Fehlerbericht\n\n") + diagnose.report(24, compact=True)


# ---------- Statistik (Rückblick 30 Tage) ----------

def statistik() -> str:
    """Die Statistik-Seite in Worten: das Wichtigste der letzten 30 Tage."""
    from services import budget, stats

    def geld() -> str:
        m = stats.money()
        cur, prev = m["months"][-1], m["months"][-2]
        line = _tr("💶 30 Tage: {v0} ausgegeben (Ø {v1}/Tag)", v0=budget.euro(round(m['total'] * 100)), v1=budget.euro(round(m['total'] * 100 / 30)))
        line += f"\n   {cur['full']}: {budget.euro(round(cur['value'] * 100))}"
        if prev["value"]:
            line += _tr(" (Vormonat gesamt {v0})", v0=budget.euro(round(prev['value'] * 100)))
        if m["categories"]:
            line += _tr("\n   Meiste Ausgaben: ") + ", ".join(f"{c['icon']} {_tr(c['name'])} {budget.euro(c['cents'])}" for c in m["categories"][:3])
        return line

    def gewohnheiten() -> str:
        h = stats.habits()
        if not h["habits"]:
            return ""
        return _tr("🎯 Gewohnheiten (14 Tage): ") + " · ".join(
            f"{x['emoji']} {x['name']} {x['percent']} %" + (f" 🔥{x['streak']}" if x["streak"] > 1 else "") for x in h["habits"])

    def akku() -> str:
        rows = stats.battery()
        return "\n".join(_tr("🔋 {v0}: Ø tiefster Stand {v1} %, tiefster {v2} %, {v3}× geladen", v0=geraete.name(d['device']), v1=d['avg_low'], v2=d['min'], v3=d['charges'])
                         for d in rows if d["avg_low"] is not None)

    def pi() -> str:
        t, n = stats.temperature(), stats.internet()
        parts = []
        if t["mean"] is not None:
            parts.append(_tr("🌡️ Pi Ø {v0} °C, höchstens {v1} °C", v0=num(t['mean']), v1=num(t['max'])))
        if n["uptime"] is not None:
            parts.append(_tr("📶 Internet {v0} % erreichbar (14 Tage)", v0=num(n['uptime'], 2)))
        return "\n".join(parts)

    def blocker() -> str:
        a = stats.adblock()
        return _tr("🛡️ {n} Anfragen geblockt", n=thousands(a['total'])) if a["has"] else ""

    parts = [_safe(fn, "") for fn in (geld, gewohnheiten, akku, pi, blocker)]
    return block(_tr("📈 STATISTIK – letzte 30 Tage"), *parts)


# ---------- Versionsverlauf (BunkerOS) ----------

def history_entry(h, details: bool = True) -> str:
    size = {"groß": "🟡 groß", "mittel": "🔵 mittel", "klein": "⚪ klein"}.get(h.get("size"), h.get("size", ""))
    date = h.get("date", "")
    head = f"{h['version']} · {size} · {date[8:10]}.{date[5:7]}.{date[:4]}\n  {h.get('text', '')}"
    if details and h.get("details"):
        head += "\n" + "\n".join(f"   – {d}" for d in h["details"])
    return head


def versions(limit: int = 8) -> str:
    from services import updater
    os_ = updater.bunkeros()
    hist = os_["history"][:limit]
    if not hist:
        return _tr("🧾 {v0} {v1}\nNoch kein Verlauf.", v0=os_['name'], v1=os_['version'])
    return block(_tr("🧾 VERSIONSVERLAUF – installiert: {v0} {v1}", v0=os_['name'], v1=os_['version']),
                 *[history_entry(h, details=i < 3) for i, h in enumerate(hist)])
