"""Module: jeder Bereich von Bunker: Nautilus lässt sich einzeln ein- und ausschalten oder ganz entfernen.

Ein Modul weiß, was zu ihm gehört: Karten im Dashboard, Menüpunkte, Schnittstellen (Router), Hintergrund-Aufgaben
im Zeitplan, Punkte in den Kurzbefehlen (BIG GET/POST/Command), Teile der Berichte und seine Datentabellen.

- „Aus“: alles davon verschwindet bzw. ruht – die Daten bleiben erhalten, Einschalten holt alles zurück.
- „Entfernen“: wie „Aus“, und zusätzlich werden die Daten des Moduls gelöscht. Die Programmdateien bleiben liegen,
  damit Updates weiter funktionieren – das Modul ist danach aber vollständig still.
Der Zustand liegt in der Tabelle meta unter „modules“ ({schlüssel: {"on": bool, "removed": bool}}).
"""
import json
import re
import shutil
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from fastapi import HTTPException

import config
from database import get_db, meta_get, meta_set
from services.i18n import t as _tr

META_KEY = "modules"

# key, Name, Symbol, Beschreibung, Karten, Menüpunkte, Router, Zeitplan-Aufgaben, Kurzbefehl-Anfänge,
# Bericht-Anfänge, Tabellen, standardmäßig an?
MODULES: List[Dict[str, Any]] = [
    {"key": "akku", "name": "Geräte & Akkus", "icon": "🔋",
     "text": "Akkustand aller Geräte (iPhone-Kurzbefehl, PC-Skript), Verlauf, Akku-Gesundheit, lernende Akku-Schätzung und Warnungen.",
     "cards": ["geraete", "history", "gesundheit"], "nav": ["geraete", "history", "gesundheit"], "routers": ["battery"],
     "jobs": ["Schätzproben", "Stille Geräte", "Zusatz-Mitteilungen", "Nutzungs-Signal"],
     "shortcuts": ["🔋", "Akku", "Akkustand", "Akkustandschätzung"], "reports": ["🔋"],
     "tables": ["device_status", "battery_alerts", "battery_probes", "battery_probe_settings", "activity"]},
    {"key": "aufgaben", "name": "Aufgaben", "icon": "✅",
     "text": "Aufgaben mit Fälligkeit und Erinnerung per Push.",
     "cards": ["aufgaben"], "nav": ["aufgaben"], "routers": ["tasks"], "jobs": ["Erinnerungen"],
     "shortcuts": ["✅", "Aufgabe mit Erinnerung", "Erinnerungen"], "reports": ["✅"], "tables": ["tasks"]},
    {"key": "gewohnheiten", "name": "Gewohnheiten & Tauch-Welt", "icon": "🎯",
     "text": "Gewohnheiten abhaken – je öfter, desto tiefer taucht die Nautilus: Ränge, Tagesaufgaben, Schatzkisten, Logbuch.",
     "cards": ["gewohnheiten", "anbord"], "nav": ["gewohnheiten", "anbord"], "routers": ["habits"],
     "jobs": ["Gewohnheiten", "Gewohnheits-Erinnerungen", "Gewohnheiten-Woche"],
     "shortcuts": ["🎯", "⚓"], "reports": ["🎯", "⚓"],
     "tables": ["habits", "habit_log", "habit_events", "habit_chests"]},
    {"key": "storymodus", "name": "Storymodus „Nautilus“", "icon": "📖",
     "text": "Das Spiel „Nautilus – Deeper than ever“: eine Geschichte in fünf Akten mit Rätseln, Seekarte, Werkstatt und mehreren Enden.",
     "cards": [], "nav": [], "routers": ["story"], "jobs": [],
     "shortcuts": ["📖"], "reports": [], "tables": ["story_save", "story_saves"]},
    {"key": "feste", "name": "Adventkalender & Geburtstag", "icon": "🎄",
     "text": "Im Dezember ein Adventkalender mit Tiefsee-Geschichten, am Geburtstag Glückwünsche und Geschenke.",
     "cards": ["advent", "geburtstag"], "nav": ["advent"], "routers": [], "jobs": ["Tauchgang & Feste"],
     "shortcuts": ["🎄"], "reports": [], "tables": []},
    {"key": "haushalt", "name": "Haushaltsbuch", "icon": "💶",
     "text": "Ausgaben und Einnahmen eintragen (auch per Kurzbefehl), Kategorien, Monatsbudget mit Warnung.",
     "cards": ["haushalt"], "nav": ["haushalt"], "routers": ["budget"], "jobs": [],
     "shortcuts": ["💶"], "reports": ["💶"], "tables": ["expenses"]},
    {"key": "highscores", "name": "Highscores", "icon": "🏆",
     "text": "Eigene Rekorde festhalten: Spiele mit Untertypen, Ergebnisse als Zahl oder Zeit, dazu ein kleiner Tracker mit Verlauf.",
     "cards": ["highscores"], "nav": ["highscores"], "routers": ["highscores"], "jobs": [],
     "shortcuts": ["🏆"], "reports": ["🏆"], "tables": ["highscore_entries", "highscore_boards"]},
    {"key": "notizen", "name": "Notizen", "icon": "🗒️",
     "text": "Schnelle Notizen vom iPhone oder aus dem Dashboard.",
     "cards": ["notizen"], "nav": ["notizen"], "routers": ["notes"], "jobs": [],
     "shortcuts": ["🗒️"], "reports": ["📝"], "tables": ["notes"]},
    {"key": "ablage", "name": "Zwischenablage", "icon": "📋",
     "text": "Text zwischen iPhone und PC hin- und herschicken.",
     "cards": ["ablage"], "nav": ["ablage"], "routers": ["clipboard"], "jobs": [],
     "shortcuts": ["📋"], "reports": [], "tables": ["clipboard"]},
    {"key": "dateien", "name": "Dateien", "icon": "📁",
     "text": "Dateien und Fotos vom iPhone auf dem Pi ablegen und wieder abholen.",
     "cards": ["dateien"], "nav": ["dateien"], "routers": ["files"], "jobs": [],
     "shortcuts": ["📁", "📥", "📤"], "reports": [], "tables": ["files"], "folders": ["FILES_DIR"]},
    {"key": "wetter", "name": "Wetter", "icon": "🌤️",
     "text": "Wetter für Deine Orte, Unwetterwarnungen und ein Regen-Radar, das kurz vor dem Regen Bescheid gibt.",
     "cards": ["wetter"], "nav": ["wetter"], "routers": ["weather"], "jobs": ["Regen-Radar", "Wetterwarnungen"],
     "shortcuts": ["🌤️", "Regen-Radar", "Wetterwarnungen"], "reports": ["🌤️"], "tables": []},
    {"key": "mail", "name": "E-Mail", "icon": "📬",
     "text": "Deine Postfächer lesen (nur lesend) und bei neuer Mail eine Mitteilung bekommen.",
     "cards": ["mail"], "nav": ["mail"], "routers": ["email", "mail"], "jobs": ["Mail-Wächter"],
     "shortcuts": ["📬", "Neue Mails", "Neueste Mail"], "reports": ["📧"], "tables": []},
    {"key": "fussstapfen", "name": "Fußstapfen", "icon": "📍",
     "text": "Dein Standort per iPhone-Automation – Deine Orte als leuchtende Kugeln auf einer 3D-Weltkugel. Bleibt nur auf Deinem Pi.",
     "cards": [], "nav": ["fussstapfen"], "routers": ["places"], "jobs": [],
     "shortcuts": ["📍"], "reports": ["📍"], "tables": ["locations", "place_names"]},
    {"key": "werbeblocker", "name": "Werbeblocker", "icon": "🛡️",
     "text": "Steuerung für Pi-hole (Werbung und Tracker im ganzen Heimnetz blockieren) direkt im Dashboard.",
     "cards": ["werbeblocker"], "nav": ["werbeblocker"], "routers": ["pihole"], "jobs": ["Werbeblocker"],
     "shortcuts": ["🛡️", "Werbeblocker"], "reports": [], "tables": ["pihole_daily"]},
    {"key": "waechter", "name": "Wächter", "icon": "🛰️",
     "text": "Behält Internet, SD-Karte, Anmeldungen am Pi und Tailscale im Blick und meldet sich bei Problemen.",
     "cards": ["waechter"], "nav": ["waechter"], "routers": [], "jobs": ["Wächter", "Tailscale-Wächter"],
     "shortcuts": [], "reports": [], "tables": ["net_checks", "security_events"]},
    {"key": "berichte", "name": "Berichte", "icon": "📰",
     "text": "Morgenbericht, Abendbericht und Wochenrückblick per Push und Mail.",
     "cards": [], "nav": [], "routers": [], "jobs": ["Morgenbericht", "Abendbericht", "Wochenrückblick"],
     "shortcuts": ["📰", "📨", "📊", "Morgenbericht", "Abendbericht", "Wochenrückblick"], "reports": [], "tables": []},
    {"key": "myway", "name": "My Own Way", "icon": "⚙️",
     "text": "Nautilus nach Deinem Geschmack: Zeiten der Berichte, Nachtruhe, Erinnerungen, Akku-Warnungen und wie laut jede Art von Mitteilung kommt. Die Startanimation lässt sich hier für alle Geräte ausschalten. Ausgeschaltet gilt wieder alles wie vorgesehen.",
     "cards": [], "nav": ["myway"], "routers": ["myway"], "jobs": [],
     "shortcuts": ["⚙️"], "reports": [], "tables": [], "default": False},
    {"key": "terminal", "name": "Terminal im Browser", "icon": "💻",
     "text": "Ein Linux-Terminal direkt im Dashboard. Mächtig: Wer Dein Passwort hat, kann damit alles auf dem Pi tun.",
     "cards": [], "nav": ["terminal"], "routers": ["terminal"], "jobs": [],
     "shortcuts": ["💻"], "reports": [], "tables": [], "default": False},
]
BY_KEY = {m["key"]: m for m in MODULES}


class ModuleError(ValueError):
    pass


# ---------- Zustand ----------

def _stored() -> Dict[str, Dict[str, bool]]:
    try:
        data = json.loads(meta_get(META_KEY) or "{}")
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def is_on(key: str) -> bool:
    mod = BY_KEY.get(key)
    if not mod:
        return True                                   # unbekannt = kein Modul = immer da
    entry = _stored().get(key)
    if entry is None:
        return bool(mod.get("default", True))
    return bool(entry.get("on"))


def state() -> List[Dict[str, Any]]:
    stored = _stored()
    out = []
    for m in MODULES:
        e = stored.get(m["key"], {})
        from services.i18n import t
        out.append({"key": m["key"], "name": t(m["name"]), "icon": m["icon"], "text": t(m["text"]), "on": is_on(m["key"]),
                    "removed": bool(e.get("removed")), "has_data": bool(m["tables"] or m.get("folders"))})
    return out


def set_on(key: str, on: bool) -> Dict[str, Any]:
    if key not in BY_KEY:
        raise ModuleError(_tr("Unbekanntes Modul."))
    data = _stored()
    data[key] = {"on": bool(on), "removed": False if on else bool(data.get(key, {}).get("removed"))}
    meta_set(META_KEY, json.dumps(data))
    return {"status": "ok", "key": key, "on": bool(on)}


def set_many(values: Dict[str, bool]) -> Dict[str, Any]:
    for key, on in values.items():
        set_on(key, on)
    return {"status": "ok", "modules": state()}


def remove(key: str) -> Dict[str, Any]:
    """Ausschalten und alle Daten des Moduls löschen."""
    mod = BY_KEY.get(key)
    if not mod:
        raise ModuleError(_tr("Unbekanntes Modul."))
    deleted = 0
    with get_db() as conn:
        existing = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table in mod["tables"]:
            if table in existing:
                deleted += conn.execute(f'DELETE FROM "{table}"').rowcount or 0
    for attr in mod.get("folders", []):
        folder = getattr(config, attr, None)
        # Nur den Inhalt des eigenen Ablage-Ordners löschen – nie etwas Kurzes wie / oder /home
        if folder and folder.is_dir() and len(folder.resolve().parts) > 3:
            for child in folder.iterdir():
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
    data = _stored()
    data[key] = {"on": False, "removed": True}
    meta_set(META_KEY, json.dumps(data))
    return {"status": "ok", "key": key, "deleted": deleted,
            "message": _tr("{v0} {v1} entfernt – {deleted} Einträge gelöscht.", v0=mod['icon'], v1=_tr(mod['name']), deleted=deleted)}


# ---------- Wo Module eingreifen ----------

def require(key: str) -> Callable[[], None]:
    """FastAPI-Abhängigkeit: Schnittstellen eines ausgeschalteten Moduls antworten mit 404."""
    def dep() -> None:
        if not is_on(key):
            raise HTTPException(status_code=404, detail=_tr("Das Modul „{v0}“ ist ausgeschaltet.", v0=_tr(BY_KEY[key]['name'])))
    return dep


def router_module(router_name: str) -> Optional[str]:
    for m in MODULES:
        if router_name in m["routers"]:
            return m["key"]
    return None


def job_on(job_name: str) -> bool:
    for m in MODULES:
        if job_name in m["jobs"]:
            return is_on(m["key"])
    return True


def _off_prefixes(field: str) -> List[str]:
    return [p for m in MODULES if not is_on(m["key"]) for p in m[field]]


def keep_items(items: Iterable[Sequence[Any]]) -> list:
    """Kurzbefehl-Punkte ausgeschalteter Module weglassen (erkannt am Anfang der Beschriftung)."""
    off = _off_prefixes("shortcuts")
    return [it for it in items if not any(str(it[0]).startswith(p) for p in off)]


def keep_sections(sections: Iterable[Tuple[str, Any]]) -> list:
    """Berichtsteile ausgeschalteter Module weglassen (erkannt am Anfang der Überschrift)."""
    off = _off_prefixes("reports")
    return [s for s in sections if not any(str(s[0]).startswith(p) for p in off)]


def nav_keys(keys: Iterable[str]) -> List[str]:
    off = {k for m in MODULES if not is_on(m["key"]) for k in m["nav"]}
    return [k for k in keys if k not in off]


def off_cards() -> List[str]:
    return [c for m in MODULES if not is_on(m["key"]) for c in m["cards"]]


_SECTION = re.compile(r'[ \t]*<section class="[^"]*"[^>]*\bid="([a-z-]+)"[^>]*>.*?</section>[ \t]*\n?', re.S)


_CHIP = re.compile(r'[ \t]*<a class="chip[^"]*" href="#([a-z-]+)"[^>]*>.*?</a>[ \t]*\n?', re.S)


def strip_cards(html: str) -> str:
    """Karten (und die Schnellinfos oben, die auf sie zeigen) ausgeschalteter Module aus der fertigen Seite entfernen.
    Karten sind nie ineinander verschachtelt, daher reicht ein einfaches Muster."""
    off = set(off_cards())
    if not off:
        return html
    html = _SECTION.sub(lambda m: "" if m.group(1) in off else m.group(0), html)
    return _CHIP.sub(lambda m: "" if m.group(1) in off else m.group(0), html)


def terminal_on() -> bool:
    return config.TERMINAL_ENABLED and is_on("terminal")
