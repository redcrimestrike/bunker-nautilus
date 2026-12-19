"""Adventkalender der Nautilus – 24 Türchen vom 1. bis 24. Dezember.

Jedes Türchen erzählt ein Stück der „Weihnachtsfahrt der Nautilus“ mit einem echten Tiefsee-Fakt und bringt Tauchmeter.
An Nikolaus, am 12., am 18. und am Heiligen Abend gibt es Schatzkisten, am 24. dazu einen Streak-Freezer.
Verpasste Türchen lassen sich bis Silvester nachholen. Geöffnet wird je Türchen einmal (Ereignis „advent“ mit Jahr-Tag).
"""
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import config
from database import get_db
from services import habits
from services.i18n import t as _tr

# (Titel, Text, Meter, Kiste: Seltenheit 0–4 oder None, Freezer)
DOORS = [
    ("Leinen los zur Weihnachtsfahrt", "Die Nautilus läuft aus: 24 Tage, 24 Tauchgänge bis Heiligabend. Erste Lektion: Nur etwa 5 % der Ozeane sind genau erforscht – wir haben also viel vor.", 40, None, False),
    ("Das Licht wird blau", "Schon nach wenigen Metern verschwindet Rot aus dem Wasser – darum wirkt alles blau. Ein roter Weihnachtsstern sähe hier unten grau aus.", 40, None, False),
    ("Meeresschnee", "Draußen rieselt es – unter Wasser auch: „Meeresschnee“ sind winzige Flocken aus Plankton und Staub, die ständig in die Tiefe sinken. Es schneit dort das ganze Jahr.", 45, None, False),
    ("Die Dämmerzone", "Ab 200 m beginnt die Dämmerzone. Viele Tiere steigen jede Nacht hunderte Meter nach oben zum Fressen – die größte Wanderung der Erde, jeden Tag.", 45, None, False),
    ("Lichterkette aus Leben", "Rund drei Viertel der Tiefseetiere können selbst leuchten (Biolumineszenz). Die Nautilus braucht keine Lichterkette – die Tiefsee schmückt sich selbst.", 50, None, False),
    ("Nikolaus an Bord", "Der Nikolaus hat im Bunker einen Stiefel gefüllt – mit einer Schatzkiste! Tipp: Dreimal antippen, vielleicht wird sie noch seltener.", 60, 1, False),
    ("Der Pottwal", "Pottwale tauchen über 2.000 m tief und bleiben bis zu 90 Minuten unten – länger als jede Weihnachtsfeier dauert.", 50, None, False),
    ("Glasschwämme", "Manche Glasschwämme in der Tiefsee werden Tausende Jahre alt. Ihr Skelett besteht aus Glas – feiner als jeder Christbaumschmuck.", 50, None, False),
    ("Der Anglerfisch", "Der Anglerfisch lockt Beute mit einer leuchtenden Angel. Das Licht machen Bakterien – eine Laterne, die nie ausgeht.", 50, None, False),
    ("Druck wie ein Elefant", "In 1.000 m Tiefe drückt das Wasser mit etwa 100 Kilogramm auf jeden Quadratzentimeter. Gut, dass die Nautilus einen starken Rumpf hat.", 55, None, False),
    ("Schwarze Raucher", "An heißen Quellen am Meeresgrund schießt bis zu 400 °C heißes Wasser heraus – und trotzdem leben dort Röhrenwürmer, Muscheln und Krebse.", 55, None, False),
    ("Halbzeit-Geschenk", "Halbzeit der Weihnachtsfahrt! Im Laderaum wartet eine epische Schatzkiste. Die Mannschaft ist stolz auf Dich.", 80, 2, False),
    ("Der Kalmar mit den Riesenaugen", "Der Koloss-Kalmar hat die größten Augen im Tierreich – so groß wie ein Fußball. Er sieht die Lichter der Tiefsee schon von weit.", 55, None, False),
    ("Stille Nacht im Ozean", "Unter Wasser trägt Schall viel weiter als in der Luft. Wale hört man über Hunderte Kilometer – ein Chor quer durch den Ozean.", 55, None, False),
    ("Korallen in der Kälte", "Nicht alle Korallen brauchen Sonne: Kaltwasserkorallen wachsen in völliger Dunkelheit, auch vor Norwegen – ein Riff in tiefer Nacht.", 60, None, False),
    ("Der Marianengraben", "Der tiefste Punkt der Erde liegt fast 11.000 m tief. Würde man den Mount Everest hineinstellen, wären darüber noch über 2 km Wasser.", 60, None, False),
    ("Seegurken", "In der tiefen Ebene sind Seegurken oft die häufigsten Tiere. Sie räumen den Meeresgrund auf – die Putzkolonne der Tiefsee.", 60, None, False),
    ("Fund am Wrack", "Die Nautilus findet ein altes Wrack – und darin eine Kiste! Wer weiß, wie selten sie wird.", 70, 1, False),
    ("Der Vampirtintenfisch", "Der Vampirtintenfisch kann keine Tinte spritzen – stattdessen stößt er eine Wolke leuchtenden Schleims aus. Feuerwerk auf Tiefsee-Art.", 60, None, False),
    ("Wintersonnenwende", "Bald sind die Tage am kürzesten. In der Tiefsee ist immer Nacht – und trotzdem blüht dort Leben. Nur noch wenige Tauchgänge bis Weihnachten!", 65, None, False),
    ("Der Grönlandhai", "Grönlandhaie können über 250 Jahre alt werden – manche schwammen schon, als die ersten Christbäume Mode wurden.", 65, None, False),
    ("Wellen von oben", "Weit oben tobt der Wintersturm, hier unten ist es ganz ruhig: Schon in 100 m Tiefe merkt man von Wellen fast nichts mehr.", 65, None, False),
    ("Fast angekommen", "Morgen ist Heiligabend. Die Mannschaft putzt die Bullaugen und hängt goldene Lichter in den Turm. Ein letzter Tauchgang noch!", 70, None, False),
    (config.hello("Frohe Weihnachten") + "!", "Die Nautilus ist angekommen – frohe Weihnachten aus der Tiefsee! Unter dem Baum: eine legendäre Schatzkiste und ein Streak-Freezer, falls es zwischen den Feiertagen einmal nicht klappt.", 150, 3, True),
]


def _year_day(today: Optional[date] = None):
    today = today or date.today()
    return today.year, (today.day if today.month == 12 else 0)


def active(today: Optional[date] = None) -> bool:
    today = today or date.today()
    return today.month == 12


def _opened(year: int) -> Dict[int, str]:
    with get_db() as conn:
        rows = conn.execute("SELECT detail, ts FROM habit_events WHERE kind = 'advent' AND detail LIKE ?", (f"{year}-%",)).fetchall()
    return {int(r["detail"].split("-")[1]): r["ts"] for r in rows}


def state(today: Optional[date] = None) -> Dict[str, Any]:
    today = today or date.today()
    year, day = _year_day(today)
    opened = _opened(year)
    doors = []
    for i, (title, text, meters, chest, freezer) in enumerate(DOORS, start=1):
        doors.append({"day": i, "title": _tr(title), "opened": i in opened, "can": active(today) and i <= min(day, 24) and i not in opened,
                      "today": i == day, "future": not active(today) or i > day,
                      "text": _tr(text) if i in opened else "", "meters": meters, "chest": chest, "freezer": freezer})
    return {"active": active(today), "year": year, "day": day, "doors": doors, "opened": len(opened),
            "today_open": day in opened if 1 <= day <= 24 else None}


def open_door(n: int, today: Optional[date] = None) -> Dict[str, Any]:
    today = today or date.today()
    year, day = _year_day(today)
    if not active(today):
        raise habits.HabitError(_tr("Der Adventkalender öffnet am 1. Dezember. 🎄"))
    if not 1 <= n <= 24:
        raise habits.HabitError(_tr("Türchen gibt es von 1 bis 24."))
    if n > day:
        raise habits.HabitError(_tr("Türchen {n} ist noch zu – Geduld bis zum {n}. Dezember. 🎄", n=n))
    title, text, meters, chest, freezer = DOORS[n - 1]
    title, text = _tr(title), _tr(text)
    ts = datetime.now().astimezone().isoformat(timespec="seconds")
    gifts = [_tr("🌊 +{meters} m Tiefe", meters=meters)]
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM habit_events WHERE kind = 'advent' AND detail = ?", (f"{year}-{n}",)).fetchone():
            return {"status": "ok", "day": n, "title": title, "text": text, "gifts": [], "already": True,
                    "message": _tr("🎄 Türchen {n}: {title}\n{text}", n=n, title=title, text=text)}
        conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'advent', NULL, ?, ?, ?)",
                     (ts, today.isoformat(), meters, f"{year}-{n}"))
        if chest is not None and habits._add_chest(conn, f"advent:{year}:{n}", "advent", chest, today):
            gifts.append(_tr("🎁 eine Schatzkiste ({v0}) – sie wartet bei den Gewohnheiten", v0=habits.TIERS[chest][0]))
        if freezer:
            stock = 0
            for e in conn.execute("SELECT kind FROM habit_events WHERE kind IN ('freezer_earned', 'freezer_used') ORDER BY id"):
                stock += 1 if e["kind"] == "freezer_earned" else -1
            if stock < habits.FREEZER_MAX:
                conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'freezer_earned', NULL, ?, 0, 'advent')",
                             (ts, today.isoformat()))
                gifts.append(_tr("🧊 ein Streak-Freezer"))
    return {"status": "ok", "day": n, "title": title, "text": text, "gifts": gifts, "already": False,
            "message": _tr("🎄 Türchen {n}: {title}\n{text}\n\n", n=n, title=title, text=text) + "\n".join(gifts)}


def today_text() -> str:
    """BIG GET „🎄 Adventkalender“: heutiges Türchen öffnen (bzw. noch einmal zeigen) – plus verpasste."""
    today = date.today()
    if not active(today):
        return _tr("🎄 Der Adventkalender der Nautilus öffnet am 1. Dezember – 24 Türchen mit Tiefsee-Geschichten und Belohnungen.")
    year, day = _year_day(today)
    if day > 24:
        st = state(today)
        missed = [d["day"] for d in st["doors"] if not d["opened"]]
        return (_tr("🎄 Frohe Weihnachten! Alle Türchen sind offen.") if not missed else
                _tr("🎄 Weihnachten ist vorbei – noch nicht geöffnet: Türchen {v0} (bis Silvester im Dashboard nachholbar).", v0=', '.join(map(str, missed))))
    r = open_door(day, today)
    st = state(today)
    missed = [d["day"] for d in st["doors"] if d["can"]]
    tail = _tr("\n\n📅 Noch nicht geöffnet: Türchen {v0} – im Dashboard nachholen.", v0=', '.join(map(str, missed))) if missed else ""
    return r["message"] + tail + _tr("\n\n{v0}/24 Türchen offen.", v0=st['opened'])


def teaser() -> Optional[str]:
    today = date.today()
    if not active(today) or today.day > 24:
        return None
    st = state(today)
    return _tr("🎄 Adventkalender: heutiges Türchen ist offen ✅") if st["today_open"] else _tr("🎄 Adventkalender: Türchen {v0} wartet!", v0=today.day)
