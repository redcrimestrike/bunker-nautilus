"""Einrichtungs-Assistent: erkennt, was schon läuft, testet Zugangsdaten und speichert Einstellungen in der .env.

Alles, was hier gespeichert wird, wirkt nach dem Neustart am Ende des Assistenten. Tests (Mitteilung, Postfach,
Pi-hole) laufen direkt mit den eingegebenen Werten, damit man sofort sieht, ob sie stimmen.
"""
import imaplib
import json
import re
import secrets
import shutil
import socket
import subprocess
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

import config
from database import meta_get, meta_set
from services import envfile, modules
from services.i18n import t as _tr, lang

DONE_KEY = "setup_done"
TIMEZONES = [("Europe/Berlin", "Deutschland"), ("Europe/Vienna", "Österreich"), ("Europe/Zurich", "Schweiz"),
             ("Europe/Luxembourg", "Luxemburg"), ("Europe/Brussels", "Belgien"), ("Europe/Amsterdam", "Niederlande"),
             ("Europe/London", "Vereinigtes Königreich"), ("Europe/Dublin", "Irland"),
             ("America/New_York", "USA – Osten"), ("America/Chicago", "USA – Mitte"), ("America/Denver", "USA – Berge"),
             ("America/Los_Angeles", "USA – Westen"), ("America/Toronto", "Kanada – Osten"), ("Australia/Sydney", "Australien – Osten")]
MAIL_PRESETS = {
    "gmail": {"name": "Gmail", "host": "imap.gmail.com", "help": "App-Passwort: myaccount.google.com/apppasswords (2-Faktor muss an sein)"},
    "icloud": {"name": "iCloud", "host": "imap.mail.me.com", "help": "App-spezifisches Passwort: account.apple.com → Anmeldung und Sicherheit"},
    "gmx": {"name": "GMX", "host": "imap.gmx.net", "help": "In den GMX-Einstellungen „POP3/IMAP-Abruf“ erlauben"},
    "webde": {"name": "WEB.DE", "host": "imap.web.de", "help": "In den WEB.DE-Einstellungen „POP3/IMAP-Abruf“ erlauben"},
    "outlook": {"name": "Outlook", "host": "outlook.office365.com", "help": "Microsoft-Konto: App-Kennwort erstellen (falls 2-Faktor an ist)"},
}


class SetupError(ValueError):
    pass


def pending() -> bool:
    """Assistent offen? Nur bei neuen Installationen (MYWEB_SETUP=1 vom Installer), bis „Fertig“ gedrückt wurde."""
    return config.SETUP_PENDING and meta_get(DONE_KEY) != "1"


def _run(cmd: List[str], timeout: float = 4) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def tailscale() -> Dict[str, Any]:
    installed = bool(shutil.which("tailscale"))
    # installiert, aber noch nicht angemeldet: dann kommt gar keine Zeile zurück
    ip = (_run(["tailscale", "ip", "-4"]).splitlines() or [""])[0] if installed else ""
    ip = ip if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ip or "") else ""
    name = ""
    if ip:
        try:
            data = json.loads(_run(["tailscale", "status", "--json"], 6) or "{}")
            name = ((data.get("Self") or {}).get("DNSName") or "").rstrip(".")
        except ValueError:
            pass
    return {"installed": installed, "ip": ip, "name": name, "locked": config.HOST == ip and bool(ip),
            "url": f"http://{ip}:{config.PORT}/" if ip else ""}


def lan_addresses() -> List[str]:
    out = []
    host = socket.gethostname()
    out.append(f"http://{host}.local:{config.PORT}/")
    for ip in _run(["hostname", "-I"]).split():
        if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ip) and not ip.startswith(("100.", "172.17.")):
            out.append(f"http://{ip}:{config.PORT}/")
    return out


def pihole() -> Dict[str, Any]:
    installed = bool(shutil.which("pihole"))
    return {"installed": installed, "configured": bool(config.PIHOLE_URL), "url": config.PIHOLE_URL or "http://127.0.0.1"}


def status() -> Dict[str, Any]:
    env = envfile.read()
    return {
        "pending": pending(),
        "name": config.OWNER_NAME,
        "mottos": config.MOTTOS,
        "timezone": config.TIMEZONE,
        "timezones": [{"id": t, "label": l} for t, l in TIMEZONES],
        "weather": config.WEATHER_PLACES,
        "modules": modules.state(),
        "tailscale": tailscale(),
        "lan": lan_addresses(),
        "pihole": pihole(),
        "ntfy": {"configured": bool(config.NTFY_TOPIC or env.get("MYWEB_NTFY_TOPIC")),
                 "topic": env.get("MYWEB_NTFY_TOPIC") or config.NTFY_TOPIC, "server": config.NTFY_URL},
        "mail": {"accounts": [a["name"] for a in config.MAIL_ACCOUNTS], "presets": MAIL_PRESETS,
                 "saved": [k for k in ("MYWEB_IMAP_USER", "MYWEB_IMAP2_USER") if env.get(k)]},
        "restart_needed": meta_get("setup_restart") == "1",
    }


def _changed(values: Dict[str, str]) -> Dict[str, Any]:
    envfile.update(values)
    meta_set("setup_restart", "1")
    return {"status": "ok", "saved": sorted(values)}


# ---------- Schritte ----------

def save_basics(name: str, timezone: str, mottos: Optional[List[str]] = None) -> Dict[str, Any]:
    name = " ".join((name or "").split())[:30]
    if timezone not in [t for t, _ in TIMEZONES]:
        raise SetupError(_tr("Unbekannte Zeitzone."))
    values = {"MYWEB_NAME": name, "MYWEB_TIMEZONE": timezone}
    if mottos is not None:   # Leitsprüche: höchstens drei, je bis 160 Zeichen, „|“ ist das Trennzeichen
        clean = [" ".join(m.replace("|", " ").split())[:160] for m in mottos]
        values["MYWEB_MOTTOS"] = " | ".join(m for m in clean if m)[:500]
    return _changed(values)


def search_place(query: str) -> List[Dict[str, Any]]:
    query = (query or "").strip()[:60]
    if len(query) < 2:
        return []
    url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode({"name": query, "count": 6, "language": lang()})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "BunkerNautilus"}), timeout=8) as r:
            data = json.loads(r.read())
    except Exception as exc:
        raise SetupError(_tr("Ortssuche gerade nicht erreichbar: {exc}", exc=exc))
    out = []
    for p in data.get("results") or []:
        region = ", ".join(x for x in (p.get("admin1"), p.get("country")) if x)
        out.append({"name": p.get("name"), "region": region, "lat": round(p["latitude"], 4), "lon": round(p["longitude"], 4)})
    return out


def save_weather(places: List[Dict[str, Any]]) -> Dict[str, Any]:
    clean = []
    for p in places[:4]:
        name = re.sub(r"[:;]", " ", str(p.get("name", ""))).strip()[:40]
        try:
            lat, lon = float(p["lat"]), float(p["lon"])
        except (KeyError, TypeError, ValueError):
            raise SetupError(_tr("Ort ohne Koordinaten."))
        if not name or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise SetupError(_tr("Ungültiger Ort."))
        clean.append(f"{name}:{lat:.4f}:{lon:.4f}")
    return _changed({"MYWEB_WEATHER_PLACES": "; ".join(clean)})


def new_ntfy_topic() -> str:
    return "nautilus-" + secrets.token_urlsafe(12).replace("_", "x").replace("-", "x").lower()


def ntfy_test(topic: str, server: str = "") -> Dict[str, Any]:
    topic = (topic or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", topic):
        raise SetupError(_tr("Das Thema darf nur Buchstaben, Ziffern, - und _ enthalten (8–64 Zeichen)."))
    server = (server or config.NTFY_URL).rstrip("/")
    req = urllib.request.Request(f"{server}/{topic}", data=_tr("✅ Bunker: Nautilus kann Dir jetzt Mitteilungen schicken.").encode(),
                                 headers={"Title": "Bunker: Nautilus - Test", "Tags": "anchor"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            if r.status >= 300:
                raise SetupError(_tr("ntfy antwortet mit {v0}.", v0=r.status))
    except SetupError:
        raise
    except Exception as exc:
        raise SetupError(_tr("Mitteilung konnte nicht gesendet werden: {exc}", exc=exc))
    return {"status": "ok"}


def save_ntfy(topic: str) -> Dict[str, Any]:
    ntfy_test(topic)
    return _changed({"MYWEB_NTFY_TOPIC": topic.strip()})


def mail_test(host: str, user: str, password: str, port: int = 993) -> Dict[str, Any]:
    try:
        m = imaplib.IMAP4_SSL(host, port, timeout=15)
        m.login(user, password)
        m.select("INBOX", readonly=True)
        unseen = m.search(None, "UNSEEN")[1]
        m.logout()
    except Exception as exc:
        raise SetupError(_tr("Anmeldung beim Postfach hat nicht geklappt: {exc}", exc=exc))
    return {"status": "ok", "unread": len((unseen[0] or b"").split()) if unseen else 0}


def save_mail(slot: int, preset: str, host: str, user: str, password: str) -> Dict[str, Any]:
    p = MAIL_PRESETS.get(preset, {})
    host = (host or p.get("host") or "").strip()
    user = (user or "").strip()
    password = (password or "").replace(" ", "") if preset == "gmail" else (password or "").strip()
    if not host or not user or not password:
        raise SetupError(_tr("Bitte Anbieter, Adresse und App-Passwort ausfüllen."))
    result = mail_test(host, user, password)
    prefix = "MYWEB_IMAP_" if slot == 1 else "MYWEB_IMAP2_"
    values = {prefix + "NAME": p.get("name") or host, prefix + "HOST": host, prefix + "PORT": "993",
              prefix + "USER": user, prefix + "PASSWORD": password, prefix + "MAILBOX": "INBOX"}
    if slot == 1:
        values["MYWEB_ALERT_TO"] = user
    _changed(values)
    return {**result, "saved": True}


def _pihole_url(url: str) -> str:
    """Adresse mit „http://“ davor – „pi.hole“ allein reicht beim Eintippen."""
    url = (url or "").strip().rstrip("/") or "http://127.0.0.1"
    return url if re.match(r"https?://", url, re.IGNORECASE) else "http://" + url


def pihole_test(url: str, password: str) -> Dict[str, Any]:
    url = _pihole_url(url)
    req = urllib.request.Request(url + "/api/auth", data=json.dumps({"password": password}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read() or b"{}")
    except Exception as exc:
        raise SetupError(_tr("Pi-hole nicht erreichbar oder Passwort falsch: {exc}", exc=exc))
    if not (data.get("session") or {}).get("valid"):
        raise SetupError(_tr("Pi-hole lehnt das Passwort ab – bitte das App-Passwort aus Pi-hole verwenden."))
    return {"status": "ok"}


def save_pihole(url: str, password: str) -> Dict[str, Any]:
    pihole_test(url, password)
    return _changed({"MYWEB_PIHOLE_URL": _pihole_url(url), "MYWEB_PIHOLE_PASSWORD": password})


def lock_to_tailscale() -> Dict[str, Any]:
    ts = tailscale()
    if not ts["ip"]:
        raise SetupError(_tr("Tailscale läuft noch nicht – zuerst Tailscale einrichten."))
    _changed({"MYWEB_HOST": ts["ip"]})
    return {"status": "ok", "url": ts["url"]}


def finish() -> Dict[str, Any]:
    meta_set(DONE_KEY, "1")
    envfile.update({"MYWEB_SETUP": "0"})
    restart = meta_get("setup_restart") == "1"
    meta_set("setup_restart", "0")
    ts = tailscale()
    url = ts["url"] if config.HOST != ts["ip"] and envfile.read().get("MYWEB_HOST") == ts["ip"] and ts["ip"] else ""
    return {"status": "ok", "restart": restart, "new_url": url}
