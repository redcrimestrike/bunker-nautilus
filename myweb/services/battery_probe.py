"""Akkustandschätzung: Schätzproben zu festen Uhrzeiten – damit die Schätzung mit der Zeit genauer wird.

Ablauf pro Gerät (im Dashboard einschaltbar, mit eigenen Uhrzeiten):
  1. Zur Uhrzeit hält Bunker Nautilus seine Schätzung fest ("iPhone jetzt ≈ 62 %").
  2. Push: „Gerät iPhone um 14:00 mit Kurzbefehl „Nautilus Akku“ Akkustand senden.“
     Antippen öffnet den Kurzbefehl direkt.
  3. Kommt die Meldung (innerhalb von 90 Minuten), wird Schätzung ↔ Wirklichkeit verglichen.
  4. Aus den Abweichungen lernt der Pi einen Korrekturfaktor für den Verbrauch des Geräts
     (z. B. ×1,2 = verbraucht in Wirklichkeit 20 % mehr als der Durchschnitt sagt).
"""
import logging
import math
import re
import urllib.parse
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import config
from database import get_db, meta_get, meta_set
from services import battery_stats
from services.notify import NORMAL, notify
from services import geraete
from services.i18n import t as _tr
from utils import num

log = logging.getLogger("myweb")

DEFAULT_TIMES = "09:00, 13:00, 17:00, 21:00"
SLOT_WINDOW_MIN = 30        # so lange nach der Uhrzeit wird die Probe noch verschickt (Pi war kurz weg)
ANSWER_WINDOW_MIN = 90      # so lange gilt eine Meldung als Antwort auf die Probe
SKIP_IF_REPORTED_MIN = 45   # kam gerade erst eine Meldung, braucht es keine Probe
LEARN_FROM = 10             # die letzten so vielen Proben fließen in den Korrekturfaktor ein
FACTOR_RANGE = (0.4, 2.5)
# Tagesabschnitte: Der Verbrauch weicht nachts anders ab als abends – je Abschnitt ein eigener Korrekturfaktor
DAYPARTS = ((0, 6, "nachts"), (6, 12, "vormittags"), (12, 18, "nachmittags"), (18, 24, "abends"))
PART_LEARN_FROM = 12        # so viele Proben je Tagesabschnitt fließen ein
PART_PRIOR = 4.0            # so viele Proben "zählt" der allgemeine Faktor gegen den des Abschnitts
# Vom Pi selbst gewählte Proben ("spontan")
EXTRA_PREFIX = "spontan"
EXTRA_CHECK_EVERY = 10 * 60
EXTRA_MIN_AGE_H = 1.25      # frühestens so lange nach der letzten Meldung (vorher gibt es nichts zu prüfen)
EXTRA_MAX_AGE_H = 20
EXTRA_GAP_H = 2.5           # Abstand zu jeder anderen Probe
EXTRA_PLAN_GAP_MIN = 60     # Abstand zu den Uhrzeiten aus dem Plan
EXTRA_SCORE = 0.45          # ab diesem Wert lohnt sich die Frage
_extra_checked = {"at": 0.0}


MODEL_VERSION = "2"         # neue Schätzung (Meldepausen) – alte Korrekturfaktoren passen nicht mehr
_migrated = False


def _migrate(conn) -> None:
    """Einmalig nach dem Umstieg auf die neue Schätzung: alte Korrekturfaktoren verwerfen und alte Proben
    nicht mehr zum Lernen verwenden (sie maßen die Fehler der alten Rechnung). Die Treffsicherheit bleibt."""
    global _migrated
    if _migrated:
        return
    row = conn.execute("SELECT value FROM meta WHERE key = 'battery_model'").fetchone()
    if not row or row["value"] != MODEL_VERSION:
        conn.execute("DELETE FROM meta WHERE key LIKE 'battery_factor:%'")
        conn.execute("UPDATE battery_probes SET source = 'alt' WHERE source = 'durchschnitt'")
        conn.execute("INSERT INTO meta (key, value) VALUES ('battery_model', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (MODEL_VERSION,))
        log.warning("Akkustandschätzung: neue Schätzung aktiv – alte Korrekturfaktoren zurückgesetzt")
    _migrated = True


def _ensure() -> None:
    with get_db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS battery_probe_settings (
            device TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0, times TEXT NOT NULL DEFAULT '')""")
        conn.execute("""CREATE TABLE IF NOT EXISTS battery_probes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT NOT NULL, slot TEXT NOT NULL, ts REAL NOT NULL,
            status TEXT NOT NULL,                 -- offen / beantwortet / verpasst / übersprungen
            predicted INTEGER, last_reported INTEGER, age_h REAL, state TEXT, rate REAL, base_rate REAL, source TEXT,
            answered_ts REAL, actual INTEGER, error REAL,
            UNIQUE (device, slot))""")
        if "via" not in {r["name"] for r in conn.execute("PRAGMA table_info(battery_probes)")}:
            conn.execute("ALTER TABLE battery_probes ADD COLUMN via TEXT")     # hand / auto
        _migrate(conn)


def parse_times(text: str) -> List[str]:
    """"9, 13:30 , 21.15" → ["09:00", "13:30", "21:15"] (ungültige werden ignoriert, sortiert)."""
    out = set()
    for part in re.split(r"[,;\s]+", text or ""):
        m = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?", part.strip())
        if m and int(m.group(1)) < 24 and int(m.group(2) or 0) < 60:
            out.add(f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}")
    return sorted(out)


# ---------- Einstellungen ----------

def settings() -> List[Dict[str, Any]]:
    from routers.battery import latest_per_device  # hier importiert: vermeidet Zirkelbezug
    _ensure()
    with get_db() as conn:
        stored = {r["device"]: dict(r) for r in conn.execute("SELECT device, enabled, times FROM battery_probe_settings")}
    out = []
    for entry in latest_per_device():
        d = entry["device"]
        st = stored.get(d, {})
        out.append({"device": d, "enabled": bool(st.get("enabled")), "times": st.get("times") or DEFAULT_TIMES,
                    **accuracy(d), "factor": factor(d), "parts": part_factors(d)})
    return out


def save(device: str, enabled: bool, times: str) -> Dict[str, Any]:
    _ensure()
    clean = ", ".join(parse_times(times)) or DEFAULT_TIMES
    with get_db() as conn:
        conn.execute("INSERT INTO battery_probe_settings (device, enabled, times) VALUES (?, ?, ?) "
                     "ON CONFLICT(device) DO UPDATE SET enabled = excluded.enabled, times = excluded.times",
                     (device, int(enabled), clean))
    return {"device": device, "enabled": enabled, "times": clean}


# ---------- Probe verschicken ----------

def _hm(hours: float) -> str:
    minutes = int(round(hours * 60))
    if minutes < 60:
        return f"{minutes} min"
    return _tr("{v0} Std", v0=minutes // 60) + (f" {minutes % 60} min" if minutes % 60 else "")


def probe_message(device: str, state: Optional[Dict[str, Any]], now: datetime) -> str:
    """Text der Mitteilung: Schätzung plus kurze Begründung und Bitte um Rückmeldung."""
    if not state or state.get("now") is None:
        return (_tr("Schätzung: noch keine – von {device} gibt es noch keine Meldung.\nAntippen führt den Kurzbefehl „{v1}“ aus, dann kann der Pi zu schätzen beginnen.", device=geraete.name(device), v1=config.BATTERY_SHORTCUT))
    lines = [_tr("Schätzung: ≈{v0} % ({device})", v0=state['now'], device=geraete.name(device))]
    if state.get("reported") is not None:
        since = now - timedelta(hours=state.get("age_hours") or 0)
        lines.append(_tr("Zuletzt gemeldet: {v0} % um {v1} (vor {v2}).", v0=state['reported'], v1=format(since, '%H:%M'), v2=_hm(state.get('age_hours') or 0)))
    rate = state.get("rate")
    if state.get("charging"):
        lines.append(_tr("Lädt gerade, etwa +{v0} % pro Stunde.", v0=num(rate)) if rate else _tr("Lädt gerade."))
    elif rate:
        lines.append(_tr("Verbrauch: etwa {v0} % pro Stunde", v0=num(abs(rate))) + ".")
    acc = accuracy(device)
    if acc["mean_error"] is not None:
        lines.append(f"Bisher im Schnitt {acc['mean_error']:.1f} % daneben ".replace(".", ",", 1)
                     + _probes_label(acc) + ".")
    until = now + timedelta(minutes=ANSWER_WINDOW_MIN)
    lines.append(_tr("Antippen führt den Kurzbefehl „{v0}“ aus – Antworten bis {v1} zählen.", v0=config.BATTERY_SHORTCUT, v1=format(until, '%H:%M')))
    return "\n".join(lines)


def shortcut_url() -> str:
    """Antippen der Mitteilung startet direkt den Kurzbefehl – mit der Eingabe "antwort".

    Reicht der Kurzbefehl seine Eingabe als "trigger" weiter, weiß Bunker Nautilus sicher: Das warst Du
    (und nicht die Zeit-Automation). Ohne diese Anpassung wird die Eingabe einfach ignoriert."""
    return ("shortcuts://run-shortcut?name=" + urllib.parse.quote(config.BATTERY_SHORTCUT)
            + "&input=text&text=antwort")


def send_probe_push(title: str, message: str) -> List[str]:
    return notify(title, message, priority=NORMAL, tags=["battery"], click=shortcut_url(), kind="akku")


def request(device: str, slot: str, now: Optional[datetime] = None, note: str = "") -> Dict[str, Any]:
    """Schätzung festhalten und Push verschicken."""
    from routers.battery import latest_per_device
    _ensure()
    now = now or datetime.now()
    entry = next((e for e in latest_per_device() if e["device"] == device), None)
    state = battery_stats.live(entry) if entry else None
    predicted = state["now"] if state else None
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO battery_probes (device, slot, ts, status, predicted, last_reported, age_h, state, "
            "rate, base_rate, source) VALUES (?, ?, ?, 'offen', ?, ?, ?, ?, ?, ?, ?)",
            (device, slot, now.timestamp(), predicted, state["reported"] if state else None,
             round(state["age_hours"], 2) if state else None, state["state"] if state else None,
             state.get("rate") if state else None, state.get("base_rate") if state else None,
             state["source"] if state else None))
    # Mehrere Geräte eingeschaltet → Gerätename in den Titel, sonst wäre unklar, wer gemeint ist
    with get_db() as conn:
        several = conn.execute("SELECT COUNT(*) FROM battery_probe_settings WHERE enabled = 1").fetchone()[0] > 1
    title = _tr("Akkustandschätzung") + (" ✨" if note else "") + (f" · {geraete.name(device)}" if several else "")
    send_probe_push(title, (note + "\n" if note else "") + probe_message(device, state, now))
    return {"device": device, "slot": slot, "predicted": predicted}


def tick(now: Optional[datetime] = None) -> None:
    """Vom Hintergrund-Zeitplan aufgerufen: fällige Proben verschicken, alte als verpasst markieren."""
    from routers.battery import latest_per_device
    _ensure()
    now = now or datetime.now()
    with get_db() as conn:
        conn.execute("UPDATE battery_probes SET status = 'verpasst' WHERE status = 'offen' AND ts < ?",
                     (now.timestamp() - ANSWER_WINDOW_MIN * 60,))
        conn.execute("DELETE FROM battery_probes WHERE ts < ?", (now.timestamp() - 120 * 86400,))
        rows = [dict(r) for r in conn.execute("SELECT device, times FROM battery_probe_settings WHERE enabled = 1")]
    if not rows:
        return
    latest = {e["device"]: e for e in latest_per_device()}
    for row in rows:
        for hm in parse_times(row["times"]):
            hour, minute = (int(x) for x in hm.split(":"))
            at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if not (at <= now < at + timedelta(minutes=SLOT_WINDOW_MIN)):
                continue
            slot = at.strftime("%Y-%m-%d %H:%M")
            with get_db() as conn:
                if conn.execute("SELECT 1 FROM battery_probes WHERE device = ? AND slot = ?", (row["device"], slot)).fetchone():
                    continue
            entry = latest.get(row["device"])
            if entry and entry.get("ts") and now.timestamp() - entry["ts"] < SKIP_IF_REPORTED_MIN * 60:
                with get_db() as conn:   # gerade erst gemeldet – heute keine Probe für diese Uhrzeit
                    conn.execute("INSERT OR IGNORE INTO battery_probes (device, slot, ts, status) VALUES (?, ?, ?, 'übersprungen')",
                                 (row["device"], slot, now.timestamp()))
                continue
            try:
                request(row["device"], slot, now)
            except Exception as exc:
                log.warning("Schätzprobe %s fehlgeschlagen: %s", row["device"], exc)
    # Zusätzlich: Proben, deren Zeitpunkt der Pi selbst wählt
    if config.PROBE_EXTRA and now.timestamp() - _extra_checked["at"] >= EXTRA_CHECK_EVERY:
        _extra_checked["at"] = now.timestamp()
        for row in rows:
            try:
                _maybe_extra(row, latest.get(row["device"]), now)
            except Exception as exc:
                log.warning("Spontane Schätzprobe %s fehlgeschlagen: %s", row["device"], exc)


def daypart(hour: int) -> int:
    return next(i for i, (a, b, _n) in enumerate(DAYPARTS) if a <= hour < b)


def extra_value(device: str, state: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    """Wie viel bringt eine Probe JETZT? (0…1) – hoch, wenn die Schätzung gerade unsicher ist und der Pi
    zu dieser Tageszeit wenig weiß; etwas niedriger, wenn Du um diese Zeit selten antwortest."""
    part = daypart(now.hour)
    lo, hi, name = DAYPARTS[part]
    with get_db() as conn:
        rows = conn.execute("SELECT ts, status, error, via FROM battery_probes WHERE device = ? AND ts >= ? "
                            "AND status IN ('beantwortet', 'verpasst')", (device, now.timestamp() - 30 * 86400)).fetchall()
    here = [r for r in rows if lo <= datetime.fromtimestamp(r["ts"]).hour < hi]
    answered = [r for r in here if r["status"] == "beantwortet" and r["error"] is not None]
    errors = sorted((abs(r["error"]) for r in sorted(answered, key=lambda r: -r["ts"])[:6]))
    mean_err = sum(errors) / len(errors) if errors else None
    drop = max(0.0, (state.get("reported") or 0) - (state.get("now") or 0))
    age = state.get("age_hours") or 0.0
    unsure = max(min(1.0, drop / 10), min(1.0, age / 6))           # viel geschätzt bzw. lange nichts gehört
    novelty = 1 / (1 + len(answered) / 3)                           # zu dieser Tageszeit noch wenig Erfahrung
    wrong = min(1.0, mean_err / 5) if mean_err is not None and len(errors) >= 2 else 0.5
    by_hand = sum(1 for r in here if r["status"] == "beantwortet" and r["via"] != "auto")
    reach = (by_hand + 1) / (len(here) + 2)                         # antwortest Du um diese Zeit?
    score = (0.45 * unsure + 0.30 * novelty + 0.25 * wrong) * (0.5 + 0.5 * reach)
    if wrong >= 0.6 and len(errors) >= 2:
        reason = _tr("{name} lag die Schätzung zuletzt im Schnitt {v1} % daneben", name=name, v1=num(mean_err))
    elif novelty >= 0.5:
        reason = _tr("{name} gibt es ", name=name) + (_tr("noch keine Probe") if not answered else
                                       f"erst {len(answered)} {'Probe' if len(answered) == 1 else 'Proben'}")
    else:
        reason = _tr("seit {v0} keine Meldung, geschätzter Verlust {v1} %", v0=_hm(age), v1=format(drop, '.0f'))
    return {"score": round(score, 3), "reason": reason, "part": name, "unsure": round(unsure, 2),
            "novelty": round(novelty, 2), "wrong": round(wrong, 2), "reach": round(reach, 2)}


def _maybe_extra(row: Dict[str, Any], entry: Optional[Dict[str, Any]], now: datetime) -> Optional[Dict[str, Any]]:
    from services.notify import quiet_now
    device = row["device"]
    if not entry or not entry.get("ts") or quiet_now() or not (7 <= now.hour < 23):
        return None
    for hm in parse_times(row["times"]):                # nicht direkt vor oder nach einer geplanten Probe
        hour, minute = (int(x) for x in hm.split(":"))
        if abs((now - now.replace(hour=hour, minute=minute, second=0, microsecond=0)).total_seconds()) < EXTRA_PLAN_GAP_MIN * 60:
            return None
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    with get_db() as conn:
        today = conn.execute("SELECT COUNT(*) FROM battery_probes WHERE device = ? AND slot LIKE ? AND ts >= ?",
                             (device, EXTRA_PREFIX + "%", day_start)).fetchone()[0]
        near = conn.execute("SELECT 1 FROM battery_probes WHERE device = ? AND ts >= ? AND status != 'übersprungen' LIMIT 1",
                            (device, now.timestamp() - EXTRA_GAP_H * 3600)).fetchone()
    if today >= config.PROBE_EXTRA or near:
        return None
    state = battery_stats.live(entry)
    if state.get("now") is None or state.get("charging") or state.get("state") in ("charging", "full", "old") \
            or not (EXTRA_MIN_AGE_H <= state["age_hours"] <= EXTRA_MAX_AGE_H):
        return None
    value = extra_value(device, state, now)
    if value["score"] < EXTRA_SCORE:
        return None
    slot = f"{EXTRA_PREFIX} {now:%Y-%m-%d %H:%M}"
    request(device, slot, now, note=_tr("Zwischenfrage vom Pi – {v0}.", v0=value['reason']))
    return {"slot": slot, **value}


# ---------- Antwort auswerten und lernen ----------

def on_report(device: str, percent: Optional[int], ts: float,
              charging: Optional[bool] = None, tag: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Nach jeder Akku-Meldung: Beantwortet sie eine offene Probe? Dann vergleichen und lernen.

    Später beantwortet (z. B. Probe 15:00, Antwort 16:00)? Kein Problem: die Schätzung wird mit dem
    Verbrauchstempo auf den Zeitpunkt der Antwort weitergerechnet, und gelernt wird über die ganze
    Zeitspanne. Hing das Gerät dazwischen aber am Ladekabel, ist der Vergleich wertlos → "gestört"
    (zählt weder für die Treffsicherheit noch zum Lernen)."""
    if percent is None:
        return None
    _ensure()
    with get_db() as conn:      # gibt es überhaupt eine Probe, um die es gehen könnte? (spart sonst die Auswertung)
        if not conn.execute("SELECT 1 FROM battery_probes WHERE device = ? AND ts <= ? AND ts >= ? AND "
                            "(status = 'offen' OR (status = 'beantwortet' AND via = 'auto')) LIMIT 1",
                            (device, ts + 300, ts - ANSWER_WINDOW_MIN * 60)).fetchone():
            return None
    # Wer hat gemeldet? Eine Zeit-Automation (alle 2 Std) kommt auch ohne Dich – der gemessene Stand ist
    # trotzdem echt und taugt zum Vergleichen. Nur eine Antwort von Dir heißt: Du warst am Gerät.
    kind = battery_stats.report_kind(device, ts, tag)
    by_hand = kind in ("antwort", "hand")
    with get_db() as conn:
        window = (device, ts + 300, ts - ANSWER_WINDOW_MIN * 60)
        probe = conn.execute("SELECT * FROM battery_probes WHERE device = ? AND status = 'offen' AND ts <= ? AND ts >= ? "
                             "ORDER BY ts DESC LIMIT 1", window).fetchone()
        if not probe and by_hand:
            # Die Automation war schneller als Du: Deine Antwort ersetzt deren Wert (sie ist die eigentliche Antwort).
            probe = conn.execute("SELECT * FROM battery_probes WHERE device = ? AND status = 'beantwortet' AND via = 'auto' "
                                 "AND ts <= ? AND ts >= ? ORDER BY ts DESC LIMIT 1", window).fetchone()
        if not probe:
            return None
        probe = dict(probe)
    with get_db() as conn:
        if by_hand and not tag:
            conn.execute("UPDATE device_status SET tag = ? WHERE device = ? AND ts = ? AND tag IS NULL",
                         (battery_stats.ANSWER_TAG, device, ts))
        conn.execute("UPDATE battery_probes SET via = ? WHERE id = ?", ("hand" if by_hand else "auto", probe["id"]))
        # Zwischendurch geladen? (gemeldet "lädt" oder der Akku ist gestiegen)
        between = conn.execute("SELECT battery, charging FROM device_status WHERE device = ? AND ts >= ? AND ts <= ?",
                               (device, probe["ts"] - 60, ts + 1)).fetchall()
        reference = probe["last_reported"]      # gemeldeter Stand vor der Probe – darüber geht es nur durch Laden
        charged = bool(charging) or any(r["charging"] == 1 for r in between) or \
            (reference is not None and probe["state"] != "charging" and percent > reference + 2)
        if charged and probe["state"] != "charging":
            conn.execute("UPDATE battery_probes SET status = 'gestört', answered_ts = ?, actual = ? WHERE id = ?",
                         (ts, percent, probe["id"]))
            return {"probe": probe["id"], "error": None, "disturbed": True, "by_hand": by_hand}
        error = None
        if probe["predicted"] is not None:
            # Schätzung auf den Zeitpunkt der Antwort weiterrechnen (Antwort kam ein paar Minuten später)
            dt_h = max(0.0, (ts - probe["ts"]) / 3600)
            expected = probe["predicted"]
            if probe["rate"]:
                expected = max(0.0, min(100.0, expected + probe["rate"] * dt_h))
            error = round(percent - expected, 1) or 0.0
        conn.execute("UPDATE battery_probes SET status = 'beantwortet', answered_ts = ?, actual = ?, error = ? WHERE id = ?",
                     (ts, percent, error, probe["id"]))
    _learn(device)
    return {"probe": probe["id"], "error": error, "late_minutes": round(max(0.0, ts - probe["ts"]) / 60),
            "by_hand": by_hand}


def _ratios(rows) -> List[tuple]:
    """(Verhältnis echter zu angenommenem Verbrauch, Gewicht) je Probe. Gewicht = angenommener Verlust in %:
    Bei 1 % Verlust macht schon das Runden der Anzeige das Verhältnis wertlos, bei 8 % ist es verlässlich."""
    out = []
    for r in rows:
        hours = r["age_h"] + max(0.0, (r["answered_ts"] - r["ts"]) / 3600)
        real_drop = r["last_reported"] - r["actual"]
        assumed_rate = -r["base_rate"]                     # Durchschnitts-Verbrauch ohne Korrektur
        if hours > 0 and assumed_rate > 0 and real_drop >= 0:
            assumed_drop = assumed_rate * hours
            out.append(((real_drop / hours) / assumed_rate, min(10.0, max(0.5, assumed_drop))))
    return out


def _weighted_median(pairs: List[tuple]) -> float:
    pairs = sorted(pairs)
    half, run = sum(w for _v, w in pairs) / 2, 0.0
    for value, weight in pairs:
        run += weight
        if run >= half:
            return value
    return pairs[-1][0]


def _clamp(value: float) -> float:
    return min(max(value, FACTOR_RANGE[0]), FACTOR_RANGE[1])


def _learn(device: str) -> None:
    """Korrekturfaktor für den Verbrauch aus den letzten beantworteten Proben im Akkubetrieb –
    einmal allgemein und einmal je Tagesabschnitt (nachts, vormittags, nachmittags, abends)."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM battery_probes WHERE device = ? AND status = 'beantwortet' AND state = 'discharging' "
            "AND source = 'durchschnitt' AND base_rate < 0 AND age_h >= 0.5 AND last_reported IS NOT NULL "
            "ORDER BY ts DESC LIMIT 80", (device,)).fetchall()
    general = _ratios(rows[:LEARN_FROM])
    if len(general) < 2:
        return
    base = _clamp(_weighted_median(general))
    meta_set(f"battery_factor:{device}", f"{base:.3f}")
    for i, (lo, hi, _name) in enumerate(DAYPARTS):
        part = _ratios([r for r in rows if lo <= datetime.fromtimestamp(r["ts"]).hour < hi][:PART_LEARN_FROM])
        if len(part) < 3:
            meta_set(f"battery_factor:{device}:{i}", None)
            continue
        # zwischen allgemeinem Faktor und dem des Abschnitts – je mehr Proben, desto mehr zählt der Abschnitt
        w = len(part) / (len(part) + PART_PRIOR)
        value = _clamp(math.exp((1 - w) * math.log(base) + w * math.log(_clamp(_weighted_median(part)))))
        meta_set(f"battery_factor:{device}:{i}", f"{value:.3f}")


def relearn(device: str) -> None:
    """Lernwerte verwerfen und aus den verbliebenen Proben neu bilden (nach dem Aussortieren falscher Meldungen)."""
    for key in [f"battery_factor:{device}"] + [f"battery_factor:{device}:{i}" for i in range(len(DAYPARTS))]:
        meta_set(key, None)
    _learn(device)


def factor(device: str, hour: Optional[int] = None) -> float:
    """Korrekturfaktor – mit Uhrzeit der für diesen Tagesabschnitt (falls schon gelernt), sonst der allgemeine."""
    try:
        if hour is not None:
            value = meta_get(f"battery_factor:{device}:{daypart(int(hour) % 24)}")
            if value:
                return float(value)
        return float(meta_get(f"battery_factor:{device}") or 1.0)
    except ValueError:
        return 1.0


def part_factors(device: str) -> List[Dict[str, Any]]:
    out = []
    for i, (_lo, _hi, name) in enumerate(DAYPARTS):
        value = meta_get(f"battery_factor:{device}:{i}")
        if value:
            out.append({"name": name, "factor": float(value)})
    return out


def accuracy(device: str) -> Dict[str, Any]:
    _ensure()
    with get_db() as conn:
        rows = conn.execute("SELECT error FROM battery_probes WHERE device = ? AND status = 'beantwortet' AND error IS NOT NULL "
                            "ORDER BY ts DESC LIMIT ?", (device, LEARN_FROM)).fetchall()
        counts = dict(conn.execute("SELECT status, COUNT(*) FROM battery_probes WHERE device = ? GROUP BY status",
                                   (device,)).fetchall())
        auto = conn.execute("SELECT COUNT(*) FROM battery_probes WHERE device = ? AND status = 'beantwortet' "
                            "AND via = 'auto'", (device,)).fetchone()[0]
        extra = conn.execute("SELECT COUNT(*) FROM battery_probes WHERE device = ? AND slot LIKE ? AND status != 'übersprungen'",
                             (device, EXTRA_PREFIX + "%")).fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM battery_probes WHERE device = ? AND status = 'beantwortet' "
                             "AND error IS NOT NULL", (device,)).fetchone()[0]
    errors = [abs(r["error"]) for r in rows]
    # "probes" = alle auswertbaren Proben; der Schnitt bezieht sich bewusst nur auf die letzten LEARN_FROM
    # (sonst hinge er an uralten Proben von vor der Verbesserung). Früher stand hier fälschlich nur deren Anzahl.
    return {"probes": total, "recent": len(errors),
            "mean_error": round(sum(errors) / len(errors), 1) if errors else None,
            "answered": counts.get("beantwortet", 0), "by_auto": auto, "extra": extra,
            "by_hand": counts.get("beantwortet", 0) - auto, "missed": counts.get("verpasst", 0),
            "disturbed": counts.get("gestört", 0), "skipped": counts.get("übersprungen", 0)}


def _probes_label(acc: Dict[str, Any]) -> str:
    """"(12 Proben, Schnitt der letzten 10)" bzw. "(7 Proben)"."""
    if acc["probes"] > acc["recent"]:
        return _tr("({v0} Proben, Schnitt der letzten {v1})", v0=acc['probes'], v1=acc['recent'])
    return f"({acc['probes']} {'Probe' if acc['probes'] == 1 else 'Proben'})"


def recent(device: str, limit: int = 5) -> List[Dict[str, Any]]:
    _ensure()
    with get_db() as conn:
        rows = conn.execute("SELECT slot, status, predicted, actual, error, ts, answered_ts, via FROM battery_probes "
                            "WHERE device = ? AND status IN ('beantwortet', 'verpasst', 'gestört', 'offen') "
                            "ORDER BY ts DESC LIMIT ?", (device, limit)).fetchall()
    out = []
    today = datetime.now().date()
    for r in rows:
        d = dict(r)
        when = datetime.fromtimestamp(d["ts"])
        d["when"] = f"{when:%H:%M}" if when.date() == today else f"{when:%d.%m. %H:%M}"
        d["late_min"] = round((d["answered_ts"] - d["ts"]) / 60) if d["answered_ts"] else None
        d["miss"] = abs(d["error"]) if d["error"] is not None else None
        d["extra"] = d["slot"].startswith(EXTRA_PREFIX)
        out.append(d)
    return out
