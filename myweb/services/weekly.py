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
from services import geraete
from services.i18n import t as _tr
from services import myway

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
        return _tr("Diese Woche nichts eingetragen.")
    by_cat: Dict[str, int] = {}
    for r in rows:
        if r["kind"] == "aus":
            by_cat[r["category"]] = by_cat.get(r["category"], 0) + r["cents"]
    lines = [_tr("Ausgegeben: {v0}", v0=budget.euro(spent)) + (_tr(" · eingenommen: {v0}", v0=budget.euro(income)) if income else "")]
    if prev:
        lines.append(_tr("Vorwoche: {v0} ({v1})", v0=budget.euro(prev), v1=budget.euro(spent - prev, sign=True)))
    for name, cents in sorted(by_cat.items(), key=lambda x: -x[1])[:5]:
        lines.append(f"  {budget.ICONS.get(name, '🏷️')} {_tr(name)}: {budget.euro(cents)}")
    month = budget.summary()
    if month["limit"]:
        lines.append(_tr("Monatsbudget: {v0} % verbraucht, noch {v1} übrig.", v0=month['limit_percent'], v1=budget.euro(max(month['left'], 0))))
    try:
        from services import budget_insights
        ins = budget_insights.insights()
        if ins["current"] and ins["spent"]:
            lines.append(_tr("Hochrechnung bis Monatsende: {v0}", v0=ins["forecast_euro"]))
        if ins["tips"]:
            lines.append(ins["tips"][0])
    except Exception:
        pass
    return "\n".join(lines)


def _habits(start: date, end: date) -> str:
    st = habits.state(award=False)
    rows = st["habits"]
    if not rows:
        return _tr("Keine Gewohnheiten angelegt.")
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    with get_db() as conn:
        log = {(r["habit_id"], r["day"]): r["kind"] or "done" for r in conn.execute(
            "SELECT habit_id, day, kind FROM habit_log WHERE day >= ? AND day <= ?", (start.isoformat(), end.isoformat()))}
    lines = [f"🌊 {st['depth_label']} Tiefe · ⚓ {st['rank']} · 🧊 {st['freezers']}/{st['freezer_max']} Freezer"
             + (_tr(" · 🌟 {v0} perfekte Wochen", v0=st['perfect_weeks']) if st["perfect_weeks"] else "")]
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
    lines.append(_tr("● erledigt · ❄ mit Freezer gerettet · ○ verpasst · · frei"))
    wk = habits.week_review(end)
    if wk and wk["quote"] is not None:
        lines.append(_tr("📊 {v0} % erledigt · +{v1} m Tiefe", v0=wk['quote'], v1=wk['gained'])
                     + (_tr(" · 🎁 {v0} Kisten gefunden", v0=wk['chests']) if wk["chests"] else ""))
        c = wk["challenge"]
        if c:
            lines.append(_tr("🧭 Expedition {v0}: ", v0=c['title']) + (_tr("geschafft ✅") if c["done"] else f"{c['cur']}/{c['target']}"))
    return "\n".join(lines)


def _tasks(start: date) -> str:
    with get_db() as conn:
        done = conn.execute("SELECT text FROM tasks WHERE done = 1 AND substr(done_at, 1, 10) >= ? ORDER BY done_at",
                            (start.isoformat(),)).fetchall()
        open_ = conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE done = 0").fetchone()["n"]
        new = conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE substr(created_at, 1, 10) >= ?",
                           (start.isoformat(),)).fetchone()["n"]
    lines = [_tr("Erledigt: {v0} · neu: {new} · noch offen: {open_}", v0=len(done), new=new, open_=open_)]
    lines += [f"  ✓ {r['text']}" for r in done[:8]]
    if len(done) > 8:
        lines.append(_tr("  … und {v0} weitere", v0=len(done) - 8))
    return "\n".join(lines)


def _pi(start: date) -> str:
    since = int(datetime.combine(start, datetime.min.time()).timestamp())
    with get_db() as conn:
        t = conn.execute("SELECT AVG(temp) AS avg, MAX(temp) AS max FROM temps WHERE ts >= ?", (since,)).fetchone()
        files = conn.execute("SELECT COUNT(*) AS n FROM files WHERE substr(created_at, 1, 10) >= ?",
                             (start.isoformat(),)).fetchone()["n"]
    lines = []
    if t["avg"] is not None:
        lines.append(_tr("Temperatur: Ø {v0} °C, höchstens {v1} °C", v0=format(t['avg'], '.0f'), v1=format(t['max'], '.0f')))
    days = max(1, (date.today() - start).days + 1)
    net = watch.net_summary(24 * days)
    if net["checks"]:
        longest = max((o["seconds"] for o in net["outages"]), default=0)
        count = len(net["outages"])
        lines.append(_tr("Internet: {v0} % erreichbar, Ø {v1} ms, ", v0=num(net['available']), v1=net['avg_ms'])
                     + (_tr("{count} {v1} (längster {v2} min)", count=count, v1=_tr('Ausfall') if count == 1 else _tr('Ausfälle'), v2=round(longest / 60)) if count
                        else _tr("keine Ausfälle")))
    st = watch.storage_level()
    lines.append(_tr("SD-Karte: {v0} GB frei ({v1} %)", v0=num(st['free_gb']), v1=st['free_percent']))
    sec = watch.security_summary(24 * days)["counts"]
    parts = [f"{sec[k]} {label}" for k, label in (("login_fail", _tr("falsche Passwörter")), ("ssh_fail", _tr("SSH-Fehlversuche")),
                                                  ("ssh_ok", _tr("SSH-Anmeldungen")), ("new_device", _tr("neue Geräte"))) if sec.get(k)]
    lines.append(_tr("Sicherheit: ") + (", ".join(parts) if parts else _tr("alles ruhig")))
    if files:
        lines.append(_tr("Datei-Ablage: {files} neue Datei{v1}", files=files, v1='en' if files != 1 else ''))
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
        w = battery_stats.week_analysis(device, t0, now, myway.get("BATTERY_ALERT_THRESHOLD"))
        if w["reports"] < 2:
            continue
        prof = profiles.get(device, {})
        live = battery_stats.live(entry)
        lines = [geraete.name(device)]
        state = f"≈ {live['now']} %" if live["estimated"] else f"{live['now']} %"
        lines.append(_tr("  Jetzt: {state}", state=state) + (f" – {live['text']}" if live["text"] else ""))
        if w.get("drain"):
            line = _tr("  Verbrauch: Ø {v0} %/Std im Akkubetrieb", v0=num(w['drain']))
            if prof.get("rate_last_week"):
                change = round((w["drain"] - prof["rate_last_week"]) / prof["rate_last_week"] * 100)
                if abs(change) >= 5:
                    line += _tr(" ({v0}{change} % ggü. Vorwoche)", v0='+' if change > 0 else '', change=change)
                else:
                    line += _tr(" (wie in der Vorwoche)")
            lines.append(line)
            lines.append(_tr("  Eine Ladung reicht ≈ {v0}", v0=battery_stats._duration_text(100 / w['drain']).replace('Tagen', _tr('Tage'))))
        lines.append(_tr("  Verbraucht: {v0} % · geladen: {v1} % (≈ {v2} volle Ladungen)", v0=w['used'], v1=w['charged'], v2=num(w['charged'] / 100)))
        if w.get("sessions"):
            line = _tr("  Ladevorgänge: {v0}, davon {v1} über Nacht · Ø +{v2} % pro Ladung", v0=w['sessions'], v1=w['overnight'], v2=w.get('avg_session', 0))
            lines.append(line)
        from services import charging
        curve = charging.summary_text(prof.get("charge_model"))
        if curve:
            lines.append("  " + curve)
        elif prof.get("charge_fast"):
            lines.append(_tr("  Ladetempo: 20→80 % in ≈ {v0}", v0=battery_stats._duration_text(60 / prof['charge_fast']))
                         + (f", 80→100 % in ≈ {battery_stats._duration_text(20 / prof['charge_slow'])}" if prof.get("charge_slow") else ""))
        low_at = w["lowest_at"]
        lines.append(_tr("  Tiefster Stand: {v0} % ({v1} {v2})", v0=w['lowest'], v1=_tr(WD[low_at.weekday()]), v2=format(low_at, '%H:%M'))
                     + (_tr(" · {v0}× unter {v1} %", v0=w['below'], v1=myway.get("BATTERY_ALERT_THRESHOLD")) if w["below"] else ""))
        if w.get("top_day"):
            d = date.fromisoformat(w["top_day"][0])
            lines.append(_tr("  Stärkster Tag: {v0} {v1} mit {v2} % Verbrauch", v0=_tr(WD[d.weekday()]), v1=format(d, '%d.%m.'), v2=w['top_day'][1]))
        # Tipps
        tips = []
        if w["full_hours"] >= 20:
            tips.append(_tr("{v0} Std bei 100 % am Kabel – „Optimiertes Laden“ bzw. „80 %-Limit“ schont den Akku", v0=w['full_hours']))
        if w["below"] >= 3:
            tips.append(_tr("oft fast leer – tagsüber zwischendurch laden, tiefe Entladung stresst den Akku"))
        if w.get("drain") and prof.get("rate_last_week") and w["drain"] > prof["rate_last_week"] * 1.3:
            tips.append(_tr("deutlich mehr Verbrauch als letzte Woche – evtl. eine App, die im Hintergrund läuft?"))
        lines += [f"  💡 {t}" for t in tips]
        try:
            from services import battery_probe
            acc = battery_probe.accuracy(device)
            if acc["probes"]:
                fac = battery_probe.factor(device)
                lines.append(_tr("  🎯 Schätzproben: Ø {v0} % daneben ({v1} beantwortet", v0=num(acc['mean_error']), v1=acc['answered'])
                             + (_tr(", {v0} verpasst", v0=acc['missed']) if acc["missed"] else "") + ")"
                             + (_tr(" · Verbrauch ×{v0}", v0=num(fac, 2)) if abs(fac - 1) >= 0.05 else ""))
        except Exception:
            pass
        lines.append(_tr("  ({v0} Meldungen diese Woche)", v0=w['reports']))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) or _tr("Diese Woche keine Akku-Meldungen.")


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
    lines.append(_tr("🔔 Erinnerungen:") if reminders else _tr("🔔 Keine Erinnerungen geplant."))
    for r in reminders[:10]:
        d = datetime.fromisoformat(r["remind_at"])
        lines.append(f"  {_tr(WD[d.weekday()])} {d:%d.%m. %H:%M} – {r['text']}")
    if open_tasks:
        oldest = open_tasks[0]
        age = (today - date.fromisoformat(oldest["created_at"][:10])).days
        lines.append(_tr("✅ {v0} offene Aufgaben", v0=len(open_tasks)) + (_tr(", die älteste seit {age} Tagen: „{v1}“", age=age, v1=oldest['text']) if age >= 3 else ""))

    rows = habits.list_habits()
    streaks = [h for h in rows if h["streak"] >= 2]
    for h in sorted(streaks, key=lambda h: -h["streak"])[:3]:
        goal = _tr(" – Rekord ({v0}) in Reichweite!", v0=h['best']) if h["best"] > h["streak"] and h["best"] - h["streak"] <= 7 else \
            _tr(" – neuer Rekord läuft! 🏆") if h["streak"] >= h["best"] and h["streak"] >= 5 else ""
        lines.append(_tr("🔥 {v0}: Serie {v1} Tage weiterführen{goal}", v0=h['name'], v1=h['streak'], goal=goal))

    month = budget.summary()
    if month["limit"]:
        last = (date(today.year + today.month // 12, today.month % 12 + 1, 1) - timedelta(days=1))
        days_left = (last - today).days
        if days_left > 0 and month["left"] is not None:
            per_day = max(month["left"], 0) / days_left
            lines.append(_tr("💶 Budget: noch {v0} für {days_left} Tage → ≈ {v2} pro Tag", v0=budget.euro(max(month['left'], 0)), days_left=days_left, v2=budget.euro(round(per_day))))

    try:
        from services.weather import week_outlook
        week = week_outlook()
    except Exception:
        week = []
    if week:
        lines.append(_tr("🌤️ Wetter:"))
        days = [d for d in week[0]["days"] if d["date"] > today.isoformat()][:7]
        for i, d in enumerate(days):
            day = date.fromisoformat(d["date"])
            parts = []
            for loc in week:
                x = next((y for y in loc["days"] if y["date"] == d["date"]), None)
                if x:
                    rain = f" ☔ {x['precipitation_probability']} %" if (x["precipitation_probability"] or 0) >= 50 else ""
                    parts.append(f"{loc['location'].split()[0]} {x['icon']} {x['temp_min']:.0f}–{x['temp_max']:.0f}°{rain}")
            lines.append(f"  {_tr(WD[day.weekday()])} {day:%d.%m.}: " + " · ".join(parts))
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
    lines = [" · ".join(f"{n} {places._fmt_h(m)}" for n, m in top) or _tr("nur unterwegs"),
             _tr("🚶 rund {v0} an {days} {v2}", v0=places._km(total_km), days=days, v2=_tr('Tag') if days == 1 else _tr('Tagen'))]
    if new:
        lines.append(_tr("✨ Neu entdeckt: ") + ", ".join(new[:5]))
    return "\n".join(lines)


def weekly_report(today: Optional[date] = None) -> str:
    start, end = _week(today)
    sections = [
        (_tr("💶 HAUSHALTSBUCH"), _money(start, end)),
        (_tr("🏆 HIGHSCORES"), _safe(lambda: __import__("services.highscores", fromlist=["x"]).report(start, end))),
        (_tr("🎯 GEWOHNHEITEN"), _habits(start, end)),
        (_tr("⚓ AN BORD"), "\n".join(x for x in (
            _safe(lambda: __import__("services.dive", fromlist=["x"]).report_week(start, end)),
            _safe(lambda: __import__("services.funde", fromlist=["x"]).week_text(start.isoformat()))) if x)),
        (_tr("📍 UNTERWEGS"), _safe(lambda: _places(start, end))),
        (_tr("✅ AUFGABEN"), _tasks(start)),
        (_tr("🔋 AKKUS DER WOCHE"), _batteries(start)),
        (_tr("🖥️ PI & WÄCHTER"), _pi(start)),
        (_tr("🔭 AUSBLICK AUF DIE NÄCHSTE WOCHE"), _outlook(end)),
    ]
    sections = modules.keep_sections(sections)
    head = _tr("Dein Wochenrückblick 📊\n{v0} – {v1}", v0=format(start, '%d.%m.'), v1=format(end, '%d.%m.%Y'))
    parts = [head] + [f"{title}\n{body}" for title, body in sections if body] + [_tr("Schönen Sonntag! – Bunker: Nautilus") if date.today().weekday() == 6 else _tr("Schöne Woche! – Bunker: Nautilus")]
    return "\n\n".join(parts)


def send() -> None:
    from services import scheduler
    from services.notify import report
    report(_tr("📊 Wochenrückblick – {v0}", v0=german_date(datetime.now())), weekly_report(),
           _tr("📊 Dein Wochenrückblick ist da"), ["bar_chart"], scheduler._teaser())


def due(now: Optional[datetime] = None) -> bool:
    """Am eingestellten Wochentag (Standard Sonntag, „My Own Way“) zur eingestellten Zeit, einmal pro Woche."""
    value = myway.get("WEEKLY_TIME").lower()
    if not value or value in ("aus", "off", "nein") or not is_configured():
        return False
    now = now or datetime.now()
    if now.weekday() != int(myway.get("WEEKLY_DAY")):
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
