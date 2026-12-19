"""Geheime Abzeichen außerhalb der Geschichte – versiegelt.

Kleine versteckte Aufgaben im Dashboard (eine bestimmte Aufgabe zu einer bestimmten Uhrzeit erledigen, eine besondere
Notiz …). Welche das sind, steht nirgends im Klartext: In story/nautilus.sealed liegt unter „funde“ nur eine Liste
verschlüsselter Kästchen. Der Schlüssel zu einem Kästchen ist die Handlung selbst.

Ablauf bei jeder Handlung im Dashboard:
  Handlung → Kandidaten wie „aufgabe:<titel>@<hh:mm>“ (Art und Werte normalisiert)
           → PBKDF2-HMAC-SHA256(Kandidat, „funde:“ + salt) → 64 Byte
           → die ersten 12 Byte (hex) sind die Kennung; gibt es ein Kästchen dazu, öffnen die letzten 32 Byte es
Arten: aufgabe (Titel, optional mit Uhrzeit), aufgabe@<zeit> (irgendeine Aufgabe zu dieser Uhrzeit), notiz (Text),
ausgabe (Betrag in Cent), gewohnheit (Name).
Verschlüsselung wie bei der Geschichte: SHA-256-Schlüsselstrom (HMAC(k,"enc") ‖ Nonce ‖ Zähler), Echtheit per HMAC.
"""
import base64
import hashlib
import hmac
import json
import logging
import re
import unicodedata
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional
from services.i18n import t as _tr

log = logging.getLogger("myweb.funde")

KDF_ITER = 30_000
META_KEY = "funde"


# ---------- Krypto ----------

def norm(text: str) -> str:
    """Groß/klein, Satzzeichen, Emojis und doppelte Leerzeichen spielen keine Rolle."""
    t = unicodedata.normalize("NFKC", str(text)).casefold()
    t = re.sub(r"[^\w]+", " ", t, flags=re.UNICODE).replace("_", " ")
    return " ".join(t.split())


def candidate(art: str, wert: str = "", zeit: str = "") -> str:
    out = art + (":" + norm(wert) if wert else "")
    return out + ("@" + zeit if zeit else "")


def derive(cand: str, salt: str) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", cand.encode(), ("funde:" + salt).encode(), KDF_ITER, 64)


def fund_id(key: bytes) -> str:
    return key[:12].hex()


def _hm(key: bytes, msg: bytes) -> bytes:
    return hmac.new(key, msg, hashlib.sha256).digest()


def _stream(key: bytes, nonce: bytes, n: int) -> bytes:
    ek, out, i = _hm(key, b"enc"), bytearray(), 0
    while len(out) < n:
        out += hashlib.sha256(ek + nonce + i.to_bytes(4, "big")).digest()
        i += 1
    return bytes(out[:n])


def seal_box(key: bytes, plain: bytes, nonce: bytes) -> Dict[str, str]:
    k = key[32:]
    ct = bytes(a ^ b for a, b in zip(plain, _stream(k, nonce, len(plain))))
    tag = _hm(_hm(k, b"mac"), nonce + ct)[:16]
    return {"n": base64.b64encode(nonce).decode(), "c": base64.b64encode(ct).decode(), "t": base64.b64encode(tag).decode()}


def open_box(key: bytes, box: Dict[str, str]) -> Optional[Dict[str, Any]]:
    try:
        k = key[32:]
        nonce, ct, tag = (base64.b64decode(box[x]) for x in ("n", "c", "t"))
        if not hmac.compare_digest(_hm(_hm(k, b"mac"), nonce + ct)[:16], tag):
            return None
        return json.loads(bytes(a ^ b for a, b in zip(ct, _stream(k, nonce, len(ct)))).decode())
    except (KeyError, ValueError, TypeError):
        return None


# ---------- Bestand ----------

def _sealed() -> Dict[str, Any]:
    try:
        from services import story
        b = story.load_bundle()
        return {"salt": b["basis"]["salt"], "boxes": (b.get("funde") or {}).get("liste") or {}}
    except Exception:          # keine Geschichte (Modul aus, Datei fehlt) → keine Funde
        return {"salt": "", "boxes": {}}


def _found() -> List[Dict[str, Any]]:
    from database import meta_get
    try:
        data = json.loads(meta_get(META_KEY) or "[]")
        return [f for f in data if isinstance(f, dict) and f.get("id")]
    except ValueError:
        return []


def _save(found: List[Dict[str, Any]]) -> None:
    from database import meta_set
    meta_set(META_KEY, json.dumps(found, ensure_ascii=False, separators=(",", ":")))


def state() -> Dict[str, Any]:
    """Für Dashboard und Berichte: gefundene Abzeichen und wie viele es insgesamt gibt."""
    found = _found()
    total = max(len(_sealed()["boxes"]), len(found))
    return {"gefunden": found, "gesamt": total, "offen": total - len(found)}


def check(candidates: Iterable[str]) -> Optional[Dict[str, Any]]:
    """Öffnet ein noch nicht gefundenes Kästchen, falls einer der Kandidaten passt. Gibt das neue Abzeichen zurück."""
    sealed = _sealed()
    if not sealed["boxes"]:
        return None
    have = {f["id"] for f in _found()}
    for cand in dict.fromkeys(candidates):
        key = derive(cand, sealed["salt"])
        fid = fund_id(key)
        box = sealed["boxes"].get(fid)
        if not box or fid in have:
            continue
        inhalt = open_box(key, box)
        if not inhalt:
            continue
        fund = {"id": fid, "symbol": str(inhalt.get("s", "🏅"))[:8], "name": str(inhalt.get("n", "Geheimes Abzeichen"))[:60],
                "text": str(inhalt.get("t", ""))[:300], "at": datetime.now().astimezone().isoformat(timespec="seconds")}
        _save(_found() + [fund])
        _announce(fund)
        return fund
    return None


def _announce(fund: Dict[str, Any]) -> None:
    try:
        from services import notify
        if notify.push_configured():
            notify.push(_tr("{v0} Geheimes Abzeichen: {v1}", v0=fund['symbol'], v1=fund['name']), fund["text"] or _tr("Gefunden!"))
    except Exception as exc:          # Mitteilung ist nett, aber nicht wichtig
        log.info("Fund-Mitteilung nicht gesendet: %s", exc)


# ---------- Handlungen im Dashboard ----------

def _clock() -> str:
    return datetime.now().astimezone().strftime("%H:%M")


def on_task_done(title: str) -> Optional[Dict[str, Any]]:
    t = _clock()
    return check([candidate("aufgabe", title, t), candidate("aufgabe", title), candidate("aufgabe", "", t)])


def on_note(text: str) -> Optional[Dict[str, Any]]:
    return check([candidate("notiz", text)]) if len(text) <= 120 else None


def on_expense(cents: int) -> Optional[Dict[str, Any]]:
    return check([candidate("ausgabe", str(int(cents)))])


def on_habit(name: str) -> Optional[Dict[str, Any]]:
    return check([candidate("gewohnheit", name)])


def safely(fn, *args) -> Optional[Dict[str, Any]]:
    """Ein Fehler beim Prüfen darf die eigentliche Handlung (Aufgabe, Notiz …) nie stören."""
    try:
        return fn(*args)
    except Exception as exc:
        log.warning("Fundprüfung fehlgeschlagen: %s", exc)
        return None


def week_text(start_iso: str) -> str:
    """Wochenbericht: in dieser Woche gefundene geheime Abzeichen."""
    new = [f for f in _found() if f.get("at", "") >= start_iso]
    if not new:
        return ""
    return _tr("Geheimes entdeckt: ") + " · ".join(f"{f['symbol']} {f['name']}" for f in new)
