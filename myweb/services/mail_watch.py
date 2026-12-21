"""Neue Mail → Push-Mitteilung.

Alle paar Minuten fragt Bunker Nautilus jedes Postfach, ob seit dem letzten Mal neue Nachrichten angekommen sind
(IMAP-UIDs steigen mit jeder neuen Mail). Beim allerersten Mal wird nur der Stand gemerkt – keine Flut alter Mails.
Antippen der Mitteilung öffnet die Mail direkt in Bunker Nautilus.  Abschalten: MYWEB_MAIL_PUSH=aus
"""
import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, List

import config
from database import meta_get, meta_set
from services import email_inbox
from services.notify import NORMAL, channels, link, notify
from services.i18n import t as _tr

log = logging.getLogger("myweb")

CHECK_EVERY = 3 * 60
MAX_SINGLE = 3                 # so viele Mails einzeln melden, darüber eine Sammel-Mitteilung
_state = {"last": 0.0}


def _new_uids(index: int) -> List[bytes]:
    """UIDs neuer, ungelesener Mails seit dem letzten Blick; beim ersten Mal nur merken.

    Bewusst ohne „UID n:*“-Suche (manche Server, auch iCloud, liefern dabei Eigenheiten) – es wird die Liste
    aller UIDs geholt und selbst verglichen. Werden die UIDs vom Server neu vergeben (UIDVALIDITY), fängt der
    Wächter einfach beim aktuellen Stand neu an, statt für immer auf eine zu hohe Zahl zu warten.
    """
    key = f"mail_last_uid:{index}"
    with email_inbox._mailbox(email_inbox._account(index)) as imap:
        all_uids = email_inbox._uids(imap, "ALL")
        top = max((int(u) for u in all_uids), default=0)
        last = meta_get(key)
        if last is None or not str(last).isdigit() or int(last) > top:
            meta_set(key, str(top))
            return []
        last = int(last)
        new = [u for u in all_uids if int(u) > last]
        if not new:
            return []
        meta_set(key, str(top))
        unseen = set(email_inbox._uids(imap, "UNSEEN"))
        return [u for u in new if u in unseen]                    # schon gelesen (z. B. am Mac) → nicht melden


def _note(**fields) -> None:
    """Letzten Lauf merken – das Dashboard zeigt, ob der Wächter arbeitet und was zuletzt schiefging."""
    try:
        state = json.loads(meta_get("mail_watch_status") or "{}")
    except ValueError:
        state = {}
    state.update(fields)
    meta_set("mail_watch_status", json.dumps(state))


def status() -> Dict[str, Any]:
    """Für die Mail-Karte: an/aus, letzte Prüfung, letzte Mitteilung, letzter Fehler."""
    try:
        state = json.loads(meta_get("mail_watch_status") or "{}")
    except ValueError:
        state = {}
    on = config.MAIL_PUSH not in ("aus", "off", "nein")
    return {"on": on, "push": bool(channels()), **state}


def tick() -> None:
    if config.MAIL_PUSH in ("aus", "off", "nein") or not config.MAIL_ACCOUNTS:
        return
    if _state["last"] and time.monotonic() - _state["last"] < CHECK_EVERY:
        return
    _state["last"] = time.monotonic()
    if not channels():
        _note(checked=datetime.now().strftime("%H:%M"), error=_tr("Keine Mitteilungen eingerichtet (ntfy fehlt)."))
        return
    errors = []
    for index, account in enumerate(config.MAIL_ACCOUNTS):
        try:
            uids = _new_uids(index)
            if not uids:
                continue
            with email_inbox._mailbox(email_inbox._account(index)) as imap:
                mails = email_inbox._fetch_headers(imap, uids[-MAX_SINGLE:])
            email_inbox.refresh_summary(index)
        except Exception as exc:
            log.warning("Mail-Wächter (%s): %s", account.get("name"), exc)
            errors.append(f"{account.get('name')}: {exc}"[:160])
            continue
        if not mails:                                                # Kopfzeilen kamen nicht an → zumindest melden
            mails = [{"from": _tr("Neue Mail"), "subject": _tr("{v0} neue Nachricht(en)", v0=len(uids)), "uid": uids[-1].decode()}]
        _note(sent=datetime.now().strftime("%d.%m. %H:%M"))
        box = f" · {account['name']}" if len(config.MAIL_ACCOUNTS) > 1 else ""
        if len(uids) > MAX_SINGLE:
            lines = [f"• {m['from']}: {m['subject']}" for m in mails]
            notify(_tr("📬 {v0} neue Mails{box}", v0=len(uids), box=box), "\n".join(lines) + _tr("\n… und {v0} weitere.", v0=len(uids) - len(mails)),
                   priority=NORMAL, tags=["envelope"], click=link().rstrip("/") + f"/mail?account={index}", kind="mail")
            continue
        for m in reversed(mails):                                    # älteste zuerst
            notify(f"📬 {m['from']}{box}", m["subject"], priority=NORMAL, tags=["envelope"],
                   click=link().rstrip("/") + f"/mail/{index}/{m['uid']}", kind="mail")
    _note(checked=datetime.now().strftime("%H:%M"), error="; ".join(errors))
