"""Anmelde-Link: Einmal antippen (z. B. per Kurzbefehl „URL öffnen“) → Bunker Nautilus merkt sich das Gerät,
ohne Passwort-Abfrage. Ein neuer Link macht alle alten Links und Anmeldungen ungültig."""
import hashlib
import hmac
import secrets
from typing import Optional

import config
from database import get_db

COOKIE = "myweb_session"
COOKIE_DAYS = 365
_KEY = "login_link_key"


def get_key() -> Optional[str]:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (_KEY,)).fetchone()
    return row["value"] if row else None


def new_key() -> str:
    key = secrets.token_urlsafe(24)
    with get_db() as conn:
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (_KEY, key))
    return key


def disable() -> None:
    with get_db() as conn:
        conn.execute("DELETE FROM meta WHERE key = ?", (_KEY,))


def url(key: str) -> str:
    return f"{config.DASHBOARD_URL.rstrip('/')}/open/{key}"


def key_matches(candidate: str) -> bool:
    key = get_key()
    return bool(key) and secrets.compare_digest(candidate.encode(), key.encode())


def cookie_value() -> Optional[str]:
    """Abgeleitet aus Link und Passwort – ändert sich eins davon, ist die Anmeldung weg."""
    key = get_key()
    if not key:
        return None
    return hmac.new(f"{key}:{config.PASSWORD}".encode(), b"myweb-session", hashlib.sha256).hexdigest()


def cookie_ok(value: Optional[str]) -> bool:
    expected = cookie_value()
    return bool(value and expected) and secrets.compare_digest(value.encode(), expected.encode())
