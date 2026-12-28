"""Tauchgang – die Spielschicht über ganz Bunker Nautilus.

  🤿 Täglicher Tauchgang  Jeden Tag 3 Tagesaufgaben aus allen Bereichen (Gewohnheiten, Aufgaben, Notizen, Haushaltsbuch,
                          Bücher, Schatzkisten). Jede erledigte Aufgabe +20 m, alle drei = Tauchgang geschafft: +50 m extra,
                          manchmal eine Schatzkiste. Tauchgänge an aufeinanderfolgenden Tagen ergeben eine Tauchgang-Serie.
  🛠️ U-Boot-Ausrüstung    Wird mit Tiefe, Serien, Fundstücken und Expeditionen freigeschaltet.
  📓 Tauch-Logbuch        Tagesprotokoll, Rekorde, Monatsrückblick, Expedition der Woche (Seite /logbuch).
Die Meter landen als Ereignisse („quest“, „dive“) in habit_events und zählen damit zur selben Tauchtiefe wie die
Gewohnheiten. Alles wird aus vorhandenen Daten berechnet; vergeben wird jeder Bonus nur einmal (Schlüssel = Datum).
"""
import json
import random
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Any, Dict, List, Optional

import config
from database import get_db, meta_get, meta_set
from services import habits
from services.i18n import t as _tr

QUEST_BONUS = 20
DIVE_BONUS = 50
DIVE_CHEST_CHANCE = 0.25

# Schlüssel → (Symbol, Text). Welche drei es heute sind, entscheidet das Datum (für alle Geräte gleich).
QUESTS = {
    "habits_all": ("🎯", "Alle geplanten Gewohnheiten abhaken"),
    "habit_one": ("🎯", "Mindestens eine Gewohnheit abhaken"),
    "early": ("🌅", "Eine Gewohnheit vor 9 Uhr abhaken"),
    "task": ("✅", "Eine Aufgabe erledigen"),
    "two_tasks": ("✅", "Zwei Aufgaben erledigen"),
    "note": ("🗒️", "Eine Notiz festhalten"),
    "money": ("💶", "Eine Ausgabe oder Einnahme eintragen"),
    "book": ("📚", "Ein Buch eintragen oder bearbeiten"),
    "chest": ("🎁", "Eine Schatzkiste öffnen"),
}

# U-Boot-Ausrüstung: (Schlüssel, Symbol, Name, Bedingung, Messgröße, Ziel)
EQUIPMENT = [
    ("lamp", "🔦", "Halogen-Scheinwerfer", "100 m Tauchtiefe", "depth", 100),
    ("sonar", "📡", "Sonar", "300 m Tauchtiefe", "depth", 300),
    ("compass", "🧭", "Tiefenkompass", "3 Tauchgänge in Folge", "dive_best", 3),
    ("arm", "🦾", "Greifarm", "5 verschiedene Fundstücke", "found", 5),
    ("hull", "🛡️", "Titanrumpf", "1.000 m Tauchtiefe", "depth", 1000),
    ("camera", "📸", "Tiefseekamera", "10 Tauchgänge insgesamt", "dives", 10),
    ("recycler", "🫧", "Sauerstoff-Recycler", "30 Tage Serie bei einer Gewohnheit", "streak", 30),
    ("screw", "🚀", "Turbo-Schraube", "2.000 m Tauchtiefe", "depth", 2000),
    ("cap", "👑", "Kapitänsmütze", "Eine perfekte Woche", "perfect_weeks", 1),
    ("gold", "🎨", "Goldene Lackierung", "Eine legendäre oder rare Kiste", "best_tier", 3),
    ("cloak", "🐙", "Kraken-Tarnung", "4.000 m Tauchtiefe", "depth", 4000),
    ("shield", "🌋", "Hitzeschild", "6.000 m – bis in den Tiefseegraben", "depth", 6000),
]


def _today_counts(day: date) -> Dict[str, Any]:
    d = day.isoformat()
    with get_db() as conn:
        tasks = conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE done = 1 AND substr(done_at, 1, 10) = ?", (d,)).fetchone()["n"]
        notes = conn.execute("SELECT COUNT(*) AS n FROM notes WHERE substr(created_at, 1, 10) = ?", (d,)).fetchone()["n"]
        money = conn.execute("SELECT COUNT(*) AS n FROM expenses WHERE substr(created_at, 1, 10) = ?", (d,)).fetchone()["n"]
        try:
            books_any = conn.execute("SELECT COUNT(*) AS n FROM books WHERE deleted = 0").fetchone()["n"]
            # updated_at steht in UTC – „heute“ = ab lokaler Mitternacht
            start = datetime.combine(day, dtime.min).astimezone().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            books = conn.execute("SELECT COUNT(*) AS n FROM books WHERE updated_at >= ? AND updated_by != 'extern'",
                                 (start,)).fetchone()["n"]
        except Exception:
            books_any = books = 0
        chests_opened = conn.execute("SELECT COUNT(*) AS n FROM habit_chests WHERE substr(opened_at, 1, 10) = ?", (d,)).fetchone()["n"]
        chests_pending = conn.execute("SELECT COUNT(*) AS n FROM habit_chests WHERE opened_at IS NULL").fetchone()["n"]
        early = conn.execute("SELECT COUNT(*) AS n FROM habit_log WHERE day = ? AND kind = 'done' AND at != '' AND at < '09:00'",
                             (d,)).fetchone()["n"]
    return {"tasks": tasks, "notes": notes, "money": money, "books": books, "books_any": books_any,
            "chests_opened": chests_opened, "chests_pending": chests_pending, "early": early}


def _pick(day: date, st: Dict[str, Any], c: Dict[str, Any]) -> List[str]:
    """Drei Tagesaufgaben – fest je Datum, nur machbare."""
    first = "habits_all" if st["planned"] >= 1 else None
    pool = ["task", "note", "money", "two_tasks"]
    if st["planned"] >= 1:
        pool.append("early")
    if not first and st["habits"]:
        pool.append("habit_one")
    if c["books_any"]:
        pool.append("book")
    if c["chests_pending"] or c["chests_opened"]:
        pool.append("chest")
    rng = random.Random(f"tauchgang:{day.isoformat()}")
    rng.shuffle(pool)
    out: List[str] = []
    for q in ([first] if first else []) + pool:
        if q in out or (q == "two_tasks" and "task" in out) or (q == "task" and "two_tasks" in out):
            continue
        out.append(q)
        if len(out) == 3:
            break
    return out


def _today_keys(day: date, st: Dict[str, Any], c: Dict[str, Any]) -> List[str]:
    """Die Auswahl gilt den ganzen Tag – sie wird beim ersten Mal gemerkt und ändert sich nicht mehr, auch wenn später
    eine Kiste auftaucht oder eine Gewohnheit dazukommt (sonst wechselten die Aufgaben mitten am Tag)."""
    try:
        saved = json.loads(meta_get("dive_pick") or "{}")
    except ValueError:
        saved = {}
    if saved.get("day") == day.isoformat() and isinstance(saved.get("keys"), list):
        keys = [k for k in saved["keys"] if k in QUESTS]
        if keys:
            return keys
    keys = _pick(day, st, c)
    meta_set("dive_pick", json.dumps({"day": day.isoformat(), "keys": keys}))
    return keys


def _quest_done(key: str, st: Dict[str, Any], c: Dict[str, Any]) -> bool:
    if key == "habits_all":
        return st["planned"] >= 1 and st["done"] >= st["planned"]
    if key == "habit_one":
        return st["done"] >= 1
    if key == "early":
        return c["early"] >= 1
    if key == "task":
        return c["tasks"] >= 1
    if key == "two_tasks":
        return c["tasks"] >= 2
    if key == "note":
        return c["notes"] >= 1
    if key == "money":
        return c["money"] >= 1
    if key == "book":
        return c["books"] >= 1
    if key == "chest":
        return c["chests_opened"] >= 1
    return False


def _dive_days() -> List[date]:
    with get_db() as conn:
        rows = conn.execute("SELECT DISTINCT day FROM habit_events WHERE kind = 'dive' AND day IS NOT NULL ORDER BY day").fetchall()
    return [date.fromisoformat(r["day"]) for r in rows]


def _streaks(days: List[date], today: date) -> Dict[str, int]:
    best = run = 0
    prev = None
    for d in days:
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        best, prev = max(best, run), d
    cur = 0
    if days and (today - days[-1]).days <= 1:
        cur = run
    return {"current": cur, "best": best, "total": len(days)}


def state(award: bool = True, st: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Tagesaufgaben, Tauchgang-Serie und Ausrüstung. award=True: neue Boni vergeben (einmalig je Datum)."""
    today = date.today()
    st = st or habits.state(award=False)
    c = _today_counts(today)
    keys = _today_keys(today, st, c)
    quests = []
    news: List[str] = []
    ts = datetime.now().astimezone().isoformat(timespec="seconds")
    with get_db() as conn:
        got = {r["detail"] for r in conn.execute("SELECT detail FROM habit_events WHERE kind IN ('quest', 'dive') AND day = ?",
                                                 (today.isoformat(),))}
        for k in keys:
            done = _quest_done(k, st, c)
            icon, label = QUESTS[k]
            quests.append({"key": k, "icon": icon, "label": _tr(label), "done": done, "bonus": QUEST_BONUS})
            if award and done and f"q:{k}" not in got:
                conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'quest', NULL, ?, ?, ?)",
                             (ts, today.isoformat(), QUEST_BONUS, f"q:{k}"))
                got.add(f"q:{k}")
                news.append(_tr("{icon} Tagesaufgabe geschafft: {label} (+{v2} m)", icon=icon, label=label, v2=QUEST_BONUS))
        complete = bool(quests) and all(q["done"] for q in quests)
        if award and complete and "dive" not in got:
            conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'dive', NULL, ?, ?, 'dive')",
                         (ts, today.isoformat(), DIVE_BONUS))
            news.append(_tr("🤿 Tauchgang geschafft – alle Tagesaufgaben erledigt! +{v0} m", v0=DIVE_BONUS))
            if random.Random(f"tauchgang-kiste:{today}").random() < DIVE_CHEST_CHANCE and \
                    habits._add_chest(conn, f"tauchgang:{today}", "tauchgang", 1, today):
                news.append(_tr("🎁 Beim Auftauchen gefunden: eine seltene Schatzkiste!"))
    streak = _streaks(_dive_days(), today)
    return {"quests": quests, "complete": complete, "done": sum(q["done"] for q in quests), "total": len(quests),
            "streak": streak, "equipment": equipment(st, streak), "news": news, "bonus": DIVE_BONUS}


def equipment(st: Dict[str, Any], streak: Dict[str, int]) -> List[Dict[str, Any]]:
    metric = {"depth": st["depth"], "dive_best": streak["best"], "dives": streak["total"], "found": st["treasury"]["found"],
              "streak": max([h["best"] for h in st["habits"]] or [0]), "perfect_weeks": st["perfect_weeks"],
              "best_tier": max(st["treasury"]["best"], -1)}
    out = []
    for key, icon, name, cond, m, goal in EQUIPMENT:
        val = metric[m]
        have = val >= goal
        out.append({"key": key, "icon": icon, "name": _tr(name), "cond": _tr(cond), "have": have,
                    "progress": 100 if have else max(0, min(99, round(max(val, 0) * 100 / goal)))})
    return out


def award_and_news() -> List[str]:
    """Für Zeitplan und Abhaken: neue Tagesaufgaben-Boni vergeben, Neuigkeiten zurückgeben."""
    return state(award=True)["news"]


# ---------- Logbuch ----------

def logbook(days: int = 14) -> Dict[str, Any]:
    today = date.today()
    hs, log, events = habits._load()
    st = habits.state(award=False)
    dv = state(award=False, st=st)
    with get_db() as conn:
        task_days = {r["d"]: r["n"] for r in conn.execute(
            "SELECT substr(done_at, 1, 10) AS d, COUNT(*) AS n FROM tasks WHERE done = 1 GROUP BY d")}
        note_days = {r["d"]: r["n"] for r in conn.execute("SELECT substr(created_at, 1, 10) AS d, COUNT(*) AS n FROM notes GROUP BY d")}
    quest_days: Dict[str, int] = {}
    dive_set = set()
    for e in events:
        if e["kind"] == "quest" and e.get("day"):
            quest_days[e["day"]] = quest_days.get(e["day"], 0) + 1
        if e["kind"] == "dive" and e.get("day"):
            dive_set.add(e["day"])
    rows = []
    prev_depth = habits._depth(hs, log, events, today - timedelta(days=days))
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        depth = habits._depth(hs, log, events, d)
        planned = sum(1 for h in hs if habits._planned(h, d) and habits._created(h) <= d)
        done = sum(1 for h in hs if (log.get(h["id"], {}).get(d) or ("", ""))[0] in ("done", "freeze"))
        chests = sum(1 for e in events if e["kind"] == "chest" and e["day"] == d.isoformat())
        rows.append({"day": d, "label": f"{habits.WEEKDAY_SHORT[d.weekday()]} {d:%d.%m.}", "gained": depth - prev_depth,
                     "depth": depth, "planned": planned, "done": done, "quests": quest_days.get(d.isoformat(), 0),
                     "dive": d.isoformat() in dive_set, "chests": chests, "tasks": task_days.get(d.isoformat(), 0),
                     "notes": note_days.get(d.isoformat(), 0), "today": d == today})
        prev_depth = depth
    rows.reverse()
    deepest = max(rows, key=lambda r: r["gained"]) if rows else None
    best_habit = max(st["habits"], key=lambda h: h["best"], default=None)

    def month(y: int, m: int) -> Dict[str, Any]:
        first = date(y, m, 1)
        last = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1))
        end = min(last, today)
        if end < first:
            return {}
        hit = planned = 0
        for h in hs:
            d = first
            while d <= end:
                if habits._planned(h, d) and habits._created(h) <= d:
                    ok = (log.get(h["id"], {}).get(d) or ("", ""))[0] in ("done", "freeze")
                    if d < today or ok:
                        planned += 1
                        hit += ok
                d += timedelta(days=1)
        gained = habits._depth(hs, log, events, end) - habits._depth(hs, log, events, first - timedelta(days=1))
        dives = sum(1 for x in dive_set if first.isoformat() <= x <= end.isoformat())
        names = [_tr("Jänner"), _tr("Februar"), _tr("März"), _tr("April"), _tr("Mai"), _tr("Juni"), _tr("Juli"), _tr("August"), _tr("September"), _tr("Oktober"), _tr("November"), _tr("Dezember")]
        return {"label": f"{names[m - 1]} {y}", "quote": round(hit * 100 / planned) if planned else None, "gained": gained,
                "dives": dives, "planned": planned, "hit": hit}

    lm_y, lm_m = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return {"rows": rows, "dive": dv, "st": st,
            "records": [
                ("🌊", _tr("Gesamttiefe"), habits._fmt_m(st["depth"]) + f" · {st['rank']}"),
                ("📈", _tr("Tiefster Tag (14 Tage)"), _tr("{v0} am {v1}", v0=habits._fmt_m(deepest['gained']), v1=deepest['label']) if deepest and deepest["gained"] > 0 else "–"),
                ("🔥", _tr("Längste Serie"), _tr("{v0} Tage · {v1}", v0=best_habit['best'], v1=best_habit['name']) if best_habit and best_habit["best"] else "–"),
                ("🤿", _tr("Tauchgänge"), _tr("{v0} insgesamt · beste Serie {v1}", v0=dv['streak']['total'], v1=dv['streak']['best'])),
                ("🌟", _tr("Perfekte Tage / Wochen"), f"{st['perfect_days']} / {st['perfect_weeks']}"),
                ("🏛️", _tr("Schatzkammer"), _tr("{v0}/{v1} Fundstücke · {v2} Kisten geöffnet", v0=st['treasury']['found'], v1=st['treasury']['total'], v2=st['treasury']['opened'])),
            ],
            "months": [x for x in (month(today.year, today.month), month(lm_y, lm_m)) if x]}


def status_text() -> str:
    """BIG GET „⚓ An Bord“."""
    st = habits.state(award=False)
    dv = state(award=True, st=st)
    lines = [_tr("⚓ An Bord der Nautilus"), f"🌊 {st['depth_label']} · {st['zone_icon']} {st['zone']} · ⚓ {st['rank']}"
             + (_tr(" (noch {v0} bis {v1})", v0=habits._fmt_m(st['to_next']), v1=st['next_rank']) if st["next_rank"] else "")]
    if dv["quests"]:
        lines.append(_tr("\n🤿 Tauchgang heute: {v0}/{v1}", v0=dv['done'], v1=dv['total']) + (_tr(" – geschafft! ✅") if dv["complete"] else ""))
        lines += [f"{'✅' if q['done'] else '⬜'} {q['icon']} {q['label']} (+{q['bonus']} m)" for q in dv["quests"]]
        if not dv["complete"]:
            lines.append(_tr("Alle drei: +{v0} m extra, manchmal eine Schatzkiste.", v0=dv['bonus']))
    s = dv["streak"]
    lines.append(_tr("\n🔥 Tauchgang-Serie: {v0} {v1} (Rekord {v2}, insgesamt {v3})", v0=s['current'], v1=_tr('Tag') if s['current'] == 1 else _tr('Tage'), v2=s['best'], v3=s['total']))
    eq = dv["equipment"]
    have = [e for e in eq if e["have"]]
    nxt = next((e for e in eq if not e["have"]), None)
    lines.append(_tr("🛠️ Ausrüstung: {v0}/{v1}", v0=len(have), v1=len(eq)) + (f" – {' '.join(e['icon'] for e in have)}" if have else ""))
    if nxt:
        lines.append(_tr("Als Nächstes: {v0} {v1} – {v2} ({v3} %)", v0=nxt['icon'], v1=nxt['name'], v2=nxt['cond'], v3=nxt['progress']))
    c = st["challenge"]
    if c:
        state_txt = (_tr("✅ geschafft!") if c["done"] else _tr("✖️ diese Woche nicht mehr schaffbar") if c["lost"]
                     else _tr("{v0}/{v1} · noch {v2} {v3}", v0=c['cur'], v1=c['target'], v2=c['days_left'], v3=_tr('Tag') if c['days_left'] == 1 else _tr('Tage')))
        lines.append(_tr("\n🧭 Expedition der Woche: {v0} {v1} – {v2}\n{state_txt}", v0=c['icon'], v1=c['title'], v2=c['text'], state_txt=state_txt)
                     + ("" if c["done"] else _tr(" · Belohnung: +{v0} m und eine epische Kiste", v0=c['bonus'])))
    if st["chests"]:
        lines.append(_tr("🎁 {v0} Schatzkiste(n) warten im Dashboard.", v0=len(st['chests'])))
    try:
        from services import advent, birthday
        g = birthday.greeting()
        if g:
            lines.insert(1, config.hello(g) + _tr("! 🎁 Deine Geschenke warten im Dashboard.\n"))
        a = advent.teaser()
        if a:
            lines.append(a)
    except Exception:
        pass
    return "\n".join(lines)


# ---------- Bausteine für die Berichte (Morgen, Abend, Woche, Überblick) ----------

def _gained(start: date, end: date) -> int:
    hs, log, events = habits._load()
    return habits._depth(hs, log, events, end) - habits._depth(hs, log, events, start - timedelta(days=1))


def report_morning() -> str:
    """Morgen: was heute an Bord ansteht – Tagesaufgaben, Serie, Expedition, Kisten, Advent, Geburtstag."""
    st = habits.state(award=False)
    dv = state(award=False, st=st)
    out = [f"🌊 {st['depth_label']} · ⚓ {st['rank']}" + (_tr(" (noch {v0} bis {v1})", v0=habits._fmt_m(st['to_next']), v1=st['next_rank']) if st["next_rank"] else "")]
    if dv["quests"]:
        out.append(_tr("🤿 Tauchgang heute: ") + " · ".join(f"{q['icon']} {q['label']}" for q in dv["quests"])
                   + _tr(" (je +{v0} m, alle drei +{v1} m)", v0=QUEST_BONUS, v1=DIVE_BONUS))
    s = dv["streak"]
    if s["current"]:
        out.append(_tr("🔥 Tauchgang-Serie: {v0} {v1} – heute weitermachen!", v0=s['current'], v1=_tr('Tag') if s['current'] == 1 else _tr('Tage')))
    c = st["challenge"]
    if c and not c["done"] and not c["lost"]:
        out.append(_tr("🧭 Expedition {v0} {v1}: {v2}/{v3} · noch {v4} {v5}", v0=c['icon'], v1=c['title'], v2=c['cur'], v3=c['target'], v4=c['days_left'], v5=_tr('Tag') if c['days_left'] == 1 else _tr('Tage')))
    if st["chests"]:
        out.append(_tr("🎁 {v0} Schatzkiste{v1} aufs Öffnen", v0=len(st['chests']), v1=_tr('n warten') if len(st['chests']) > 1 else _tr(' wartet')))
    try:
        from services import advent
        t = advent.teaser()
        if t:
            out.append(t)
    except Exception:
        pass
    return "\n".join(out)


def report_evening() -> str:
    """Abend: wie lief der Tag an Bord – Tauchgang, gewonnene Tiefe, Funde, Expedition."""
    today = date.today()
    st = habits.state(award=False)
    dv = state(award=True, st=st)
    gained = _gained(today, today)
    out = [(_tr("🤿 Tauchgang geschafft! ✅") if dv["complete"] else f"🤿 Tauchgang: {dv['done']}/{dv['total']} Tagesaufgaben")
           + (_tr(" · 🔥 Serie {v0}", v0=dv['streak']['current']) if dv["streak"]["current"] else "")]
    left = [q for q in dv["quests"] if not q["done"]]
    if left and not dv["complete"]:
        out.append(_tr("Noch offen: ") + ", ".join(f"{q['icon']} {q['label']}" for q in left))
    out.append(_tr("🌊 Heute +{v0} getaucht · jetzt {v1} ({v2})", v0=habits._fmt_m(max(gained, 0)), v1=st['depth_label'], v2=st['rank']))
    with get_db() as conn:
        found = conn.execute("SELECT COUNT(*) AS n FROM habit_chests WHERE day = ?", (today.isoformat(),)).fetchone()["n"]
    if found:
        out.append(_tr("🎁 Heute {found} Schatzkiste{v1} gefunden", found=found, v1='n' if found > 1 else ''))
    c = st["challenge"]
    if c:
        out.append(_tr("🧭 Expedition {v0}: ", v0=c['title']) + (_tr("geschafft ✅") if c["done"] else _tr("nicht mehr schaffbar") if c["lost"] else f"{c['cur']}/{c['target']}"))
    return "\n".join(out)


def report_week(start: date, end: date) -> str:
    """Woche: Tiefe der Woche, Tauchgänge, Ausrüstung."""
    st = habits.state(award=False)
    dv = state(award=False, st=st)
    days = [d for d in _dive_days() if start <= d <= end]
    have = [e for e in dv["equipment"] if e["have"]]
    nxt = next((e for e in dv["equipment"] if not e["have"]), None)
    out = [_tr("🌊 +{v0} getaucht · jetzt {v1} ({v2})", v0=habits._fmt_m(max(_gained(start, end), 0)), v1=st['depth_label'], v2=st['rank']),
           _tr("🤿 {v0} von 7 Tauchgängen · beste Serie bisher {v1}", v0=len(days), v1=dv['streak']['best']),
           _tr("🛠️ Ausrüstung {v0}/{v1}", v0=len(have), v1=len(dv['equipment'])) + (_tr(" · als Nächstes {v0} {v1} ({v2} %)", v0=nxt['icon'], v1=nxt['name'], v2=nxt['progress']) if nxt else _tr(" – komplett! 🏆"))]
    return "\n".join(out)


def overview_line() -> str:
    st = habits.state(award=False)
    dv = state(award=False, st=st)
    return (f"⚓ {st['depth_label']} · {st['rank']}" + (f" · 🤿 {dv['done']}/{dv['total']}" if dv["quests"] else "")
            + (" ✅" if dv["complete"] else ""))
