"""Sicherung zum Herunterladen: Datenbank und Ablage als ZIP (ohne Passwörter aus der .env).

Gedacht vor dem Entfernen oder vor einem Umzug auf einen neuen Pi. Zurückspielen steht in LIESMICH.txt im ZIP.
"""
import os
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

import config
import database

README = """Bunker: Nautilus – Sicherung vom {stand}

Inhalt
  nautilus.db   alle Daten: Aufgaben, Gewohnheiten, Akku-Verlauf, Haushaltsbuch, Notizen, Spielstand …
  ablage/       Deine hochgeladenen Dateien und Fotos

Bitte vertraulich aufbewahren: Die Datenbank enthält auch Deinen persönlichen Anmelde-Link.

Nicht enthalten: die Einstellungen mit Passwörtern (.env) – die gibst Du bei einer neuen Installation neu ein.

Zurückspielen (am Pi, nach einer neuen Installation):
  1. sudo systemctl stop myweb
  2. nautilus.db in den Nautilus-Ordner kopieren und in myweb.db umbenennen (die alte vorher wegsichern)
  3. den Ordner ablage/ in den Nautilus-Ordner kopieren
  4. sudo systemctl start myweb
"""


def build() -> Path:
    """ZIP in eine temporäre Datei schreiben und ihren Pfad zurückgeben (der Aufrufer löscht sie)."""
    fd, name = tempfile.mkstemp(prefix="nautilus-sicherung-", suffix=".zip")
    os.close(fd)
    out = Path(name)
    snap = out.with_suffix(".db")
    try:
        # Datenbank im laufenden Betrieb sauber kopieren (SQLite-Sicherung, kein halber Schreibvorgang)
        src = sqlite3.connect(str(database.DB_PATH))
        dst = sqlite3.connect(str(snap))
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("LIESMICH.txt", README.format(stand=datetime.now().strftime("%d.%m.%Y %H:%M")))
            z.write(snap, "nautilus.db")
            files = Path(config.FILES_DIR)
            if files.is_dir():
                for p in sorted(files.rglob("*")):
                    if p.is_file() and not p.is_symlink():
                        z.write(p, "ablage/" + p.relative_to(files).as_posix(), compress_type=zipfile.ZIP_STORED)
    except Exception:
        out.unlink(missing_ok=True)
        raise
    finally:
        snap.unlink(missing_ok=True)
    return out


def filename() -> str:
    return f"nautilus-sicherung-{datetime.now().strftime('%Y-%m-%d')}.zip"


def app_dir() -> str:
    """Programmordner für Befehle in der Oberfläche – mit ~ statt des vollen Home-Pfads."""
    path = str(config.BASE_DIR)
    home = str(Path.home())
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path
