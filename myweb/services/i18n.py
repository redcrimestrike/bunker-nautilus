"""Sprachen der Oberfläche: Deutsch (Original) und Englisch.

Alle Texte stehen im Code auf Deutsch. ``i18n/en.json`` ordnet jedem deutschen Text seine englische Fassung zu.
Fehlt eine Übersetzung, bleibt der deutsche Text stehen – es wird nie etwas leer.

Platzhalter: ``t("Noch {n} Tage", n=3)`` – in beiden Sprachen mit denselben Namen in geschweiften Klammern.
Die Sprache gilt für das ganze Nautilus (Oberfläche, Berichte, Mitteilungen) und lässt sich jederzeit umschalten
(Assistent oder „Darstellung“); Vorgabe aus der .env: ``MYWEB_LANG=en``.
"""
import json
import time
from typing import Any, Dict

import config
from database import meta_get, meta_set

LANGS = {"de": "Deutsch", "en": "English"}
META_KEY = "lang"
_DIR = config.BASE_DIR / "i18n"
_tables: Dict[str, Dict[str, Any]] = {}
_lang_cache = {"value": None, "at": 0.0}


def default_lang() -> str:
    v = (getattr(config, "LANG", "") or "de").strip().lower()[:2]
    return v if v in LANGS else "de"


def lang() -> str:
    """Aktuelle Sprache – kurz zwischengespeichert, damit nicht jeder Text die Datenbank fragt."""
    now = time.monotonic()
    if _lang_cache["value"] is None or now - _lang_cache["at"] > 5:
        try:
            v = meta_get(META_KEY)
        except Exception:      # z. B. Datenbank noch nicht angelegt
            v = None
        _lang_cache["value"] = v if v in LANGS else default_lang()
        _lang_cache["at"] = now
    return _lang_cache["value"]


def set_lang(code: str) -> str:
    code = (code or "").strip().lower()[:2]
    if code not in LANGS:
        raise ValueError(f"Unbekannte Sprache: {code}")
    meta_set(META_KEY, code)
    _lang_cache.update(value=code, at=time.monotonic())
    return code


def table(code: str) -> Dict[str, str]:
    """Übersetzungstabelle einer Sprache (wird neu gelesen, wenn sich die Datei ändert)."""
    if code == "de":
        return {}
    path = _DIR / f"{code}.json"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    entry = _tables.get(code)
    if not entry or entry["mtime"] != mtime:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        entry = {"mtime": mtime, "data": {k: v for k, v in data.items() if isinstance(v, str) and v}}
        _tables[code] = entry
    return entry["data"]


def version(code: str) -> int:
    try:
        return int((_DIR / f"{code}.json").stat().st_mtime)
    except OSError:
        return 0


def t(text: str, /, _lang: str = "", **values: Any) -> str:
    """Text in der aktuellen Sprache; Platzhalter werden danach eingesetzt."""
    code = _lang or lang()
    out = table(code).get(text, text) if code != "de" else text
    if values:
        try:
            out = out.format(**values)
        except (KeyError, IndexError, ValueError):
            out = text.format(**values) if text != out else out
    return out


def js_payload(code: str) -> str:
    """Inhalt von /i18n.js: Übersetzungen plus die Funktion T() für die Skripte im Browser."""
    data = json.dumps(table(code), ensure_ascii=False, separators=(",", ":"))
    return ("window.__L=" + json.dumps(code) + ";window.__T=" + data + ";"
            "window.T=function(s,v){var o=(window.__T&&window.__T[s])||s;"
            "if(v){for(var k in v){o=o.split('{'+k+'}').join(v[k]);}}return o;};")
