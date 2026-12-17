"""Wochenrückblick: sonntags per Mail (plus Push-Hinweis) – was war los von Montag bis heute?"""
import logging
import time
from datetime import date, datetime, timedelta
from typing import Dict, Optional

from services import modules
import config
from database import get_db, meta_get, meta_set
from services import battery_stats, budget, habits, watch
from services.mailer import is_configured
from utils import german_date, num

log = logging.getLogger("myweb")

CATCH_UP_HOURS = 3


def _week(today: Optional[date] = None):
    today = today or date.today()
    start = today - timedelta(days=today.weekday())        # Montag
    return start, today


def _money(start: date, end: date) -> str:
    with get_db() as conn:
        rows = conn.execute("SELECT cents, kind, category FROM expenses WHERE day >= ? AND day <= ?",
                            (start.isoformat(), end.isoformat())).fetchall()
        prev = conn.execute("SELECT COALESCE(SUM(cents), 0) AS c FROM expenses WHERE kind = 'aus' AND day >= ? AND day < ?",
                            ((start - timedelta(days=7)).isoformat(), start.isoformat())).fetchone()["c"]
    spent = sum(r["cents"] for r in rows if r["kind"] == "aus")
    income = sum(r["cents"] for r in rows if r["kind"] == "ein")
    if not rows:
        return "Diese Woche nichts eingetragen."
    by_cat: Dict[str, int] = {}
    for r in rows:
        if r["kind"] == "aus":
            by_cat[r["category"]] = by_cat.get(r["category"], 0) + r["cents"]
    lines = [f"Ausgegeben: {budget.euro(spent)}" + (f" · eingenommen: {budget.euro(income)}" if income else "")]
    if prev:
        lines.append(f"Vorwoche: {budget.euro(prev)} ({budget.euro(spent - prev, sign=True)})")
    for name, cents in sorted(by_cat.items(), key=lambda x: -x[1])[:5]:
        lines.append(f"  {budget.ICONS.get(name, '🏷️')} {name}: {budget.euro(cents)}")
    month = budget.summary()
    if month["limit"]:
        lines.append(f"Monatsbudget: {month['limit_percent']} % verbraucht, noch {budget.euro(max(month['left'], 0))} übrig.")
    return "\n".join(lines)


def _habits(start: date, end: date) -> str:
    st = habits.state(award=False)
    rows = st["habits"]
    if not rows:
        return "Keine Gewohnheiten angelegt."
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    with get_db() as conn:
        log = {(r["habit_id"], r["day"]): r["kind"] or "done" for r in conn.execute(
            "SELECT habit_id, day, kind FROM habit_log WHERE day >= ? AND day <= ?", (start.isoformat(), end.isoformat()))}
    lines = [f"🌊 {st['depth_label']} Tiefe · ⚓ {st['rank']} · 🧊 {st['freezers']}/{st['freezer_max']} Freezer"
             + (f" · 🌟 {st['perfect_weeks']} perfekte Wochen" if st["perfect_weeks"] else "")]
    for h in rows:
        marks, done, planned = [], 0, 0
        for d in days:
            kind = log.get((h["id"], d.isoformat()))
            is_planned = str(d.isoweekday()) in (h.get("days") or "1234567")
            planned += 1 if is_planned else 0
            if kind == "done":
                done += 1
                marks.append("●")
            elif kind == "freeze":
                marks.append("❄")
            else:
                marks.append("○" if is_planned else "·")
        streak = f" · 🔥 {h['streak']}" if h["streak"] else ""
        lines.append(f"{h['emoji'] + ' ' if h['emoji'] else ''}{h['name']}: {''.join(marks)} {done}/{planned}{streak}")
    lines.append("● erledigt · ❄ mit Freezer gerettet · ○ verpasst · · frei")
    wk = habits.week_review(end)
    if wk and wk["quote"] is not None:
        lines.append(f"📊 {wk['quote']} % erledigt · +{wk['gained']} m Tiefe"
                     + (f" · 🎁 {wk['chests']} Kisten gefunden" if wk["chests"] else ""))
        c = wk["challenge"]
        if c:
            lines.append(f"🧭 Expedition {c['title']}: " + ("geschafft ✅" if c["done"] else f"{c['cur']}/{c['target']}"))
    return "\n".join(lines)


def _tasks(start: date) -> str:
    with get_db() as conn:
        done = conn.execute("SELECT text FROM tasks WHERE done = 1 AND substr(done_at, 1, 10) >= ? ORDER BY done_at",
                            (start.isoformat(),)).fetchall()
        open_ = conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE done = 0").fetchone()["n"]
        new = conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE substr(created_at, 1, 10) >= ?",
                           (start.isoformat(),)).fetchone()["n"]
    lines = [f"Erledigt: {len(done)} · neu: {new} · noch offen: {open_}"]
    lines += [f"  ✓ {r['text']}" for r in done[:8]]
    if len(done) > 8:
        lines.append(f"  … und {len(done) - 8} weitere")
    return "\n".join(lines)


def _pi(start: date) -> str:
    since = int(datetime.combine(start, datetime.min.time()).timestamp())
    with get_db() as conn:
        t = conn.execute("SELECT AVG(temp) AS avg, MAX(temp) AS max FROM temps WHERE ts >= ?", (since,)).fetchone()
        files = conn.execute("SELECT COUNT(*) AS n FROM files WHERE substr(created_at, 1, 10) >= ?",
                             (start.isoformat(),)).fetchone()["n"]
    lines = []
    if t["avg"] is not None:
        lines.append(f"Temperatur: Ø {t['avg']:.0f} °C, höchstens {t['max']:.0f} °C".replace(".", ","))
    days = max(1, (date.today() - start).days + 1)
    net = watch.net_summary(24 * days)
    if net["checks"]:
        longest = max((o["seconds"] for o in net["outages"]), default=0)
        count = len(net["outages"])
        lines.append(f"Internet: {num(net['available'])} % erreichbar, Ø {net['avg_ms']} ms, "
                     + (f"{count} {'Ausfall' if count == 1 else 'Ausfälle'} (längster {round(longest / 60)} min)" if count
                        else "keine Ausfälle"))
    st = watch.storage_level()
    lines.append(f"SD-Karte: {num(st['free_gb'])} GB frei ({st['free_percent']} %)")
    sec = watch.security_summary(24 * days)["counts"]
    parts = [f"{sec[k]} {label}" for k, label in (("login_fail", "falsche Passwörter"), ("ssh_fail", "SSH-Fehlversuche"),
                                                  ("ssh_ok", "SSH-Anmeldungen"), ("new_device", "neue Geräte")) if sec.get(k)]
    lines.append("Sicherheit: " + (", ".join(parts) if parts else "alles ruhig"))
    if files:
        lines.append(f"Datei-Ablage: {files} neue Datei{'en' if files != 1 else ''}")
    return "\n".join(lines)


WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _batteries(start: date) -> str:
    """Ausführlicher Akkubericht pro Gerät."""
    from routers.battery import latest_per_device  # hier importiert: vermeidet Zirkelbezug

    t0 = datetime.combine(start, datetime.min.time()).timestamp()
    now = time.time()
    profiles = {h["device"]: h for h in battery_stats.health()}
    blocks = []
    for entry in latest_per_device():
        device = entry["device"]
        w = battery_stats.week_analysis(device, t0, now, config.BATTERY_ALERT_THRESHOLD)
        if w["reports"] < 2:
            continue
        prof = profiles.get(device, {})
        live = battery_stats.live(entry)
        lines = [f"{device}"]
        state = f"≈ {live['now']} %" if live["estimated"] else f"{live['now']} %"
        lines.append(f"  Jetzt: {state}" + (f" – {live['text']}" if live["text"] else ""))
        if w.get("drain"):
            line = f"  Verbrauch: Ø {num(w['drain'])} %/Std im Akkubetrieb"
            if prof.get("rate_last_week"):
                change = round((w["drain"] - prof["rate_last_week"]) / prof["rate_last_week"] * 100)
                if abs(change) >= 5:
                    line += f" ({'+' if change > 0 else ''}{change} % ggü. Vorwoche)"
                else:
                    line += " (wie in der Vorwoche)"
            lines.append(line)
            lines.append(f"  Eine Ladung reicht ≈ {battery_stats._duration_text(100 / w['drain']).replace('Tagen', 'Tage')}")
        lines.append(f"  Verbraucht: {w['used']} % · geladen: {w['charged']} % (≈ {num(w['charged'] / 100)} volle Ladungen)")
        if w.get("sessions"):
            line = f"  Ladevorgänge: {w['sessions']}, davon {w['overnight']} über Nacht · Ø +{w.get('avg_session', 0)} % pro Ladung"
            lines.append(line)
        from services import charging
        curve = charging.summary_text(prof.get("charge_model"))
        if curve:
            lines.append("  " + curve)
        elif prof.get("charge_fast"):
            lines.append(f"  Ladetempo: 20→80 % in ≈ {battery_stats._duration_text(60 / prof['charge_fast'])}"
                         + (f", 80→100 % in ≈ {battery_stats._duration_text(20 / prof['charge_slow'])}" if prof.get("charge_slow") else ""))
        low_at = w["lowest_at"]
        lines.append(f"  Tiefster Stand: {w['lowest']} % ({WD[low_at.weekday()]} {low_at:%H:%M})"
                     + (f" · {w['below']}× unter {config.BATTERY_ALERT_THRESHOLD} %" if w["below"] else ""))
        if w.get("top_day"):
            d = date.fromisoformat(w["top_day"][0])
            lines.append(f"  Stärkster Tag: {WD[d.weekday()]} {d:%d.%m.} mit {w['top_day'][1]} % Verbrauch")
        # Tipps
        tips = []
        if w["full_hours"] >= 20:
            tips.append(f"{w['full_hours']} Std bei 100 % am Kabel – „Optimiertes Laden“ bzw. „80 %-Limit“ schont den Akku")
        if w["below"] >= 3:
            tips.append("oft fast leer – tagsüber zwischendurch laden, tiefe Entladung stresst den Akku")
        if w.get("drain") and prof.get("rate_last_week") and w["drain"] > prof["rate_last_week"] * 1.3:
            tips.append("deutlich mehr Verbrauch als letzte Woche – evtl. eine App, die im Hintergrund läuft?")
        lines += [f"  💡 {t}" for t in tips]
        try:
            from services import battery_probe
            acc = battery_probe.accuracy(device)
            if acc["probes"]:
                fac = battery_probe.factor(device)
                lines.append(f"  🎯 Schätzproben: Ø {num(acc['mean_error'])} % daneben ({acc['answered']} beantwortet"
                             + (f", {acc['missed']} verpasst" if acc["missed"] else "") + ")"
                             + (f" · Verbrauch ×{num(fac, 2)}" if abs(fac - 1) >= 0.05 else ""))
        except Exception:
            pass
        lines.append(f"  ({w['reports']} Meldungen diese Woche)")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) or "Diese Woche keine Akku-Meldungen."


def _outlook(today: date) -> str:
    """Was bringt die nächste Woche?"""
    lines = []
    nxt = today + timedelta(days=1)
    until = today + timedelta(days=8)
    with get_db() as conn:
        reminders = conn.execute(
            "SELECT text, remind_at FROM tasks WHERE done = 0 AND remind_at IS NOT NULL AND remind_at >= ? AND remind_at < ? "
            "ORDER BY remind_at", (nxt.isoformat(), until.isoformat())).fetchall()
        open_tasks = conn.execute("SELECT text, created_at FROM tasks WHERE done = 0 ORDER BY created_at").fetchall()
    lines.append("🔔 Erinnerungen:" if reminders else "🔔 Keine Erinnerungen geplant.")
    for r in reminders[:10]:
        d = datetime.fromisoformat(r["remind_at"])
        lines.append(f"  {WD[d.weekday()]} {d:%d.%m. %H:%M} – {r['text']}")
    if open_tasks:
        oldest = open_tasks[0]
        age = (today - date.fromisoformat(oldest["created_at"][:10])).days
        lines.append(f"✅ {len(open_tasks)} offene Aufgaben" + (f", die älteste seit {age} Tagen: „{oldest['text']}“" if age >= 3 else ""))

    rows = habits.list_habits()
    streaks = [h for h in rows if h["streak"] >= 2]
    for h in sorted(streaks, key=lambda h: -h["streak"])[:3]:
        goal = f" – Rekord ({h['best']}) in Reichweite!" if h["best"] > h["streak"] and h["best"] - h["streak"] <= 7 else \
            " – neuer Rekord läuft! 🏆" if h["streak"] >= h["best"] and h["streak"] >= 5 else ""
        lines.append(f"🔥 {h['name']}: Serie {h['streak']} Tage weiterführen{goal}")

    month = budget.summary()
    if month["limit"]:
        last = (date(today.year + today.month // 12, today.month % 12 + 1, 1) - timedelta(days=1))
        days_left = (last - today).days
        if days_left > 0 and month["left"] is not None:
            per_day = max(month["left"], 0) / days_left
            lines.append(f"💶 Budget: noch {budget.euro(max(month['left'], 0))} für {days_left} Tage → ≈ {budget.euro(round(per_day))} pro Tag")

    try:
        from services.weather import week_outlook
        week = week_outlook()
    except Exception:
        week = []
    if week:
        lines.append("🌤️ Wetter:")
        days = [d for d in week[0]["days"] if d["date"] > today.isoformat()][:7]
        for i, d in enumerate(days):
            day = date.fromisoformat(d["date"])
            parts = []
            for loc in week:
                x = next((y for y in loc["days"] if y["date"] == d["date"]), None)
                if x:
                    rain = f" ☔ {x['precipitation_probability']} %" if (x["precipitation_probability"] or 0) >= 50 else ""
                    parts.append(f"{loc['location'].split()[0]} {x['icon']} {x['temp_min']:.0f}–{x['temp_max']:.0f}°{rain}")
            lines.append(f"  {WD[day.weekday()]} {day:%d.%m.}: " + " · ".join(parts))
    return "\n".join(lines)


def _safe(fn) -> str:
    try:
        return fn() or ""
    except Exception:
        return ""


def _places(start: date, end: date) -> str:
    """Woche unterwegs: Orte mit Zeit, Kilometer, neu entdeckte Orte."""
    from services import places
    data = places.compute()
    total_km, by_place, days = 0.0, {}, 0
    d = start
    while d <= end:
        s = places.day_stats(d, data)
        if s["points"]:
            days += 1
            total_km += s["km"]
            for p in s["places"]:
                by_place[p["name"]] = by_place.get(p["name"], 0) + p["minutes"]
        d += timedelta(days=1)
    if not days:
        return ""
    top = sorted(by_place.items(), key=lambda x: -x[1])[:4]
    new = [p["name"] for p in data["places"] if start.isoformat() <= p["first"][:10] <= end.isoformat()]
    lines = [" · ".join(f"{n} {places._fmt_h(m)}" for n, m in top) or "nur unterwegs",
             f"🚶 rund {places._km(total_km)} an {days} {'Tag' if days == 1 else 'Tagen'}"]
    if new:
        lines.append("✨ Neu entdeckt: " + ", ".join(new[:5]))
    return "\n".join(lines)


def weekly_report(today: Optional[date] = None) -> str:
    start, end = _week(today)
    sections = [
        ("💶 HAUSHALTSBUCH", _money(start, end)),
        ("🎯 GEWOHNHEITEN", _habits(start, end)),
        ("⚓ AN BORD", "\n".join(x for x in (
            _safe(lambda: __import__("services.dive", fromlist=["x"]).report_week(start, end)),
            _safe(lambda: __import__("services.funde", fromlist=["x"]).week_text(start.isoformat()))) if x)),
        ("📍 UNTERWEGS", _safe(lambda: _places(start, end))),
        ("✅ AUFGABEN", _tasks(start)),
        ("🔋 AKKUS DER WOCHE", _batteries(start)),
        ("🖥️ PI & WÄCHTER", _pi(start)),
        ("🔭 AUSBLICK AUF DIE NÄCHSTE WOCHE", _outlook(end)),
    ]
    sections = modules.keep_sections(sections)
    head = f"Dein Wochenrückblick 📊\n{start:%d.%m.} – {end:%d.%m.%Y}"
    parts = [head] + [f"{title}\n{body}" for title, body in sections if body] + ["Schönen Sonntag! – Bunker: Nautilus"]
    return "\n\n".join(parts)


def send() -> None:
    from services import scheduler
    from services.notify import report
    report(f"📊 Wochenrückblick – {german_date(datetime.now())}", weekly_report(),
           "📊 Dein Wochenrückblick ist da", ["bar_chart"], scheduler._teaser())


def due(now: Optional[datetime] = None) -> bool:
    """Sonntag zur eingestellten Zeit (bis 3 Stunden später nachholen), einmal pro Woche."""
    value = config.WEEKLY_TIME.lower()
    if not value or value in ("aus", "off", "nein") or not is_configured():
        return False
    now = now or datetime.now()
    if now.weekday() != 6:
        return False
    try:
        hour, minute = (int(x) for x in value.split(":"))
    except ValueError:
        return False
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return at <= now < at + timedelta(hours=CATCH_UP_HOURS) and meta_get("weekly_last_sent") != now.date().isoformat()


def run_if_due() -> None:
    if not due():
        return
    meta_set("weekly_last_sent", date.today().isoformat())   # zuerst merken – kein Dauerfeuer bei Fehlern
    send()
