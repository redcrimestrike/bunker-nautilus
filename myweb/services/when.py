"""Erinnerungszeiten verstehen – aus dem Dashboard, aus Kurzbefehlen oder getippt.

Beispiele: "2026-10-14T09:00:00+02:00" (Kurzbefehl, ISO 8601), "morgen 9", "heute 18:30",
"übermorgen 7.15 Uhr", "in 30 min", "in 2 Stunden", "14.10. 9:00", "14. Okt. 2026 um 09:00",
"Freitag 8 Uhr", "20:00" (heute – oder morgen, wenn schon vorbei).
"""
import re
from datetime import datetime, timedelta
from typing import Optional
from services.i18n import t as _tr

DEFAULT_HOUR = 9   # nur ein Tag angegeben → um 9 Uhr erinnern

MONTHS = {"jän": 1, "jan": 1, "feb": 2, "mär": 3, "mar": 3, "mrz": 3, "apr": 4, "mai": 5,
          "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12, "may": 5}
WEEKDAYS = {"montag": 0, "mo": 0, "dienstag": 1, "di": 1, "mittwoch": 2, "mi": 2, "donnerstag": 3,
            "do": 3, "freitag": 4, "fr": 4, "samstag": 5, "sa": 5, "sonntag": 6, "so": 6,
            # Englisch
            "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3,
            "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}
UNITS = {"min": 1, "minute": 1, "minuten": 1, "m": 1, "h": 60, "std": 60, "stunde": 60,
         "stunden": 60, "tag": 1440, "tage": 1440, "tagen": 1440, "d": 1440,
         "mins": 1, "minutes": 1, "hr": 60, "hrs": 60, "hour": 60, "hours": 60, "day": 1440, "days": 1440}


# Tageszeiten in Worten ("morgen früh", "heute abend", "Sonntag mittag")
DAYTIMES = {"früh": (8, 0), "frueh": (8, 0), "morgens": (8, 0), "vormittag": (10, 0), "vormittags": (10, 0),
            "mittag": (12, 0), "mittags": (12, 0), "nachmittag": (15, 0), "nachmittags": (15, 0),
            "abend": (19, 0), "abends": (19, 0), "nacht": (21, 0), "nachts": (21, 0),
            "morning": (8, 0), "noon": (12, 0), "afternoon": (15, 0), "evening": (19, 0), "night": (21, 0),
            "tonight": (21, 0)}


class WhenError(ValueError):
    pass


def _time(text: str):
    """"9", "9 uhr", "9:30", "9.30 uhr" → (Stunde, Minute) oder None."""
    text = text.strip()
    if text in DAYTIMES:
        return DAYTIMES[text]
    m = re.fullmatch(r"(?:(?:um|at|in the)\s+)?(\d{1,2})(?:[:.](\d{2}))?(?:\s*(uhr|am|pm|a\.m\.|p\.m\.))?", text)
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    suffix = (m.group(3) or "").replace(".", "")
    if suffix in ("am", "pm") and 1 <= hour <= 12:
        hour = hour % 12 + (12 if suffix == "pm" else 0)
    if hour > 23 or minute > 59:
        raise WhenError(_tr("Uhrzeit ungültig"))
    return hour, minute


def parse(value: Optional[str], now: Optional[datetime] = None) -> Optional[datetime]:
    """Text → lokale Uhrzeit (ohne Zeitzone). Leer → None. Unverständlich → WhenError."""
    text = (value or "").strip().lower()
    if not text:
        return None
    now = (now or datetime.now()).replace(second=0, microsecond=0)

    # 1) ISO 8601 aus dem Kurzbefehl ("Datum formatieren" → ISO 8601)
    try:
        iso = datetime.fromisoformat(text.upper().replace("Z", "+00:00"))
        if iso.tzinfo:
            iso = iso.astimezone().replace(tzinfo=None)
        if len(text) <= 10:      # nur ein Datum
            iso = iso.replace(hour=DEFAULT_HOUR)
        return iso.replace(second=0, microsecond=0)
    except ValueError:
        pass

    text = re.sub(r"(?<!\d),|,(?!\d)", " ", text)      # Kommas weg – aber nicht in "1,5"
    text = re.sub(r"\s+", " ", text).strip()

    # 2) "in 30 min", "in 2 stunden", "in einer stunde"
    text = re.sub(r"\b(einer|einem|eine|ein) halbe[n]? stunde\b", "30 min", text)
    text = re.sub(r"\bhalbe[n]? stunde\b", "30 min", text)
    text = re.sub(r"\b(einer|einem|eine|ein)\b", "1", text)
    text = re.sub(r"\b(an|a) (half )?(hour|minute|day)\b", lambda m: "30 min" if m.group(2) else "1 " + m.group(3), text)
    text = re.sub(r"^tonight\b", "today night", text)
    text = re.sub(r"\bday after tomorrow\b", "übermorgen", text)
    text = re.sub(r"^(today|tomorrow)\b", lambda m: {"today": "heute", "tomorrow": "morgen"}[m.group(1)], text)
    text = re.sub(r"\bat (\d)", r"\1", text)
    m = re.fullmatch(r"in (\d+(?:[.,]\d+)?) ?([a-zä]+)", text)
    if m:
        unit = UNITS.get(m.group(2))
        if unit is None:
            raise WhenError(_tr("Einheit unbekannt (min, Stunden, Tage)"))
        return now + timedelta(minutes=round(float(m.group(1).replace(",", ".")) * unit))

    # 3) Tag bestimmen: heute / morgen / übermorgen / Wochentag / Datum
    day = None
    rest = text
    weekday_today = False
    m = re.match(r"(heute|morgen|übermorgen|uebermorgen)\b ?(.*)", text)
    if m:
        offset = {"heute": 0, "morgen": 1}.get(m.group(1), 2)
        day, rest = now.date() + timedelta(days=offset), m.group(2)
    if day is None:
        m = re.match(r"([a-z]+)\b ?(.*)", text)
        if m and m.group(1) in WEEKDAYS:
            ahead = (WEEKDAYS[m.group(1)] - now.weekday()) % 7
            weekday_today = ahead == 0          # "Freitag 18 Uhr" am Freitagvormittag → heute, nicht nächste Woche
            day, rest = now.date() + timedelta(days=ahead), m.group(2)
    if day is None:
        # "14. okt. 2026", "14 oktober"
        m = re.match(r"(\d{1,2})\.? ?([a-zä]{3})[a-zä]*\.?(?: ?(\d{2,4}))? ?(.*)", text)
        if m and m.group(2) in MONTHS:
            year = int(m.group(3)) if m.group(3) else None
            day, rest = _date(int(m.group(1)), MONTHS[m.group(2)], year, now), m.group(4)
    if day is None:
        # "14.10.", "14.10.2026", "14.10.26"
        m = re.match(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4})?)?(?: (.*))?$", text)
        if m:
            year = int(m.group(3)) if m.group(3) else None
            day, rest = _date(int(m.group(1)), int(m.group(2)), year, now), m.group(4) or ""

    rest = rest.strip()
    if day is not None:
        hm = _time(rest) if rest else (DEFAULT_HOUR, 0)
        if hm is None:
            raise WhenError(_tr("Uhrzeit nicht verstanden: „{rest}“", rest=rest))
        result = datetime.combine(day, datetime.min.time()).replace(hour=hm[0], minute=hm[1])
        if weekday_today and result <= now:
            result += timedelta(days=7)         # heute schon vorbei → nächste Woche
        return result

    # 4) nur Uhrzeit: heute, oder morgen, wenn schon vorbei
    hm = _time(text)
    if hm is not None:
        result = now.replace(hour=hm[0], minute=hm[1])
        return result if result > now else result + timedelta(days=1)

    raise WhenError(_tr("Zeit nicht verstanden: „{value}“ – z. B. „morgen 9“, „in 30 min“ oder „14.10. 18:00“", value=value))


def _date(day: int, month: int, year: Optional[int], now: datetime):
    if year is not None and year < 100:
        year += 2000
    try:
        result = now.replace(year=year or now.year, month=month, day=day).date()
    except ValueError:
        raise WhenError(_tr("Datum ungültig"))
    if year is None and result < now.date():
        try:
            result = result.replace(year=result.year + 1)   # "3.1." im Dezember → nächstes Jahr
        except ValueError:
            raise WhenError(_tr("Den 29. Februar gibt es im nächsten Jahr nicht"))
    return result


def describe(moment: datetime, now: Optional[datetime] = None) -> str:
    """Kurz und gesprochen gut lesbar: "heute 18:30", "morgen 09:00", "Fr 17.10. 08:00"."""
    now = now or datetime.now()
    days = (moment.date() - now.date()).days
    clock = moment.strftime("%H:%M")
    if days == 0:
        return _tr("heute {clock}", clock=clock)
    if days == 1:
        return _tr("morgen {clock}", clock=clock)
    if days == -1:
        return _tr("gestern {clock}", clock=clock)
    short = _tr(["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][moment.weekday()])
    day = moment.strftime("%d.%m." if moment.year == now.year else "%d.%m.%Y")
    return f"{short} {day} {clock}"
