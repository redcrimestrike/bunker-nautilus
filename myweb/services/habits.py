"""Gewohnheiten 2.0 – abhaken, Serien halten, abtauchen.

Jede Gewohnheit hat geplante Wochentage (z. B. Mo–Fr), beliebig viele Erinnerungszeiten und ein „Warum“.
Freie Tage brechen keine Serie. Abhaken geht für heute und gestern (ehrlich bleiben).

Spiel (Bunker-Nautilus-Welt):
  🌊 Tauchtiefe   Jeder erledigte Tag bringt Tiefenmeter: 10 m + 1 m je Serientag (höchstens +20).
                   Bonus: perfekter Tag (alles Geplante erledigt, ab 2 Gewohnheiten) +20 m, alles vor 12 Uhr +15 m,
                   perfekte Woche +100 m, Meilensteine (einmalig je Gewohnheit) extra.
  ⚓ Ränge        Schiffsjunge … Großadmiral (bei 11.000 m – so tief ist der Marianengraben).
  🧊 Freezer      Rettet einen verpassten Tag (gestern/vorgestern). Gibt es nur selten: bei den Serien-Meilensteinen
                   7, 30, 75, 150 und 365 Tage – je Gewohnheit nur einmal, höchstens 3 auf Vorrat.
  🏅 Abzeichen    für besondere Leistungen (erste Woche, Comeback, Frühaufsteher …).
  🧭 Expedition     Jeden Montag eine neue Wochenaufgabe (+150 m und eine epische Kiste).
  🎁 Schatzkisten  Manchmal beim Abhaken, sicher an Meilensteinen und für die Herausforderung. Vor dem Öffnen
                   dreimal antippen – jedes Tippen kann die Seltenheit steigern (Gewöhnlich → Selten → Episch →
                   Legendär → Rar). Drin: Tiefenmeter, manchmal ein Freezer und ein Fundstück für die Schatzkammer.
Tiefe und Serien werden immer aus dem Verlauf berechnet; Meilensteine, Herausforderungen und Freezer stehen als
Ereignisse in habit_events, Kisten in habit_chests (damit nichts doppelt vergeben wird).
"""
import hashlib
import random
import re
import unicodedata
from datetime import date, datetime, time as dtime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from database import get_db, meta_get, meta_set
from services.i18n import t as _tr
from utils import thousands

HISTORY_DAYS = 7
KEEP_DAYS = 3650                  # Verlauf bleibt (Tiefe wird daraus berechnet)
WEEKDAY_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
ALL_DAYS = "1234567"

MILESTONES = [7, 14, 30, 50, 75, 100, 150, 200, 365]
MILESTONE_BONUS = {7: 30, 14: 50, 30: 100, 50: 150, 75: 200, 100: 300, 150: 400, 200: 500, 365: 1000}
FREEZE_AT = (7, 30, 75, 150, 365)
FREEZER_MAX = 3
RESCUE_DAYS = 2                   # so viele Tage zurück lässt sich ein Freezer einsetzen
PERFECT_DAY_BONUS, EARLY_BONUS, PERFECT_WEEK_BONUS = 20, 15, 100

RANKS = [(0, "Schiffsjunge"), (100, "Matrose"), (300, "Obermatrose"), (600, "Bootsmann"), (1000, "Steuermann"),
         (1600, "Leutnant"), (2500, "Kapitänleutnant"), (4000, "Kapitän"), (6000, "Kommodore"), (8500, "Admiral"),
         (11000, "Großadmiral")]
ZONES = [(0, "Sonnenlichtzone", "☀️"), (200, "Dämmerzone", "🌅"), (1000, "Mitternachtszone", "🌑"),
         (4000, "Tiefseeebene", "🐙"), (6000, "Tiefseegraben", "🕳️"), (11000, "Marianengraben", "🏆")]

BADGES = [
    ("first", "🪝", "Erster Haken", "Die erste Gewohnheit abgehakt"),
    ("streak7", "🔥", "Eine Woche", "7 Tage Serie"),
    ("streak30", "🌋", "Ein Monat", "30 Tage Serie"),
    ("streak100", "💯", "Hundert", "100 Tage Serie"),
    ("perfect_day", "🌟", "Perfekter Tag", "An einem Tag alles Geplante erledigt (ab 2 Gewohnheiten)"),
    ("perfect_week", "👑", "Perfekte Woche", "Eine ganze Woche (Mo–So) alles erledigt"),
    ("early", "🌅", "Frühaufsteher", "Vor 7 Uhr etwas abgehakt"),
    ("night", "🦉", "Nachteule", "Nach 23 Uhr noch abgehakt – knapp, aber geschafft"),
    ("comeback", "🔄", "Comeback", "Nach einer gerissenen Serie wieder 7 Tage geschafft"),
    ("rescuer", "🧊", "Retter", "Zum ersten Mal einen Freezer eingesetzt"),
    ("collector", "🧰", "Volle Kühlbox", "3 Freezer gleichzeitig auf Vorrat"),
    ("abyss", "🐙", "Tiefseetaucher", "4.000 m Tiefe erreicht"),
    ("challenger", "🧭", "Expeditionsleiter", "Eine Expedition der Woche geschafft"),
    ("treasure", "💎", "Schatzjäger", "Eine legendäre oder rare Kiste geöffnet"),
    ("curator", "🏛️", "Kurator", "10 verschiedene Fundstücke in der Schatzkammer"),
    ("diver", "🤿", "Tiefseetaucher-Brevet", "7 Tauchgänge (alle Tagesaufgaben) in Folge"),
    ("advent", "🎄", "Adventstaucher", "Alle 24 Türchen des Adventkalenders geöffnet"),
    ("birthday", "🎂", "Geburtstagskind", "Am Geburtstag die Geschenke ausgepackt"),
]

# ---------- Schatzkisten ----------
# Seltenheit: Index 0 … 4 (Name, Farbe)
TIERS = [("Gewöhnlich", "#a3adb8"), ("Selten", "#3ea8ff"), ("Episch", "#b06bff"), ("Legendär", "#ffb52e"), ("Rar", "#ff3d6e")]
CHEST_NAMES = ["Gewöhnliche Kiste", "Seltene Kiste", "Epische Kiste", "Legendäre Kiste", "RARE KISTE"]
CHEST_TAPS = 3
UPGRADE = [0.32, 0.24, 0.16, 0.10]          # Chance pro Tippen, eine Stufe höher zu springen (je nach aktueller Stufe)
CHEST_METERS = [(15, 30), (40, 70), (90, 150), (200, 300), (400, 600)]
CHEST_FREEZER = [0.0, 0.0, 0.25, 0.6, 1.0]  # Chance auf einen Freezer
CHEST_CHANCE = 0.07                          # je Abhaken (einmal pro Gewohnheit und Tag ausgewürfelt)
PERFECT_CHEST_CHANCE = 0.2                   # perfekter Tag
MILESTONE_TIER = {7: 0, 14: 0, 30: 1, 50: 1, 75: 2, 100: 2, 150: 3, 200: 3, 365: 3}
SOURCES = {"zufall": "Zufallsfund", "perfekt": "Perfekter Tag", "meilenstein": "Meilenstein", "woche": "Expedition",
           "tauchgang": "Tauchgang", "advent": "Adventkalender", "geburtstag": "Geburtstag",
           "aufgabe": "Aufgabe erledigt", "highscore": "Highscore", "haushalt": "Haushaltsbuch", "notiz": "Notiz", "buch": "Bücher", "story": "Nautilus-Story"}
# Schatzkisten überall im Bunker: kleine Chance beim Erledigen von Dingen (fest je Eintrag – Hin- und Herklicken bringt nichts)
FIND_CHANCE = {"aufgabe": 0.10, "buch": 0.08, "haushalt": 0.06, "notiz": 0.05, "highscore": 0.06}
FIND_PER_DAY = 2                             # höchstens so viele solche Funde am Tag
ITEMS = [
    [("🐚", "Muschel"), ("🪸", "Korallenstück"), ("🦀", "Krebspanzer"), ("🪨", "Glatter Kiesel"), ("🌿", "Seegras"),
     ("🐟", "Silberne Schuppe")],
    [("🦪", "Auster"), ("⚓", "Kleiner Anker"), ("🧭", "Alter Kompass"), ("🍾", "Flaschenpost"), ("🪝", "Bronzehaken")],
    [("🦈", "Haizahn"), ("🗝️", "Rostiger Schlüssel"), ("🔭", "Messing-Fernrohr"), ("🏺", "Amphore")],
    [("🪙", "Golddublone"), ("🔱", "Dreizack"), ("👑", "Krone von Atlantis"), ("🫧", "Schwarze Perle")],
    [("🐉", "Schuppe des Seedrachen"), ("🌌", "Leuchtender Tiefseestein"), ("🐋", "Walgesang-Muschel")],
]
ITEMS_TOTAL = sum(len(t) for t in ITEMS)

# ---------- Wochen-Herausforderungen (jeden Montag eine neue) ----------
CHALLENGE_BONUS = 150
CHALLENGE_TIER = 2                            # epische Kiste
CHALLENGES = [
    ("perfect4", "🌟", "Vier perfekte Tage", "An 4 Tagen alles Geplante erledigen"),
    ("early3", "⏰", "Früher Vogel", "An 3 Tagen alles Geplante vor 12 Uhr erledigen"),
    ("gapless", "🛡️", "Lückenlos", "Die ganze Woche nichts Geplantes verpassen – ohne Freezer"),
    ("hooks", "🪝", "Hakenparade", "Diese Woche {target} Haken setzen"),
    ("dawn", "🌅", "Morgenmensch", "An 3 Tagen etwas vor 8 Uhr abhaken"),
    ("allball", "🔥", "Alle am Ball", "Jede Gewohnheit mindestens 4× (oder an all ihren geplanten Tagen)"),
]
CAL_WEEKS = 12
# Ereignisse, deren Meter zur Tauchtiefe zählen (Meilensteine, Expeditionen, Tauchgänge, Advent, Geburtstag)
DEPTH_KINDS = ("milestone", "challenge", "quest", "dive", "advent", "birthday")
# Expeditionen: zu jeder Wochenaufgabe eine kleine Geschichte
STORIES = {
    "perfect4": "Expedition zum Korallenturm: Vier ruhige Tauchtage – nur wer jeden Handgriff sitzt, findet den Eingang.",
    "early3": "Morgenexpedition: Im ersten Licht sind die Strömungen sanft. Wer früh abtaucht, kommt weiter.",
    "gapless": "Expedition ins Wrack der „Seeschlange“: Eine Woche ohne Lücke im Logbuch – sonst reißt die Leine.",
    "hooks": "Bergungsmission: Jeder Haken hält ein Stück Ladung. Genug Haken – und der Schatz kommt an die Oberfläche.",
    "dawn": "Expedition Morgenrot: Dreimal vor 8 Uhr unterwegs – dann zeigt sich der leuchtende Kalmar.",
    "allball": "Expedition Mannschaftsgeist: Jede Station an Bord muss arbeiten, damit die Nautilus tiefer kommt.",
}
CHEERS = ["Stark!", "Weiter so!", "Sauber!", "Läuft bei Dir!", "Das zählt!", "Tiefer geht's!", "Kurs gehalten!",
          "Bravo!", "Noch ein Ring am Rumpf!", "Nautilus ist stolz auf Dich!"]


class HabitError(ValueError):
    pass


# ---------- Hilfen ----------

def _split_emoji(text: str):
    """"💧 Wasser trinken" → ("💧", "Wasser trinken")."""
    text = " ".join(text.split())
    i = 0
    while i < len(text) and (unicodedata.category(text[i]) in ("So", "Sk", "Mn", "Cf") or text[i] == "️"):
        i += 1
    return text[:i].strip(), text[i:].strip()


def _norm(text: str) -> str:
    return re.sub(r"[^\wäöüß]+", " ", _split_emoji(text)[1].lower()).strip()


def _now() -> datetime:
    return datetime.now()


def _fmt_m(m: int) -> str:
    return thousands(m) + " m"


_DAY_WORDS = {"mo": 1, "di": 2, "mi": 3, "do": 4, "fr": 5, "sa": 6, "so": 7,
              "tu": 2, "we": 3, "th": 4, "su": 7}      # Englisch (mon, tue, wed, thu, fri, sat, sun)


def parse_days(text: str) -> str:
    """„Mo-Fr“, „Mo,Mi,Fr“, „Werktage“, „Wochenende“, „täglich“, leer → '1234567' usw."""
    t = (text or "").strip().lower()
    if not t or t in ("täglich", "taeglich", "jeden tag", "alle", "immer", "-", "daily", "every day", "always", "all"):
        return ALL_DAYS
    if re.fullmatch(r"[1-7]+", t):
        return "".join(sorted(set(t)))
    if t in ("werktags", "werktage", "wochentags", "unter der woche", "weekdays", "workdays"):
        return "12345"
    if t in ("wochenende", "am wochenende", "weekend", "weekends", "on weekends"):
        return "67"
    out = set()
    t = re.sub(r"\s+(?:bis|to)\s+", "-", t)
    for part in re.split(r"[,;/ ]+|\bund\b|\band\b", t):
        part = part.strip(" .")
        if not part:
            continue
        m = re.fullmatch(r"([a-zä]{2})[a-zä]*\s*(?:[-–]|bis|to)\s*([a-zä]{2})[a-zä]*", part)
        if m and m.group(1) in _DAY_WORDS and m.group(2) in _DAY_WORDS:
            a, b = _DAY_WORDS[m.group(1)], _DAY_WORDS[m.group(2)]
            rng = range(a, b + 1) if a <= b else list(range(a, 8)) + list(range(1, b + 1))
            out.update(rng)
        elif part[:2] in _DAY_WORDS:
            out.add(_DAY_WORDS[part[:2]])
        else:
            raise HabitError(_tr("Tag „{part}“ verstehe ich nicht – z. B. „Mo-Fr“, „Mo,Mi,Fr“ oder „täglich“.", part=part))
    if not out:
        return ALL_DAYS
    return "".join(str(d) for d in sorted(out))


def days_label(days: str) -> str:
    days = days or ALL_DAYS
    if days == ALL_DAYS:
        return _tr("täglich")
    if days == "12345":
        return _tr("Mo–Fr")
    if days == "67":
        return _tr("Sa+So")
    return ", ".join(_tr(WEEKDAY_SHORT[int(d) - 1]) for d in days)


def parse_reminders(text: str) -> str:
    """„7:30, 20 Uhr“ → '07:30,20:00' (höchstens 6 Zeiten)."""
    t = (text or "").strip().lower()
    if not t or t in ("keine", "kein", "nein", "-", "aus"):
        return ""
    times = set()
    for part in re.split(r"[,;/ ]+|\bund\b", t.replace("uhr", " ")):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?", part)
        if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
            raise HabitError(_tr("Uhrzeit „{part}“ verstehe ich nicht – z. B. „07:30, 20:00“.", part=part))
        times.add(f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}")
    if len(times) > 6:
        raise HabitError(_tr("Höchstens 6 Erinnerungen pro Gewohnheit."))
    return ",".join(sorted(times))


def _planned(h: Dict[str, Any], d: date) -> bool:
    return str(d.isoweekday()) in (h.get("days") or ALL_DAYS)


def _created(h: Dict[str, Any]) -> date:
    try:
        return date.fromisoformat(str(h["created_at"])[:10])
    except (KeyError, ValueError):
        return date.today()


# ---------- Anlegen, ändern, löschen ----------

def create(text: str, days: str = "", reminders: str = "", why: str = "") -> Dict[str, Any]:
    emoji, name = _split_emoji(text)
    if not name:
        raise HabitError(_tr("Bitte einen Namen angeben – z. B. „💧 Wasser trinken“"))
    if len(name) > 60:
        raise HabitError(_tr("Name zu lang (höchstens 60 Zeichen)"))
    existing = find(name)
    if existing and _norm(existing["name"]) == _norm(name):
        raise HabitError(_tr("„{name}“ gibt es schon.", name=name))
    d, r = parse_days(days), parse_reminders(reminders)
    with get_db() as conn:
        cur = conn.execute("INSERT INTO habits (name, emoji, created_at, days, reminders, why) VALUES (?, ?, ?, ?, ?, ?)",
                           (name, emoji[:8], _now().astimezone().isoformat(timespec="seconds"), d, r, (why or "").strip()[:140]))
    msg = _tr("Neue Gewohnheit: {v0}{name} – {v2}", v0=emoji + ' ' if emoji else '', name=name, v2=days_label(d))
    if r:
        msg += _tr(", Erinnerung {v0}", v0=r.replace(',', ', '))
    return {"status": "ok", "id": cur.lastrowid, "message": msg + _tr(". Auf geht's – der erste Meilenstein (🧊) wartet bei 7 Tagen!")}


def update(habit_id: int, days: Optional[str] = None, reminders: Optional[str] = None, why: Optional[str] = None,
           name: Optional[str] = None) -> Dict[str, Any]:
    fields, values = [], []
    if days is not None:
        fields.append("days = ?"); values.append(parse_days(days))
    if reminders is not None:
        fields.append("reminders = ?"); values.append(parse_reminders(reminders))
    if why is not None:
        fields.append("why = ?"); values.append(why.strip()[:140])
    if name is not None:
        emoji, nm = _split_emoji(name)
        if not nm:
            raise HabitError(_tr("Name darf nicht leer sein"))
        fields += ["name = ?", "emoji = ?"]; values += [nm[:60], emoji[:8]]
    if not fields:
        return {"status": "ok"}
    with get_db() as conn:
        if conn.execute(f"UPDATE habits SET {', '.join(fields)} WHERE id = ?", (*values, habit_id)).rowcount == 0:
            raise HabitError(_tr("Gewohnheit nicht gefunden"))
    return {"status": "ok", "message": _tr("Gespeichert ✓")}


def delete(habit_id: int) -> bool:
    with get_db() as conn:
        conn.execute("DELETE FROM habit_log WHERE habit_id = ?", (habit_id,))
        conn.execute("DELETE FROM habit_events WHERE habit_id = ? AND kind != 'freezer_used' AND kind != 'freezer_earned'", (habit_id,))
        return conn.execute("DELETE FROM habits WHERE id = ?", (habit_id,)).rowcount > 0


def find(text: str) -> Optional[Dict[str, Any]]:
    """Gewohnheit zum gesprochenen/geschriebenen Namen: genau, Anfang, Wortteil."""
    wanted = _norm(text)
    wanted = re.sub(r"\b(erledigt|gemacht|geschafft|fertig|heute|abhaken|ich habe|hab)\b", "", wanted).strip()
    if not wanted:
        return None
    with get_db() as conn:
        habits = [dict(r) for r in conn.execute("SELECT id, name, emoji FROM habits ORDER BY id")]
    for test in (lambda n: n == wanted, lambda n: n.startswith(wanted), lambda n: wanted in n,
                 lambda n: any(w in n.split() for w in wanted.split() if len(w) >= 3)):
        hits = [h for h in habits if test(_norm(h["name"]))]
        if hits:
            return hits[0]
    return None


# ---------- Verlauf lesen und auswerten ----------

def _load(conn=None) -> Tuple[List[Dict[str, Any]], Dict[int, Dict[date, Tuple[str, str]]], List[Dict[str, Any]]]:
    def run(c):
        hs = [dict(r) for r in c.execute("SELECT id, name, emoji, created_at, days, reminders, why FROM habits ORDER BY id")]
        log: Dict[int, Dict[date, Tuple[str, str]]] = {}
        for r in c.execute("SELECT habit_id, day, kind, at FROM habit_log"):
            log.setdefault(r["habit_id"], {})[date.fromisoformat(r["day"])] = (r["kind"] or "done", r["at"] or "")
        ev = [dict(r) for r in c.execute("SELECT id, ts, kind, habit_id, day, amount, detail FROM habit_events ORDER BY id")]
        ev += [{"kind": "chest", "id": r["id"], "key": r["key"], "ts": r["ts"], "day": r["day"], "source": r["source"],
                "tier_start": r["tier_start"], "opened_at": r["opened_at"], "tier": r["tier"], "reward_m": r["reward_m"],
                "freezer": r["freezer"], "item": r["item"]}
               for r in c.execute("SELECT * FROM habit_chests ORDER BY id")]
        return hs, log, ev
    if conn is not None:
        return run(conn)
    with get_db() as c:
        return run(c)


def _timeline(h: Dict[str, Any], log: Dict[date, Tuple[str, str]], today: date) -> Dict[str, Any]:
    """Serie, Rekord, Tiefe und Rettungsmöglichkeit einer Gewohnheit aus ihrem Verlauf."""
    start = min([_created(h)] + list(log.keys()))
    run = best = xp = 0
    broke_once = comeback = False
    missed: Dict[date, int] = {}          # verpasster geplanter Tag → Serie, die dort gerissen ist
    d = start
    while d <= today:
        kind = log.get(d, ("", ""))[0]
        if kind == "done":
            run += 1
            xp += 10 + min(run - 1, 20)
            if broke_once and run >= 7:
                comeback = True
        elif kind == "freeze":
            pass
        elif _planned(h, d) and d != today:
            if run:
                missed[d] = run
                broke_once = True
            run = 0
        best = max(best, run)
        d += timedelta(days=1)
    rescue = None
    for back in range(1, RESCUE_DAYS + 1):
        day = today - timedelta(days=back)
        if day in missed and missed[day] >= 1:
            rescue = {"day": day.isoformat(), "streak": missed[day], "label": "gestern" if back == 1 else "vorgestern"}
            break
    nxt = next((m for m in MILESTONES if m > run), None)
    prev = max([0] + [m for m in MILESTONES if m <= run])
    flame = 0 if not run else 1 if run < 7 else 2 if run < 30 else 3 if run < 100 else 4
    return {"streak": run, "best": best, "xp": xp, "comeback": comeback, "rescue": rescue, "flame": flame,
            "ms_progress": round((run - prev) * 100 / (nxt - prev)) if nxt else 100,
            "next_milestone": nxt, "to_next": (nxt - run) if nxt else None,
            "next_freezer": next((m for m in FREEZE_AT if m > run), None)}


def _bonus_xp(habits: List[Dict[str, Any]], log: Dict[int, Dict[date, Tuple[str, str]]], today: date) -> Dict[str, Any]:
    """Tagesmissionen: perfekter Tag, alles vor 12 Uhr, perfekte Wochen – aus dem Verlauf berechnet."""
    if not habits:
        return {"xp": 0, "perfect_days": 0, "early_days": 0, "perfect_weeks": 0, "perfect_dates": set()}
    first = min(min([_created(h)] + list(log.get(h["id"], {}).keys())) for h in habits)
    xp = perfect_days = early_days = perfect_weeks = 0
    perfect_dates = set()
    d = first
    while d <= today:
        planned = [h for h in habits if _planned(h, d) and _created(h) <= d]
        if len(planned) >= 2:
            entries = [log.get(h["id"], {}).get(d) for h in planned]
            if all(e and e[0] == "done" for e in entries):
                xp += PERFECT_DAY_BONUS
                perfect_days += 1
                perfect_dates.add(d)
                if all(e[1] and e[1][:5] < "12:00" for e in entries):
                    xp += EARLY_BONUS
                    early_days += 1
        d += timedelta(days=1)
    # perfekte Wochen (Mo–So, abgeschlossen): an jedem Tag mit Geplantem alles erledigt oder per Freezer überbrückt
    monday = first - timedelta(days=first.weekday())
    while monday + timedelta(days=6) < today:
        ok, any_planned = True, False
        for i in range(7):
            day = monday + timedelta(days=i)
            for h in habits:
                if _planned(h, day) and _created(h) <= day:
                    any_planned = True
                    e = log.get(h["id"], {}).get(day)
                    if not e:
                        ok = False
        if ok and any_planned and monday >= first:
            xp += PERFECT_WEEK_BONUS
            perfect_weeks += 1
        monday += timedelta(days=7)
    return {"xp": xp, "perfect_days": perfect_days, "early_days": early_days, "perfect_weeks": perfect_weeks,
            "perfect_dates": perfect_dates}


def _inventory(events: List[Dict[str, Any]]) -> Tuple[int, int]:
    """(Freezer jetzt, höchster Vorrat je)"""
    stock = top = 0
    for e in events:
        if e["kind"] == "freezer_earned":
            stock += 1
        elif e["kind"] == "freezer_used":
            stock -= 1
        top = max(top, stock)
    return max(0, min(stock, FREEZER_MAX)), top


def _rank(depth: int) -> Dict[str, Any]:
    idx = max(i for i, (m, _) in enumerate(RANKS) if depth >= m)
    cur_m, name = RANKS[idx]
    nxt = RANKS[idx + 1] if idx + 1 < len(RANKS) else None
    zone = [z for z in ZONES if depth >= z[0]][-1]
    progress = 100 if not nxt else round((depth - cur_m) * 100 / (nxt[0] - cur_m))
    return {"rank": _tr(name), "rank_no": idx + 1, "next_rank": _tr(nxt[1]) if nxt else None, "next_at": nxt[0] if nxt else None,
            "to_next": (nxt[0] - depth) if nxt else 0, "progress": progress, "zone": _tr(zone[1]), "zone_icon": zone[2]}


# ---------- Wochen-Herausforderung ----------

def _week_key(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def _challenge_def(d: date):
    y, w, _ = d.isocalendar()
    return CHALLENGES[(y * 53 + w) % len(CHALLENGES)]     # aufeinanderfolgende Wochen sind immer verschieden


def _challenge(habits: List[Dict[str, Any]], log: Dict[int, Dict[date, Tuple[str, str]]], today: date) -> Optional[Dict[str, Any]]:
    """Stand der Herausforderung dieser Woche – aus dem Verlauf berechnet."""
    if not habits:
        return None
    key, icon, title, text = _challenge_def(today)
    monday = today - timedelta(days=today.weekday())
    week = [monday + timedelta(days=i) for i in range(7)]
    past = [d for d in week if d <= today]
    days_left = 6 - today.weekday()                   # Tage nach heute

    def planned(d):
        return [h for h in habits if _planned(h, d) and _created(h) <= d]

    def entry(h, d):
        return log.get(h["id"], {}).get(d)

    def full(d):
        p = planned(d)
        return bool(p) and all((entry(h, d) or ("", ""))[0] == "done" for h in p)

    def early(d):
        return full(d) and all((entry(h, d)[1] or "99")[:5] < "12:00" for h in planned(d))

    lost = False
    if key == "perfect4":
        target, cur = 4, sum(1 for d in past if full(d))
        lost = cur + days_left + (0 if full(today) else 1) < target
    elif key == "early3":
        target, cur = 3, sum(1 for d in past if early(d))
        lost = cur + days_left + (0 if early(today) else 1) < target
    elif key == "gapless":
        target = 7
        ok = [d for d in past if not planned(d) or full(d)]
        cur = len(ok)
        lost = any(d < today and d not in ok for d in past)
    elif key == "hooks":
        slots = sum(len(planned(d)) for d in week)
        target = max(3, round(slots * 0.85))
        cur = sum(1 for d in past for h in habits if (entry(h, d) or ("", ""))[0] == "done")
        left_slots = sum(len(planned(d)) for d in week if d > today) + sum(
            1 for h in planned(today) if (entry(h, today) or ("", ""))[0] != "done")
        lost = cur + left_slots < target
        text = text.format(target=target)
    elif key == "dawn":
        target = 3
        cur = sum(1 for d in past if any((entry(h, d) or ("", ""))[0] == "done" and (entry(h, d)[1] or "99")[:5] < "08:00"
                                         for h in habits))
        lost = cur + days_left + 1 < target
    else:   # allball
        target = len(habits)
        cur = 0
        for h in habits:
            need = min(4, sum(1 for d in week if _planned(h, d) and _created(h) <= d))
            got = sum(1 for d in past if (entry(h, d) or ("", ""))[0] == "done")
            cur += 1 if got >= need else 0
    cur = min(cur, target)
    done = cur >= target
    return {"key": key, "week": _week_key(today), "icon": icon, "title": _tr(title), "text": _tr(text), "cur": cur, "target": target,
            "story": _tr(STORIES.get(key, "")),
            "percent": round(cur * 100 / target) if target else 100, "done": done, "lost": lost and not done,
            "days_left": days_left + 1, "bonus": CHALLENGE_BONUS, "tier_name": _tr(TIERS[CHALLENGE_TIER][0])}


def next_challenge(today: Optional[date] = None) -> Dict[str, str]:
    key, icon, title, text = _challenge_def((today or date.today()) + timedelta(days=7))
    return {"icon": icon, "title": title, "text": text.replace("{target} ", "viele ").replace("{target}", "viele")}


# ---------- Tiefe zu einem Stichtag (für den Wochenrückblick) ----------

def _depth(habits, log, events, day: date) -> int:
    lines = {h["id"]: _timeline(h, {d: e for d, e in log.get(h["id"], {}).items() if d <= day}, day) for h in habits}
    bonus = _bonus_xp(habits, log, day)
    extra = sum(int(e.get("amount") or 0) for e in events
                if e["kind"] in DEPTH_KINDS and (e.get("day") or "") <= day.isoformat())
    chests = sum(int(e["reward_m"] or 0) for e in events
                 if e["kind"] == "chest" and e["opened_at"] and e["opened_at"][:10] <= day.isoformat())
    return sum(x["xp"] for x in lines.values()) + bonus["xp"] + extra + chests


# ---------- Verlaufs-Kalender ----------

def _calendar(h: Dict[str, Any], days: Dict[date, Tuple[str, str]], today: date) -> Tuple[List[Dict[str, Any]], Optional[int]]:
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=CAL_WEEKS - 1)
    created = _created(h)
    first = min([created] + list(days.keys()))
    weeks, hit, miss = [], 0, 0
    for w in range(CAL_WEEKS):
        monday = start + timedelta(weeks=w)
        cells = []
        for i in range(7):
            d = monday + timedelta(days=i)
            kind = days.get(d, ("", ""))[0]
            if d > today:
                st = "future"
            elif kind == "done":
                st = "done"
            elif kind == "freeze":
                st = "freeze"
            elif d < first:
                st = "none"
            elif not _planned(h, d):
                st = "free"
            elif d == today:
                st = "open"
            else:
                st = "miss"
            hit += st in ("done", "freeze")
            miss += st == "miss"
            label = {"done": _tr("erledigt"), "freeze": _tr("mit Freezer gerettet"), "miss": _tr("verpasst"), "free": _tr("frei"),
                     "open": _tr("heute offen"), "future": "", "none": _tr("noch nicht angelegt")}[st]
            cells.append({"s": st, "t": f"{_tr(WEEKDAY_SHORT[i])} {d:%d.%m.}" + (f" – {label}" if label else "")})
        month = ""
        for i in range(7):
            d = monday + timedelta(days=i)
            if d.day == 1 or (w == 0 and i == 0):
                month = ["Jän", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"][d.month - 1]
        weeks.append({"month": month, "cells": cells})
    quote = round(hit * 100 / (hit + miss)) if hit + miss else None
    # Wochen vor dem Anlegen weglassen (leere Kästchen verwirren), aber mindestens 6 Spalten zeigen
    while len(weeks) > 6 and all(c["s"] == "none" for c in weeks[0]["cells"]):
        weeks.pop(0)
    if weeks and not weeks[0]["month"]:
        first_monday = today - timedelta(days=today.weekday()) - timedelta(weeks=len(weeks) - 1)
        weeks[0]["month"] = ["Jän", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"][first_monday.month - 1]
    return weeks, quote


# ---------- Schatzkisten ----------

def _salt() -> str:
    s = meta_get("habit_chest_salt")
    if not s:
        s = hashlib.sha256(str(random.SystemRandom().random()).encode()).hexdigest()[:16]
        meta_set("habit_chest_salt", s)
    return s


def _roll(key: str) -> float:
    """Fester Würfelwurf je Schlüssel – Ab- und wieder Anhaken würfelt nicht neu."""
    return random.Random(f"{_salt()}:{key}").random()


def _add_chest(conn, key: str, source: str, tier: int, day: date) -> bool:
    cur = conn.execute("INSERT OR IGNORE INTO habit_chests (key, ts, day, source, tier_start) VALUES (?, ?, ?, ?, ?)",
                       (key, _now().astimezone().isoformat(timespec="seconds"), day.isoformat(), source, tier))
    return cur.rowcount > 0


def maybe_chest(source: str, key: str) -> Optional[str]:
    """Kleine Chance auf eine Schatzkiste beim Erledigen (Aufgabe, Ausgabe, Notiz, Buch). Gibt die Meldung zurück oder None.
    Ob es klappt, steht je Eintrag fest (gleicher Schlüssel → gleiches Ergebnis), höchstens FIND_PER_DAY am Tag."""
    chance = FIND_CHANCE.get(source)
    if not chance:
        return None
    rng = random.Random(f"fund:{key}")
    if rng.random() >= chance:
        return None
    roll = rng.random()
    tier = 2 if roll < 0.05 else 1 if roll < 0.30 else 0
    today = date.today()
    try:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            n = conn.execute("SELECT COUNT(*) AS n FROM habit_chests WHERE day = ? AND source IN (%s)"
                             % ",".join("?" * len(FIND_CHANCE)), (today.isoformat(), *FIND_CHANCE)).fetchone()["n"]
            if n >= FIND_PER_DAY or not _add_chest(conn, f"{source}:{key}", source, tier, today):
                return None
    except Exception:
        return None
    return _tr("🎁 Glück gehabt – eine Schatzkiste ({v0})! Sie wartet bei den Gewohnheiten.", v0=_tr(TIERS[tier][0]))


def _item(code: str) -> Optional[Dict[str, Any]]:
    try:
        t, i = (int(x) for x in code.split(":"))
        icon, name = ITEMS[t][i]
        return {"icon": icon, "name": _tr(name), "tier": t, "tier_name": _tr(TIERS[t][0]), "color": TIERS[t][1]}
    except (ValueError, IndexError):
        return None


def _chest_view(e: Dict[str, Any]) -> Dict[str, Any]:
    t = e["tier"] if e["tier"] is not None else e["tier_start"]
    label = _tr(SOURCES.get(e["source"], "Fund"))
    if e["source"] == "meilenstein":
        label += " " + e["key"].rsplit(":", 1)[-1]
    return {"id": e["id"], "tier": t, "tier_name": _tr(TIERS[t][0]), "color": TIERS[t][1], "source_label": label,
            "day": e["day"]}


def _treasury(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    for e in events:
        if e["kind"] == "chest" and e["item"]:
            counts[e["item"]] = counts.get(e["item"], 0) + 1
    tiers = []
    for t, items in enumerate(ITEMS):
        tiers.append({"name": _tr(TIERS[t][0]), "color": TIERS[t][1], "tier": t,
                      "list": [{"icon": icon, "name": name, "count": counts.get(f"{t}:{i}", 0)} for i, (icon, name) in enumerate(items)]})
    opened = [e for e in events if e["kind"] == "chest" and e["opened_at"]]
    return {"tiers": tiers, "found": len(counts), "total": ITEMS_TOTAL, "opened": len(opened),
            "best": max((e["tier"] for e in opened), default=-1)}


def open_chest(chest_id: int) -> Dict[str, Any]:
    """Kiste öffnen: drei Tipp-Würfe (jeder kann die Seltenheit steigern), dann der Inhalt."""
    rng = random.SystemRandom()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM habit_chests WHERE id = ?", (chest_id,)).fetchone()
        if not row:
            raise HabitError(_tr("Kiste nicht gefunden"))
        row = dict(row)
        if not row["opened_at"]:
            tier = row["tier_start"]
            steps = [tier]
            for _ in range(CHEST_TAPS):
                if tier < len(TIERS) - 1 and rng.random() < UPGRADE[tier]:
                    tier += 1
                steps.append(tier)
            lo, hi = CHEST_METERS[tier]
            meters = rng.randint(lo // 5, hi // 5) * 5
            freezer = 0
            if rng.random() < CHEST_FREEZER[tier]:
                stock = 0
                for e in conn.execute("SELECT kind FROM habit_events WHERE kind IN ('freezer_earned', 'freezer_used') ORDER BY id"):
                    stock += 1 if e["kind"] == "freezer_earned" else -1
                if stock < FREEZER_MAX:
                    freezer = 1
                    conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'freezer_earned', NULL, ?, 0, 'kiste')",
                                 (_now().astimezone().isoformat(timespec="seconds"), date.today().isoformat()))
                else:
                    meters += 100
            item = f"{tier}:{rng.randrange(len(ITEMS[tier]))}"
            row.update(opened_at=_now().astimezone().isoformat(timespec="seconds"), tier=tier,
                       steps=",".join(map(str, steps)), reward_m=meters, freezer=freezer, item=item)
            conn.execute("UPDATE habit_chests SET opened_at = ?, tier = ?, steps = ?, reward_m = ?, freezer = ?, item = ? WHERE id = ?",
                         (row["opened_at"], tier, row["steps"], meters, freezer, item, chest_id))
            ev = [dict(r) for r in conn.execute("SELECT item FROM habit_chests WHERE item = ? AND id != ?", (item, chest_id))]
            new_item = not ev
        else:
            new_item = False
    it = _item(row["item"])
    t = row["tier"]
    msg = _tr("{v0}! +{v1} Tiefe", v0=_tr(CHEST_NAMES[t]), v1=_fmt_m(row['reward_m']))
    if row["freezer"]:
        msg += _tr(" · 🧊 ein Streak-Freezer")
    if it:
        msg += _tr(" · Fundstück: {v0} {v1}", v0=it['icon'], v1=it['name']) + (" (neu!)" if new_item else "")
    return {"status": "ok", "id": chest_id, "steps": [int(x) for x in row["steps"].split(",") if x != ""],
            "tier": t, "tier_name": _tr(TIERS[t][0]), "color": TIERS[t][1], "tiers": [{"name": _tr(n), "color": c} for n, c in TIERS],
            "meters": row["reward_m"], "freezer": bool(row["freezer"]), "item": it, "new_item": new_item, "message": msg}


def _roll_chests(habit_id: int, day: date) -> List[str]:
    """Nach dem Abhaken (heute): manchmal eine Zufallskiste, bei perfektem Tag manchmal eine seltene."""
    news = []
    st = state(award=False)
    with get_db() as conn:
        if _roll(f"zufall:{habit_id}:{day}") < CHEST_CHANCE and _add_chest(conn, f"zufall:{habit_id}:{day}", "zufall", 0, day):
            news.append(_tr("🎁 Du hast eine Schatzkiste gefunden! Öffne sie im Dashboard."))
        if (st["planned"] >= 2 and st["done"] == st["planned"] and _roll(f"perfekt:{day}") < PERFECT_CHEST_CHANCE
                and _add_chest(conn, f"perfekt:{day}", "perfekt", 1, day)):
            news.append(_tr("🎁 Perfekter Tag – dafür gibt's eine seltene Schatzkiste!"))
    return news


def week_review(today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """Zahlen für den Wochenrückblick (Montag bis heute)."""
    today = today or date.today()
    habits, log, events = _load()
    if not habits:
        return None
    monday = today - timedelta(days=today.weekday())
    hit = planned = 0
    for h in habits:
        for i in range((today - monday).days + 1):
            d = monday + timedelta(days=i)
            ok = (log.get(h["id"], {}).get(d) or ("", ""))[0] in ("done", "freeze")
            if _planned(h, d) and _created(h) <= d and (d < today or ok):   # heute zählt erst, wenn erledigt
                planned += 1
                hit += ok
    gained = _depth(habits, log, events, today) - _depth(habits, log, events, monday - timedelta(days=1))
    chests = [e for e in events if e["kind"] == "chest" and e["day"] >= monday.isoformat()]
    return {"quote": round(hit * 100 / planned) if planned else None, "hit": hit, "planned": planned, "gained": gained,
            "chests": len(chests), "challenge": _challenge(habits, log, today), "next": next_challenge(today)}


# ---------- Spielstand ----------

def _award(conn, habits: List[Dict[str, Any]], lines: Dict[int, Dict[str, Any]], events: List[Dict[str, Any]],
           challenge: Optional[Dict[str, Any]] = None) -> List[str]:
    """Neue Meilensteine vergeben (einmalig je Gewohnheit), Freezer bei den seltenen Meilensteinen,
    Schatzkisten an Meilensteinen und die Belohnung der Wochen-Herausforderung."""
    got = {(e["habit_id"], e["detail"]) for e in events if e["kind"] == "milestone"}
    stock, _ = _inventory(events)
    news, ts = [], _now().astimezone().isoformat(timespec="seconds")
    for h in habits:
        streak = lines[h["id"]]["streak"]
        for m in MILESTONES:
            if streak < m or (h["id"], str(m)) in got:
                continue
            bonus = MILESTONE_BONUS[m]
            conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'milestone', ?, ?, ?, ?)",
                         (ts, h["id"], date.today().isoformat(), bonus, str(m)))
            events.append({"kind": "milestone", "habit_id": h["id"], "detail": str(m), "amount": bonus})
            news.append(_tr("🏅 Meilenstein {m} Tage bei „{v1}“! +{v2}", m=m, v1=h['name'], v2=_fmt_m(bonus)))
            tier = MILESTONE_TIER.get(m, 0)
            if _add_chest(conn, f"meilenstein:{h['id']}:{m}", "meilenstein", tier, date.today()):
                news.append(_tr("🎁 Dazu gibt's eine Schatzkiste ({v0}) – öffne sie im Dashboard!", v0=_tr(TIERS[tier][0])))
            if m in FREEZE_AT:
                if stock < FREEZER_MAX:
                    conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'freezer_earned', ?, ?, 0, ?)",
                                 (ts, h["id"], date.today().isoformat(), str(m)))
                    events.append({"kind": "freezer_earned", "habit_id": h["id"], "detail": str(m), "amount": 0})
                    stock += 1
                    news.append(_tr("🧊 Du hast einen Streak-Freezer verdient! Vorrat: {stock}/{v1}", stock=stock, v1=FREEZER_MAX))
                else:
                    conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'milestone', ?, ?, ?, ?)",
                                 (ts, h["id"], date.today().isoformat(), 75, f"{m}-voll"))
                    events.append({"kind": "milestone", "habit_id": h["id"], "detail": f"{m}-voll", "amount": 75})
                    news.append(_tr("🧰 Kühlbox voll (3/3) – statt Freezer gibt's +75 m"))
    if challenge and challenge["done"] and not any(e["kind"] == "challenge" and e["detail"] == challenge["week"] for e in events):
        conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'challenge', NULL, ?, ?, ?)",
                     (ts, date.today().isoformat(), CHALLENGE_BONUS, challenge["week"]))
        events.append({"kind": "challenge", "habit_id": None, "detail": challenge["week"], "amount": CHALLENGE_BONUS,
                       "day": date.today().isoformat()})
        _add_chest(conn, f"woche:{challenge['week']}", "woche", CHALLENGE_TIER, date.today())
        news.append(_tr("🧭 Expedition der Woche „{v0}“ geschafft! +{v1} und eine 🎁 epische Schatzkiste!", v0=challenge['title'], v1=_fmt_m(CHALLENGE_BONUS)))
    return news


def state(award: bool = True) -> Dict[str, Any]:
    """Alles für Dashboard, Kurzbefehle und Erinnerungen – berechnet aus dem Verlauf."""
    today = date.today()
    with get_db() as conn:
        habits, log, events = _load(conn)
        lines = {h["id"]: _timeline(h, log.get(h["id"], {}), today) for h in habits}
        challenge = _challenge(habits, log, today)
        news = _award(conn, habits, lines, events, challenge) if award else []
        if news:   # neue Kisten mitnehmen
            events = [e for e in events if e["kind"] != "chest"] + [
                {"kind": "chest", **dict(r)} for r in conn.execute("SELECT * FROM habit_chests ORDER BY id")]
    bonus = _bonus_xp(habits, log, today)
    milestone_xp = sum(int(e.get("amount") or 0) for e in events if e["kind"] in DEPTH_KINDS)
    chest_xp = sum(int(e["reward_m"] or 0) for e in events if e["kind"] == "chest" and e["opened_at"])
    depth = sum(line["xp"] for line in lines.values()) + bonus["xp"] + milestone_xp + chest_xp
    stock, top = _inventory(events)
    week = [today - timedelta(days=i) for i in range(HISTORY_DAYS - 1, -1, -1)]
    rows = []
    for h in habits:
        days = log.get(h["id"], {})
        line = lines[h["id"]]
        entry = days.get(today)
        planned_today = _planned(h, today)
        h.update(line)
        h["today"] = bool(entry and entry[0] == "done")
        h["planned"] = planned_today
        h["days"] = h.get("days") or ALL_DAYS
        h["days_label"] = days_label(h["days"])
        h["reminder_list"] = [t for t in (h.get("reminders") or "").split(",") if t]
        h["at_risk"] = planned_today and not h["today"] and line["streak"] >= 1
        h["last30"] = sum(1 for d, e in days.items() if e[0] == "done" and (today - d).days < 30)
        h["week"] = [{"day": d.isoformat(), "label": _tr(WEEKDAY_SHORT[d.weekday()]),
                      "state": (days.get(d, ("", ""))[0] or ("open" if _planned(h, d) else "free")),
                      "done": days.get(d, ("", ""))[0] == "done", "frozen": days.get(d, ("", ""))[0] == "freeze",
                      "planned": _planned(h, d), "today": d == today,
                      "editable": (today - d).days <= 1} for d in week]
        h["calendar"], h["quote"] = _calendar(h, days, today)
        rows.append(h)
    planned = [h for h in rows if h["planned"]]
    done_today = [h for h in planned if h["today"]]
    treasury = _treasury(events)
    achieved = _badges(rows, bonus, depth, events, top, log, treasury)
    now = _now()
    missions = []
    if len(planned) >= 2:
        missions.append({"icon": "🌟", "label": _tr("Perfekter Tag – alles Geplante erledigt"), "bonus": PERFECT_DAY_BONUS,
                         "done": len(done_today) == len(planned)})
        early_ok = len(done_today) == len(planned) and all(log.get(h["id"], {}).get(today, ("", ""))[1][:5] < "12:00" for h in planned)
        missions.append({"icon": "⏰", "label": _tr("Alles vor 12 Uhr"), "bonus": EARLY_BONUS, "done": early_ok,
                         "lost": not early_ok and now.time() >= dtime(12, 0)})
    rescues = [{"habit_id": h["id"], "name": h["name"], "emoji": h["emoji"], **h["rescue"]} for h in rows if h["rescue"]]
    return {
        "habits": rows, "planned": len(planned), "done": len(done_today),
        "depth": depth, "depth_label": _fmt_m(depth), **_rank(depth),
        "freezers": stock, "freezer_max": FREEZER_MAX, "rescues": rescues if stock else [],
        "rescues_any": rescues, "missions": missions, "badges": achieved, "news": news,
        "perfect_days": bonus["perfect_days"], "perfect_weeks": bonus["perfect_weeks"],
        "challenge": challenge, "chests": [_chest_view(e) for e in events if e["kind"] == "chest" and not e["opened_at"]],
        "treasury": treasury, "tiers": [{"name": n, "color": c} for n, c in TIERS],
    }


def _badges(rows, bonus, depth, events, top_stock, log, treasury) -> List[Dict[str, Any]]:
    have = set()
    if any(e[0] == "done" for days in log.values() for e in days.values()):
        have.add("first")
    best = max((h["best"] for h in rows), default=0)
    for n, key in ((7, "streak7"), (30, "streak30"), (100, "streak100")):
        if best >= n:
            have.add(key)
    if bonus["perfect_days"]:
        have.add("perfect_day")
    if bonus["perfect_weeks"]:
        have.add("perfect_week")
    times = [e[1][:5] for days in log.values() for e in days.values() if e[0] == "done" and e[1]]
    if any(t < "07:00" for t in times):
        have.add("early")
    if any(t >= "23:00" for t in times):
        have.add("night")
    if any(h["comeback"] for h in rows):
        have.add("comeback")
    if any(e["kind"] == "freezer_used" for e in events):
        have.add("rescuer")
    if top_stock >= FREEZER_MAX:
        have.add("collector")
    if depth >= 4000:
        have.add("abyss")
    if any(e["kind"] == "challenge" for e in events):
        have.add("challenger")
    if treasury["best"] >= 3:
        have.add("treasure")
    if treasury["found"] >= 10:
        have.add("curator")
    if any(e["kind"] == "birthday" for e in events):
        have.add("birthday")
    if sum(1 for e in events if e["kind"] == "advent" and str(e.get("detail", "")).startswith(str(date.today().year))) >= 24:
        have.add("advent")
    dives = sorted({e.get("day") for e in events if e["kind"] == "dive" and e.get("day")})
    run = best = 0
    prev = None
    for d in dives:
        cur = date.fromisoformat(d)
        run = run + 1 if prev is not None and (cur - prev).days == 1 else 1
        best, prev = max(best, run), cur
    if best >= 7:
        have.add("diver")
    return [{"key": k, "icon": i, "name": _tr(n), "text": _tr(t), "have": k in have} for k, i, n, t in BADGES]


def list_habits() -> List[Dict[str, Any]]:
    """Kompatibel zu früher: Liste der Gewohnheiten mit today, streak, best, last30, week (+ neue Felder)."""
    return state(award=False)["habits"]


def today_planned() -> List[Dict[str, Any]]:
    return [h for h in list_habits() if h["planned"]]


def open_today() -> List[Dict[str, Any]]:
    return [h for h in list_habits() if h["planned"] and not h["today"]]


# ---------- Abhaken und Freezer ----------

def set_done(habit_id: int, day: Optional[date] = None, done: bool = True) -> List[str]:
    """Abhaken (heute oder gestern). Gibt neue Belohnungen zurück (Meilensteine, Freezer)."""
    today = date.today()
    day = day or today
    if day > today:
        raise HabitError(_tr("Die Zukunft kann man noch nicht abhaken. 😉"))
    if (today - day).days > 1:
        raise HabitError(_tr("Nachtragen geht nur für gestern – ehrlich bleiben. 😉 Für verpasste Tage gibt es Streak-Freezer."))
    with get_db() as conn:
        if not conn.execute("SELECT 1 FROM habits WHERE id = ?", (habit_id,)).fetchone():
            raise HabitError(_tr("Gewohnheit nicht gefunden"))
        if done:
            at = _now().strftime("%H:%M") if day == today else ""      # nachgetragen: Uhrzeit unbekannt
            conn.execute("INSERT INTO habit_log (habit_id, day, kind, at) VALUES (?, ?, 'done', ?) "
                         "ON CONFLICT(habit_id, day) DO UPDATE SET kind = 'done', at = excluded.at", (habit_id, day.isoformat(), at))
        else:
            conn.execute("DELETE FROM habit_log WHERE habit_id = ? AND day = ? AND kind = 'done'", (habit_id, day.isoformat()))
    if not done:
        return []
    news = state(award=True)["news"]
    if day == today:
        news += _roll_chests(habit_id, day)
    return news


def use_freezer(habit_id: Optional[int] = None, day: Optional[date] = None) -> Dict[str, Any]:
    """Einen verpassten Tag (gestern/vorgestern) mit einem Freezer überbrücken – rettet die Serie."""
    st = state(award=False)
    if st["freezers"] <= 0:
        raise HabitError(_tr("Keine Streak-Freezer auf Vorrat. Die gibt es bei den Meilensteinen 7, 30, 75, 150 und 365 Tage."))
    cands = st["rescues_any"]
    if habit_id is not None:
        cands = [c for c in cands if c["habit_id"] == habit_id]
    if day is not None:
        cands = [c for c in cands if c["day"] == day.isoformat()]
    if not cands:
        raise HabitError(_tr("Da gibt es nichts zu retten – keine Serie ist in den letzten zwei Tagen gerissen. 💪"))
    c = max(cands, key=lambda c: c["streak"])
    ts = _now().astimezone().isoformat(timespec="seconds")
    with get_db() as conn:
        conn.execute("INSERT INTO habit_log (habit_id, day, kind, at) VALUES (?, ?, 'freeze', '') "
                     "ON CONFLICT(habit_id, day) DO UPDATE SET kind = 'freeze'", (c["habit_id"], c["day"]))
        conn.execute("INSERT INTO habit_events (ts, kind, habit_id, day, amount, detail) VALUES (?, 'freezer_used', ?, ?, 0, '')",
                     (ts, c["habit_id"], c["day"]))
    after = state(award=True)
    h = next(x for x in after["habits"] if x["id"] == c["habit_id"])
    msg = (_tr("🧊 Serie gerettet! {v0}{v1}: {v2} ist überbrückt – 🔥 {v3} {v4}. Freezer übrig: {v5}/{v6}.", v0=c['emoji'] + ' ' if c['emoji'] else '', v1=c['name'], v2=c['label'], v3=h['streak'], v4=_tr('Tag') if h['streak'] == 1 else _tr('Tage'), v5=after['freezers'], v6=FREEZER_MAX))
    if h["planned"] and not h["today"]:
        msg += _tr(" Jetzt heute abhaken, damit sie weiterläuft!")
    return {"status": "ok", "message": msg, "news": after["news"]}


def check(habit_id: int) -> Dict[str, Any]:
    """Heute abhaken – mit Belohnungs-Antwort (Tiefe, Serie, Meilensteine, Rang)."""
    before = state(award=False)
    news = set_done(habit_id)
    after = state(award=False)
    h = next(x for x in after["habits"] if x["id"] == habit_id)
    gained = after["depth"] - before["depth"]
    cheer = _tr(CHEERS[(date.today().toordinal() + habit_id + h["streak"]) % len(CHEERS)])
    msg = (_tr("{v0}{v1} erledigt! {cheer} 🔥 {v3} {v4} in Folge", v0=h['emoji'] + ' ' if h['emoji'] else '', v1=h['name'], cheer=cheer, v3=h['streak'], v4=_tr('Tag') if h['streak'] == 1 else _tr('Tage')) + (_tr(" · +{v0} Tiefe", v0=_fmt_m(gained)) if gained > 0 else "") + ".")
    extras = list(news)
    hb = next((x for x in before["habits"] if x["id"] == habit_id), h)
    if h["streak"] > hb["best"] and hb["best"] >= 3:
        extras.append(_tr("🏆 Neuer Rekord! Vorher {v0} Tage.", v0=hb['best']))
    elif h["best"] > h["streak"] and h["best"] - h["streak"] <= 3:
        extras.append(_tr("🏆 Noch {v0} bis zu Deinem Rekord ({v1})!", v0=h['best'] - h['streak'], v1=h['best']))
    if h["to_next"] and h["to_next"] <= 3 and h["next_milestone"]:
        extras.append(_tr("🎯 Noch {v0} bis zum Meilenstein {v1}", v0=h['to_next'], v1=h['next_milestone'])
                      + (_tr(" (🧊 Freezer!)") if h["next_milestone"] in FREEZE_AT else "") + ".")
    if after["rank"] != before["rank"]:
        extras.append(_tr("⚓ Beförderung! Neuer Rang: {v0} ({v1} {v2}).", v0=after['rank'], v1=after['zone_icon'], v2=after['zone']))
    if after["planned"] >= 2 and after["done"] == after["planned"] and before["done"] < before["planned"]:
        extras.append(_tr("🌟 Perfekter Tag – alles erledigt! +{v0} m", v0=PERFECT_DAY_BONUS))
    left = [x for x in after["habits"] if x["planned"] and not x["today"]]
    if left:
        extras.append(_tr("Noch offen: ") + ", ".join(x["name"] for x in left) + ".")
    elif after["planned"] < 2:
        extras.append(_tr("Alles für heute geschafft! 🎉"))
    try:                                             # Tagesaufgaben des Tauchgangs gleich mitprüfen
        from services import dive
        extras += dive.award_and_news()
    except Exception:
        pass
    return {"status": "ok", "id": habit_id, "streak": h["streak"], "depth": after["depth"],
            "message": " ".join([msg] + [e for e in extras if e])}


def check_by_name(text: str) -> Dict[str, Any]:
    habit = find(text)
    if habit is None:
        names = ", ".join(h["name"] for h in list_habits()) or _tr("noch keine angelegt")
        raise HabitError(_tr("Keine Gewohnheit „{v0}“ gefunden. Vorhanden: {names}", v0=text.strip(), names=names))
    return check(habit["id"])


# ---------- Texte ----------

def habits_text() -> str:
    """BIG GET „🎯 Gewohnheiten“: Tiefe, Rang, Freezer, Missionen, jede Gewohnheit mit Serie und Ziel."""
    st = state(award=False)
    if not st["habits"]:
        return _tr("Noch keine Gewohnheiten angelegt. In BIG POST → „➕ Neue Gewohnheit“ oder im Dashboard.")
    out = [_tr("🌊 {v0} Tiefe · ⚓ {v1} (Tauchgang, Expedition & Ausrüstung: BIG GET „⚓ An Bord“)", v0=st['depth_label'], v1=st['rank']),
           f"🧊 Freezer: {st['freezers']}/{st['freezer_max']}" + (_tr(" · 🌟 {v0} perfekte Tage", v0=st['perfect_days']) if st["perfect_days"] else "")]
    if st["rescues"]:
        for r in st["rescues"]:
            out.append(_tr("⚠️ {v0}: {v1} verpasst – {v2}-Tage-Serie mit einem Freezer rettbar (BIG POST → 🧊)", v0=r['name'], v1=r['label'], v2=r['streak']))
    lines = []
    for h in st["habits"]:
        if not h["planned"]:
            mark = "💤"
        else:
            mark = "✅" if h["today"] else ("⚠️" if h["at_risk"] else "⬜")
        txt = f"{mark} {h['emoji'] + ' ' if h['emoji'] else ''}{h['name']}"
        txt += f" – 🔥 {h['streak']}" if h["streak"] else _tr(" – noch keine Serie")
        if h["next_milestone"]:
            txt += (_tr(" · noch {v0} {v1} bis Meilenstein {v2}", v0=h['to_next'], v1=_tr('Tag') if h['to_next'] == 1 else _tr('Tage'), v2=h['next_milestone'])
                    + (" 🧊" if h["next_milestone"] in FREEZE_AT else ""))
        if not h["planned"]:
            txt += _tr(" · heute frei")
        lines.append(txt)
    out.append("\n".join(lines))
    left = [h for h in st["habits"] if h["planned"] and not h["today"]]
    if st["missions"]:
        out.append(_tr("Missionen heute: ") + " · ".join(f"{'✅' if m['done'] else ('✖️' if m.get('lost') else '⬜')} {m['icon']} {m['label']} (+{m['bonus']} m)"
                                                    for m in st["missions"]))
    out.append(_tr("Alles für heute geschafft! 🎉") if not left else _tr("Heute noch offen: {v0} – ", v0=len(left))
               + ", ".join(h["name"] for h in left) + ".")
    wk = week_review()
    if wk and wk["quote"] is not None:
        out.append(_tr("📊 Diese Woche: {v0} % erledigt ({v1}/{v2}) · +{v3} Tiefe", v0=wk['quote'], v1=wk['hit'], v2=wk['planned'], v3=_fmt_m(wk['gained'])))
    quotes = [f"{h['emoji'] + ' ' if h['emoji'] else ''}{h['name']} {h['quote']} %" for h in st["habits"] if h["quote"] is not None]
    if quotes:
        out.append(_tr("📅 Quote der letzten 12 Wochen: ") + " · ".join(quotes))
    if st["chests"]:
        n = len(st["chests"])
        out.append(_tr("🎁 {n} ungeöffnete {v1} – im Dashboard öffnen!", n=n, v1=_tr('Schatzkiste') if n == 1 else _tr('Schatzkisten')))
    tr = st["treasury"]
    if tr["opened"]:
        out.append(_tr("🏛️ Schatzkammer: {v0}/{v1} Fundstücke", v0=tr['found'], v1=tr['total']))
    badges = [b for b in st["badges"] if b["have"]]
    if badges:
        out.append(f"Abzeichen ({len(badges)}/{len(st['badges'])}): " + " · ".join(f"{b['icon']} {b['name']}" for b in badges))
    todo = [b for b in st["badges"] if not b["have"]]
    if todo:
        out.append(_tr("Noch zu holen:\n") + "\n".join(f"{b['icon']} {b['name']} – {b['text']}" for b in todo))
    return "\n\n".join(out)


def week_review_text(today: Optional[date] = None) -> Optional[Tuple[str, str]]:
    """Mitteilung am Sonntagabend: Quote, Tiefe, beste Serie, Herausforderung, Kisten, nächste Woche."""
    wk = week_review(today)
    if not wk or wk["quote"] is None:
        return None
    st = state(award=False)
    q = wk["quote"]
    mood = (_tr("Überragend! 🏆") if q >= 95 else _tr("Starke Woche! 💪") if q >= 80 else _tr("Solide – da geht noch was.") if q >= 60
            else _tr("Neue Woche, neue Chance. 🌱"))
    parts = [_tr("{v0} % erledigt ({v1}/{v2}) – {v3}", v0=q, v1=wk['hit'], v2=wk['planned'], v3=mood),
             _tr("🌊 +{v0} Tiefe, jetzt {v1} · ⚓ {v2}", v0=_fmt_m(wk['gained']), v1=st['depth_label'], v2=st['rank'])]
    best = max(st["habits"], key=lambda h: h["streak"], default=None)
    if best and best["streak"]:
        parts.append(_tr("🔥 Längste Serie: {v0}{v1} – {v2} Tage", v0=best['emoji'] + ' ' if best['emoji'] else '', v1=best['name'], v2=best['streak']))
    c = wk["challenge"]
    if c:
        parts.append(_tr("🧭 Expedition {v0}: ", v0=c['title']) + (_tr("geschafft ✅") if c["done"] else f"{c['cur']}/{c['target']} – knapp vorbei"))
    if wk["chests"]:
        parts.append(_tr("🎁 {v0} {v1} gefunden", v0=wk['chests'], v1=_tr('Schatzkiste') if wk['chests'] == 1 else _tr('Schatzkisten'))
                     + (_tr(", {v0} noch zu öffnen", v0=len(st['chests'])) if st["chests"] else ""))
    n = wk["next"]
    parts.append(_tr("Nächste Woche: {v0} {v1} – {v2}", v0=n['icon'], v1=n['title'], v2=n['text']))
    return _tr("📊 Deine Gewohnheiten-Woche"), "\n".join(parts)


# ---------- Erinnerungen (vom Zeitplan jede Minute aufgerufen) ----------

def reminders_due(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Fällige Einzel-Erinnerungen: geplant, noch offen, Zeit erreicht (bis 20 Min danach)."""
    now = now or _now()
    out = []
    for h in list_habits():
        if not h["planned"] or h["today"]:
            continue
        times = h["reminder_list"]
        for i, t in enumerate(times):
            hh, mm = (int(x) for x in t.split(":"))
            due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if due <= now < due + timedelta(minutes=20):
                out.append({"habit": h, "time": t, "last": i == len(times) - 1})
    return out


def reminder_text(h: Dict[str, Any], last: bool, freezers: int) -> Tuple[str, str]:
    name = f"{h['emoji'] + ' ' if h['emoji'] else ''}{h['name']}"
    why = _tr(" Dein Warum: „{v0}“", v0=h['why']) if h.get("why") else ""
    if last and h["streak"] >= 3:
        title = _tr("🔥 {name}: Serie in Gefahr!", name=name)
        text = (_tr("Letzte Erinnerung für heute – Deine {v0}-Tage-Serie endet um Mitternacht.", v0=h['streak'])
                + (_tr(" Du hast keinen Freezer mehr – heute zählt!") if not freezers else _tr(" ({freezers} Freezer auf Vorrat)", freezers=freezers)) + why)
    elif h["streak"] >= 1:
        title = f"🎯 {name}"
        text = _tr("Zeit dafür! Halte Deine {v0}-Tage-Serie am Leben.", v0=h['streak']) + (
            _tr(" Noch {v0} bis zum Meilenstein {v1}.", v0=h['to_next'], v1=h['next_milestone']) if h.get("to_next") and h["to_next"] <= 5 else "") + why
    else:
        title = f"🎯 {name}"
        text = _tr("Zeit dafür! Heute startet eine neue Serie – der erste Freezer wartet bei 7 Tagen.") + why
    return title, text
