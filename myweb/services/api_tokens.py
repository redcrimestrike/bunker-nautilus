"""Kurzbefehl-Schlüssel: eigene Zugangsschlüssel für Kurzbefehle, statt Benutzername + Passwort.

Vorteile gegenüber "Basic …" (= nur umcodiertes Passwort):
  • Das echte Passwort muss nie aufs iPhone.
  • Jeder Schlüssel ist einzeln widerrufbar – geht einer verloren, bleibt alles andere gültig.
  • Gespeichert wird nur ein Hash; der Schlüssel selbst wird genau einmal angezeigt.
Verwendung im Kurzbefehl: Header  Authorization = Bearer <schlüssel>
"""
import hashlib
import secrets
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from database import get_db
from services.i18n import t as _tr

PREFIX = "bn_"
TOUCH_EVERY = 300          # "zuletzt benutzt" höchstens alle 5 Minuten schreiben (schont die SD-Karte)

_lock = threading.Lock()
_cache: Optional[Dict[str, int]] = None      # Hash → ID
_touched: Dict[int, float] = {}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _ensure() -> None:
    with get_db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS api_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL, last_used TEXT, last_ip TEXT NOT NULL DEFAULT '')""")


def _load() -> Dict[str, int]:
    global _cache
    with _lock:
        if _cache is None:
            _ensure()
            with get_db() as conn:
                _cache = {r["hash"]: r["id"] for r in conn.execute("SELECT id, hash FROM api_tokens")}
        return _cache


def _reset() -> None:
    global _cache
    with _lock:
        _cache = None


def create(name: str) -> Dict[str, Any]:
    name = " ".join(name.split())[:40] or "Kurzbefehl"
    token = PREFIX + secrets.token_urlsafe(30)
    _ensure()
    with get_db() as conn:
        cur = conn.execute("INSERT INTO api_tokens (name, hash, created_at) VALUES (?, ?, ?)",
                           (name, _hash(token), datetime.now().astimezone().isoformat(timespec="seconds")))
    _reset()
    return {"id": cur.lastrowid, "name": name, "token": token, "header": f"Bearer {token}"}


def revoke(token_id: int) -> bool:
    _ensure()
    with get_db() as conn:
        gone = conn.execute("DELETE FROM api_tokens WHERE id = ?", (token_id,)).rowcount > 0
    _reset()
    return gone


def list_tokens() -> List[Dict[str, Any]]:
    _ensure()
    with get_db() as conn:
        rows = conn.execute("SELECT id, name, created_at, last_used, last_ip FROM api_tokens ORDER BY id").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["created"] = d["created_at"][8:10] + "." + d["created_at"][5:7] + "." + d["created_at"][:4]
        d["used"] = (datetime.fromisoformat(d["last_used"]).strftime("%d.%m. %H:%M") if d["last_used"] else _tr("noch nie"))
        out.append(d)
    return out


def check(token: str, ip: Optional[str] = None) -> Optional[int]:
    """Gültiger Schlüssel → ID, sonst None. Zeitkonstanter Vergleich über den Hash."""
    if not token.startswith(PREFIX) or len(token) > 100:
        return None
    digest = _hash(token)
    token_id = None
    for known, tid in _load().items():
        if secrets.compare_digest(known, digest):
            token_id = tid
    if token_id is not None and time.time() - _touched.get(token_id, 0) > TOUCH_EVERY:
        _touched[token_id] = time.time()
        with get_db() as conn:
            conn.execute("UPDATE api_tokens SET last_used = ?, last_ip = ? WHERE id = ?",
                         (datetime.now().astimezone().isoformat(timespec="seconds"), ip or "", token_id))
    return token_id
