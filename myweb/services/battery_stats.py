"""Auswertungen aus dem Akku-Verlauf: Live-Schätzung, Ladeprognose und Akku-Verbrauch ("Gesundheit").

Bunker Nautilus lernt pro Gerät aus den letzten 30 Tagen:
  • wie schnell der Akku im Betrieb sinkt (%/Std),
  • wie schnell er lädt – getrennt bis 80 % (schnell) und darüber (langsam, wie bei iPhone & Co.).
Damit wird geschätzt, wo der Akku JETZT steht, auch wenn die letzte Meldung ein paar Stunden alt ist,
und wann er voll bzw. leer ist.
"""
import re
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from database import get_db
from services import geraete
from services.alerts import battery_percent
from services import charging as charging_model
from services.cache import TTLCache
from services.i18n import t as _tr
from utils import num

Point = Tuple[float, int, Optional[int]]   # (Unix-Zeit in Sekunden, Prozent, lädt 1/0/None)

FORECAST_WINDOW_H = 3       # so weit zurück wird für die Prognose aus Messungen geschaut
FORECAST_MAX_AGE_H = 2      # ältere letzte Meldung → Prognose nur aus gelernten Werten
ESTIMATE_FROM_H = 0.25      # ab diesem Alter der letzten Meldung wird hochgerechnet
ESTIMATE_MAX_H = 24         # älter → keine Schätzung mehr (zu unsicher)
MIN_RATE = 0.5              # %/h – darunter gilt der Akku als "stabil"
PAIR_MAX_GAP_H = 2          # längere Lücken zählen nicht zur Verbrauchsrechnung
MAX_DRAIN_RATE = 60         # %/h – schnellere "Entladung" ist ein Sprung/Messfehler
MAX_CHARGE_RATE = 150       # %/h – schnelleres "Laden" ebenso
SLOW_FROM = 80              # ab hier lädt ein Akku deutlich langsamer
PROFILE_MAX_GAP_H = 30      # so lange Meldepausen fließen in Verbrauch und Tagesprofil ein


def _points(device: str, hours: float) -> List[Point]:
    since = datetime.now(timezone.utc).timestamp() - hours * 3600
    with get_db() as conn:
        rows = conn.execute(
            "SELECT battery, ts, charging FROM device_status WHERE device = ? AND ts >= ? ORDER BY ts, id",
            (device, since),
        ).fetchall()
    points = []
    for row in rows:
        percent = battery_percent(row["battery"])
        if percent is not None and row["ts"] is not None:
            points.append((row["ts"], percent, row["charging"]))
    return points


# ---------- Auslöser der Meldungen ("trigger") ----------
# Automationen können mitschicken, WARUM sie melden – das ist für die Schätzung Gold wert:
#   "schwelle"      Akku ist unter einen Wert gefallen (iOS-Automation "Batteriestand fällt unter …")
#   "auf <Name>"    eine stromhungrige App wurde geöffnet (z. B. "auf Video")
#   "zu <Name>"     … und wieder geschlossen
THRESHOLD_TAG = "schwelle"


#   "antwort"       Du hast selbst gemeldet (Antwort auf eine Akkustandschätzung) – Du bist also am Gerät
ANSWER_TAG = "antwort"
_TAG_ALIASES = {"probe": "antwort", "schätzung": "antwort", "schaetzung": "antwort", "manuell": "antwort",
                "hand": "antwort", "ich": "antwort", "selbst": "antwort", "selbst ausgelöst": "antwort", "selbst ausgeloest": "antwort",
                "auto": "zeit", "automatisch": "zeit", "timer": "zeit",
                "2h": "zeit", "uhrzeit": "zeit",
                "sparen an": "spar an", "sparmodus an": "spar an", "stromsparmodus an": "spar an", "stromsparen an": "spar an",
                "low power an": "spar an", "spar ein": "spar an",
                "sparen aus": "spar aus", "sparmodus aus": "spar aus", "stromsparmodus aus": "spar aus",
                "stromsparen aus": "spar aus", "low power aus": "spar aus",
                # Englisch
                "self": "antwort", "me": "antwort", "manual": "antwort", "answer": "antwort", "estimate": "antwort",
                "threshold": "schwelle", "low power on": "spar an", "low power off": "spar aus", "saver on": "spar an",
                "saver off": "spar aus", "time": "zeit"}
SAVE_ON, SAVE_OFF = "spar an", "spar aus"


def clean_tag(value: Any) -> Optional[str]:
    """Eingabe der Automation vereinheitlichen ("  Auf  Video " → "auf video"); leer → None."""
    if value is None or isinstance(value, bool):
        return None
    text = " ".join(str(value).lower().split())[:40]
    text = re.sub(r"^open (.+)", r"auf \1", re.sub(r"^close (.+)", r"zu \1", text))   # englisch: open Video / close Video
    return _TAG_ALIASES.get(text, text) or None


def _tags(device: str, hours: float) -> Dict[float, str]:
    """Zeitpunkt → Auslöser für alle markierten Meldungen."""
    since = datetime.now(timezone.utc).timestamp() - hours * 3600
    with get_db() as conn:
        rows = conn.execute("SELECT ts, tag FROM device_status WHERE device = ? AND ts >= ? AND tag IS NOT NULL",
                            (device, since)).fetchall()
    out: Dict[float, str] = {}
    for r in rows:
        # zwei Meldungen im selben Augenblick: App auf/zu ist die wichtigere Auskunft
        if r["ts"] not in out or r["tag"].split(" ", 1)[0] in (OPEN_PREFIX, CLOSE_PREFIX):
            out[r["ts"]] = r["tag"]
    return out


OPEN_PREFIX, CLOSE_PREFIX = "auf", "zu"
APP_STALE_H = 4.0           # "App läuft" gilt höchstens so lange ohne "geschlossen"-Meldung


def contexts(points: List[Point], tags: Dict[float, str]) -> Dict[float, Optional[str]]:
    """Zustand zum Zeitpunkt jeder Meldung: "auf <name>" (App läuft), "zu" (keine der überwachten Apps offen)
    oder None (unbekannt). Der Zustand bleibt über Zeit- und Schwellen-Meldungen hinweg erhalten –
    "YouTube läuft" gilt, bis "zu" kommt, das Gerät ans Ladekabel geht oder 4 Std vergangen sind."""
    out: Dict[float, Optional[str]] = {}
    state: Optional[str] = None
    since = 0.0
    for ts, _pct, charging in points:
        tag = tags.get(ts)
        if charging == 1:
            state = None
        elif tag and tag.split(" ", 1)[0] == OPEN_PREFIX:
            state, since = tag, ts
        elif tag and tag.split(" ", 1)[0] == CLOSE_PREFIX:
            state, since = CLOSE_PREFIX, ts
        elif state and state != CLOSE_PREFIX and ts - since > APP_STALE_H * 3600:
            state = None                      # "geschlossen" ist wohl verloren gegangen
        out[ts] = state
    return out


def saving_states(points: List[Point], tags: Dict[float, str]) -> Dict[float, bool]:
    """Stromsparmodus zum Zeitpunkt jeder Meldung (aus den Automationen „spar an“ / „spar aus“).
    Laden beendet ihn (iOS schaltet ihn beim Laden ab 80 % selbst aus), spätestens nach 24 Std gilt er als aus."""
    out: Dict[float, bool] = {}
    on, since = False, 0.0
    for ts, pct, charging in points:
        tag = tags.get(ts)
        if tag == SAVE_ON:
            on, since = True, ts
        elif tag == SAVE_OFF or (charging == 1 and pct >= 80) or (on and ts - since > 86400):
            on = False
        out[ts] = on
    return out


def _thresholds(device: str, days: int = 30) -> List[int]:
    """Schwellen, bei denen sich das Gerät zuverlässig meldet ("fällt unter 60 %" kommt mit 59 % an → 60)."""
    since = datetime.now(timezone.utc).timestamp() - days * 86400
    with get_db() as conn:
        rows = conn.execute("SELECT battery FROM device_status WHERE device = ? AND ts >= ? AND tag = ?",
                            (device, since, THRESHOLD_TAG)).fetchall()
    values = {battery_percent(r["battery"]) for r in rows}
    return sorted(v + 1 for v in values if v is not None and v < 100)


def _slope(points: List[Point]) -> float:
    """Lineare Regression → Prozent pro Stunde."""
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    var = sum((p[0] - mx) ** 2 for p in points)
    if var == 0:
        return 0.0
    return sum((p[0] - mx) * (p[1] - my) for p in points) / var * 3600


def _duration_text(hours: float) -> str:
    if hours < 1:
        return _tr("{v0} Min", v0=max(5, round(hours * 60 / 5) * 5))
    if hours < 10:
        return _tr("{v0} Std", v0=num(hours, 0 if round(hours, 1) % 1 == 0 else 1))
    if hours < 48:
        return _tr("{v0} Std", v0=round(hours))
    return _tr("{v0} Tagen", v0=num(hours / 24, 1))


def _clock(hours: float) -> str:
    """Zeitpunkt in `hours` Stunden, gesprochen gut lesbar: "gegen 21:30", "morgen gegen 7:10"."""
    when = datetime.now() + timedelta(hours=hours)
    days = (when.date() - datetime.now().date()).days
    clock = f"{when.hour}:{when.minute:02d}"
    if days == 0:
        return _tr("gegen {clock}", clock=clock)
    if days == 1:
        return _tr("morgen gegen {clock}", clock=clock)
    return f"in ≈ {_duration_text(hours)}"


# ---------- Gelernte Werte ----------

def _usage(points: List[Point], start: float, end: float) -> Dict[str, float]:
    """Verbrauch, Akkubetrieb-Stunden und Laden (getrennt nach unter/über 80 %) zwischen start und end."""
    r = {"used": 0.0, "hours": 0.0, "charged": 0.0, "fast_pct": 0.0, "fast_h": 0.0, "slow_pct": 0.0, "slow_h": 0.0}
    for (t1, p1, c1), (t2, p2, c2) in zip(points, points[1:]):
        # Laden nur über kurze Abstände auswerten; Verbrauch auch über lange Meldepausen (= Herumliegen)
        if t1 < start or t2 > end or t2 <= t1 or t2 - t1 > PROFILE_MAX_GAP_H * 3600:
            continue
        dt_h = (t2 - t1) / 3600
        if p2 > p1:
            r["charged"] += p2 - p1           # geladene Menge zählt immer (auch über Nacht ohne Zwischenmeldung)
            # Ladetempo nur aus kurzen Abständen – über Stunden hinweg wüsste man nicht, wann es voll war
            if dt_h <= PAIR_MAX_GAP_H and (p2 - p1) / dt_h <= MAX_CHARGE_RATE:
                band = "fast" if p1 < SLOW_FROM else "slow"
                r[f"{band}_pct"] += p2 - p1
                r[f"{band}_h"] += dt_h
        elif c1 == 1 or c2 == 1 or (p1 >= 100 and p2 >= 100):   # am Ladekabel zählt nicht als Verbrauch
            continue
        elif (p1 - p2) / dt_h <= MAX_DRAIN_RATE:
            r["used"] += p1 - p2
            r["hours"] += dt_h
    return r


HALF_LIFE_DAYS = 7          # jüngere Tage zählen mehr: eine Woche alte Daten nur noch halb
PRIOR_HOURS = 2.0           # so viele "Stunden" Durchschnitt mischt jede Tagesstunde bei (glättet dünne Daten)


def _hourly_profile(points: List[Point], now: float) -> Tuple[Optional[float], Optional[List[float]]]:
    """Verbrauch je Tagesstunde (%/Std), jüngere Tage stärker gewichtet.

    Nachts im Standby verliert ein Handy kaum etwas, tagsüber viel – ein fester Durchschnitt
    schätzt deshalb abends zu tief und morgens zu hoch. Dünn besetzte Stunden werden zum
    Gesamtschnitt hin gezogen und mit den Nachbarstunden geglättet.
    """
    used = [0.0] * 24
    hours = [0.0] * 24
    for (t1, p1, c1), (t2, p2, c2) in zip(points, points[1:]):
        dt_h = (t2 - t1) / 3600
        # gleichbleibende Abschnitte zählen mit (sonst wirkt die ruhige Nacht viel zu teuer)
        # Auch lange Meldepausen zählen – das ist meist Herumliegen, und genau das fehlte sonst im Profil
        if not (0 < dt_h <= PROFILE_MAX_GAP_H) or p2 > p1 or c1 == 1 or c2 == 1 or (p1 >= 100 and p2 >= 100) \
                or (p1 - p2) / dt_h > MAX_DRAIN_RATE:
            continue
        w = 0.5 ** ((now - t2) / 86400 / HALF_LIFE_DAYS)
        # Zeitspanne auf die berührten Stunden aufteilen (10-Minuten-Schritte)
        steps = max(1, int(dt_h * 6))
        for k in range(steps):
            h = datetime.fromtimestamp(t1 + (k + 0.5) * (t2 - t1) / steps).hour
            used[h] += w * (p1 - p2) / steps
            hours[h] += w * dt_h / steps
    total_h = sum(hours)
    if total_h < 3:
        return None, None
    overall = sum(used) / total_h
    raw = [(used[h] + PRIOR_HOURS * overall) / (hours[h] + PRIOR_HOURS) for h in range(24)]
    smooth = [(raw[h - 1] + 2 * raw[h] + raw[(h + 1) % 24]) / 4 for h in range(24)]
    return round(overall, 2), [round(r, 2) for r in smooth]


# ---------- Benutzung oder Herumliegen? ----------
# Kernidee: Wie viel verliert ein Gerät, während es sich NICHT meldet? Liegt es herum, kommen kaum
# Meldungen – und es verbraucht fast nichts. Wird es benutzt, melden Automationen meist öfter.
# Aus allen vergangenen Meldepausen lernt der Pi für jede Pausenlänge den typischen Verbrauch:
# "nach 4 Std Funkstille waren es im Schnitt 0,7 %/Std" (= lag herum) oder "6 %/Std" (= Meldungen nur
# alle paar Stunden, auch bei Benutzung). Das passt sich so von selbst daran an, wie Deine Kurzbefehle melden.
SILENCE_AGES = [0.25, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24]
SILENCE_MAX_GAP_H = 30
SILENCE_PRIOR_N = 2.0       # so viele "Beispiele" des vorigen Werts mischt jede Stufe bei (dünne Daten glätten)
IDLE_GAP_H = 3.0            # Pausen ab dieser Länge zeigen den Standby-Verbrauch


def _pairs(points: List[Point], now: float, max_gap_h: float, tags: Optional[Dict[float, str]] = None):
    """Aufeinanderfolgende Meldungen im Akkubetrieb:
    (Start, Dauer Std, Verbrauch %/Std, Gewicht, Tempo der Pause davor oder None, deren Dauer oder None,
     Zustand am Anfang der Pause: "auf <App>", "zu" oder None – siehe contexts())."""
    out = []
    ctx = contexts(points, tags) if tags else {}
    before = None            # (Ende, Tempo, Dauer) der unmittelbar vorangehenden Pause
    for (t1, p1, c1), (t2, p2, c2) in zip(points, points[1:]):
        dt_h = (t2 - t1) / 3600
        if not (1 / 12 <= dt_h <= max_gap_h) or c1 == 1 or c2 == 1 or p2 > p1 or (p1 >= 100 and p2 >= 100):
            before = None
            continue
        rate = (p1 - p2) / dt_h
        if rate > MAX_DRAIN_RATE:
            before = None
            continue
        prev = before if before and before[0] == t1 else None
        out.append((t1, dt_h, rate, 0.5 ** ((now - t2) / 86400 / HALF_LIFE_DAYS),
                    prev[1] if prev else None, prev[2] if prev else None, ctx.get(t1)))
        before = (t2, rate, dt_h)
    return out


AFTER_CHARGE = (-1.0, 0.0)   # Kennung: die Meldung kam beim Abstecken (davor lud das Gerät)


def last_pause(points: List[Point], ts: float) -> Optional[Tuple[float, float]]:
    """(Tempo %/Std, Dauer Std) der Pause direkt vor der Meldung um `ts` – oder None.
    Kam die Meldung direkt nach dem Laden (Abstecken), steht dort AFTER_CHARGE: Nach dem Abstecken wird
    ein Gerät meist gleich benutzt – das ist eine eigene Lage und wird getrennt gelernt."""
    pts = [p for p in points if p[0] <= ts + 1]
    if len(pts) < 2:
        return None
    (t1, p1, c1), (t2, p2, c2) = pts[-2], pts[-1]
    if c1 == 1 and c2 != 1:
        return AFTER_CHARGE
    dt_h = (t2 - t1) / 3600
    if not (1 / 12 <= dt_h <= SILENCE_MAX_GAP_H) or c1 == 1 or c2 == 1 or p2 > p1 or (p1 >= 100 and p2 >= 100):
        return None
    rate = (p1 - p2) / dt_h
    return (rate, dt_h) if rate <= MAX_DRAIN_RATE else None


TIMED_TAG = "zeit"
SLOT_MIN = 10               # Raster (Minuten) für "kommt jeden Tag um diese Zeit"


def _slot(ts: float) -> int:
    moment = datetime.fromtimestamp(ts)
    return (moment.hour * 60 + moment.minute) // SLOT_MIN


def _regular_slots(points: List[Point], tags: Dict[float, str], with_charging: bool = False) -> set:
    """Uhrzeiten, zu denen das Gerät regelmäßig von selbst meldet (Zeit-Automation, z. B. alle 2 Std).
    Solche Meldungen sagen nichts über die Nutzung – ein Verlauf läuft über sie hinweg weiter."""
    seen: Dict[int, set] = {}
    days = set()
    for ts, _pct, charging in points:
        if (charging == 1 and not with_charging) or tags.get(ts):
            continue
        day = datetime.fromtimestamp(ts).date()
        days.add(day)
        seen.setdefault(_slot(ts), set()).add(day)
    need = max(4, 0.35 * len(days))
    return {slot for slot, when in seen.items() if len(when) >= need}


_slot_cache: Dict[str, Tuple[float, set]] = {}
KIND_LABELS = {"spar": "🪫 Stromsparen", "antwort": "✋ von Dir", "hand": "✋ von Hand", "zeit": "⏱ automatisch", "schwelle": "📉 Schwelle",
               "app": "📱 App", "laden": "🔌 Ladekabel", "auto": "⚙️ Automation"}


def report_kind(device: str, ts: float, tag: Optional[str]) -> str:
    """Wie kam diese Meldung zustande?

    "antwort"  Du selbst (Antwort auf eine Schätzprobe) – sicher am Gerät
    "hand"     vermutlich Du selbst: kein Auslöser, keine gewohnte Automations-Uhrzeit
    "zeit"     Zeit-Automation (z. B. alle 2 Std) – kommt auch, wenn das Gerät nur herumliegt
    "schwelle" / "app" / "laden" / "auto"   andere Automationen
    """
    tag = clean_tag(tag)
    if tag == ANSWER_TAG:
        return "antwort"
    if tag in (TIMED_TAG, THRESHOLD_TAG):
        return tag
    if tag in (SAVE_ON, SAVE_OFF):
        return "spar"
    if tag:
        return "app" if tag.split(" ", 1)[0] in (OPEN_PREFIX, CLOSE_PREFIX) else "auto"
    with get_db() as conn:
        rows = conn.execute("SELECT ts, charging, tag FROM device_status WHERE device = ? AND ts >= ? AND ts <= ? "
                            "ORDER BY ts, id", (device, ts - 6 * 3600, ts + 0.5)).fetchall()
    mine = next((r for r in reversed(rows) if abs(r["ts"] - ts) < 0.5), None)
    before = [r for r in rows if r["ts"] < ts - 0.5]
    if mine is not None and before and mine["charging"] is not None and before[-1]["charging"] is not None \
            and mine["charging"] != before[-1]["charging"]:
        return "laden"                              # Automation "Ladegerät verbunden / getrennt"
    cached = _slot_cache.get(device)
    if not cached or time.monotonic() - cached[0] > 600:
        # auch Meldungen beim Laden mitzählen: die Zeit-Automation meldet ja auch, wenn das Gerät am Kabel hängt
        cached = (time.monotonic(), _regular_slots(_points(device, 30 * 24), _tags(device, 30 * 24), with_charging=True))
        _slot_cache[device] = cached
    slot, per_day = _slot(ts), 24 * 60 // SLOT_MIN
    if any(s in cached[1] for s in (slot, (slot - 1) % per_day, (slot + 1) % per_day)):
        # Die Automation meldet einmal pro Uhrzeit. Kam kurz davor schon eine Meldung ohne Auslöser,
        # war DAS die Automation – und diese hier kommt von Dir.
        if not any(not r["tag"] and ts - r["ts"] < 25 * 60 for r in before):
            return "zeit"
    return "hand"


def _passes(ts: float, tag: Optional[str], slots: set) -> bool:
    """Meldung ohne Aussage über die Nutzung (Zeit-Automation, Schwelle)? Dann läuft der Verlauf weiter."""
    if tag in (THRESHOLD_TAG, TIMED_TAG):
        return True
    if tag:
        return False
    slot, per_day = _slot(ts), 24 * 60 // SLOT_MIN
    return slot in slots or (slot - 1) % per_day in slots or (slot + 1) % per_day in slots


def _exact(percent: float, tag: Optional[str]) -> float:
    """Eine Schwellen-Meldung mit 59 % heißt: gerade eben unter 59,5 % gefallen."""
    return percent + 0.5 if tag == THRESHOLD_TAG else float(percent)


def _spans(points: List[Point], now: float, tags: Dict[float, str]) -> List[tuple]:
    """Für jede Meldung im Akkubetrieb der weitere Verlauf, bis wirklich etwas Neues passiert
    (App auf/zu, Laden, unerwartete Meldung) – über Zeit- und Schwellen-Meldungen hinweg.

    Ergebnis je Meldung: (Start-Stunde, Gewicht, Tempo der Pause davor, deren Dauer, Zustand, Stützpunkte),
    Stützpunkte = ((Std seit Start, Verlust in %), …). Daraus lässt sich für jede Pausenlänge ablesen,
    wie viel das Gerät in vergleichbaren Lagen verloren hat."""
    slots = _regular_slots(points, tags)
    ctx = contexts(points, tags)
    saving = saving_states(points, tags)
    out = []
    for i, (t0, p0, c0) in enumerate(points):
        if c0 == 1:
            continue
        start = _exact(p0, tags.get(t0))
        knots = []
        prev_t, prev_l = t0, start
        for t, p, c in points[i + 1:]:
            if c == 1 or t - prev_t > SILENCE_MAX_GAP_H * 3600:
                break
            level = _exact(p, tags.get(t))
            if level > prev_l + 0.5:
                break                              # gestiegen → zwischendurch geladen
            level = min(level, prev_l)
            dt_h = (t - t0) / 3600
            if dt_h > 0:
                knots.append((round(dt_h, 4), round(start - level, 2)))
            prev_t, prev_l = t, level
            if not _passes(t, tags.get(t), slots) or dt_h >= SILENCE_MAX_GAP_H:
                break
        if not knots or knots[-1][0] < 1 / 12 or knots[-1][1] / knots[-1][0] > MAX_DRAIN_RATE:
            continue
        before = last_pause(points[max(0, i - 1):i + 1], t0)
        moment = datetime.fromtimestamp(t0)
        out.append((moment.hour + moment.minute / 60, round(0.5 ** ((now - t0) / 86400 / HALF_LIFE_DAYS), 4),
                    before[0] if before else None, before[1] if before else None, ctx.get(t0), tuple(knots),
                    moment.weekday() >= 5, saving.get(t0, False)))
    return out


def _drop_at(knots: tuple, age_h: float) -> float:
    """Verlust nach `age_h` Std entlang eines Verlaufs (zwischen den Meldungen linear)."""
    last_t, last_d = 0.0, 0.0
    for t, d in knots:
        if age_h <= t:
            return last_d + (d - last_d) * (age_h - last_t) / (t - last_t)
        last_t, last_d = t, d
    return last_d


def _silence_profile(points: List[Point], now: float, tags: Optional[Dict[float, str]] = None) -> Optional[Dict[str, Any]]:
    """Verbrauch während einer Meldepause, je nach deren Länge – plus Standby- und Benutzungs-Tempo."""
    pairs = _pairs(points, now, SILENCE_MAX_GAP_H, tags)
    if len(pairs) < 8:
        return None
    full = pairs
    pairs = [x[:4] for x in full]
    total_w = sum(w * dt for _, dt, _, w in pairs)
    overall = sum(w * dt * r for _, dt, r, w in pairs) / total_w if total_w else None
    if not overall:
        return None
    spans = _spans(points, now, tags or {})
    rates = []
    for age in SILENCE_AGES:
        # Verläufe, die mindestens so lange gedauert haben – genau die Lage "seit `age` Std nichts Neues"
        sel = [(_drop_at(sp[5], age) / age, sp[1]) for sp in spans if sp[5][-1][0] >= age]
        wsum = sum(w for _, w in sel)
        # Dünne Daten zum vorigen (kürzeren) Wert hin ziehen; so lange Pausen gab es noch nie → fortschreiben
        anchor = rates[-1] if rates else overall
        mean = sum(r * w for r, w in sel) / wsum if wsum else anchor
        rates.append(round((mean * wsum + anchor * SILENCE_PRIOR_N) / (wsum + SILENCE_PRIOR_N), 3))
    long = sorted((r, w * dt) for _, dt, r, w in pairs if dt >= IDLE_GAP_H)
    short = sorted((r, w * dt) for _, dt, r, w in pairs if dt < 1.5)

    def wmedian(items):
        if not items:
            return None
        half, acc = sum(w for _, w in items) / 2, 0.0
        for r, w in items:
            acc += w
            if acc >= half:
                return r
        return items[-1][0]

    idle = wmedian(long) if sum(w for _, w in long) >= 4 else None
    # "In Benutzung": das obere Viertel der kurzen Abschnitte (kurze Pausen = Gerät wird gerade bewegt)
    busy = None
    if short:
        top = short[int(len(short) * 0.75):] or short
        busy = sum(r * w for r, w in top) / max(1e-9, sum(w for _, w in top))
    return {"ages": SILENCE_AGES, "rates": rates, "overall": round(overall, 3), "spans": spans,
            "tagged": any(sp[4] for sp in spans),
            "saving": sum(1 for sp in spans if sp[7]),
            "idle": round(idle, 2) if idle is not None else None,
            "busy": round(busy, 1) if busy and (idle is None or busy > idle * 2) else None}


HOUR_KERNEL_H = 2.5         # Pausen, die zu ähnlicher Uhrzeit begannen, zählen stärker
HOUR_PRIOR_H = 1.0


PREV_RATE_BW = 0.35         # Ähnlichkeit "Tempo der Pause davor" (logarithmisch)
PREV_GAP_BW = 1.5           # Ähnlichkeit "Länge der Pause davor" (logarithmisch)
NO_PREV_WEIGHT = 0.05       # Pausen ohne bekannte Vorgeschichte zählen nur wenig mit
HOUR_FLOOR = 0.4            # auch Pausen zu ganz anderer Uhrzeit zählen ein wenig
MEDIAN_SHARE = 0.75         # Anteil des gewichteten Medians am Ergebnis (Rest: Mittelwert)
MEDIAN_MIN_N = 1.5          # so viel Gewicht an Beispielen braucht der Median mindestens
TAG_OTHER = 0.08            # Pausen mit anderem Auslöser ("auf Video" vs. Zeit-Meldung) zählen kaum mit
UNSET = object()


DAYTYPE_OTHER = 0.35        # Pausen vom anderen Tagestyp (Wochenende ↔ Werktag) zählen weniger
SAVE_OTHER = 0.1            # Pausen mit anderem Stromsparmodus zählen kaum mit
SAVE_PRIOR = 0.6            # so viel verbraucht der Stromsparmodus im Vergleich, bis eigene Daten da sind
DEFAULT_PARAMS = {"hour_kernel": HOUR_KERNEL_H, "hour_floor": HOUR_FLOOR, "prev_rate_bw": PREV_RATE_BW,
                  "prev_gap_bw": PREV_GAP_BW, "no_prev": NO_PREV_WEIGHT, "median_share": MEDIAN_SHARE,
                  "daytype_other": DAYTYPE_OTHER}


def silence_rate(silence: Dict[str, Any], age_h: float, start_hour: Optional[float] = None,
                 prev: Optional[Tuple[float, float]] = None, tag: Any = UNSET,
                 max_drop: Optional[float] = None, weekend: Optional[bool] = None,
                 saving: bool = False, exclude: Optional[int] = None, params: Optional[Dict[str, float]] = None) -> float:
    """Typisches Tempo (%/Std) in einer Meldepause, die schon `age_h` Std dauert.

    Gewichtet werden frühere Pausen, die der jetzigen ähneln:
      • ähnliche Tageszeit (eine stille Nacht ist etwas anderes als ein stiller Nachmittag),
      • gleicher Tagestyp (ein Samstag läuft anders als ein Dienstag),
      • ähnliche Vorgeschichte (`prev` = Tempo und Länge der Pause direkt davor): Kam die letzte Meldung
        nach langer Ruhe, wurde das Gerät meist gerade in die Hand genommen; kam sie nach hohem
        Verbrauch, wird es meist gerade weggelegt.
      • gleicher Auslöser (`tag`): Nach "auf Video" läuft eine stromhungrige App, nach "zu Video" ist Ruhe.
      • gleicher Stromsparmodus (`saving`).
      • `max_drop`: Mehr kann der Akku nicht verloren haben, sonst hätte sich eine Schwellen-Automation
        gemeldet – frühere Verläufe mit größerem Verlust passen nicht zur jetzigen Lage und zählen nicht.
    Die Gewichte (`params`) stimmt der Pi jede Nacht an den eigenen Daten des Geräts ab (battery_tune.py).
    Dünne Daten werden zum allgemeinen Wert gezogen."""
    P = params or silence.get("params") or DEFAULT_PARAMS
    base = _silence_rate_plain(silence, age_h)
    use_tag = tag is not UNSET and silence.get("tagged")
    spans = silence.get("spans")
    if not spans or (start_hour is None and prev is None and not use_tag and max_drop is None
                     and weekend is None and not saving):
        return base * (SAVE_PRIOR if saving else 1.0)
    if max_drop is not None:
        base = min(base, max_drop / age_h)
    q_after = prev == AFTER_CHARGE
    q_rate = math.log1p(prev[0]) if prev and not q_after else None
    q_gap = math.log(max(prev[1], 0.05)) if prev and not q_after else None
    kern, floor, rbw, gbw = P["hour_kernel"], P["hour_floor"], P["prev_rate_bw"], P["prev_gap_bw"]
    no_prev, share, other_day = P["no_prev"], P["median_share"], P["daytype_other"]
    wsum = acc = save_w = 0.0
    items: List[Tuple[float, float]] = []
    for idx, sp in enumerate(spans):
        if idx == exclude:
            continue
        hour, w, p_rate, p_gap, p_tag, knots = sp[:6]
        s_weekend, s_saving = (sp[6], sp[7]) if len(sp) > 7 else (None, False)
        if knots[-1][0] < age_h:
            continue
        drop = _drop_at(knots, age_h)
        if max_drop is not None and drop > max_drop + 0.25:
            continue
        rate = drop / age_h
        k = 1.0 if not use_tag or p_tag == tag else TAG_OTHER
        if s_saving != saving:
            k *= SAVE_OTHER
        if weekend is not None and s_weekend is not None and s_weekend != weekend:
            k *= other_day
        if start_hour is not None:
            diff = abs(hour - start_hour) % 24
            diff = min(diff, 24 - diff)
            k *= floor + (1 - floor) * max(0.0, 1 - diff / kern)
        if prev is not None:
            s_after = p_rate is not None and p_rate < 0
            if q_after or s_after:
                k *= 1.0 if q_after and s_after else no_prev   # nach dem Abstecken nur mit seinesgleichen
            elif p_rate is None:
                k *= no_prev
            else:
                k *= math.exp(-0.5 * ((math.log1p(p_rate) - q_rate) / rbw) ** 2
                              - 0.5 * ((math.log(max(p_gap, 0.05)) - q_gap) / gbw) ** 2)
        if s_saving and saving:
            save_w += w
        wsum += k * w
        acc += k * w * rate
        if share:
            items.append((rate, k * w))
    prior = base * (SAVE_PRIOR if saving else 1.0)
    mean = (acc + prior * HOUR_PRIOR_H) / (wsum + HOUR_PRIOR_H)
    if not share or wsum < MEDIAN_MIN_N:
        result = mean
    else:
        items.sort()
        half, run, median = wsum / 2, 0.0, items[-1][0]
        for rate, weight in items:
            run += weight
            if run >= half:
                median = rate
                break
        result = share * median + (1 - share) * mean
    if saving and save_w < 2:
        # Kaum eigene Erfahrung mit dem Stromsparmodus: die gewohnte Rechnung (ohne Sparen) ist zu hoch,
        # daher mit der Erfahrung "Sparen braucht etwa 60 %" abschwächen – je mehr eigene Daten, desto weniger.
        result *= SAVE_PRIOR + (1 - SAVE_PRIOR) * save_w / 2
    return result


def _silence_rate_plain(silence: Dict[str, Any], age_h: float) -> float:
    ages, rates = silence["ages"], silence["rates"]
    if age_h <= ages[0]:
        return rates[0]
    for (a1, r1), (a2, r2) in zip(zip(ages, rates), zip(ages[1:], rates[1:])):
        if age_h <= a2:
            return r1 + (r2 - r1) * (age_h - a1) / (a2 - a1)
    return rates[-1]


def _silence_drop(silence: Dict[str, Any], age_h: float, start_ts: Optional[float] = None,
                  prev: Optional[Tuple[float, float]] = None, tag: Any = UNSET,
                  max_drop: Optional[float] = None, saving: bool = False) -> float:
    """Erwarteter Verlust (%) nach `age_h` Std ohne Meldung (seit der Meldung um `start_ts`)."""
    hour = weekend = None
    if start_ts is not None:
        moment = datetime.fromtimestamp(start_ts)
        hour = moment.hour + moment.minute / 60
        weekend = moment.weekday() >= 5
    return silence_rate(silence, age_h, hour, prev, tag, max_drop, weekend, saving) * age_h


# ---------- Nutzungs-Signal (Internet-Anfragen über den Werbeblocker) ----------

ACT_MIN_COVER = 0.8         # so viel des Zeitraums muss gemessen sein
ACT_MIN_PAIRS = 10


def _active_scale(slots: Dict[int, int]) -> Tuple[float, float]:
    """Ab wann gilt ein 10-Minuten-Fenster als "in Benutzung"? (Hintergrund-Rauschen vs. echte Nutzung)"""
    vals = sorted(slots.values())
    base = vals[len(vals) // 2] if vals else 0
    lo = max(4.0, base * 2.5)
    busy = [v for v in vals if v > lo]
    hi = busy[int(len(busy) * 0.6)] if len(busy) >= 5 else lo * 4
    return lo, max(hi, lo + 4)


def _active_hours(slots: Dict[int, int], start: float, end: float, scale: Tuple[float, float]) -> Tuple[float, float]:
    """(aktive Stunden, Abdeckung) im Zeitraum: jedes Fenster zählt anteilig, je nachdem wie viel los war."""
    from services import activity
    lo, hi = scale
    act = covered = 0.0
    s = int(start // activity.SLOT * activity.SLOT)
    while s < end:
        part = (min(end, s + activity.SLOT) - max(start, s)) / activity.SLOT
        if s in slots:
            act += part * min(1.0, max(0.0, (slots[s] - lo) / (hi - lo)))
            covered += part
        s += activity.SLOT
    total = (end - start) / activity.SLOT
    return act * activity.SLOT / 3600, (covered / total if total else 0.0)


def _fit2(rows: List[tuple]) -> Tuple[float, float]:
    """y ≈ a·x1 + c·x2 (gewichtet, beide ≥ 0)."""
    s11 = sum(w * x1 * x1 for x1, x2, y, w in rows); s22 = sum(w * x2 * x2 for x1, x2, y, w in rows)
    s12 = sum(w * x1 * x2 for x1, x2, y, w in rows)
    b1 = sum(w * x1 * y for x1, x2, y, w in rows); b2 = sum(w * x2 * y for x1, x2, y, w in rows)
    det = s11 * s22 - s12 * s12
    a = (b1 * s22 - b2 * s12) / det if det > 1e-9 else 0.0
    c = (s11 * b2 - s12 * b1) / det if det > 1e-9 else 0.0
    if c < 0:
        a, c = (b1 / s11 if s11 else 0.0), 0.0
    if a < 0:
        a, c = 0.0, (b2 / s22 if s22 else 0.0)
    return a, c


def _activity_model(device: str, points: List[Point], now: float, silence: Optional[Dict[str, Any]],
                    tags: Dict[float, str]) -> Optional[Dict[str, Any]]:
    """Verbrauch aus der gemessenen Nutzung – gelernt aus den eigenen Meldungen, in zwei Varianten:
      "anfragen":  Grundverbrauch × Stunden + Verbrauch je 100 Internet-Anfragen
      "aktiv":     Grundverbrauch × Stunden + Verbrauch je Stunde, in der das Gerät aktiv war
    Danach der Selbsttest auf den letzten zwei Wochen: Welche Variante – und wie gut im Vergleich zum
    Pausen-Modell – hätte die vergangenen Meldepausen getroffen? Danach richten sich Wahl und Gewicht."""
    from services import activity
    slots = dict(activity.series(device, now - 31 * 86400, now))
    if len(slots) < 36:
        return None
    scale = _active_scale(slots)
    rows = []
    saving = saving_states(points, tags)
    for i, ((t1, p1, c1), (t2, p2, c2)) in enumerate(zip(points, points[1:])):
        dt_h = (t2 - t1) / 3600
        if c1 == 1 or c2 == 1 or not (1 / 6 <= dt_h <= SILENCE_MAX_GAP_H) or saving.get(t1):
            continue
        y = _exact(p1, tags.get(t1)) - _exact(p2, tags.get(t2))
        if y < -0.6:
            continue                                  # gestiegen → geladen, gehört nicht hierher
        win = activity.window(device, t1, t2, slots)
        if not win or win[1] < ACT_MIN_COVER:
            continue
        q = win[0] / win[1] / 100                     # Anfragen (in Hundert), Lücken hochgerechnet
        ah, cov = _active_hours(slots, t1, t2, scale)
        w = 0.5 ** ((now - t2) / 86400 / HALF_LIFE_DAYS)
        rows.append((dt_h, q, ah / max(cov, 0.01), max(0.0, y), w, t1, i))
    if len(rows) < ACT_MIN_PAIRS:
        return None
    fits = {"anfragen": _fit2([(h, q, y, w) for h, q, ah, y, w, *_ in rows]),
            "aktiv": _fit2([(h, ah, y, w) for h, q, ah, y, w, *_ in rows])}
    errs = {k: 0.0 for k in fits}
    err_sil = n = 0.0
    for h, q, ah, y, w, t1, i in rows:
        if now - t1 > 14 * 86400:
            continue
        errs["anfragen"] += abs(fits["anfragen"][0] * h + fits["anfragen"][1] * q - y)
        errs["aktiv"] += abs(fits["aktiv"][0] * h + fits["aktiv"][1] * ah - y)
        if silence:
            prev = last_pause(points[max(0, i - 1):i + 1], t1)
            err_sil += abs(_silence_drop(silence, h, t1, prev) - y)
        n += 1
    if n < 5:
        return None
    kind = min(errs, key=errs.get)
    err_act, err_sil = errs[kind] / n, (err_sil / n if silence else None)
    weight = 1.0 if err_sil is None else max(0.0, min(1.0, err_sil ** 2 / (err_act ** 2 + err_sil ** 2) * 1.6 - 0.3))
    a, c = fits[kind]
    return {"kind": kind, "idle": round(a, 3), "per100": round(c, 3) if kind == "anfragen" else None,
            "per_active_h": round(c, 3) if kind == "aktiv" else None, "scale": scale,
            "pairs": len(rows), "err": round(err_act, 2),
            "err_silence": round(err_sil, 2) if err_sil is not None else None, "weight": round(weight, 2)}


def activity_drop(device: str, am: Dict[str, Any], start: float, end: float) -> Optional[Tuple[float, float]]:
    """(erwarteter Verlust, gemessene Nutzung) zwischen start und end nach dem gelernten Nutzungs-Modell."""
    from services import activity
    slots = dict(activity.series(device, start - activity.SLOT, end))
    hours = (end - start) / 3600
    if am["kind"] == "aktiv":
        ah, cov = _active_hours(slots, start, end, tuple(am["scale"]))
        if cov < 0.6:
            return None
        ah /= cov
        return am["idle"] * hours + am["per_active_h"] * ah, ah
    win = activity.window(device, start, end, slots)
    if not win or win[1] < 0.6:
        return None
    q = win[0] / win[1]
    return am["idle"] * hours + am["per100"] * q / 100, q


def _analyse(device: str) -> Dict[str, Any]:
    points = _points(device, 30 * 24)
    now = datetime.now(timezone.utc).timestamp()
    week = 7 * 86400

    def rate(start: float, end: float) -> Optional[float]:
        u = _usage(points, start, end)
        return round(u["used"] / u["hours"], 1) if u["hours"] >= 3 else None

    this_week = rate(now - week, now)
    last_week = rate(now - 2 * week, now - week)
    month = rate(now - 30 * 86400, now)
    total = _usage(points, now - 30 * 86400, now)

    trend = None
    if this_week and last_week:
        trend = round((this_week - last_week) / last_week * 100)
    reference = this_week or month
    weighted, hourly = _hourly_profile(points, now)
    full_band = [(p1, p2, (t2 - t1) / 3600) for (t1, p1, c1), (t2, p2, c2) in zip(points, points[1:])
                 if p1 >= 95 and p2 > p1 and 0 < t2 - t1 <= PAIR_MAX_GAP_H * 3600]
    top_h = sum(b[2] for b in full_band)
    fast = round(total["fast_pct"] / total["fast_h"], 1) if total["fast_h"] >= 0.3 else None
    slow = round(total["slow_pct"] / total["slow_h"], 1) if total["slow_h"] >= 0.3 else None
    result = {
        "device": device,
        "rate_week": this_week,
        "rate_last_week": last_week,
        "rate_month": month,
        "trend_percent": trend,
        "range_hours": round(100 / reference) if reference else None,
        "cycles_month": round(total["charged"] / 100, 1),
        "charge_fast": fast,          # %/Std unter 80 %
        "charge_slow": slow,          # %/Std ab 80 %
        "charge_top": round(sum(b[1] - b[0] for b in full_band) / top_h, 1) if top_h >= 0.3 else None,  # ab 95 %
        "rate_weighted": weighted,    # Verbrauch, jüngere Tage stärker gewichtet
        "hourly": hourly,             # Verbrauch je Tagesstunde (0–23 Uhr)
        # Verbrauch in Meldepausen (Benutzung vs. Herumliegen), mit den Auslösern der Meldungen
        "silence": _silence_profile(points, now, _tags(device, 30 * 24)),
        "thresholds": _thresholds(device),      # Schwellen-Automationen dieses Geräts
        "charge_model": charging_model.learn(points, now),   # Ladekurve, Netzteile, Halt bei 80 %, Ladegrenze
    }
    out = result
    out["activity"] = _activity_model(device, points, now, out["silence"], _tags(device, 30 * 24))
    return out


def _all_health() -> List[Dict[str, Any]]:
    since = datetime.now(timezone.utc).timestamp() - 30 * 86400
    with get_db() as conn:
        devices = [r["device"] for r in conn.execute(
            "SELECT DISTINCT device FROM device_status WHERE ts >= ? ORDER BY device COLLATE NOCASE", (since,)
        ).fetchall()]
    return [_analyse(d) for d in devices]


_health_cache = TTLCache(10 * 60, _all_health, "Akku-Gesundheit")


def health() -> List[Dict[str, Any]]:
    return _health_cache.get() or []


def forget() -> None:
    """Gemerkte Auswertungen verwerfen – z. B. wenn Meldungen einem anderen Gerät zugeordnet wurden."""
    _health_cache.clear()
    _slot_cache.clear()


def profile(device: str) -> Dict[str, Any]:
    return next((h for h in health() if h["device"] == device), {})


# ---------- Prognose aus den letzten Messungen ----------

def forecast(device: str) -> Optional[Dict[str, Any]]:
    """Richtung und Tempo aus den Meldungen der letzten 3 Stunden (oder None)."""
    points = _points(device, FORECAST_WINDOW_H)
    now = datetime.now(timezone.utc).timestamp()
    if not points or now - points[-1][0] > FORECAST_MAX_AGE_H * 3600:
        return None
    current = points[-1][1]

    # Nur der letzte zusammenhängende Abschnitt mit gleicher Richtung (Laden ODER Entladen).
    run = [points[-1]]
    direction = 0
    for prev in reversed(points[:-1]):
        delta = run[0][1] - prev[1]
        sign = (delta > 0) - (delta < 0)
        if sign and direction and sign != direction:
            break
        direction = direction or sign
        run.insert(0, prev)

    if current >= 100 and direction >= 0:
        return {"state": "full", "rate": 0.0}
    if len(run) < 3 or run[-1][0] - run[0][0] < 15 * 60:
        return None
    rate = _slope(run)
    if abs(rate) < MIN_RATE:
        return {"state": "stable", "rate": rate}
    return {"state": "charging" if rate > 0 else "discharging", "rate": round(rate, 1)}


TOP_FROM = 95               # die letzten Prozent lädt ein Akku noch einmal langsamer


def _charge_bands(fast: float, slow: float, top: Optional[float]) -> List[Tuple[float, float, float]]:
    """(von %, bis %, Tempo %/Std) – schnell bis 80 %, langsam bis 95 %, ganz langsam bis 100 %."""
    return [(0, SLOW_FROM, fast), (SLOW_FROM, TOP_FROM, slow), (TOP_FROM, 100, top or slow * 0.6)]


def _charge_hours(start: float, end: float, fast: float, slow: float, top: Optional[float] = None) -> float:
    """Ladezeit von start % bis end %."""
    hours = 0.0
    for lo, hi, rate in _charge_bands(fast, slow, top):
        a, b = max(start, lo), min(end, hi)
        if b > a:
            hours += (b - a) / rate
    return hours


def _charge_gain(start: float, hours: float, fast: float, slow: float, top: Optional[float] = None) -> float:
    """Wie weit lädt der Akku in `hours` Stunden?"""
    level = start
    for lo, hi, rate in _charge_bands(fast, slow, top):
        if level >= hi:
            continue
        need = (hi - level) / rate
        if hours <= need:
            return min(100.0, level + hours * rate)
        hours -= need
        level = hi
    return 100.0


# ---------- Entladen nach Tagesprofil ----------

STEP_S = 600   # Rechenschritt 10 Minuten


def _drain_rate(hourly: Optional[List[float]], flat: float, t: float) -> float:
    return hourly[datetime.fromtimestamp(t).hour] if hourly else flat


def _boost_at(boost: float, dt_h: float) -> float:
    """Gemessenes Tempo (letzte Stunden) wirkt anfangs voll und klingt in 3 Std auf das Profil ab."""
    return 1 + (boost - 1) * max(0.0, 1 - dt_h / 3)


def _drop(hourly, flat: float, start: float, hours: float, factor: float = 1.0, boost: float = 1.0) -> float:
    """Wie viele Prozent gehen zwischen start (Unix-Zeit) und start + hours verloren?"""
    lost, t, end = 0.0, start, start + hours * 3600
    while t < end:
        dt = min(STEP_S, end - t)
        lost += _drain_rate(hourly, flat, t) * factor * _boost_at(boost, (t - start) / 3600) * dt / 3600
        t += dt
    return lost


def _hours_until_empty(level: float, hourly, flat: float, start: float, factor: float, boost: float,
                       boost_start: float, limit_h: float = 96) -> Optional[float]:
    if level <= 0:
        return 0.0                       # schon leer – nicht "hält noch über 3 Tage" melden
    t = start
    while level > 0 and t - start < limit_h * 3600:
        lost = _drain_rate(hourly, flat, t) * factor * _boost_at(boost, (t - boost_start) / 3600) * STEP_S / 3600
        if lost >= level:
            return (t - start) / 3600 + level / lost * STEP_S / 3600
        level -= lost
        t += STEP_S
    return None


# ---------- Alles zusammen: Zustand eines Geräts ----------

def _probe_factor(device: str) -> float:
    """Korrektur aus den Schätzproben – je Tagesabschnitt gelernt (services/battery_probe.py)."""
    try:
        from services import battery_probe
        return battery_probe.factor(device, datetime.now().hour)
    except Exception:
        return 1.0


def _last_pair_rate(device: str, ts: float) -> Optional[float]:
    """Tempo (%/Std, negativ = Verbrauch) zwischen den beiden letzten Meldungen, wenn sie nah beieinander liegen."""
    points = [p for p in _points(device, 3) if p[0] <= ts + 1]
    if len(points) < 2:
        return None
    (t1, p1, c1), (t2, p2, c2) = points[-2], points[-1]
    if c1 == 1 or c2 == 1 or not (5 * 60 <= t2 - t1 <= 3600):
        return None
    return (p2 - p1) / ((t2 - t1) / 3600)


def live(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Zustand für Dashboard und Siri: geschätzter Stand jetzt, lädt?, Prognose als Text.

    entry: neueste Meldung (device, battery, ts, charging) – wie latest_per_device() sie liefert.
    """
    device = entry["device"]
    reported = battery_percent(entry["battery"])
    now = datetime.now(timezone.utc).timestamp()
    ts = entry.get("ts")
    if ts is None:
        try:
            ts = datetime.fromisoformat(entry["timestamp"]).timestamp()
        except (KeyError, ValueError):
            ts = now
    age_h = max(0.0, (now - ts) / 3600)
    result: Dict[str, Any] = {"reported": reported, "now": reported, "estimated": False, "charging": None,
                              "state": None, "text": None, "eta_hours": None, "source": None, "age_hours": age_h,
                              "rate": None, "base_rate": None, "factor": 1.0, "activity": None,
                              "idle_rate": None, "busy_rate": None, "idle_hours": None}
    if reported is None:
        return result

    prof = profile(device)
    fc = forecast(device)
    flat = prof.get("rate_weighted") or prof.get("rate_week") or prof.get("rate_month")
    hourly = prof.get("hourly")
    fast = prof.get("charge_fast") or prof.get("charge_slow")
    slow = prof.get("charge_slow") or (fast / 2.5 if fast else None)
    top = prof.get("charge_top")

    # Lädt das Gerät? Gemeldet schlägt geraten.
    flag = entry.get("charging")
    if flag is not None:
        charging = bool(flag)
    elif fc and fc["state"] in ("charging", "full"):
        charging = True
    elif fc and fc["state"] == "discharging":
        charging = False
    else:
        charging = None
    result["charging"] = charging

    # Tempo: gemessen (letzte 3 Std) verfeinert das Gelernte (30 Tage, nach Tageszeit)
    measured = fc["rate"] if fc and fc["state"] in ("charging", "discharging") else None
    factor, boost = 1.0, 1.0
    if charging:
        if measured and measured > 0:
            if reported < SLOW_FROM:
                fast = measured
                slow = slow or measured / 2.5
            else:
                slow = measured
                fast = fast or measured * 2.5
            result["source"] = "messung"
        elif fast:
            result["source"] = "durchschnitt"
    elif flat:
        factor = _probe_factor(device)       # gelernt aus den Schätzproben (services/battery_probe.py)
        result["factor"] = factor
        result["source"] = "durchschnitt"
        if measured and measured < 0:
            # Verhältnis "gerade gemessen" zu "laut Profil um diese Zeit" – wirkt in den nächsten Stunden nach
            expected = _drop(hourly, flat, ts - 2 * 3600, 2) / 2 or flat
            boost = max(0.3, min(3.0, -measured / expected))
            factor = 1.0                     # die Messung enthält die Korrektur schon
            result["source"] = "messung"
    elif measured and measured < 0:
        flat = -measured
        result["source"] = "messung"
    cm = prof.get("charge_model")
    chg = None
    if charging and cm:
        # Eigenes Lademodell (getrennt vom Verbrauch): Kurve, Netzteil, Halt bei 80 %, Ladegrenze
        chg = charging_model.estimate(cm, _points(device, charging_model.SESSION_MAX_H + age_h + 1), reported, ts, now)
        result["rate"] = chg["rate"]
        chg["accuracy"] = cm.get("accuracy")
        result["charge"] = chg
        result["source"] = "lademodell"
    elif charging and fast and slow:
        result["rate"] = fast if reported < SLOW_FROM else slow if reported < TOP_FROM else (top or slow * 0.6)
    elif charging is not True and flat:
        base_now = _drain_rate(hourly, flat, now)
        result["rate"] = -round(base_now * factor * _boost_at(boost, age_h), 1)
        result["base_rate"] = -round(base_now, 2)
    result["hourly"] = hourly

    # Stand jetzt schätzen, wenn die Meldung schon etwas älter ist
    level = float(reported)
    if ESTIMATE_FROM_H <= age_h <= ESTIMATE_MAX_H:
        if chg:
            level = chg["level"]
        elif charging and fast and slow:
            level = _charge_gain(reported, age_h, fast, slow, top)
        elif charging is not True and flat:
            silence = prof.get("silence")
            look = max(SILENCE_MAX_GAP_H, 26) + age_h + 1
            saving_now = saving_states(_points(device, look), _tags(device, look)).get(ts, False)
            result["saving"] = saving_now
            if silence:
                # Gelernt aus früheren Meldepausen: liegt das Gerät gerade nur herum, verliert es kaum etwas
                recent = _points(device, SILENCE_MAX_GAP_H + age_h + 1)
                state_now = contexts(recent, _tags(device, SILENCE_MAX_GAP_H + age_h + 1)).get(ts) \
                    if silence.get("tagged") else None
                if state_now and state_now != CLOSE_PREFIX:
                    result["app"] = state_now.split(" ", 1)[-1]          # diese App läuft (vermutlich) noch
                # Schwellen-Automationen: unter die nächste Schwelle kann der Akku nicht gefallen sein
                exact = _exact(reported, clean_tag(entry.get("tag")))
                floor = max((t for t in prof.get("thresholds") or [] if t <= reported), default=None)
                room = exact - (floor - 0.5) if floor is not None else None
                base_drop = _silence_drop(silence, age_h, ts, last_pause(recent, ts), state_now, room, saving_now)
                result["model"] = "pausen"
                factor = _probe_factor(device)       # Korrektur aus Schätzproben gilt auch hier
                result["factor"], result["source"] = factor, "durchschnitt"
            else:
                base_drop = _drop(hourly, flat, ts, age_h) * (SAVE_PRIOR if saving_now else 1.0)
                result["model"] = "tageszeit"
            # für das Lernen aus Schätzproben: Ø-Tempo des Modells über genau diese Zeitspanne
            result["base_rate"] = -round(base_drop / age_h, 2)
            # Die Pausen-Statistik enthält schon, dass Geräte nach einer Benutzung meist weggelegt werden –
            # das zuletzt gemessene (hohe) Tempo einfach weiterzurechnen, schätzt dann viel zu tief.
            used = base_drop * factor if silence else _drop(hourly, flat, ts, age_h, factor, boost)
            # Gemessene Nutzung seit der Meldung (Internet-Anfragen über den Werbeblocker) – wenn der Selbsttest
            # zeigt, dass sie für dieses Gerät besser trifft, bekommt sie entsprechend Gewicht.
            am = prof.get("activity")
            if am and am["weight"] > 0 and not saving_now:
                got = activity_drop(device, am, ts, now)
                if got:
                    act_drop, measured_use = got
                    used = am["weight"] * act_drop + (1 - am["weight"]) * used
                    result["usage"] = {"kind": am["kind"], "value": round(measured_use, 2)}
                    if am["weight"] >= 0.5:
                        result["model"] = "nutzung"
            level = max(0.0, _exact(reported, clean_tag(entry.get("tag"))) - used)
            # Schwellen-Automationen: Wäre der Akku unter die nächste Schwelle gefallen, hätte sich das Gerät
            # gemeldet. Keine Meldung → der Stand liegt noch darüber (das begrenzt den Fehler hart).
            floor = max((t for t in prof.get("thresholds") or [] if t <= reported), default=None)
            if floor is not None:
                result["floor"] = floor
                level = max(level, floor - 0.49)
        if round(level) != reported:
            result["now"] = int(round(level))
            result["estimated"] = True
    elif age_h > ESTIMATE_MAX_H:
        result["state"] = "old"
        result["text"] = _tr("letzte Meldung über einen Tag alt")
        return result

    # Benutzt oder liegt herum? (für Anzeige und Szenarien)
    silence = prof.get("silence") or {}
    idle_rate, busy_rate = silence.get("idle"), silence.get("busy")
    # Nur wenn sich Benutzung und Herumliegen klar unterscheiden lassen (sonst wäre "liegt" geraten)
    if charging is not True and idle_rate and busy_rate:
        result["idle_rate"] = idle_rate
        result["busy_rate"] = busy_rate
        split = (idle_rate * busy_rate) ** 0.5
        recent = measured if measured and measured < 0 else _last_pair_rate(device, ts)
        if age_h >= 1 and silence_rate(silence, age_h) <= max(split * 0.6, idle_rate * 1.8):
            result["activity"] = "ruhend"          # schon länger still – liegt (im Test zu 100 % richtig)
        elif age_h < 1 and recent is not None and -recent >= split:
            # Bis zur letzten Meldung viel verbraucht → wurde eben benutzt. Ob es JETZT noch benutzt wird,
            # lässt sich nicht sagen (oft kommt die Meldung genau beim Weglegen) – daher bewusst "eben".
            result["activity"] = "eben"
        # Wie lange hält der Akku, wenn das Gerät nur herumliegt?
        result["idle_hours"] = round(level / max(0.05, idle_rate * factor), 1) if level > 0 else 0.0
    # Erwarteter Stand in 6 Std bei gewohnter Nutzung (für Tests und Anzeige)
    if charging is not True and flat:
        result["future6"] = round(max(0.0, level - _drop(hourly, flat, now, 6, factor, boost if not prof.get("silence") else 1.0)), 1)
    # Wie kam die letzte Meldung zustande? Eine Antwort von Dir heißt: Du hattest das Gerät eben in der Hand.
    # Eine Zeit-Meldung (alle 2 Std) sagt darüber nichts – sie kommt auch, wenn es nur herumliegt.
    kind = report_kind(device, ts, entry.get("tag"))
    result["report_kind"] = kind
    result["report_label"] = _tr(KIND_LABELS[kind]) if kind in KIND_LABELS else None
    if kind in ("antwort", "hand") and age_h < 0.5 and charging is not True:
        result["activity"] = "hand"
    now_level = result["now"]
    if chg and chg.get("cap") and now_level >= chg["cap"] - 0.5:
        result.update(state="full", text=_tr("Ladegrenze {v0} % erreicht", v0=chg['cap']))
    elif charging and now_level >= 100:
        result.update(state="full", text=_tr("voll geladen"))
    elif chg:
        eta = chg["eta"]
        if chg["holding"]:
            text = _tr("hält {v0} % (Optimiertes Laden) bis ≈ {v1}", v0=round(now_level), v1=charging_model.clock(chg['release']))
            if eta is not None:
                text += _tr(" · voll {v0}", v0=_clock(eta))
        elif eta is None:
            text = _tr("lädt sehr langsam")
        elif chg.get("cap"):
            text = _tr("lädt · {v0} % {v1}", v0=chg['cap'], v1=_clock(eta))
        else:
            text = _tr("lädt · voll {v0}", v0=_clock(eta))
            if chg.get("eta80") is not None and chg["eta80"] >= 0.25:
                text += f" (80 % {_clock(chg['eta80'])})"
        result.update(state="charging", eta_hours=round(eta, 2) if eta is not None else None, text=text)
    elif charging:
        if fast and slow:
            eta = _charge_hours(level, 100, fast, slow, top)
            result.update(state="charging", eta_hours=round(eta, 1),
                          text=_tr("lädt · voll {v0}", v0=_clock(eta)) if eta <= 24 else _tr("lädt sehr langsam"))
        else:
            result.update(state="charging", text="lädt")
    elif charging is not True and flat and flat >= MIN_RATE:
        eta = _hours_until_empty(level, hourly, flat, now, factor, boost, ts)
        if level <= 0.5:
            text = _tr("vermutlich leer")
        elif eta is None or eta > 72:
            text = _tr("hält noch über 3 Tage")
            eta = eta or 96.0
        elif eta > 24:
            text = _tr("hält noch ≈ {v0}", v0=_duration_text(eta))
        else:
            text = f"leer {_clock(eta)}"
        result.update(state="discharging", eta_hours=round(eta, 1), text=text)
    elif fc and fc["state"] == "stable":
        result.update(state="stable", text="stabil")

    return result


def level_after(device: str, level: float, start_ts: float, hours: float) -> Optional[float]:
    """Vorausschau: Stand nach `hours` Std ab jetzt bei gewohnter Nutzung (Tagesprofil, Korrektur aus Schätzproben)."""
    prof = profile(device)
    flat = prof.get("rate_weighted") or prof.get("rate_week") or prof.get("rate_month")
    if not flat:
        return None
    return max(0.0, level - _drop(prof.get("hourly"), flat, start_ts, hours, _probe_factor(device)))


def health_text_line(h: Dict[str, Any]) -> str:
    if not h["rate_week"] and not h["rate_month"]:
        return _tr("{v0}: noch zu wenig Daten", v0=geraete.name(h['device']))
    rate = h["rate_week"] or h["rate_month"]
    line = f"{geraete.name(h['device'])}: Ø {num(rate)}" + _tr(" %/Std")
    if h["range_hours"]:
        line += _tr(", eine Ladung reicht ≈ {v0}", v0=_duration_text(h['range_hours']).replace('Tagen', 'Tage'))
    if h["trend_percent"] is not None and abs(h["trend_percent"]) >= 10:
        line += _tr(" ({v0}{v1} % ggü. Vorwoche)", v0='+' if h['trend_percent'] > 0 else '', v1=h['trend_percent'])
    sil = h.get("silence") or {}
    if sil.get("idle") and sil.get("busy"):
        line += _tr(", herumliegend {v0} %/Std, in Benutzung {v1} %/Std", v0=num(sil['idle']), v1=num(sil['busy']))
    if h.get("charge_fast"):
        to80 = (SLOW_FROM - 20) / h["charge_fast"]
        line += _tr(", lädt 20→80 % in ≈ {v0}", v0=_duration_text(to80))
    return line


# ---------- Wochenauswertung (für den Wochenrückblick) ----------

def week_analysis(device: str, start: float, end: float, threshold: int) -> Dict[str, Any]:
    """Ausführliche Auswertung eines Geräts zwischen start und end (Unix-Zeit)."""
    points = [p for p in _points(device, 30 * 24) if start - 3600 <= p[0] <= end]
    inside = [p for p in points if p[0] >= start]
    result: Dict[str, Any] = {"device": device, "reports": len(inside)}
    if len(inside) < 2:
        return result
    u = _usage(points, start, end)
    result["used"] = round(u["used"])
    result["drain"] = round(u["used"] / u["hours"], 1) if u["hours"] >= 2 else None
    result["charged"] = round(u["charged"])

    # Ladevorgänge: zusammenhängendes Steigen (oder gemeldetes Laden) um mindestens 5 %
    sessions, cur = [], None
    for (t1, p1, c1), (t2, p2, c2) in zip(points, points[1:]):
        rising = (p2 > p1 or (c2 == 1 and p2 >= p1)) and t2 - t1 <= PAIR_MAX_GAP_H * 3600
        if rising:
            if cur is None:
                cur = {"start": t1, "from": p1}
            cur.update(end=t2, to=p2)
        elif cur is not None:
            sessions.append(cur)
            cur = None
    if cur is not None:
        sessions.append(cur)
    sessions = [s for s in sessions if s["to"] - s["from"] >= 5 and s["end"] >= start]
    result["sessions"] = len(sessions)
    result["overnight"] = sum(1 for s in sessions if datetime.fromtimestamp(s["start"]).hour >= 21
                              or datetime.fromtimestamp(s["end"]).hour < 7)
    if sessions:
        result["avg_session"] = round(sum(s["to"] - s["from"] for s in sessions) / len(sessions))

    # Stunden bei 100 % am Kabel (belastet den Akku auf Dauer)
    full_h = 0.0
    for (t1, p1, c1), (t2, p2, c2) in zip(inside, inside[1:]):
        if p1 >= 100 and p2 >= 100 and c2 != 0 and t2 - t1 <= PAIR_MAX_GAP_H * 3600:
            full_h += (t2 - t1) / 3600
    result["full_hours"] = round(full_h)

    # Tiefster Stand und wie oft unter die Warnschwelle
    low = min(inside, key=lambda p: p[1])
    result["lowest"] = low[1]
    result["lowest_at"] = datetime.fromtimestamp(low[0])
    below, under = 0, False
    for p in inside:
        if p[1] <= threshold and not under:
            below += 1
        under = p[1] <= threshold
    result["below"] = below

    # Verbrauchsstärkster Tag
    per_day: Dict[str, float] = {}
    for (t1, p1, c1), (t2, p2, c2) in zip(inside, inside[1:]):
        dt_h = (t2 - t1) / 3600
        if p2 < p1 and c1 != 1 and 0 < dt_h <= PAIR_MAX_GAP_H and (p1 - p2) / dt_h <= MAX_DRAIN_RATE:
            day = datetime.fromtimestamp(t2).date().isoformat()
            per_day[day] = per_day.get(day, 0) + p1 - p2
    if per_day:
        top = max(per_day.items(), key=lambda x: x[1])
        result["top_day"] = (top[0], round(top[1]))
    return result
