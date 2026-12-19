"""Einstellungen in der .env-Datei ändern – für den Einrichtungs-Assistenten.

Nur ausdrücklich erlaubte Schlüssel lassen sich setzen. Die Datei bleibt nur für den Besitzer lesbar (600),
Kommentare und unbekannte Zeilen bleiben erhalten, geschrieben wird über eine Zwischendatei (nie halb fertig).
Neue Werte wirken nach einem Neustart von Bunker: Nautilus.
"""
import os
import re
from pathlib import Path
from typing import Dict, Optional

import config
from services.i18n import t as _tr

ENV_PATH = config.BASE_DIR / ".env"

ALLOWED = {
    "MYWEB_NAME", "MYWEB_MOTTOS", "MYWEB_TIMEZONE", "MYWEB_WEATHER_PLACES", "MYWEB_HOST", "MYWEB_SETUP",
    "MYWEB_NTFY_TOPIC", "MYWEB_NTFY_URL",
    "MYWEB_IMAP_NAME", "MYWEB_IMAP_HOST", "MYWEB_IMAP_PORT", "MYWEB_IMAP_USER", "MYWEB_IMAP_PASSWORD", "MYWEB_IMAP_MAILBOX",
    "MYWEB_IMAP2_NAME", "MYWEB_IMAP2_HOST", "MYWEB_IMAP2_PORT", "MYWEB_IMAP2_USER", "MYWEB_IMAP2_PASSWORD", "MYWEB_IMAP2_MAILBOX",
    "MYWEB_ALERT_TO", "MYWEB_PIHOLE_URL", "MYWEB_PIHOLE_PASSWORD", "MYWEB_TERMINAL", "MYWEB_LANG",
}
_KEY = re.compile(r"^\s*(?:export\s+)?([A-Z0-9_]+)\s*=")


class EnvError(ValueError):
    pass


def _quote(value: str) -> str:
    if value == "" or re.fullmatch(r"[A-Za-z0-9_.,:;@/+\-]+", value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def read(path: Optional[Path] = None) -> Dict[str, str]:
    """Nur die Schlüssel (für Statusanzeigen) – Werte werden nicht zurückgegeben, wenn sie geheim sind."""
    path = path or ENV_PATH
    out: Dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        m = _KEY.match(line)
        if m:
            out[m.group(1)] = line.split("=", 1)[1].strip().strip('"')
    return out


def update(values: Dict[str, str], path: Optional[Path] = None) -> None:
    path = path or ENV_PATH
    for key, value in values.items():
        if key not in ALLOWED:
            raise EnvError(_tr("„{key}“ darf hier nicht geändert werden.", key=key))
        if "\n" in str(value) or "\r" in str(value) or len(str(value)) > 500:
            raise EnvError(_tr("Ungültiger Wert für {key}.", key=key))
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    done = set()
    for i, line in enumerate(lines):
        m = _KEY.match(line)
        if m and m.group(1) in values:
            lines[i] = f"{m.group(1)}={_quote(str(values[m.group(1)]))}"
            done.add(m.group(1))
    for key, value in values.items():
        if key not in done:
            lines.append(f"{key}={_quote(str(value))}")
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    os.chmod(path, 0o600)
