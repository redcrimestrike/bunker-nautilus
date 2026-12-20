"""Kleine Hilfsfunktionen für Zeit- und Zahlenformate (deutsch)."""
from datetime import datetime

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]


def _en() -> bool:
    """Englische Oberfläche eingestellt? (Import hier, damit utils ohne Datenbank nutzbar bleibt.)"""
    try:
        from services import i18n
        return i18n.lang() == "en"
    except Exception:
        return False


_EN_UNITS = {"Minute": "minute", "Minuten": "minutes", "Stunde": "hour", "Stunden": "hours", "Tag": "day", "Tagen": "days"}


def _plural(n: int, singular: str, plural: str) -> str:
    if _en():
        return f"{n} {_EN_UNITS[singular if n == 1 else plural]} ago"
    return f"vor {n} {singular if n == 1 else plural}"


def time_ago(timestamp: str, now: datetime) -> str:
    try:
        then = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except ValueError:
        return "unknown" if _en() else "unbekannt"
    # naive und zeitzonenbehaftete Angaben nicht mischen (sonst TypeError und die Seite bricht ab)
    if then.tzinfo is None and now.tzinfo is not None:
        then = then.astimezone()
    elif then.tzinfo is not None and now.tzinfo is None:
        now = now.astimezone()
    seconds = int((now - then).total_seconds())
    if seconds < 60:
        return "just now" if _en() else "gerade eben"
    minutes = seconds // 60
    if minutes < 60:
        return _plural(minutes, "Minute", "Minuten")
    hours = minutes // 60
    if hours < 24:
        return _plural(hours, "Stunde", "Stunden")
    return _plural(hours // 24, "Tag", "Tagen")


def duration(seconds: float, dative: bool = False) -> str:
    """z. B. '2 Tage, 3 Stunden' oder '14 Minuten'; dative=True für „seit/vor …“ → '2 Tagen'."""
    minutes = int(seconds // 60)
    days, minutes = divmod(minutes, 1440)
    hours, minutes = divmod(minutes, 60)
    parts = []
    if _en():
        if days:
            parts.append(f"{days} {'day' if days == 1 else 'days'}")
        if hours:
            parts.append(f"{hours} {'hour' if hours == 1 else 'hours'}")
        if not days and (minutes or not parts):
            parts.append(f"{minutes} {'minute' if minutes == 1 else 'minutes'}")
        return ", ".join(parts)
    if days:
        parts.append(f"{days} {'Tag' if days == 1 else ('Tagen' if dative else 'Tage')}")
    if hours:
        parts.append(f"{hours} {'Stunde' if hours == 1 else 'Stunden'}")
    if not days and (minutes or not parts):
        parts.append(f"{minutes} {'Minute' if minutes == 1 else 'Minuten'}")
    return ", ".join(parts)


def german_date(day: datetime) -> str:
    if _en():
        return f"{WEEKDAYS_EN[day.weekday()]}, {MONTHS_EN[day.month - 1]} {day.day}, {day.year}"
    return f"{WEEKDAYS[day.weekday()]}, {day.day}. {MONTHS[day.month - 1]} {day.year}"


def readable_time(timestamp: str) -> str:
    """ISO-Zeitstempel → 'Freitag, 2. Oktober 2026 um 14:35 Uhr' (in der Ortszeit des Pi)."""
    try:
        moment = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return str(timestamp)
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    if _en():
        return f"{german_date(moment)} at {moment:%H:%M}"
    return f"{german_date(moment)} um {moment:%H:%M} Uhr"


def short_time(timestamp: str) -> str:
    """Für Listen: heute '14:35', sonst '2.10.' bzw. '2.10.2025'."""
    try:
        moment = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return ""
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    today = datetime.now().date()
    if moment.date() == today:
        return f"{moment:%H:%M}"
    if _en():
        return f"{MONTHS_EN[moment.month - 1][:3]} {moment.day}" + (f", {moment.year}" if moment.year != today.year else "")
    if moment.year == today.year:
        return f"{moment.day}.{moment.month}."
    return f"{moment.day}.{moment.month}.{moment.year}"


def thousands(value: int) -> str:
    """Ganze Zahl mit Tausendertrennung: Deutsch 11.310, Englisch 11,310."""
    out = f"{value:,}"
    return out if _en() else out.replace(",", ".")


def num(value: float, digits: int = 1) -> str:
    """Zahl mit Dezimalkomma."""
    if value is None:
        return "–"
    out = f"{value:.{digits}f}"
    return out if _en() else out.replace(".", ",")
