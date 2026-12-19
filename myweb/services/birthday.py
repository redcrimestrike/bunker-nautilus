"""Geburtstag: Der Pi gratuliert – mit Mitteilung am Morgen, Gruß in der Startanimation und Geschenken im Dashboard.

Datum in meta „birthday“ (TT.MM. oder TT.MM.JJJJ, gespeichert als „MM-TT“ bzw. „JJJJ-MM-TT“).
Geschenke (einmal pro Jahr, beim Auspacken): +500 m Geburtstags-Tiefe, eine legendäre Schatzkiste, ein Streak-Freezer
(falls Platz) und das Abzeichen „Geburtstagskind“.
"""
import re
from datetime import date, datetime
from typing import Any, Dict, Optional

import config
from database import get_db, meta_get, meta_set
from services import habits
from services.i18n import t as _tr

GIFT_METERS = 500


def parse(text: str) -> Optional[str]:
    """„14.03.“ / „14.3.1995“ / „14,3“ / „1995-03-14“ → „03-14“ bzw. „1995-03-14“. Leer → None (löschen)."""
    t = (text or "").strip()
    if not t:
        return None
    # Trennzeichen großzügig: „14.03.“, „14,3“, „14/03/1995“, „14 3 1995“, „14-03-1995“
    m = re.fullmatch(r"(\d{1,2})\s*[.,/\- ]\s*(\d{1,2})\s*[.,/\- ]?\s*(\d{4})?\s*[.,]?", t)
    if m and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
        if not m:
            raise habits.HabitError(_tr("Bitte als TT.MM. oder TT.MM.JJJJ eingeben, z. B. 14.03. oder 14.03.1995."))
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
    if y and not 1900 <= int(y) <= date.today().year:
        raise habits.HabitError(_tr("Das Jahr passt nicht – bitte vierstellig, z. B. 14.03.1995."))
    try:
        date(int(y) if y else 2000, mo, d)
    except ValueError:
        raise habits.HabitError(_tr("Dieses Datum gibt es nicht."))
    return (f"{int(y):04d}-" if y else "") + f"{mo:02d}-{d:02d}"


def get() -> Optional[Dict[str, Any]]:
    v = meta_get("birthday")
    if not v:
        return None
    parts = v.split("-")
    year = int(parts[0]) if len(parts) == 3 else None
    mo, d = int(parts[-2]), int(parts[-1])
    return {"month": mo, "day": d, "year": year, "label": f"{d:02d}.{mo:02d}." + (str(year) if year else "")}


def set_birthday(text: str) -> Dict[str, Any]:
    v = parse(text)
    meta_set("birthday", v)
    b = get()
    return {"status": "ok", "birthday": b, "message": _tr("🎂 Gespeichert: {v0}", v0=b['label']) if b else _tr("Geburtstag gelöscht.")}


def is_today(today: Optional[date] = None) -> bool:
    b = get()
    today = today or date.today()
    if not b:
        return False
    if b["month"] == 2 and b["day"] == 29 and not (today.year % 4 == 0 and (today.year % 100 or today.year % 400 == 0)):
        return today.month == 2 and today.day == 28            # 29. Februar → in anderen Jahren am 28.
    return today.month == b["month"] and today.day == b["day"]


def age(today: Optional[date] = None) -> Optional[int]:
    b = get()
    today = today or date.today()
    return today.year - b["year"] if b and b["year"] else None


def opened(today: Optional[date] = None) -> bool:
    today = today or date.today()
    with get_db() as conn:
        return conn.execute("SELECT 1 FROM habit_events WHERE kind = 'birthday' AND detail = ?", (str(today.year),)).fetchone() is not None


def state() -> Dict[str, Any]:
    today = date.today()
    return {"birthday": get(), "today": is_today(today), "opened": opened(today) if is_today(today) else False, "age": age(today)}


def greeting() -> Optional[str]:
    if not is_today():
        return None
    a = age()
    return _tr("🎂 Alles Gute zum {a}. Geburtstag", a=a) if a else _tr("🎂 Alles Gute zum Geburtstag")


def open_gifts() -> Dict[str, Any]:
    today = date.today()
    if not is_today(today):
        raise habits.HabitError(_tr("Heute ist nicht Dein Geburtstag – die Geschenke warten noch. 🎁"))
    ts = datetime.now().astimezone().isoformat(timespec="seconds")
    gifts = [_tr("🌊 +{v0} m Geburtstags-Tiefe", v0=GIFT_METERS)]
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM habit_events WHERE kind = 'birthday' AND detail = ?", (str(today.year),)).fetchone():
            return {"status": "ok", "already": True, "gifts": [], "message": _tr("🎁 Die Geschenke sind schon ausgepackt – hab einen schönen Tag!")}
        conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'birthday', NULL, ?, ?, ?)",
                     (ts, today.isoformat(), GIFT_METERS, str(today.year)))
        if habits._add_chest(conn, _tr("geburtstag:{v0}", v0=today.year), "geburtstag", 3, today):
            gifts.append(_tr("🎁 eine legendäre Schatzkiste (dreimal antippen – vielleicht wird sie RAR!)"))
        stock = 0
        for e in conn.execute("SELECT kind FROM habit_events WHERE kind IN ('freezer_earned', 'freezer_used') ORDER BY id"):
            stock += 1 if e["kind"] == "freezer_earned" else -1
        if stock < habits.FREEZER_MAX:
            conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'freezer_earned', NULL, ?, 0, 'geburtstag')",
                         (ts, today.isoformat()))
            gifts.append(_tr("🧊 ein Streak-Freezer"))
        gifts.append(_tr("🎂 das Abzeichen „Geburtstagskind“"))
    a = age(today)
    return {"status": "ok", "already": False, "gifts": gifts,
            "message": ("🎂 " + config.hello(_tr("Alles Gute zum {a}. Geburtstag", a=a) if a else _tr("Alles Gute zum Geburtstag")) + "!") + "\n" + "\n".join(gifts)}
