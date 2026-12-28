"""Highscore-Checker: Spiele (und Untertypen, z. B. Schach › Ohne Hinsehen), Ergebnisse eintragen, kleiner Tracker dazu.

Ein „Brett“ ist ein Spiel oder ein Untertyp davon – beide können eigene Ergebnisse haben. Je Brett ist festgelegt, was gezählt
wird (Zahl mit Einheit oder Zeit) und ob mehr oder weniger besser ist. Rekorde werden immer aus dem Verlauf berechnet:
Wird ein Eintrag gelöscht oder nachgetragen, stimmt danach alles von selbst.
"""
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from database import get_db
from services.i18n import t as _tr

MAX_NAME, MAX_UNIT, MAX_NOTE = 60, 16, 200
SEP = " › "
CHART_LAST = 30
AVG = 5


class ScoreError(ValueError):
    pass


def _clean(text: Any, limit: int) -> str:
    return " ".join(str(text or "").replace(SEP.strip(), " ").split())[:limit]


def _norm(text: str) -> str:
    return re.sub(r"[^\wäöüß]+", "", text.casefold())


# ---------- Werte lesen und schreiben ----------

def _number(text: str) -> float:
    s = re.sub(r"[\s'’]", "", text)
    m = re.match(r"^([-+−]?)(\d[\d.,]*)", s)
    if not m:
        raise ScoreError(_tr("Das ist kein Ergebnis, z. B. 1250 oder 12,5."))
    sign, digits = m.groups()
    digits = digits.rstrip(".,")
    if "." in digits and "," in digits:                       # das hintere Zeichen trennt die Kommastellen
        dec = max(digits.rfind("."), digits.rfind(","))
        digits = re.sub(r"[.,]", "", digits[:dec]) + "." + digits[dec + 1:]
    elif re.fullmatch(r"\d{1,3}(,\d{3})+" if _english() else r"\d{1,3}(\.\d{3})+", digits):
        digits = re.sub(r"[.,]", "", digits)                   # 1.250 = tausendzweihundertfünfzig
    else:
        digits = digits.replace(",", ".")
    try:
        value = float(digits)
    except ValueError:
        raise ScoreError(_tr("Das ist kein Ergebnis, z. B. 1250 oder 12,5."))
    return -value if sign and sign != "+" else value


def _seconds(text: str) -> float:
    s = text.strip().casefold().replace(",", ".")
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,3}):(\d{1,2}(?:\.\d+)?)", s)
    if m:
        h, mi, sec = int(m.group(1) or 0), int(m.group(2)), float(m.group(3))
        if sec >= 60 or (m.group(1) and mi >= 60):
            raise ScoreError(_tr("Das ist keine Zeit, z. B. 1:23,4 oder 45 s."))
        return h * 3600 + mi * 60 + sec
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*(?:h|std\.?|stunden?|hours?))?\s*(?:(\d+(?:\.\d+)?)\s*(?:m|min\.?|minuten?|minutes?))?"
                     r"\s*(?:(\d+(?:\.\d+)?)\s*(?:s|sek\.?|sekunden?|sec\.?|seconds?)?)?", s)
    if not m or not any(m.groups()):
        raise ScoreError(_tr("Das ist keine Zeit, z. B. 1:23,4 oder 45 s."))
    h, mi, sec = (float(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + sec


def parse(text: Any, kind: str) -> float:
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        value = float(text)            # echte Zahl (JSON): 12.125 ist kein „12.125“ mit Tausenderpunkt
    else:
        raw = str(text if text is not None else "").strip()[:40]
        value = _seconds(raw) if kind == "zeit" else _number(raw)
    if not abs(value) < 1e12:
        raise ScoreError(_tr("Dieses Ergebnis ist zu groß."))
    return round(value, 3)


def _num(value: float, digits: int = 3) -> str:
    text = f"{value:,.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text if _english() else text.translate(str.maketrans(",.", ".,"))


def _english() -> bool:
    try:
        from services import i18n
        return i18n.lang() == "en"
    except Exception:
        return False


def show(value: Optional[float], board: Dict[str, Any], digits: int = 3) -> str:
    if value is None:
        return "–"
    if board["kind"] != "zeit":
        return _num(value, digits) + (f" {board['unit']}" if board["unit"] else "")
    total = round(value, min(digits, 2))
    if total < 60:
        return f"{_num(total, min(digits, 2))} s"
    whole = int(total)
    frac = _num(total - whole, 2)[1:] if total - whole >= 0.005 else ""
    h, m, s = whole // 3600, whole % 3600 // 60, whole % 60
    return (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}") + frac + (" h" if h else " min")


# ---------- Bretter ----------

def _boards(conn) -> Dict[int, Dict[str, Any]]:
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT id, parent_id, name, unit, better, kind, created_at FROM highscore_boards ORDER BY id")}
    for b in rows.values():
        parent = rows.get(b["parent_id"])
        b["title"] = f"{parent['name']}{SEP}{b['name']}" if parent else b["name"]
    return rows


def _get(conn, board_id: int) -> Dict[str, Any]:
    board = _boards(conn).get(board_id)
    if not board:
        raise ScoreError(_tr("Dieses Spiel gibt es nicht mehr."))
    return board


def _free(boards: Dict[int, Dict[str, Any]], name: str, parent_id: Optional[int], own_id: Optional[int] = None) -> None:
    for b in boards.values():
        if b["id"] != own_id and b["parent_id"] == parent_id and (b["name"].casefold() == name.casefold()):
            raise ScoreError(_tr("„{name}“ gibt es schon.", name=name))


def _rule(kind: str, better: str) -> Tuple[str, str]:
    kind = "zeit" if kind == "zeit" else "zahl"
    if better not in ("mehr", "weniger"):
        better = "weniger" if kind == "zeit" else "mehr"
    return kind, better


def create(name: str, parent_id: Optional[int] = None, unit: str = "", better: str = "", kind: str = "") -> Dict[str, Any]:
    """Spiel anlegen – oder einen Untertyp (parent_id). Ohne eigene Angaben zählt der Untertyp wie das Spiel."""
    name = _clean(name, MAX_NAME)
    if not name:
        raise ScoreError(_tr("Bitte einen Namen angeben, z. B. „♟️ Schach“."))
    with get_db() as conn:
        boards = _boards(conn)
        parent = boards.get(parent_id) if parent_id is not None else None
        if parent_id is not None and (not parent or parent["parent_id"] is not None):
            raise ScoreError(_tr("Untertypen gibt es nur direkt unter einem Spiel."))
        _free(boards, name, parent_id)
        if parent and not kind and not better:
            kind, better, unit = parent["kind"], parent["better"], unit or parent["unit"]
        kind, better = _rule(kind, better)
        unit = "" if kind == "zeit" else _clean(unit, MAX_UNIT)
        cur = conn.execute("INSERT INTO highscore_boards (parent_id, name, unit, better, kind, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                           (parent_id, name, unit, better, kind, datetime.now().astimezone().isoformat(timespec="seconds")))
        board = _get(conn, cur.lastrowid)
    return {"status": "ok", "id": board["id"], "title": board["title"], "message": _tr("🏆 „{name}“ angelegt.", name=board["title"])}


def edit(board_id: int, name: str, unit: str = "", better: str = "") -> Dict[str, Any]:
    """Name, Einheit und Richtung ändern. Zahl oder Zeit bleibt, sonst wären alte Ergebnisse falsch."""
    name = _clean(name, MAX_NAME)
    if not name:
        raise ScoreError(_tr("Bitte einen Namen angeben, z. B. „♟️ Schach“."))
    with get_db() as conn:
        board = _get(conn, board_id)
        _free(_boards(conn), name, board["parent_id"], board_id)
        _kind, better = _rule(board["kind"], better or board["better"])
        conn.execute("UPDATE highscore_boards SET name = ?, unit = ?, better = ? WHERE id = ?",
                     (name, "" if board["kind"] == "zeit" else _clean(unit, MAX_UNIT), better, board_id))
    return {"status": "ok", "id": board_id}


def delete_board(board_id: int) -> Dict[str, Any]:
    """Spiel samt Untertypen und allen Ergebnissen löschen."""
    with get_db() as conn:
        _get(conn, board_id)
        ids = [board_id] + [r["id"] for r in conn.execute("SELECT id FROM highscore_boards WHERE parent_id = ?", (board_id,))]
        marks = ",".join("?" * len(ids))
        n = conn.execute(f"DELETE FROM highscore_entries WHERE board_id IN ({marks})", ids).rowcount
        conn.execute(f"DELETE FROM highscore_boards WHERE id IN ({marks})", ids)
    return {"status": "ok", "deleted": n}


# ---------- Ergebnisse ----------

def _day(text: Optional[str]) -> str:
    if not text:
        return date.today().isoformat()
    try:
        d = date.fromisoformat(text)
    except ValueError:
        raise ScoreError(_tr("Das Datum verstehe ich nicht."))
    if d > date.today():
        raise ScoreError(_tr("Das Datum liegt in der Zukunft."))
    return d.isoformat()


def _entries(conn, board: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ergebnisse, ältestes zuerst, mit Rekord-Vermerk (record: war es beim Eintragen das beste?)."""
    rows = [dict(r) for r in conn.execute("SELECT id, value, note, day FROM highscore_entries WHERE board_id = ? ORDER BY day, id", (board["id"],))]
    best = None
    for r in rows:
        r["record"] = best is None or better_than(r["value"], best, board)
        r["before"] = best
        if r["record"]:
            best = r["value"]
    return rows


def better_than(a: float, b: float, board: Dict[str, Any]) -> bool:
    return a < b if board["better"] == "weniger" else a > b


def add(board_id: int, value: Any, note: str = "", day: Optional[str] = None) -> Dict[str, Any]:
    from services import habits
    with get_db() as conn:
        board = _get(conn, board_id)
        number = parse(value, board["kind"])
        when = _day(day)
        cur = conn.execute("INSERT INTO highscore_entries (board_id, value, note, day, created_at) VALUES (?, ?, ?, ?, ?)",
                           (board_id, number, " ".join(str(note or "").split())[:MAX_NOTE], when,
                            datetime.now().astimezone().isoformat(timespec="seconds")))
        rows = _entries(conn, board)
    row = next(r for r in rows if r["id"] == cur.lastrowid)
    best = (min if board["better"] == "weniger" else max)(r["value"] for r in rows)
    record = row["record"] and number == best                  # nachgetragen und längst überboten zählt nicht als neuer Rekord
    title, shown = board["title"], show(number, board)
    if len(rows) == 1:
        text = _tr("🏆 {title}: {value}. Dein erster Eintrag, ab jetzt gilt es, ihn zu schlagen!", title=title, value=shown)
    elif record:
        text = _tr("🏆 Neuer Rekord bei {title}: {value} (vorher {old})!", title=title, value=shown, old=show(row["before"], board))
    elif number == best:
        text = _tr("🎯 {title}: {value}. Rekord eingestellt!", title=title, value=shown)
    else:
        text = _tr("✅ {title}: {value} eingetragen. Zum Rekord ({best}) fehlen {gap}.", title=title, value=shown, best=show(best, board),
                   gap=show(round(abs(best - number), 3), board))
    chest = habits.maybe_chest("highscore", str(cur.lastrowid))
    return {"status": "ok", "id": cur.lastrowid, "board": board_id, "record": record, "first": len(rows) == 1,
            "chest": bool(chest), "message": text + (f"\n{chest}" if chest else "")}


def delete_entry(entry_id: int) -> bool:
    with get_db() as conn:
        return conn.execute("DELETE FROM highscore_entries WHERE id = ?", (entry_id,)).rowcount > 0


# ---------- Tracker ----------

def _chart(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Punkte für die kleine Kurve: x und y in 0–100 (y nach unten), Rekorde markiert."""
    rows = rows[-CHART_LAST:]
    if len(rows) < 2:
        return []
    low, high = min(r["value"] for r in rows), max(r["value"] for r in rows)
    span = high - low
    return [{"x": round(i * 100 / (len(rows) - 1), 2), "y": round(100 - (r["value"] - low) * 100 / span, 2) if span else 50.0,
             "record": r["record"]} for i, r in enumerate(rows)]


def _tracker(board: Dict[str, Any], rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = {**board, "count": len(rows), "best": None, "last": None, "chart": [], "entries": [], "records": 0}
    if not rows:
        return out
    best = [r for r in rows if r["record"]][-1]
    values = [r["value"] for r in rows]
    recent, prior = values[-AVG:], values[-2 * AVG:-AVG]
    trend = None
    if len(prior) == AVG:
        a, b = sum(recent) / AVG, sum(prior) / AVG
        trend = "gleich" if abs(a - b) <= abs(b) * 0.02 else "besser" if better_than(a, b, board) else "schlechter"
    out.update(best={"value": best["value"], "text": show(best["value"], board), "day": best["day"], "note": best["note"],
                     "days": (date.today() - date.fromisoformat(best["day"])).days},
               last={"text": show(values[-1], board), "day": rows[-1]["day"], "id": rows[-1]["id"], "record": rows[-1]["record"]},
               average=show(sum(recent) / len(recent), board, 1), trend=trend, records=sum(r["record"] for r in rows) - 1,
               chart=_chart(rows),
               entries=[{**r, "text": show(r["value"], board), "top": r["id"] == best["id"]} for r in reversed(rows)])
    return out


def state() -> Dict[str, Any]:
    """Alle Spiele mit ihren Untertypen; zuletzt gespielte zuerst."""
    with get_db() as conn:
        boards = _boards(conn)
        every = {b["id"]: _tracker(b, _entries(conn, b)) for b in boards.values()}
        recent = {r["board_id"]: r["m"] for r in conn.execute("SELECT board_id, MAX(id) AS m FROM highscore_entries GROUP BY board_id")}
    games = []
    for b in every.values():
        if b["parent_id"] is None:
            group = [b] + [x for x in every.values() if x["parent_id"] == b["id"]]
            last = max(recent.get(x["id"], 0) for x in group)
            games.append({"id": b["id"], "name": b["name"], "boards": group, "last": last,
                          "active": max(group, key=lambda x: recent.get(x["id"], 0))["id"]})
    games.sort(key=lambda g: (-g["last"], -g["id"]))
    played = sorted((b for b in every.values() if b["count"]), key=lambda b: -recent[b["id"]])
    return {"games": games, "played": played, "boards": sorted(every.values(), key=lambda b: (-recent.get(b["id"], 0), b["title"].casefold()))}


def find(word: str) -> List[Dict[str, Any]]:
    """Bretter zum genannten Namen: genau, sonst enthalten („schach ohne“ findet Schach › Ohne Hinsehen)."""
    key = _norm(word)
    with get_db() as conn:
        boards = list(_boards(conn).values())
    if not key:
        return []
    return ([b for b in boards if _norm(b["title"]) == key] or [b for b in boards if _norm(b["name"]) == key]
            or [b for b in boards if key in _norm(b["title"])])


# ---------- Texte: BIGs und Berichte ----------

def text() -> str:
    """BIG GET „🏆 Highscores“."""
    st = state()
    if not st["games"]:
        return _tr("🏆 Noch keine Highscores. Leg im Dashboard oder über BIG POST Dein erstes Spiel an.")
    out = [_tr("🏆 HIGHSCORES")]
    for g in st["games"]:
        for b in g["boards"]:
            if not b["count"]:
                if len(g["boards"]) == 1:
                    out.append(f"• {b['title']}: " + _tr("noch kein Ergebnis"))
                continue
            line = f"• {b['title']}: {b['best']['text']}"
            line += " (" + (_tr("heute") if b["best"]["days"] == 0 else f"{date.fromisoformat(b['best']['day']):%d.%m.%Y}") + ")"
            if b["count"] > 1:
                line += "\n   " + _tr("zuletzt {last} · Ø {avg} · {n} Ergebnisse", last=b["last"]["text"], avg=b["average"], n=b["count"])
                if b["trend"]:
                    line += " · " + {"besser": _tr("wird besser 📈"), "schlechter": _tr("lässt nach 📉"), "gleich": _tr("gleichbleibend")}[b["trend"]]
            out.append(line)
    return "\n".join(out)


def _between(start: date, end: date) -> List[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
    with get_db() as conn:
        out = []
        for b in _boards(conn).values():
            rows = [r for r in _entries(conn, b) if start.isoformat() <= r["day"] <= end.isoformat()]
            if rows:
                out.append((b, rows))
    return out


def report(start: date, end: date) -> str:
    """Abend- und Wochenbericht: was eingetragen wurde, Rekorde zuerst."""
    lines = []
    for b, rows in _between(start, end):
        news = [r for r in rows if r["record"]]
        if news:
            r = news[-1]
            lines.insert(0, f"🏆 {b['title']}: {show(r['value'], b)} – " + (_tr("erster Eintrag") if r["before"] is None else _tr("neuer Rekord (vorher {old})!", old=show(r["before"], b))))
        else:
            top = (min if b["better"] == "weniger" else max)(r["value"] for r in rows)
            lines.append(f"🎮 {b['title']}: " + _tr("bestes Ergebnis {value} ({n}× gespielt)", value=show(top, b), n=len(rows)))
    return "\n".join(lines)


def overview_line() -> str:
    """Überblick: nur an Tagen mit einem neuen Rekord."""
    today = date.today()
    hits = [f"{b['title']} {show(r['value'], b)}" for b, rows in _between(today, today) for r in [x for x in rows if x["record"] and x["before"] is not None][-1:]]
    return ("🏆 " + _tr("Neuer Rekord heute:") + " " + ", ".join(hits)) if hits else ""
