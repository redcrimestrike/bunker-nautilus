#!/usr/bin/env python3
"""Fragt alle Zugangsdaten ab und schreibt die .env-Datei (nur Standardbibliothek).

Aufruf im Projektordner:  python3 setup_env.py
Passwörter werden beim Tippen nicht angezeigt.
"""
import getpass
import os
import secrets
import subprocess
import sys
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent / ".env"
DEFAULT_TAILSCALE_IP = "127.0.0.1"   # falls Tailscale noch nicht läuft – später in der .env ändern


def ask(prompt, default=""):
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def ask_secret(prompt, allow_empty=False):
    while True:
        value = getpass.getpass(f"{prompt}: ").strip()
        if value or allow_empty:
            return value
        print("  Bitte etwas eingeben.")


def yes(prompt, default=True):
    hint = "J/n" if default else "j/N"
    answer = input(f"{prompt} ({hint}): ").strip().lower()
    return default if not answer else answer in ("j", "ja", "y", "yes")


def tailscale_ip():
    try:
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        ip = out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""
        return ip or DEFAULT_TAILSCALE_IP
    except Exception:
        return DEFAULT_TAILSCALE_IP


def quote(value):
    """Für python-dotenv in einfache Anführungszeichen setzen (keine ${…}-Ersetzung)."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def write_env(env):
    lines = ["# Erstellt mit setup_env.py – enthält Zugangsdaten, nicht weitergeben!"]
    lines += [f"{key}={quote(value)}" for key, value in env.items()]
    fd = os.open(ENV_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(ENV_PATH, 0o600)


def minimal():
    """Nur Benutzername und Passwort – alles Weitere erledigt der Einrichtungs-Assistent im Browser."""
    print("\n--- Zugang zu Bunker: Nautilus ---")
    print("Mit diesem Benutzernamen und Passwort meldest Du Dich im Browser an.")
    user = ask("Benutzername", os.environ.get("USER", "kapitaen"))
    while True:
        pw = ask_secret("Passwort (leer lassen = sicheres Passwort erzeugen)", allow_empty=True)
        if not pw:
            pw = secrets.token_urlsafe(14)
            print(f"\n  Erzeugtes Passwort:  {pw}")
            print("  -> Jetzt aufschreiben bzw. im Passwort-Manager speichern!\n")
            break
        if len(pw) < 8:
            print("  Bitte mindestens 8 Zeichen.")
            continue
        if pw == ask_secret("Passwort wiederholen"):
            break
        print("  Die Passwörter stimmen nicht überein, bitte noch einmal.")
    # Bis Tailscale eingerichtet ist, im Heimnetz erreichbar – der Assistent stellt danach auf Tailscale um.
    write_env({"MYWEB_USERNAME": user, "MYWEB_PASSWORD": pw, "MYWEB_HOST": "0.0.0.0", "MYWEB_PORT": "8000",
               "MYWEB_SETUP": "1"})
    print(f"\nFertig: {ENV_PATH} wurde geschrieben (nur für Dich lesbar).")


def main():
    print("\n=== Bunker: Nautilus: .env einrichten ===\n")
    if ENV_PATH.exists() and not yes(".env existiert bereits. Überschreiben?", default=False):
        print("Abgebrochen, nichts verändert.")
        return

    env = {}

    print("\n--- Zugang zum Dashboard ---")
    env["MYWEB_USERNAME"] = ask("Benutzername", os.environ.get("USER", "kapitaen"))
    while True:
        pw = ask_secret("Passwort (leer lassen = sicheres Passwort erzeugen)", allow_empty=True)
        if not pw:
            pw = secrets.token_urlsafe(18)
            print(f"\n  Erzeugtes Passwort:  {pw}")
            print("  -> Jetzt aufschreiben bzw. im Passwort-Manager speichern!\n")
            break
        if pw == ask_secret("Passwort wiederholen"):
            break
        print("  Die Passwörter stimmen nicht überein, bitte noch einmal.")
    env["MYWEB_PASSWORD"] = pw

    name = ask("Dein Vorname für Begrüßungen (leer = ohne Namen)")
    if name:
        env["MYWEB_NAME"] = name

    print("\n--- Netzwerk (nur Tailscale) ---")
    env["MYWEB_HOST"] = ask("Tailscale-IP des Pi", tailscale_ip())
    env["MYWEB_PORT"] = ask("Port", "8000")

    print("\n--- Gmail ---")
    if yes("Gmail-Postfach einbinden?"):
        env["MYWEB_IMAP_NAME"] = "Gmail"
        env["MYWEB_IMAP_HOST"] = "imap.gmail.com"
        env["MYWEB_IMAP_PORT"] = "993"
        env["MYWEB_IMAP_USER"] = ask("Gmail-Adresse")
        # Google zeigt das App-Passwort mit Leerzeichen an – die werden hier entfernt.
        env["MYWEB_IMAP_PASSWORD"] = ask_secret("Gmail-App-Passwort (16 Zeichen)").replace(" ", "")
        env["MYWEB_IMAP_MAILBOX"] = "INBOX"

    print("\n--- iCloud ---")
    if yes("iCloud-Postfach einbinden?"):
        env["MYWEB_IMAP2_NAME"] = "iCloud"
        env["MYWEB_IMAP2_HOST"] = "imap.mail.me.com"
        env["MYWEB_IMAP2_PORT"] = "993"
        env["MYWEB_IMAP2_USER"] = ask("iCloud-Mailadresse (…@icloud.com / @me.com)")
        # Apple-Passwörter behalten ihre Bindestriche.
        env["MYWEB_IMAP2_PASSWORD"] = ask_secret("iCloud-App-Passwort (xxxx-xxxx-xxxx-xxxx)").replace(" ", "")
        env["MYWEB_IMAP2_MAILBOX"] = "INBOX"

    print("\n--- Akku-Warnungen per E-Mail (gesendet über iCloud) ---")
    default_to = env.get("MYWEB_IMAP2_USER", env.get("MYWEB_IMAP_USER", ""))
    env["MYWEB_ALERT_TO"] = ask("Warnungen senden an", default_to)
    env["MYWEB_BATTERY_ALERT"] = ask("Warnen ab Akkustand (%)", "20")
    env["MYWEB_REPORT_TIME"] = ask("Morgenbericht um (HH:MM, 'aus' = keiner)", "07:00")

    print("\n--- Push-Mitteilungen (ntfy) ---")
    if yes("Push-Mitteilungen über ntfy einrichten?"):
        topic = "myweb-" + secrets.token_urlsafe(12).replace("_", "x").replace("-", "x")
        env["MYWEB_NTFY_TOPIC"] = ask("ntfy-Thema (geheim halten!)", topic)
        print(f"  → In der ntfy-App dieses Thema abonnieren: {env['MYWEB_NTFY_TOPIC']}")

    print("\n--- Updates von GitHub ---")
    token = ask_secret("GitHub-Lese-Token (leer lassen = später)", allow_empty=True)
    if token:
        env["MYWEB_UPDATE_TOKEN"] = token

    lines = ["# Erstellt mit setup_env.py – enthält Zugangsdaten, nicht weitergeben!"]
    lines += [f"{key}={quote(value)}" for key, value in env.items()]
    fd = os.open(ENV_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(ENV_PATH, 0o600)

    print(f"\nFertig: {ENV_PATH} wurde geschrieben (nur für Dich lesbar).")


if __name__ == "__main__":
    try:
        minimal() if "--minimal" in sys.argv else main()
    except (KeyboardInterrupt, EOFError):
        print("\nAbgebrochen, nichts verändert.")
        sys.exit(1)
