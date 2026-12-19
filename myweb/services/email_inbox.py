"""Postfächer per IMAP: Übersicht, Liste, einzelne Mail lesen, als (un)gelesen markieren.

Öffnen einer Mail ändert nichts am Postfach (BODY.PEEK) – gelesen wird sie erst,
wenn man es ausdrücklich so markiert.
"""
import email
import email.policy
import imaplib
import re
import time
from contextlib import contextmanager
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formatdate, getaddresses, make_msgid, parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any, Dict, Iterator, List, Optional, Tuple

import config
from services import mailer
from services.cache import TTLCache
from utils import readable_time
from services.i18n import t as _tr

CACHE_SECONDS = 5 * 60
SUMMARY_MESSAGES = 5
LIST_MESSAGES = 30
MAX_FULL_BYTES = 5_000_000      # größere Mails nur teilweise laden (Pi 3 hat wenig RAM)
PARTIAL_BYTES = 1_000_000


class MailError(Exception):
    pass


def _decode(value: Optional[str]) -> str:
    try:
        return str(make_header(decode_header(value or "")))
    except Exception:
        return value or ""


def _account(index: int) -> Dict[str, Any]:
    if not 0 <= index < len(config.MAIL_ACCOUNTS):
        raise MailError(_tr("Postfach nicht gefunden"))
    return config.MAIL_ACCOUNTS[index]


@contextmanager
def _mailbox(account: Dict[str, Any], readonly: bool = True) -> Iterator[imaplib.IMAP4_SSL]:
    with imaplib.IMAP4_SSL(account["host"], account["port"], timeout=20) as imap:
        imap.login(account["user"], account["password"])
        status, _ = imap.select(f'"{account["mailbox"]}"', readonly=readonly)
        if status != "OK":
            raise MailError(_tr("Ordner {v0} nicht gefunden", v0=account['mailbox']))
        yield imap


def _uids(imap: imaplib.IMAP4_SSL, criteria: str) -> List[bytes]:
    _, data = imap.uid("search", None, criteria)
    # iCloud liefert bei 0 Treffern [None] statt [b""].
    return (data[0] or b"").split() if data else []


def _parse_fetch(data: list) -> List[Tuple[bytes, bytes]]:
    """IMAP-FETCH-Antwort → [(Metadaten, Inhalt)].

    Server ordnen die Felder unterschiedlich an (iCloud z. B. setzt FLAGS gern
    hinter den Inhalt), daher werden die Teile vor und nach dem Inhalt zusammengeführt.
    """
    result = []
    for i, item in enumerate(data):
        if isinstance(item, tuple):
            meta = item[0]
            if i + 1 < len(data) and isinstance(data[i + 1], bytes):
                meta += data[i + 1]
            result.append((meta, item[1]))
    return result


def _meta(meta: bytes) -> Dict[str, Any]:
    uid = re.search(rb"UID (\d+)", meta)
    flags = re.search(rb"FLAGS \(([^)]*)\)", meta)
    size = re.search(rb"RFC822\.SIZE (\d+)", meta)
    return {
        "uid": uid.group(1).decode() if uid else "",
        "seen": bool(flags and b"\\Seen" in flags.group(1)),
        "size": int(size.group(1)) if size else 0,
    }


def _header_summary(raw: bytes) -> Dict[str, str]:
    header = email.message_from_bytes(raw)
    name, address = parseaddr(_decode(header.get("From", "")))
    try:
        date = parsedate_to_datetime(header.get("Date")).isoformat()
    except Exception:
        date = ""
    return {
        "from": name or address,
        "subject": _decode(header.get("Subject", "")) or _tr("(kein Betreff)"),
        "date": date,
    }


def _fetch_headers(imap: imaplib.IMAP4_SSL, uids: List[bytes]) -> List[Dict[str, Any]]:
    if not uids:
        return []
    _, data = imap.uid("fetch", b",".join(uids),
                       _tr("(UID FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])"))
    messages = [{**_meta(meta), **_header_summary(raw)} for meta, raw in _parse_fetch(data)]
    messages.sort(key=lambda m: int(m["uid"] or 0), reverse=True)
    return messages


# ---------- Übersicht fürs Dashboard (zwischengespeichert) ----------

def _summary(account: Dict[str, Any]) -> Dict[str, Any]:
    with _mailbox(account) as imap:
        unseen = _uids(imap, "UNSEEN")
        latest = _fetch_headers(imap, unseen[-SUMMARY_MESSAGES:])
    return {"unread": len(unseen), "latest": latest}


# Ein eigener Zwischenspeicher pro Postfach, damit ein Fehler nicht alle betrifft.
_caches = [
    (account, TTLCache(CACHE_SECONDS, lambda account=account: _summary(account), f"E-Mail {account['name']}"))
    for account in config.MAIL_ACCOUNTS
]


def get_inbox() -> Dict[str, Any]:
    accounts = []
    for index, (account, cache) in enumerate(_caches):
        data = cache.get() or {"unread": None, "latest": []}
        accounts.append({"index": index, "name": account["name"], **data, "error": cache.error})
    return {"configured": bool(accounts), "accounts": accounts}


def refresh_summary(index: int) -> None:
    """Nach einer Änderung (gelesen/ungelesen) beim nächsten Aufruf neu laden."""
    if 0 <= index < len(_caches):
        _caches[index][1]._attempted = False


# ---------- Liste und einzelne Mail ----------

def list_messages(index: int, only_unread: bool = False, limit: int = LIST_MESSAGES) -> List[Dict[str, Any]]:
    with _mailbox(_account(index)) as imap:
        uids = _uids(imap, "UNSEEN" if only_unread else "ALL")
        return _fetch_headers(imap, uids[-limit:])


class _HTMLToText(HTMLParser):
    """Sehr einfache HTML→Text-Umwandlung: kein Skript, kein Bild, keine Formatierung."""

    BLOCK = {"p", "div", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "hr"}
    SKIP = {"script", "style", "head", "title"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self.skip = 0
        self.href: Optional[str] = None

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("\n• ")
        if tag == "a":
            self.href = dict(attrs).get("href")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.parts.append("\n")
        if tag == "a" and self.href:
            if self.href.startswith(("http://", "https://")):
                self.parts.append(f" ({self.href})")
            self.href = None

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

    def text(self) -> str:
        text = "".join(self.parts).replace("\xa0", " ")
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r" *\n *", "\n", text)
        return re.sub(r"\n{3,}", "\n\n", text).strip()


def html_to_text(html: str) -> str:
    parser = _HTMLToText()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        return re.sub(r"<[^>]+>", " ", html)
    return parser.text()


def _body_text(msg: email.message.EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except Exception:
        payload = part.get_payload(decode=True) or b""
        content = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    if part.get_content_type() == "text/html":
        return html_to_text(content)
    return content.replace("\r\n", "\n").strip()


def get_message(index: int, uid: str) -> Dict[str, Any]:
    if not uid.isdigit():
        raise MailError(_tr("Ungültige Mail-Kennung"))
    account = _account(index)
    with _mailbox(account) as imap:
        _, data = imap.uid("fetch", uid, _tr("(UID FLAGS RFC822.SIZE)"))
        first = next((d[0] if isinstance(d, tuple) else d for d in data if d), b"")
        if b"UID" not in first:
            raise MailError(_tr("Mail nicht gefunden (vielleicht gelöscht oder verschoben)"))
        info = _meta(first)
        truncated = info["size"] > MAX_FULL_BYTES
        section = f"BODY.PEEK[]<0.{PARTIAL_BYTES}>" if truncated else "BODY.PEEK[]"
        _, data = imap.uid("fetch", uid, f"(UID {section})")
        fetched = _parse_fetch(data)
    if not fetched:
        raise MailError(_tr("Mail konnte nicht geladen werden"))

    msg = email.message_from_bytes(fetched[0][1], policy=email.policy.default)
    attachments = []
    for att in msg.iter_attachments():
        payload = att.get_payload(decode=True) or b""
        attachments.append({"name": att.get_filename() or _tr("(ohne Namen)"), "size": len(payload)})

    try:
        date = parsedate_to_datetime(msg.get("Date")).isoformat()
    except Exception:
        date = ""
    sender_name, sender_addr = parseaddr(str(msg.get("From", "")))
    _, reply_addr = parseaddr(str(msg.get("Reply-To", "")))
    return {
        "message_id": str(msg.get("Message-ID", "")).strip(),
        "references": str(msg.get("References", "")).strip(),
        "reply_to": reply_addr or sender_addr,
        "can_reply": mailer.is_configured(),
        "sender": config.SMTP_USER,
        "account": account["name"],
        "index": index,
        "uid": uid,
        "seen": info["seen"],
        "from_name": sender_name,
        "from_address": sender_addr,
        "to": ", ".join(a for _, a in getaddresses([str(msg.get("To", ""))]) if a),
        "subject": str(msg.get("Subject", "")) or _tr("(kein Betreff)"),
        "date": date,
        "body": _body_text(msg),
        "attachments": attachments,
        "truncated": truncated,
    }


def set_seen(index: int, uid: str, seen: bool) -> None:
    if not uid.isdigit():
        raise MailError(_tr("Ungültige Mail-Kennung"))
    with _mailbox(_account(index), readonly=False) as imap:
        status, _ = imap.uid("store", uid, "+FLAGS" if seen else "-FLAGS", "(\\Seen)")
        if status != "OK":
            raise MailError(_tr("Status konnte nicht geändert werden"))
    refresh_summary(index)


# ---------- Antworten ----------

def _sent_folder(imap: imaplib.IMAP4_SSL) -> Optional[str]:
    """Ordner "Gesendet" über das IMAP-Merkmal \\Sent finden (iCloud: "Sent Messages")."""
    _, folders = imap.list()
    for line in folders or []:
        text = line.decode(errors="replace") if isinstance(line, bytes) else str(line)
        if "\\Sent" in text:
            match = re.search(r'"([^"]+)"\s*$', text) or re.search(r"(\S+)\s*$", text)
            if match:
                return match.group(1)
    return None


def _quote(original: Dict[str, Any]) -> str:
    who = original["from_name"] or original["from_address"]
    when = readable_time(original["date"]) if original["date"] else _tr("einem früheren Zeitpunkt")
    body = "\n".join("> " + line for line in original["body"].splitlines()[:200])
    return _tr("\n\nAm {when} schrieb {who}:\n{body}", when=when, who=who, body=body)


def reply(index: int, uid: str, text: str, quote: bool = True) -> Dict[str, str]:
    """Antwort auf eine Mail verschicken, in "Gesendet" ablegen und das Original markieren."""
    if not mailer.is_configured():
        raise MailError(_tr("E-Mail-Versand ist nicht eingerichtet."))
    original = get_message(index, uid)
    subject = original["subject"]
    if not re.match(r"(?i)^(re|aw):", subject):
        subject = "Re: " + subject

    msg = EmailMessage()
    msg["From"] = config.SMTP_USER
    msg["To"] = original["reply_to"]
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=config.SMTP_USER.split("@")[-1] or "myweb.local")
    if original["message_id"]:
        msg["In-Reply-To"] = original["message_id"]
        msg["References"] = (original["references"] + " " + original["message_id"]).strip()
    msg.set_content(text.strip() + (_quote(original) if quote else ""))
    mailer.send_message(msg)

    # Nebensachen – ein Fehler hier macht die gesendete Antwort nicht ungeschehen.
    notes = []
    try:
        with _mailbox(_account(index), readonly=False) as imap:
            imap.uid("store", uid, "+FLAGS", "(\\Answered)")
    except Exception:
        notes.append(_tr("Original konnte nicht als beantwortet markiert werden"))
    sender_account = next((a for a in config.MAIL_ACCOUNTS if a["user"].lower() == config.SMTP_USER.lower()), None)
    if sender_account:
        try:
            with _mailbox(sender_account) as imap:
                folder = _sent_folder(imap)
                if folder:
                    imap.append(f'"{folder}"', "(\\Seen)", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
                else:
                    notes.append(_tr("kein Ordner „Gesendet“ gefunden"))
        except Exception:
            notes.append(_tr("Ablage in „Gesendet“ fehlgeschlagen"))
    refresh_summary(index)
    return {"to": msg["To"], "subject": subject, "note": "; ".join(notes)}
