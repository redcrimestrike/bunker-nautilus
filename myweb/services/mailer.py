"""E-Mail-Versand per SMTP (STARTTLS).

Testmail vom Pi aus:  venv/bin/python -m services.mailer
"""
import logging
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import config
from services.i18n import t as _tr

log = logging.getLogger("myweb")


def is_configured() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASSWORD and config.ALERT_TO)


def send_mail(subject: str, body: str, to: str = "") -> str:
    """Schickt eine Mail (Standard: an MYWEB_ALERT_TO). Wirft eine Exception, wenn es nicht klappt.
    Gibt die Message-ID zurück – damit kann eine Mitteilung genau diese Mail in der Mail-App öffnen."""
    to = to or config.ALERT_TO
    if not is_configured():
        raise RuntimeError(_tr("E-Mail-Versand ist nicht eingerichtet (kein iCloud-Postfach bzw. MYWEB_SMTP_*)."))
    msg = EmailMessage()
    msg["From"] = _tr("Bunker: Nautilus <{v0}>", v0=config.SMTP_USER)
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="myweb.local")
    msg.set_content(body)
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(msg)
    log.warning("Mail gesendet an %s: %s", to, subject)
    return str(msg["Message-ID"])


def send_message(msg: EmailMessage) -> None:
    """Fertige Mail (z. B. eine Antwort) über SMTP verschicken."""
    if not is_configured():
        raise RuntimeError(_tr("E-Mail-Versand ist nicht eingerichtet."))
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(msg)
    log.warning("Mail gesendet an %s: %s", msg["To"], msg["Subject"])


if __name__ == "__main__":
    print(f"Sende Testmail über {config.SMTP_HOST} an {config.ALERT_TO} …")
    send_mail("Bunker: Nautilus: Testmail", "Wenn Du das liest, funktionieren die Warnungen von Bunker: Nautilus.")
    print("Erfolg! Schau in Dein Postfach.")
