"""„My Own Way“: Nautilus nach eigenem Geschmack einstellen – ohne die .env anzufassen.

Was sich einstellen lässt: Zeiten der Berichte, Nachtruhe, Erinnerungen, Akku-Warnungen, Regen-Radar,
wie laut jede Art von Mitteilung kommt – und ob die Startanimation läuft.
Was bewusst NICHT einstellbar ist: Logo, Name, Farben der Marke und die Startanimation selbst (nur ausschalten).

Gilt nur, solange das Modul „myway“ eingeschaltet ist. Ausgeschaltet greifen wieder die Werte aus der .env
bzw. die eingebauten Standards – gespeichert bleibt trotzdem alles (Tabelle meta, Schlüssel „myway“).
"""
import json
import re
from typing import Any, Dict, List, Optional

import config
from database import meta_get, meta_set
from services.i18n import t as _tr

META_KEY = "myway"
TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
HOURS = re.compile(r"^([01]?\d|2[0-3])-([01]?\d|2[0-3])$")
WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

# Einstellungen, die einen Wert aus config ersetzen: Name → (Art, Gruppe, Beschriftung, Hinweis)
#   time = HH:MM oder „aus“ · hours = „22-7“ · int = Zahl mit Grenzen · onoff · day = Wochentag 0–6
SETTINGS: Dict[str, Dict[str, Any]] = {
    "REPORT_TIME":   {"kind": "time", "group": "berichte", "label": "☀️ Morgenbericht"},
    "EVENING_TIME":  {"kind": "time", "group": "berichte", "label": "🌙 Abendbericht"},
    "WEEKLY_TIME":   {"kind": "time", "group": "berichte", "label": "📊 Wochenrückblick – Uhrzeit"},
    "WEEKLY_DAY":    {"kind": "day", "group": "berichte", "label": "📊 Wochenrückblick – Tag", "default": 6},
    "QUIET_HOURS":   {"kind": "hours", "off": True, "group": "ruhe", "label": "🌙 Nachtruhe",
                      "hint": "In dieser Zeit kommen normale Mitteilungen ohne Ton. Wichtiges klingelt weiter."},
    "HABIT_REMINDER": {"kind": "time", "group": "ruhe", "label": "🎯 Erinnerung an offene Gewohnheiten"},
    "RAIN_HOURS":    {"kind": "hours", "group": "ruhe", "label": "🌂 Regen-Radar meldet nur zwischen"},
    "BATTERY_ALERT_THRESHOLD": {"kind": "int", "min": 5, "max": 50, "group": "akku", "label": "🪫 Akku-Warnung ab", "unit": "%"},
    "CHARGE_REMINDER": {"kind": "time", "auto": True, "group": "akku", "label": "🔌 Lade-Erinnerung",
                        "hint": "„Automatisch“ = kurz nach Deiner gewohnten Schlafenszeit (lernt Nautilus selbst)."},
    "CHARGE_REMINDER_BELOW": {"kind": "int", "min": 10, "max": 90, "group": "akku", "label": "🔌 Lade-Erinnerung, wenn morgens unter", "unit": "%"},
    "BATTERY_FULL_PUSH": {"kind": "onoff", "group": "akku", "label": "🔋 Mitteilung bei 100 %"},
    "SILENT_HOURS":  {"kind": "int", "min": 0, "max": 72, "group": "akku", "label": "📵 „Gerät meldet sich nicht“ nach", "unit": "h",
                      "hint": "0 = nie melden."},
}

# Arten von Mitteilungen und wie laut sie kommen sollen
CATEGORIES: Dict[str, Dict[str, str]] = {
    "akku":          {"label": "🔋 Akkus & Geräte"},
    "erinnerungen":  {"label": "🔔 Erinnerungen an Aufgaben"},
    "gewohnheiten":  {"label": "🎯 Gewohnheiten & Tauchgang"},
    "berichte":      {"label": "📰 Berichte (Morgen, Abend, Woche)"},
    "wetter":        {"label": "🌤️ Wetterwarnungen & Regen"},
    "mail":          {"label": "📬 Neue Mails"},
    "sicherheit":    {"label": "🔐 Sicherheit (Anmeldungen, neue Geräte)"},
    "system":        {"label": "🖥️ Pi, Internet, SD-Karte & Werbeblocker"},
    "budget":        {"label": "💶 Haushaltsbuch"},
    "updates":       {"label": "⬆️ Updates & Neustarts"},
    "feste":         {"label": "🎄 Feste, Geburtstag & Storymodus"},
}
LEVELS = ["standard", "lauter", "leiser", "stumm", "aus"]
LEVEL_LABELS = {"standard": "Wie vorgesehen", "lauter": "Eine Stufe lauter", "leiser": "Eine Stufe leiser",
                "stumm": "Ohne Ton", "aus": "Gar nicht"}
GROUPS = {"berichte": "📰 Berichte", "ruhe": "🌙 Ruhezeiten & Erinnerungen", "akku": "🔋 Akku"}


class MyWayError(ValueError):
    pass


def _on() -> bool:
    from services import modules
    return modules.is_on("myway")


def _stored() -> Dict[str, Any]:
    try:
        data = json.loads(meta_get(META_KEY) or "{}")
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def _default(name: str) -> Any:
    spec = SETTINGS[name]
    value = spec["default"] if "default" in spec else getattr(config, name)
    if spec["kind"] == "int" and isinstance(value, float) and value.is_integer():
        value = int(value)                       # 12.0 → 12
    return value


def get(name: str) -> Any:
    """Wert einer Einstellung: eigener Wert (wenn „My Own Way“ an ist), sonst .env bzw. Standard."""
    if _on():
        value = _stored().get("values", {}).get(name)
        if value is not None:
            return value
    return _default(name)


def level(kind: str, priority: int) -> Optional[int]:
    """Lautstärke einer Mitteilung nach eigener Wahl; None = gar nicht schicken."""
    if not kind or not _on():
        return priority
    choice = _stored().get("levels", {}).get(kind, "standard")
    if choice == "aus":
        return None
    if choice == "stumm":
        return 2
    if choice == "lauter":
        return min(5, priority + 1)
    if choice == "leiser":
        return max(2, priority - 1)
    return priority


def intro_off() -> bool:
    """Startanimation für alle Geräte aus? (Sie bleibt erhalten – sie läuft nur nicht.)"""
    return _on() and bool(_stored().get("intro_off"))


# ---------- Prüfen & Speichern ----------

def _clean(name: str, raw: Any) -> Any:
    spec = SETTINGS[name]
    kind = spec["kind"]
    text = str(raw).strip().lower() if raw is not None else ""
    if kind == "time":
        if text in ("aus", "off", "nein", ""):
            return "aus"
        if spec.get("auto") and text == "auto":
            return "auto"
        m = TIME.match(text)
        if not m:
            raise MyWayError(_tr("{label}: Uhrzeit bitte als HH:MM, z. B. 07:30 (oder „aus“).", label=_tr(spec["label"])))
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    if kind == "hours":
        if spec.get("off") and text in ("aus", "off", "nein"):
            return "aus"
        m = HOURS.match(text.replace(" ", ""))
        if not m:
            raise MyWayError(_tr("{label}: bitte als „von-bis“ in Stunden, z. B. 22-7.", label=_tr(spec["label"])))
        return f"{int(m.group(1))}-{int(m.group(2))}"
    if kind == "int":
        try:
            value = int(float(text.replace(",", ".")))
        except ValueError:
            raise MyWayError(_tr("{label}: bitte eine Zahl.", label=_tr(spec["label"])))
        if not spec["min"] <= value <= spec["max"]:
            raise MyWayError(_tr("{label}: bitte zwischen {a} und {b}.", label=_tr(spec["label"]), a=spec["min"], b=spec["max"]))
        return value
    if kind == "onoff":
        return text in ("1", "true", "an", "on", "ja", "yes")
    if kind == "day":
        try:
            value = int(text)
        except ValueError:
            raise MyWayError(_tr("Ungültiger Wochentag."))
        if not 0 <= value <= 6:
            raise MyWayError(_tr("Ungültiger Wochentag."))
        return value
    raise MyWayError(_tr("Unbekannte Einstellung."))


def save(values: Dict[str, Any], levels: Dict[str, str], intro_off_value: bool) -> Dict[str, Any]:
    """Alles auf einmal speichern. Werte gleich dem Standard werden nicht gespeichert (bleiben „Standard“)."""
    stored = {"values": {}, "levels": {}, "intro_off": bool(intro_off_value)}
    for name, raw in (values or {}).items():
        if name not in SETTINGS:
            raise MyWayError(_tr("Unbekannte Einstellung."))
        value = _clean(name, raw)
        if _normal(name, value) != _normal(name, _default(name)):
            stored["values"][name] = value
    for kind, choice in (levels or {}).items():
        if kind not in CATEGORIES or choice not in LEVELS:
            raise MyWayError(_tr("Unbekannte Einstellung."))
        if choice != "standard":
            stored["levels"][kind] = choice
    meta_set(META_KEY, json.dumps(stored, ensure_ascii=False))
    return {"status": "ok", "message": _tr("Gespeichert – gilt ab sofort.")}


def reset() -> Dict[str, Any]:
    meta_set(META_KEY, "{}")
    return {"status": "ok", "message": _tr("Alles wieder wie vorgesehen.")}


def _normal(name: str, value: Any) -> str:
    text = str(value).strip().lower()
    return "aus" if text in ("off", "nein", "") else text


# ---------- Anzeige ----------

def _display(name: str, value: Any) -> str:
    kind = SETTINGS[name]["kind"]
    if kind == "onoff":
        return _tr("an") if value else _tr("aus")
    if kind == "day":
        return _tr(WEEKDAYS[int(value)])
    if kind == "int":
        return f"{value} {SETTINGS[name].get('unit', '')}".strip()
    if kind == "hours":
        if not HOURS.match(str(value).replace(" ", "")):
            return _tr("aus") if SETTINGS[name].get("off") else str(value)
        a, b = (int(x) for x in str(value).split("-"))
        return _tr("{a} bis {b} Uhr", a=a, b=b)
    if str(value).lower() in ("aus", "off", "nein", ""):
        return _tr("aus")
    return _tr("automatisch") if str(value).lower() == "auto" else str(value)


def view() -> Dict[str, Any]:
    """Alles für die Seite: Gruppen mit Feldern, Mitteilungs-Arten, Startanimation."""
    stored = _stored()
    own = stored.get("values", {})
    groups: List[Dict[str, Any]] = []
    for gkey, gname in GROUPS.items():
        fields = []
        for name, spec in SETTINGS.items():
            if spec["group"] != gkey:
                continue
            value = own.get(name, _default(name))
            if spec["kind"] == "time" and TIME.match(str(value)):
                value = str(value).zfill(5)          # „7:30“ aus der .env → „07:30“, sonst bliebe das Zeitfeld leer
            if spec["kind"] == "hours" and not HOURS.match(str(value).replace(" ", "")):
                value = "aus"                        # „aus“ (oder ein Tippfehler) in der .env
            fields.append({"name": name, "kind": spec["kind"], "label": _tr(spec["label"]), "hint": _tr(spec.get("hint", "")),
                           "value": value, "own": name in own, "default": _display(name, _default(name)),
                           "auto": spec.get("auto", False), "off": spec.get("off", False), "min": spec.get("min"), "max": spec.get("max"),
                           "unit": spec.get("unit", "")})
        groups.append({"key": gkey, "name": _tr(gname), "fields": fields})
    levels = stored.get("levels", {})
    cats = [{"key": k, "label": _tr(v["label"]), "value": levels.get(k, "standard")} for k, v in CATEGORIES.items()]
    return {"on": _on(), "groups": groups, "categories": cats,
            "levels": [{"key": k, "label": _tr(LEVEL_LABELS[k])} for k in LEVELS],
            "weekdays": [_tr(d) for d in WEEKDAYS], "intro_off": bool(stored.get("intro_off"))}


def summary_text() -> str:
    """BIG GET „⚙️ My Own Way“: nur ansehen – geändert wird im Dashboard."""
    stored = _stored()
    own = stored.get("values", {})
    lines = [_tr("⚙️ MY OWN WAY")]
    for gkey, gname in GROUPS.items():
        lines.append("")
        lines.append(_tr(gname))
        for name, spec in SETTINGS.items():
            if spec["group"] == gkey:
                mark = " ✏️" if name in own else ""
                lines.append(f"• {_tr(spec['label'])}: {_display(name, own.get(name, _default(name)))}{mark}")
    changed = [(k, v) for k, v in stored.get("levels", {}).items() if k in CATEGORIES]
    lines.append("")
    lines.append(_tr("🔔 Mitteilungen"))
    if changed:
        lines += [f"• {_tr(CATEGORIES[k]['label'])}: {_tr(LEVEL_LABELS[v])}" for k, v in changed]
    else:
        lines.append(_tr("• alle wie vorgesehen"))
    lines.append("")
    lines.append(_tr("🎬 Startanimation: {v}", v=_tr("aus") if stored.get("intro_off") else _tr("an")))
    lines.append("")
    lines.append(_tr("✏️ = selbst eingestellt · Ändern im Dashboard unter „My Own Way“."))
    return "\n".join(lines)
