"""Anordnung der Karten im Dashboard – gilt für ALLE Geräte (wird am Pi gespeichert).

Zwei Arten:
  "smart"   (Standard) Die Karten ordnen sich selbst: Was am häufigsten aufgesucht wird, rückt nach oben.
  "custom"  Eigene, feste Reihenfolge.
Aufgesucht = über Menü/Schnellzugriff angesprungen oder in der Karte etwas angetippt. Alte Besuche
verblassen (halbe Wirkung nach rund drei Wochen), damit sich die Ordnung an neue Gewohnheiten anpasst.
"""
import json
import re
import threading
from datetime import date
from typing import Any, Dict, List, Optional

from database import meta_get, meta_set

DEFAULT = ["geraete", "history", "gesundheit", "aufgaben", "gewohnheiten", "anbord", "advent", "haushalt", "highscores", "notizen", "wetter", "mail",
           "ablage", "dateien", "pi", "waechter", "werbeblocker", "temperatur", "system"]
# Menü (Leiste oben, Leiste unten, „Mehr“): (Schlüssel, Ziel, Symbol, Name, Kurzname) in der Grund-Reihenfolge.
# Die Reihenfolge passt sich an, was Du am häufigsten öffnest – gezählt werden dieselben Besuche wie bei den Karten.
NAV = [
    ("geraete", "#geraete", "battery", "Geräte & Akkus", "Geräte"),
    ("aufgaben", "#aufgaben", "tasks", "Aufgaben", "Aufgaben"),
    ("wetter", "#wetter", "cloud", "Wetter", "Wetter"),
    ("mail", "#mail", "mail", "Mail", "Mail"),
    ("pi", "#pi", "cpu", "Pi-Status", "Pi"),
    ("gewohnheiten", "#gewohnheiten", "target", "Gewohnheiten", "Routinen"),
    ("anbord", "#anbord", "sub", "An Bord", "An Bord"),
    ("haushalt", "#haushalt", "wallet", "Haushaltsbuch", "Geld"),
    ("highscores", "/highscores", "trophy", "Highscores", "Rekorde"),
    ("notizen", "#notizen", "note", "Notizen", "Notizen"),
    ("advent", "#advent", "gift", "Adventkalender", "Advent"),
    ("history", "#history", "chart", "Akku-Verlauf", "Verlauf"),
    ("gesundheit", "#gesundheit", "heart", "Akku-Gesundheit & Schätzung", "Akku"),
    ("ablage", "#ablage", "clipboard", "Zwischenablage", "Ablage"),
    ("dateien", "#dateien", "folder", "Dateien", "Dateien"),
    ("waechter", "#waechter", "shield", "Wächter", "Wächter"),
    ("werbeblocker", "#werbeblocker", "shield", "Werbeblocker", "Blocker"),
    ("temperatur", "#temperatur", "thermo", "Temperatur", "Temp."),
    ("system", "#system", "terminal", "System", "System"),
    ("statistik", "/statistik", "chart", "Statistik", "Statistik"),
    ("module", "/module", "grid", "Module ein- und ausschalten", "Module"),
    ("myway", "/myway", "edit", "My Own Way – eigene Einstellungen", "My Way"),
    ("fussstapfen", "/fussstapfen", "home", "Fußstapfen (Weltkugel)", "Orte"),
    ("terminal", "/terminal", "terminal", "Terminal", "Terminal"),
]
NAV_KEYS = [n[0] for n in NAV]
NAV_LEAD = 2.0                 # so viel Vorsprung braucht ein Menüpunkt, um einen anderen zu überholen
DECAY_PER_DAY = 0.967          # ≈ halbe Wirkung nach 3 Wochen
MIN_LEAD = 3.0                 # so viel Vorsprung braucht eine Karte, um eine andere zu überholen (kein Hin-und-her)
_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
_lock = threading.Lock()


def _load() -> Dict[str, Any]:
    try:
        data = json.loads(meta_get("dash_layout") or "{}")
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    visits = data.get("visits") if isinstance(data.get("visits"), dict) else {}
    order = [c for c in data.get("order") or [] if isinstance(c, str) and _ID.match(c)]
    return {"mode": "custom" if data.get("mode") == "custom" else "smart", "order": order,
            "visits": {k: float(v) for k, v in visits.items() if _ID.match(str(k)) and isinstance(v, (int, float))},
            "day": data.get("day") if isinstance(data.get("day"), str) else date.today().isoformat(),
            "smart": [c for c in data.get("smart") or [] if isinstance(c, str) and _ID.match(c)],
            "nav": [c for c in data.get("nav") or [] if isinstance(c, str) and _ID.match(c)]}


def _save(data: Dict[str, Any]) -> None:
    meta_set("dash_layout", json.dumps(data, separators=(",", ":")))


def _decay(data: Dict[str, Any]) -> None:
    today = date.today()
    try:
        days = (today - date.fromisoformat(data["day"])).days
    except ValueError:
        days = 0
    if days > 0:
        f = DECAY_PER_DAY ** days
        data["visits"] = {k: round(v * f, 3) for k, v in data["visits"].items() if v * f >= 0.05}
        data["day"] = today.isoformat()


def _complete(order: List[str]) -> List[str]:
    """Unbekannte raus, fehlende (neue Karten) gleich hinter ihrem Vorgänger aus DEFAULT einfügen, nichts doppelt."""
    seen, out = set(), []
    for c in order:
        if c in DEFAULT and c not in seen:
            seen.add(c)
            out.append(c)
    for i, c in enumerate(DEFAULT):
        if c in seen:
            continue
        prev = next((DEFAULT[j] for j in range(i - 1, -1, -1) if DEFAULT[j] in seen), None)
        out.insert(out.index(prev) + 1 if prev else 0, c)
        seen.add(c)
    return out


def _smart(data: Dict[str, Any]) -> List[str]:
    """Nach Besuchen ordnen – ausgehend von der letzten Ordnung, damit Karten nicht bei jedem Besuch springen:
    eine Karte überholt die davor erst mit klarem Vorsprung."""
    order = _complete(data.get("smart") or DEFAULT)
    v = data["visits"]
    for _ in range(len(order)):                      # ein paar Durchläufe "nach oben blubbern"
        moved = False
        for i in range(1, len(order)):
            if v.get(order[i], 0.0) > v.get(order[i - 1], 0.0) + MIN_LEAD:
                order[i - 1], order[i] = order[i], order[i - 1]
                moved = True
        if not moved:
            break
    return order


def order() -> List[str]:
    data = _load()
    return _complete(data["order"]) if data["mode"] == "custom" else _smart(data)


def state() -> Dict[str, Any]:
    data = _load()
    return {"mode": data["mode"], "order": order(), "default": DEFAULT,
            "visits": {k: round(v, 1) for k, v in sorted(data["visits"].items(), key=lambda x: -x[1])}}


def visit(card: str) -> None:
    if card not in DEFAULT and card not in NAV_KEYS:
        return
    with _lock:
        data = _load()
        _decay(data)
        data["visits"][card] = round(data["visits"].get(card, 0.0) + 1.0, 3)
        data["smart"] = _smart(data)
        data["nav"] = _nav_order(data)
        _save(data)


def _nav_order(data: Dict[str, Any]) -> List[str]:
    """Wie bei den Karten: von der letzten Menü-Reihenfolge aus, ein Punkt rückt erst mit klarem Vorsprung vor."""
    saved = [k for k in (data.get("nav") or []) if k in NAV_KEYS]
    order = saved + [k for k in NAV_KEYS if k not in saved]
    v = data["visits"]
    for _ in range(len(order)):
        moved = False
        for i in range(1, len(order)):
            if v.get(order[i], 0.0) > v.get(order[i - 1], 0.0) + NAV_LEAD:
                order[i - 1], order[i] = order[i], order[i - 1]
                moved = True
        if not moved:
            break
    return order


def nav(available: List[str], labels: Optional[Dict[str, str]] = None) -> List[Dict[str, str]]:
    """Menüpunkte in intelligenter Reihenfolge – nur die, die es gerade gibt (z. B. Advent nur im Dezember)."""
    data = _load()
    meta = {n[0]: n for n in NAV}
    out = []
    for k in _nav_order(data):
        if k not in available:
            continue
        key, href, icon, name, short = meta[k]
        from services.i18n import t
        name, short = t(name), t(short)
        if labels and k in labels:
            name = short = labels[k]
        out.append({"key": key, "href": href, "icon": icon, "name": name, "short": short})
    return out


def save(mode: str, new_order: List[str]) -> Dict[str, Any]:
    with _lock:
        data = _load()
        data["mode"] = "custom" if mode == "custom" else "smart"
        if data["mode"] == "custom":
            data["order"] = _complete([c for c in new_order if isinstance(c, str)])
        _save(data)
    return state()


def reset_visits() -> Dict[str, Any]:
    with _lock:
        data = _load()
        data["visits"], data["smart"], data["nav"] = {}, [], []
        _save(data)
    return state()
