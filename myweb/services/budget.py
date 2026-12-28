"""Haushaltsbuch: Ausgaben und Einnahmen, am liebsten in einer Zeile.

"12,50 Mittagessen" → 12,50 € Essen & Trinken
"Billa 23.80"       → 23,80 € Lebensmittel
"+2000 Gehalt"      → 2.000 € Einnahme
"8 Kino #Freizeit"  → Kategorie selbst bestimmen
"gestern 4,20 Kaffee" → auf gestern gebucht
"am 3.12. 18 Kino", "28.11.2026 Billa 40", "vor 5 Tagen 9 Pizza", "Montag 4 Kaffee" → auf diesen Tag gebucht
"""
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import config
from database import get_db
from services.notify import LOW, NORMAL, notify
from services.i18n import t as _tr, lang

MONTHS = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]

# (Name, Symbol, Stichwörter) – das erste passende gewinnt. Kurze Stichwörter (≤ 3 Zeichen)
# müssen als ganzes Wort vorkommen, längere dürfen auch Wortteil sein ("Mittagessen" → "essen").
CATEGORIES: List[Tuple[str, str, List[str]]] = [
    ("Lebensmittel", "🛒", ["billa", "spar", "hofer", "lidl", "penny", "merkur", "unimarkt", "mpreis",
                           "rewe", "edeka", "aldi", "netto", "kaufland", "norma", "migros", "coop", "denner",
                           "supermarkt", "einkauf", "lebensmittel", "bäck", "ströck", "anker", "markt", "obst",
                           "grocer", "supermarket", "tesco", "sainsbury", "walmart", "bakery", "fruit"]),
    ("Essen & Trinken", "🍽️", ["essen", "mittag", "frühstück", "jause", "kaffee", "café", "cafe", "restaurant",
                              "pizza", "döner", "kebab", "burger", "mcdonald", "bier", "wein", "bar", "lokal",
                              "heurig", "mensa", "lieferando", "mjam", "wolt", "eis", "würstel", "schnitzel", "getränk",
                              "lunch", "dinner", "breakfast", "coffee", "food", "drink", "pub", "takeaway", "snack"]),
    ("Mobilität", "🚇", ["öffi", "jahreskarte", "klimaticket", "öbb", "zug", "bahn", "ticket",
                        "fahrschein", "taxi", "uber", "bolt", "tank", "benzin", "diesel", "sprit", "park",
                        "garage", "vignette", "auto", "rad", "scooter", "westbahn", "flug", "deutschlandticket", "bvg", "mvg", "hvv", "sbb", "flixbus",
                        "train", "bus", "fuel", "petrol", "parking", "flight", "metro", "subway"]),
    ("Wohnen", "🏠", ["miete", "strom", "gas", "heizung", "internet", "handy", "magenta", "a1", "telekom", "vodafone", "o2", "swisscom", "gez",
                     "rundfunk", "orf", "versicherung", "betriebskosten", "möbel", "ikea", "haushalt",
                     "rent", "electricity", "heating", "insurance", "furniture", "phone bill"]),
    ("Freizeit", "🎟️", ["kino", "konzert", "theater", "museum", "netflix", "spotify", "disney", "spiel", "game",
                        "steam", "playstation", "buch", "comic", "taschenbuch", "hobby", "urlaub",
                        "ausflug", "eintritt", "sport", "fitness", "bad", "therme",
                        "cinema", "movie", "concert", "book", "holiday", "vacation", "gym", "trip"]),
    ("Gesundheit", "💊", ["apotheke", "arzt", "ärztin", "zahn", "medikament", "tablette", "drogerie", "dm",
                         "bipa", "müller", "rossmann", "friseur",
                         "pharmacy", "doctor", "dentist", "medicine", "haircut"]),
    ("Kleidung", "👕", ["kleidung", "h&m", "zara", "schuh", "hose", "jacke", "shirt", "pullover", "c&a", "primark",
                       "clothes", "shoes", "trousers", "jacket", "dress"]),
    ("Geschenke", "🎁", ["geschenk", "geburtstag", "weihnacht", "spende", "trinkgeld", "gift", "present", "birthday",
                        "christmas", "donation", "tip"]),
    ("Technik", "💻", ["technik", "kabel", "ladegerät", "raspberry", "pi", "amazon", "mediamarkt", "saturn",
                      "computer", "laptop", "iphone", "ipad", "akku", "festplatte", "sd-karte", "charger", "cable", "battery"]),
]
OTHER = ("Sonstiges", "📦")
# Nur eindeutige Wörter – "erhalten", "zurück" & Co. kommen auch in Ausgaben vor ("Paket erhalten").
INCOME = ("Einnahmen", "💶", ["gehalt", "lohn", "einnahme", "rückzahlung", "taschengeld", "bonus", "prämie",
                              "zinsen", "überweisung von", "verkauft", "salary", "wage", "income", "refund", "pocket money",
                              "interest", "sold"])
# Ausdrücklich angesagt: "Ausgabe 16,99 Kino" / "Einnahme 50 Flohmarkt" – gilt immer und kommt nicht in die Notiz
EXPLICIT = re.compile(r"^\s*(ausgabe|ausgaben|einnahme|einnahmen|expense|income)\b\s*[:\-–]?\s*", re.IGNORECASE)
ICONS = {name: icon for name, icon, _ in CATEGORIES} | {OTHER[0]: OTHER[1], INCOME[0]: INCOME[1]}

AMOUNT = re.compile(r"(?<![\w.,])([+-]?)\s*(?:€\s*)?(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
                    r"(\s*(?:€|eur|euro)\b|\s*€)?(?![\w.,]*\d)(?![a-zäöüß])", re.IGNORECASE)


class BudgetError(ValueError):
    pass


def euro(cents: int, sign: bool = False) -> str:
    """1234567 → "12.345,67 €", 200000 → "2.000 €"."""
    value = abs(cents)
    whole, rest = divmod(value, 100)
    prefix = ("−" if cents < 0 else "+") if sign else ("−" if cents < 0 else "")
    if lang() == "en":                       # englisch: €12.50, €2,000
        return f"{prefix}€{whole:,}" + (f".{rest:02d}" if rest else "")
    text = f"{whole:,}".replace(",", ".")
    if rest:
        text += f",{rest:02d}"
    return f"{prefix}{text} €"


def _has(text: str, word: str) -> bool:
    if len(word) <= 3:
        return re.search(rf"(?<![\wäöüß]){re.escape(word)}(?![\wäöüß])", text) is not None
    return word in text


def _first_hit(text: str, word: str) -> Optional[int]:
    if len(word) <= 3:
        m = re.search(rf"(?<![\wäöüß]){re.escape(word)}(?![\wäöüß])", text)
        return m.start() if m else None
    i = text.find(word)
    return i if i >= 0 else None


def guess_category(note: str) -> str:
    """Zuerst, was Du für dasselbe Wort schon einmal gebucht (oder korrigiert) hast – sonst die Kategorie, deren
    Stichwort am weitesten vorne steht ("Kino 2 Tickets" → Freizeit, nicht Mobilität)."""
    from services import budget_insights
    learned = budget_insights.learned_category(note)
    if learned:
        return learned
    text = note.lower()
    best: Optional[Tuple[int, int, str]] = None
    for order, (name, _icon, words) in enumerate(CATEGORIES):
        hits = [h for h in (_first_hit(text, w) for w in words) if h is not None]
        if hits and (best is None or (min(hits), order) < best[:2]):
            best = (min(hits), order, name)
    return best[2] if best else OTHER[0]


def _known_category(raw: str) -> str:
    """"freizeit" → "Freizeit", "essen" → "Essen & Trinken", Neues → so wie geschrieben."""
    wanted = raw.strip().lower()
    names = [c[0] for c in CATEGORIES] + [OTHER[0], INCOME[0]]
    for name in names:
        en = _tr(name, _lang="en").lower()     # englische Namen gehen auch („#leisure“ → Freizeit)
        if name.lower() == wanted or name.lower().startswith(wanted) or en == wanted or en.startswith(wanted):
            return name
    return raw.strip()[:40].capitalize()


def parse_amount(raw: Any) -> int:
    """"12,50" / "12.50" / "1.250,00" / 12.5 → Cent."""
    if isinstance(raw, (int, float)):
        return round(float(raw) * 100)
    text = str(raw).strip().replace("€", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d{1,2})?", text):
        text = text.replace(".", "")
    text = text.replace(",", ".")
    try:
        return round(float(text) * 100)
    except ValueError:
        raise BudgetError(_tr("Betrag nicht verstanden: „{raw}“", raw=raw))


WEEKDAYS = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]
WEEKDAYS_EN = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_day(line: str, today: Optional[date] = None) -> Tuple[date, str]:
    """Datum aus der Zeile holen (und entfernen): gestern, vorgestern, vor N Tagen, Wochentag (der letzte),
    „am 3.12.“ / „3.12.“ / „3.12.2026“. Ohne Jahr und in der Zukunft → voriges Jahr. Nichts gefunden → heute.
    Achtung „3.12 Kaffee“ (ohne Schlusspunkt, ohne „am“) bleibt ein Betrag von 3,12 €."""
    today = today or date.today()
    cut = lambda m: re.sub(r"\s+", " ", (line[:m.start()] + " " + line[m.end():])).strip()
    m = re.search(r"\b(gestern|vorgestern|yesterday|day before yesterday)\b", line, re.IGNORECASE)
    if m:
        return today - timedelta(days=1 if m.group(1).lower() in ("gestern", "yesterday") else 2), cut(m)
    m = (re.search(r"\bvor\s+(\d{1,3})\s+tag(en)?\b", line, re.IGNORECASE)
         or re.search(r"\b(\d{1,3})\s+days?\s+ago\b", line, re.IGNORECASE))
    if m:
        return today - timedelta(days=int(m.group(1))), cut(m)
    m = re.search(r"\b(?:on\s+|last\s+)?(" + "|".join(WEEKDAYS_EN) + r")\b", line, re.IGNORECASE)
    if m:
        back = (today.weekday() - WEEKDAYS_EN.index(m.group(1).lower())) % 7 or 7
        return today - timedelta(days=back), cut(m)
    m = re.search(r"\b(?:am\s+|letzten\s+|letzter\s+)?(" + "|".join(WEEKDAYS) + r")\b", line, re.IGNORECASE)
    if m:
        back = (today.weekday() - WEEKDAYS.index(m.group(1).lower())) % 7 or 7
        return today - timedelta(days=back), cut(m)
    m = (re.search(r"(?:^|\s)(?:am|on)\s+(\d{1,2})\.(\d{1,2})\.?(\d{4})?(?=\s|$)", line, re.IGNORECASE)
         or re.search(r"(?:^|\s)(\d{1,2})\.(\d{1,2})\.(\d{4})?(?=\s|$)", line))
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        try:
            day = date(int(y) if y else today.year, mo, d)
        except ValueError:
            raise BudgetError(_tr("Das Datum {d}.{mo}. gibt es nicht.", d=d, mo=mo))
        if not y and day > today:
            try:
                day = day.replace(year=today.year - 1)
            except ValueError:
                raise BudgetError(_tr("Den 29. Februar gab es im vorigen Jahr nicht."))
        if day > today:
            raise BudgetError(_tr("Das Datum liegt in der Zukunft."))
        return day, cut(m)
    return today, line


def parse_line(text: str) -> Dict[str, Any]:
    """Eine Zeile wie "12,50 Mittagessen" in Betrag, Art, Kategorie, Notiz und Tag zerlegen."""
    line = " ".join(text.split())
    explicit = None
    m = EXPLICIT.match(line)
    if m:
        explicit = "ein" if m.group(1).lower().startswith("einnahme") else "aus"
        line = line[m.end():]
    category = None
    m = re.search(r"#([\wäöüÄÖÜß&-]+)", line)
    if m:
        category = _known_category(m.group(1).replace("-", " "))
        line = (line[:m.start()] + line[m.end():]).strip()

    day, line = parse_day(line)

    # Mehrere Zahlen ("Kino 2 Tickets 18", "iPhone 15 Pro 1199")? Bevorzugt: mit €/Vorzeichen,
    # dann mit Kommastellen, sonst die letzte Zahl.
    found = list(AMOUNT.finditer(line))
    if not found:
        raise BudgetError(_tr("Kein Betrag gefunden – z. B. „12,50 Mittagessen“"))
    def rank(item):
        index, match = item
        marked = bool(match.group(3)) or bool(match.group(1)) or "€" in line[max(0, match.start() - 2):match.start()]
        decimals = bool(re.search(r"[.,]\d{1,2}$", match.group(2)))
        return (marked, decimals, index)
    m = max(enumerate(found), key=rank)[1]
    sign = m.group(1)
    cents = parse_amount(m.group(2))
    note = (line[:m.start()] + " " + line[m.end():]).strip(" -–:")
    note = re.sub(r"\s+", " ", note).strip()
    note = re.sub(r"^(für|fuer)\s+", "", note, flags=re.IGNORECASE)

    lowered = note.lower()
    if explicit:
        income = explicit == "ein"
    elif sign == "-":
        income = False
    else:
        income = sign == "+" or category == INCOME[0] or (category is None and any(_has(lowered, w) for w in INCOME[2]))
    if income:
        category = INCOME[0] if category is None else category
    return {"cents": cents, "kind": "ein" if income else "aus",
            "category": category or guess_category(note), "note": note[:200], "day": day}


def add(text: str = "", amount: Any = None, category: str = "", note: str = "",
        kind: str = "", day: Optional[str] = None) -> Dict[str, Any]:
    if amount not in (None, ""):
        # Felder einzeln (z. B. aus einem Kurzbefehl mit Zahl-Eingabe)
        cents = parse_amount(amount)
        income = (kind or "").lower() in ("ein", "einnahme", "einnahmen", "+")
        entry = {"cents": abs(cents), "kind": "ein" if income else "aus",
                 "category": _known_category(category) if category else (INCOME[0] if income else guess_category(note or text)),
                 "note": (note or text).strip()[:200], "day": date.today()}
    else:
        if not text.strip():
            raise BudgetError(_tr("Bitte Betrag und wofür angeben – z. B. „12,50 Mittagessen“"))
        entry = parse_line(text)
        if category:
            entry["category"] = _known_category(category)
    if day:
        try:
            entry["day"] = date.fromisoformat(day[:10])
        except ValueError:
            raise BudgetError(_tr("Datum bitte als JJJJ-MM-TT"))
        if entry["day"] > date.today():
            raise BudgetError(_tr("Das Datum liegt in der Zukunft."))
    if entry["cents"] <= 0:
        raise BudgetError(_tr("Der Betrag muss größer als 0 sein."))
    if entry["cents"] > 100_000_000:
        raise BudgetError(_tr("Der Betrag ist unrealistisch hoch."))

    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (cents, kind, category, note, day, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (entry["cents"], entry["kind"], entry["category"], entry["note"], entry["day"].isoformat(),
             datetime.now().astimezone().isoformat(timespec="seconds")),
        )
    month = summary(entry["day"].strftime("%Y-%m"))
    what = f"{euro(entry['cents'])} {ICONS.get(entry['category'], '🏷️')} {_tr(entry['category'])}"
    if entry["note"]:
        what += f" ({entry['note']})"
    when = "" if entry["day"] == date.today() else (_tr(" für gestern") if entry["day"] == date.today() - timedelta(days=1)
                                                     else _tr(" für {v0}", v0=format(entry['day'], '%d.%m.%Y')))
    if entry["kind"] == "ein":
        message = _tr("Einnahme eingetragen{when}: {what}.", when=when, what=what)
    else:
        message = _tr("Eingetragen{when}: {what}. {v2} bisher: {v3}.", when=when, what=what, v2=_tr(MONTHS[entry['day'].month - 1]), v3=euro(month['spent']))
        if month["limit"]:
            message += _tr(" Noch {v0} übrig.", v0=euro(month['left'])) if month["left"] >= 0 else \
                _tr(" Budget um {v0} überschritten!", v0=euro(-month['left']))
        _check_limit(month)
    from services import habits
    found = habits.maybe_chest("haushalt", str(cur.lastrowid))
    if found:
        message += " " + found
    return {"status": "ok", "id": cur.lastrowid, "message": message, "chest": bool(found), **{k: entry[k] for k in ("cents", "kind", "category", "note")},
            "day": entry["day"].isoformat()}


def delete(entry_id: int) -> bool:
    with get_db() as conn:
        return conn.execute("DELETE FROM expenses WHERE id = ?", (entry_id,)).rowcount > 0


def _month_bounds(month: str) -> Tuple[date, date]:
    try:
        first = datetime.strptime(month, "%Y-%m").date()
    except ValueError:
        raise BudgetError(_tr("Monat bitte als JJJJ-MM"))
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, nxt


def summary(month: Optional[str] = None) -> Dict[str, Any]:
    today = date.today()
    month = month or today.strftime("%Y-%m")
    first, nxt = _month_bounds(month)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, cents, kind, category, note, day, created_at FROM expenses "
            "WHERE day >= ? AND day < ? ORDER BY day DESC, id DESC",
            (first.isoformat(), nxt.isoformat()),
        ).fetchall()
        # Vormonat bis zum selben Tag – fairer Vergleich mitten im Monat
        prev_first = (first - timedelta(days=1)).replace(day=1)
        same_day = min(today.day if month == today.strftime("%Y-%m") else 31, 31)
        prev_end = min(prev_first + timedelta(days=same_day), first)
        prev = conn.execute(
            "SELECT COALESCE(SUM(cents), 0) AS c FROM expenses WHERE kind = 'aus' AND day >= ? AND day < ?",
            (prev_first.isoformat(), prev_end.isoformat()),
        ).fetchone()["c"]

    entries = [dict(r) for r in rows]
    spent = sum(e["cents"] for e in entries if e["kind"] == "aus")
    income = sum(e["cents"] for e in entries if e["kind"] == "ein")
    by_cat: Dict[str, int] = {}
    for e in entries:
        if e["kind"] == "aus":
            by_cat[e["category"]] = by_cat.get(e["category"], 0) + e["cents"]
    categories = [{"name": name, "icon": ICONS.get(name, "🏷️"), "cents": cents,
                   "percent": round(cents * 100 / spent) if spent else 0}
                  for name, cents in sorted(by_cat.items(), key=lambda x: -x[1])]
    for e in entries:
        e["icon"] = ICONS.get(e["category"], "🏷️")
        e["euro"] = euro(e["cents"])
    limit = round(config.BUDGET_LIMIT * 100)
    return {
        "month": month,
        "label": f"{_tr(MONTHS[first.month - 1])} {first.year}",
        "spent": spent, "income": income, "balance": income - spent,
        "previous": prev,
        "limit": limit, "left": limit - spent if limit else None,
        "limit_percent": round(spent * 100 / limit) if limit else None,
        "categories": categories,
        "entries": entries,
    }


def summary_text(month: Optional[str] = None) -> str:
    s = summary(month)
    if not s["entries"]:
        return _tr("{v0}: noch nichts eingetragen.", v0=s['label'])
    lines = [_tr("{v0}: {v1} ausgegeben", v0=s['label'], v1=euro(s['spent']))
             + (_tr(", {v0} eingenommen", v0=euro(s['income'])) if s["income"] else "") + "."]
    if s["limit"]:
        if s["left"] >= 0:
            lines.append(_tr("Budget: {v0} % von {v1} – noch {v2} übrig.", v0=s['limit_percent'], v1=euro(s['limit']), v2=euro(s['left'])))
        else:
            lines.append(_tr("Budget überschritten um {v0}!", v0=euro(-s['left'])))
    if s["previous"]:
        diff = s["spent"] - s["previous"]
        lines.append(_tr("Vormonat bis heute: {v0} ({v1}).", v0=euro(s['previous']), v1=euro(diff, sign=True)))
    if s["categories"]:
        top = ", ".join(f"{_tr(c['name'])} {euro(c['cents'])}" for c in s["categories"][:3])
        lines.append(_tr("Größte Posten: {top}.", top=top))
    return "\n".join(lines)


def _check_limit(month: Dict[str, Any]) -> None:
    """Einmal bei 80 % und einmal bei 100 % des Monatsbudgets melden."""
    if not month["limit"] or month["month"] != date.today().strftime("%Y-%m"):
        return
    level = 100 if month["spent"] >= month["limit"] else 80 if month["limit_percent"] >= 80 else 0
    if not level:
        return
    key = "budget_alert"
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        done = row["value"] if row else ""
        mark = f"{month['month']}:{level}"
        if done == mark or (done.startswith(month["month"]) and done.endswith(":100")):
            return
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, mark))
    if level == 100:
        notify(_tr("💸 Monatsbudget aufgebraucht"),
               _tr("{v0}: {v1} von {v2} ausgegeben.", v0=month['label'], v1=euro(month['spent']), v2=euro(month['limit'])),
               priority=NORMAL, tags=["money_with_wings"], kind="budget")
    else:
        notify(_tr("💶 80 % vom Monatsbudget"),
               _tr("{v0}: {v1} von {v2} – noch {v3} übrig.", v0=month['label'], v1=euro(month['spent']), v2=euro(month['limit']), v3=euro(month['left'])),
               priority=LOW, tags=["moneybag"], kind="budget")
