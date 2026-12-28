"""Benachrichtigungen: Push über ntfy und/oder Mail – ein Aufruf für alle Warnungen."""
import json
import logging
import smtplib
import time
import urllib.parse
import urllib.request
from datetime import date, datetime
from typing import Callable, Dict, List, Optional, Tuple

import config
from database import meta_set
from services import mailer
from services.i18n import t as _tr
from services import myway

log = logging.getLogger("myweb")

# ntfy-Prioritäten: 1 = min … 3 = normal … 5 = dringend
LOW, NORMAL, HIGH, URGENT = 2, 3, 4, 5


# Sprungziel beim Antippen: die passende Karte im Dashboard (statt immer nur die Startseite)
ANCHOR_BY_TAG = {
    "umbrella": "wetter", "battery": "geraete", "electric_plug": "geraete", "dart": "gewohnheiten",
    "alarm_clock": "aufgaben", "money_with_wings": "haushalt", "moneybag": "haushalt",
    "floppy_disk": "waechter", "globe_with_meridians": "waechter", "turtle": "waechter", "lock": "waechter",
    "shield": "werbeblocker", "arrow_up": "system",
    "ice_cube": "temperatur", "thermometer": "temperatur", "rotating_light": "temperatur",
}
ANCHOR_BY_TITLE = (("Werbeblocker", "werbeblocker"), ("meldet sich nicht", "geraete"), ("ist wieder da", "geraete"),
                   ("Pi wird warm", "temperatur"), ("Entwarnung", "temperatur"), ("Kühlen", "temperatur"),
                   ("SD-Karte", "waechter"), ("SSH", "waechter"), ("Neues Gerät", "waechter"), ("Anmeldungen", "waechter"),
                   ("⛈", "wetter"), ("💨", "wetter"), ("🌧", "wetter"), ("🧊 Glatteis", "wetter"), ("❄", "wetter"),
                   ("🥶", "wetter"), ("🥵", "wetter"))


def link(anchor: str = "") -> str:
    """Adresse des Dashboards, auf Wunsch direkt bei einer Karte (z. B. link("wetter"))."""
    base = config.DASHBOARD_URL.rstrip("/") + "/"
    return f"{base}#{anchor}" if anchor else base


def _target(title: str, tags: Optional[List[str]]) -> str:
    for tag in tags or []:
        if tag in ANCHOR_BY_TAG:
            return link(ANCHOR_BY_TAG[tag])
    for needle, anchor in ANCHOR_BY_TITLE:
        if needle in title:
            return link(anchor)
    return link()


def quiet_now() -> bool:
    """Nachtruhe (MYWEB_QUIET_HOURS, z. B. "22-7"): Unwichtiges kommt dann ohne Ton."""
    try:
        start, end = (int(x) for x in myway.get("QUIET_HOURS").split("-"))
    except ValueError:
        return False
    hour = datetime.now().hour
    return (start <= hour or hour < end) if start > end else (start <= hour < end)


def mail_link(message_id: str) -> str:
    """Öffnet am iPhone/Mac genau diese Mail in der Mail-App (sobald sie dort angekommen ist)."""
    return "message://" + urllib.parse.quote(message_id, safe="")


def _starts_with_emoji(text: str) -> bool:
    import unicodedata
    first = (text or "").lstrip()[:1]
    return bool(first) and (unicodedata.category(first) in ("So", "Sk") or ord(first) > 0x2190)


def push_configured() -> bool:
    return bool(config.NTFY_TOPIC)


def push(title: str, message: str, priority: int = NORMAL,
         tags: Optional[List[str]] = None, click: str = "", actions: Optional[List[dict]] = None) -> None:
    """Schickt eine Push-Mitteilung. Wirft eine Exception, wenn es nicht klappt."""
    if not push_configured():
        raise RuntimeError(_tr("ntfy ist nicht eingerichtet (MYWEB_NTFY_TOPIC fehlt)."))
    if priority <= NORMAL and quiet_now():
        priority = min(priority, LOW)          # Nachtruhe: sichtbar, aber ohne Ton – Wichtiges klingelt weiter
    payload = {
        "topic": config.NTFY_TOPIC,
        "title": title,
        "message": message,
        "priority": priority,
        # ntfy setzt für Tags wie „dart“ selbst ein Emoji vor den Titel – hat der Titel schon eins, käme es doppelt
        # (z. B. „🎯 🎯 Dehnen“). Dann keine Tags mitschicken; für die Sprungziele (Karte im Dashboard) zählen sie hier weiter.
        "tags": [] if _starts_with_emoji(title) else (tags or []),
        "click": click or _target(title, tags),
    }
    if actions:
        payload["actions"] = actions      # Knöpfe in der Mitteilung (ntfy "view"-Aktionen)
    request = urllib.request.Request(
        config.NTFY_URL, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )
    if config.NTFY_TOKEN:
        request.add_header("Authorization", f"Bearer {config.NTFY_TOKEN}")
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read()
    log.warning("Push gesendet: %s", title)


def channels() -> List[str]:
    result = []
    if push_configured():
        result.append("push")
    if mailer.is_configured() and (config.ALERT_MAIL or not push_configured()):
        result.append("mail")
    return result


def notify(title: str, message: str, priority: int = NORMAL,
           tags: Optional[List[str]] = None, click: str = "", actions: Optional[List[dict]] = None,
           kind: str = "") -> List[str]:
    """Warnung über alle eingerichteten Wege. Gibt zurück, welche geklappt haben.
    kind = Art der Mitteilung (z. B. „akku“) – bei „My Own Way“ lässt sich je Art einstellen, wie laut sie kommt."""
    from services import myway
    chosen = myway.level(kind, priority)
    if chosen is None:
        return []                                   # „Gar nicht“ gewählt
    priority = chosen
    sent = []
    for channel in channels():
        try:
            if channel == "push":
                push(title, message, priority, tags, click, actions)
            else:
                mailer.send_mail(title, message + _tr("\n\n– Bunker: Nautilus"))
            sent.append(channel)
        except Exception as exc:
            log.warning("Benachrichtigung (%s) fehlgeschlagen: %s", channel, exc)
    return sent


REPORT_TRIES, REPORT_PAUSE = 3, 10 * 60
_tries: Dict[str, Tuple[str, int, float]] = {}          # Bericht → (Tag, Fehlversuche, frühestens wieder)


def send_report_once(key: str, send: Callable[[], None]) -> None:
    """Fälligen Bericht einmal am Tag verschicken. Ist nur kurz das Netz weg, folgen bis zu zwei weitere
    Versuche im Abstand von 10 Minuten – kein Dauerfeuer und nicht bei falschem Passwort."""
    today = date.today().isoformat()
    day, failed, after = _tries.get(key, ("", 0, 0.0))
    if day != today:
        failed, after = 0, 0.0
    if time.monotonic() < after:
        return
    meta_set(key, today)                                 # zuerst merken, falls mittendrin etwas abbricht
    try:
        send()
    except OSError as exc:                               # auch alle Mail-Fehler (smtplib)
        failed += 1
        _tries[key] = (today, failed, time.monotonic() + REPORT_PAUSE)
        again = failed < REPORT_TRIES and not isinstance(exc, smtplib.SMTPAuthenticationError)
        if again:
            meta_set(key, "")
        log.warning("Bericht nicht gesendet (%s): %s%s", key, exc, " – neuer Versuch in 10 Minuten" if again else "")


def report(subject: str, body: str, title: str, tags: List[str], teaser: str = "") -> None:
    """Bericht per Mail – dazu eine Mitteilung mit Kurzfassung. Antippen öffnet die Mail in der Mail-App."""
    message_id = mailer.send_mail(subject, body, to=config.REPORT_TO)
    if not push_configured():
        return
    text = (teaser.strip() + "\n\n" if teaser.strip() else "") + _tr("✉️ Antippen öffnet den ganzen Bericht in Mail.")
    try:
        from services import myway
        chosen = myway.level("berichte", LOW)
        if chosen is None:
            return
        push(title, text, priority=chosen, tags=tags,
             click=mail_link(message_id) if config.REPORT_CLICK == "mail" else link())
    except Exception as exc:
        log.warning("Mitteilung zum Bericht fehlgeschlagen: %s", exc)
