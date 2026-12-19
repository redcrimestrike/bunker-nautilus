"""Zentrale Konfiguration – liest Werte aus der .env-Datei im Projektordner."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
# interpolate=False: Passwörter mit "${…}" werden nicht als Variable aufgelöst.
load_dotenv(BASE_DIR / ".env", interpolate=False)

USERNAME = os.getenv("MYWEB_USERNAME", "")
# Dein Vorname für Begrüßungen („Guten Morgen, Alex“). Leer = Begrüßung ohne Namen.
OWNER_NAME = os.getenv("MYWEB_NAME", "").strip()
# Sprache der Oberfläche als Vorgabe ("de" oder "en") – umschaltbar im Assistenten und unter „Darstellung“
LANG = os.getenv("MYWEB_LANG", "de").strip().lower()[:2] or "de"
# Zeitzone für Wetter und Berichte
TIMEZONE = os.getenv("MYWEB_TIMEZONE", "Europe/Berlin").strip() or "Europe/Berlin"


def _places(text: str):
    out = []
    for part in text.split(";"):
        bits = [b.strip() for b in part.split(":")]
        if len(bits) == 3:
            try:
                out.append({"name": bits[0], "lat": float(bits[1].replace(",", ".")), "lon": float(bits[2].replace(",", "."))})
            except ValueError:
                pass
    return out


# Wetter-Orte: „Name:Breitengrad:Längengrad“, mehrere mit „;“ getrennt
# Ohne Eintrag gibt es keinen Wetterort (kein Standard-Ort – den wählt jeder selbst in der Einrichtung).
WEATHER_PLACES = _places(os.getenv("MYWEB_WEATHER_PLACES", ""))


# Leitsprüche oben im Dashboard: selbst gewählt in der Einrichtung, mehrere mit „|“ getrennt (leer = keine)
MOTTOS = [m.strip() for m in os.getenv("MYWEB_MOTTOS", "").split("|") if m.strip()][:3]


def hello(greeting: str) -> str:
    """„Guten Morgen“ → „Guten Morgen, Alex“ (wenn ein Name eingetragen ist)."""
    return f"{greeting}, {OWNER_NAME}" if OWNER_NAME else greeting
PASSWORD = os.getenv("MYWEB_PASSWORD", "")
DB_PATH = Path(os.getenv("MYWEB_DB_PATH", str(BASE_DIR / "myweb.db")))

# Nur an die Tailscale-IP binden, damit der Server im Heimnetz nicht erreichbar ist.
HOST = os.getenv("MYWEB_HOST", "127.0.0.1")
# Neue Installation: Einrichtungs-Assistent anzeigen, bis er abgeschlossen ist (setzt install.sh)
SETUP_PENDING = os.getenv("MYWEB_SETUP", "").strip() == "1"
PORT = int(os.getenv("MYWEB_PORT", "8000"))
# Alte Adresse über die Tailscale-IP – geht auch ohne „Tailscale-DNS verwenden“ (Knopf auf der Offline-Seite)
OLD_ADDRESS = "" if HOST in ("127.0.0.1", "0.0.0.0", "::", "localhost", "") else \
    f"http://{'[' + HOST + ']' if ':' in HOST else HOST}:{PORT}/"
# Zusätzlich auf 127.0.0.1 lauschen – für HTTPS über Tailscale Serve (docs/HTTPS-Anleitung.md). „0“ schaltet es ab.
LOCAL_LISTEN = os.getenv("MYWEB_LOCAL_LISTEN", "1").strip().lower() not in ("0", "nein", "aus", "false", "off")

# E-Mail-Postfächer (IMAP). Erstes Postfach: MYWEB_IMAP_*, weitere: MYWEB_IMAP2_*, MYWEB_IMAP3_* …
# Ein Postfach ohne HOST/USER/PASSWORD wird ignoriert.
def _default_mail_name(host: str, user: str) -> str:
    if "gmail" in host:
        return "Gmail"
    if "me.com" in host or "icloud" in host:
        return "iCloud"
    return user


def _load_mail_accounts() -> list:
    accounts = []
    for index in range(1, 10):
        prefix = "MYWEB_IMAP_" if index == 1 else f"MYWEB_IMAP{index}_"
        host = os.getenv(prefix + "HOST", "").strip()
        user = os.getenv(prefix + "USER", "").strip()
        password = os.getenv(prefix + "PASSWORD", "").strip()
        if not (host and user and password):
            continue
        accounts.append({
            "name": os.getenv(prefix + "NAME", "").strip() or _default_mail_name(host, user),
            "host": host,
            "port": int(os.getenv(prefix + "PORT", "993")),
            "user": user,
            "password": password,
            "mailbox": os.getenv(prefix + "MAILBOX", "INBOX").strip() or "INBOX",
        })
    return accounts


MAIL_ACCOUNTS = _load_mail_accounts()


# E-Mail-Versand (SMTP) für Warnungen. Ohne eigene Angaben wird das iCloud-Postfach
# von oben verwendet (dasselbe App-spezifische Passwort funktioniert auch zum Senden).
_icloud = next((a for a in MAIL_ACCOUNTS if "me.com" in a["host"] or "icloud" in a["host"]), None)
SMTP_HOST = os.getenv("MYWEB_SMTP_HOST", "").strip() or ("smtp.mail.me.com" if _icloud else "")
SMTP_PORT = int(os.getenv("MYWEB_SMTP_PORT", "587"))
SMTP_USER = os.getenv("MYWEB_SMTP_USER", "").strip() or (_icloud["user"] if _icloud else "")
SMTP_PASSWORD = os.getenv("MYWEB_SMTP_PASSWORD", "").strip() or (_icloud["password"] if _icloud else "")
ALERT_TO = os.getenv("MYWEB_ALERT_TO", "").strip() or SMTP_USER

# Morgenbericht per Mail, z. B. "07:00". Leer oder "aus" = abgeschaltet.
REPORT_TIME = os.getenv("MYWEB_REPORT_TIME", "07:00").strip()
REPORT_TO = os.getenv("MYWEB_REPORT_TO", "").strip() or ALERT_TO

# Web-Terminal im Dashboard – Hauptschalter: "aus" sperrt es ganz. "an" heißt nur „erlaubt“: eingeschaltet wird es
# im Dashboard unter Menü → Module (dort ist es bei einer neuen Installation aus). Erreichbar nur, wenn beides an ist.
TERMINAL_ENABLED = os.getenv("MYWEB_TERMINAL", "an").strip().lower() not in ("aus", "off", "nein", "0")

# Nachtruhe für Mitteilungen: in dieser Zeit kommt Unwichtiges ohne Ton ("aus" = immer mit Ton).
QUIET_HOURS = os.getenv("MYWEB_QUIET_HOURS", "22-7").strip()
# Antippen einer Berichts-Mitteilung: "mail" öffnet die Mail in der Mail-App, "dashboard" Bunker Nautilus.
REPORT_CLICK = os.getenv("MYWEB_REPORT_CLICK", "mail").strip().lower()
# "Laden nicht vergessen": abends Mitteilung, wenn ein Gerät unter so viel Prozent liegt und nicht lädt ("aus" = nie).
CHARGE_REMINDER = os.getenv("MYWEB_CHARGE_REMINDER", "auto").strip()   # auto = nach gelernter Schlafenszeit
CHARGE_REMINDER_BELOW = int(os.getenv("MYWEB_CHARGE_REMINDER_BELOW", "40"))

# Akku-Warnung: Mail, sobald ein Gerät auf diesen Wert (in %) oder darunter fällt.
BATTERY_ALERT_THRESHOLD = int(os.getenv("MYWEB_BATTERY_ALERT", "20"))

# Push-Mitteilungen über ntfy (https://ntfy.sh). Ohne Thema = abgeschaltet.
NTFY_URL = os.getenv("MYWEB_NTFY_URL", "https://ntfy.sh").strip().rstrip("/")
NTFY_TOPIC = os.getenv("MYWEB_NTFY_TOPIC", "").strip()
NTFY_TOKEN = os.getenv("MYWEB_NTFY_TOKEN", "").strip()
# Link, der beim Antippen einer Mitteilung geöffnet wird.
DASHBOARD_URL = os.getenv("MYWEB_DASHBOARD_URL", "").strip() or f"http://{HOST}:{PORT}/"

# Warnungen gehen per Push (ntfy). Per Mail nur, wenn ntfy fehlt – oder zusätzlich mit MYWEB_ALERT_MAIL=an.
# Der Morgenbericht kommt immer per Mail (plus Push-Hinweis).
ALERT_MAIL = os.getenv("MYWEB_ALERT_MAIL", "aus").strip().lower() in ("an", "on", "ja", "1")

# Push, sobald ein Gerät beim Laden 100 % erreicht (nicht nachts). "aus" = keiner.
BATTERY_FULL_PUSH = os.getenv("MYWEB_BATTERY_FULL_PUSH", "an").strip().lower() not in ("aus", "off", "nein", "0")

# Akkustandschätzung: so heißt der Kurzbefehl, der den Akkustand an den Pi schickt
# (die Schätzprobe-Mitteilung öffnet ihn direkt).
# Zusätzliche Schätzproben, deren Zeitpunkt der Pi selbst wählt (pro Gerät und Tag; 0 = keine)
try:
    PROBE_EXTRA = max(0, min(6, int(os.getenv("MYWEB_PROBE_EXTRA", "2"))))
except ValueError:
    PROBE_EXTRA = 2
BATTERY_SHORTCUT = os.getenv("MYWEB_BATTERY_SHORTCUT", "Nautilus Akku").strip() or "Nautilus Akku"

# "Gerät meldet sich nicht": Warnung nach so vielen Stunden Funkstille (0 = aus).
SILENT_HOURS = float(os.getenv("MYWEB_SILENT_HOURS", "12"))
SILENT_IGNORE = {d.strip().lower() for d in os.getenv("MYWEB_SILENT_IGNORE", "").split(",") if d.strip()}

# Wetterwarnungen per Push (Gewitter, Sturm, Starkregen, Glatteis, Schnee, Frost, Hitze)
WEATHER_ALERTS = os.getenv("MYWEB_WEATHER_ALERTS", "an").strip().lower() not in ("aus", "off", "nein", "0")

# Haushaltsbuch: Monatsbudget in Euro (0 = keins). Push bei 80 % und 100 %.
BUDGET_LIMIT = float(os.getenv("MYWEB_BUDGET_LIMIT", "0").replace(",", ".") or 0)

# Gewohnheiten: abends Push, wenn heute noch etwas offen ist ("aus" = keine Erinnerung)
HABIT_REMINDER = os.getenv("MYWEB_HABIT_REMINDER", "20:00").strip()

# Abendbericht: täglicher Tagesabschluss um diese Uhrzeit per Mail (+ Push-Hinweis). "aus" = abgeschaltet.
EVENING_TIME = os.getenv("MYWEB_EVENING_REPORT", "19:30").strip()

# Wochenrückblick: sonntags um diese Uhrzeit per Mail (+ Push-Hinweis). "aus" = abgeschaltet.
WEEKLY_TIME = os.getenv("MYWEB_WEEKLY_REPORT", "20:00").strip()

# Regen-Radar: Push kurz bevor es zu regnen beginnt. "alle" = alle Wetter-Orte, sonst z. B. "Berlin",
# "aus" = abgeschaltet.
RAIN_PLACES = [p.strip() for p in os.getenv("MYWEB_RAIN_PLACES", "alle").split(",") if p.strip()]
RAIN_HOURS = os.getenv("MYWEB_RAIN_HOURS", "7-22").strip()   # nur in diesem Zeitraum melden

# Datei-Ablage: Ordner und Grenze pro Datei (MB)
FILES_DIR = Path(os.getenv("MYWEB_FILES_DIR", "").strip() or BASE_DIR / "ablage")
FILES_MAX_MB = int(os.getenv("MYWEB_FILES_MAX_MB", "200"))

# Sicherheitswächter: Push bei jeder erfolgreichen SSH-Anmeldung ("aus" = nur Fehlversuche melden)
SSH_LOGIN_PUSH = os.getenv("MYWEB_SSH_LOGIN_PUSH", "an").strip().lower() not in ("aus", "off", "nein", "0")

# Werbeblocker (Pi-hole auf demselben Pi). Adresse der Pi-hole-Weboberfläche, z. B. http://127.0.0.1
# (leer = Werbeblocker-Karte aus). Passwort = App-Passwort aus Pi-hole (Einstellungen → Web interface / API).
PIHOLE_URL = os.getenv("MYWEB_PIHOLE_URL", "").strip()
PIHOLE_PASSWORD = os.getenv("MYWEB_PIHOLE_PASSWORD", "").strip()

# Selbst-Update von GitHub
UPDATE_REPO = os.getenv("MYWEB_UPDATE_REPO", "redcrimestrike/bunker-nautilus").strip()
UPDATE_BRANCH = os.getenv("MYWEB_UPDATE_BRANCH", "main").strip() or "main"
# Woher kommen Updates? „release“ (Standard) = nur fertige Veröffentlichungen (GitHub-Releases, z. B. V1.4.1);
# „branch“ = jede Änderung im Branch sofort (nur für Entwickler).
UPDATE_CHANNEL = "branch" if os.getenv("MYWEB_UPDATE_CHANNEL", "release").strip().lower() == "branch" else "release"
# Diagnose-Brücke: Der Pi beantwortet /diagnose und /logs in einem GitHub-Issue (Token nur mit „Issues: Lesen/Schreiben“)
DIAG_TOKEN = os.getenv("MYWEB_DIAG_TOKEN", "").strip()
DIAG_REPO = os.getenv("MYWEB_DIAG_REPO", "").strip()     # nur wenn selbst eingetragen (eigenes privates Repo!)
DIAG_ISSUE = os.getenv("MYWEB_DIAG_ISSUE", "").strip()
UPDATE_TOKEN = os.getenv("MYWEB_UPDATE_TOKEN", "").strip()  # nur für private Repositories nötig

if not USERNAME or not PASSWORD:
    raise RuntimeError(
        "MYWEB_USERNAME und MYWEB_PASSWORD müssen in der .env-Datei gesetzt sein "
        "(Vorlage: .env.example)."
    )

# Push-Mitteilung bei neuer Mail (an/aus)
MAIL_PUSH = os.getenv("MYWEB_MAIL_PUSH", "an").strip().lower()

# Storymode: Name des Kapitäns (Platzhalter {name} in der Geschichte, im Spielmenü änderbar) – Standard: Dein Name aus der
# Einrichtung, sonst „Nemo“.
STORY_CAPTAIN = os.getenv("MYWEB_STORY_CAPTAIN", "").strip() or OWNER_NAME
