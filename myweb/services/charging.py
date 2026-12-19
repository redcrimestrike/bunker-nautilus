"""Lademodell: Bunker Nautilus lernt aus jedem Ladevorgang – getrennt vom Verbrauch im Akkubetrieb.

Was gelernt wird (aus den Meldungen der letzten 30 Tage, jüngere zählen mehr):
  • Ladekurve:   Tempo in 5-%-Schritten (unter 80 % schnell, darüber langsamer, die letzten % sehr langsam)
  • Ladegeräte:  ob nachts und tagsüber unterschiedlich schnell geladen wird (anderes Netzteil, kabellos …)
  • Halt bei 80 %: iPhones mit „Optimiertem Laden“ halten nachts bei 80 % und laden erst kurz vor dem
                 Aufstehen fertig – wann genau, lernt der Pi aus den vergangenen Nächten
  • Ladegrenze:  ist am iPhone „Laden bis 80 %“ eingestellt, kommt es nie darüber
Während eines Ladevorgangs verfeinert jede neue Meldung das Tempo dieses einen Ladevorgangs (Netzteil heute).
"""
import math
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from services.i18n import t as _tr

Point = Tuple[float, int, Optional[int]]

BAND = 5                       # Prozent je Kurvenstück
NBANDS = 100 // BAND
PRIOR = [30.0] * 16 + [12.0] * 3 + [5.0]          # %/Std – Ausgangskurve, bis eigene Daten da sind
PRIOR_H = 0.4                  # so viele "Stunden" zählt die Ausgangskurve je Kurvenstück
HALF_LIFE_D = 10
SESSION_MAX_H = 16
NIGHT_FROM, NIGHT_TO = 20, 4   # Ladevorgang, der in dieser Zeit beginnt, gilt als "Nachtladen"
HOLD_LO, HOLD_HI = 76, 84
STEP_H = 1 / 12                # Rechenschritt 5 Minuten


def _band(level: float) -> int:
    return min(NBANDS - 1, max(0, int(level // BAND)))


def is_night(ts: float) -> bool:
    h = datetime.fromtimestamp(ts).hour
    return h >= NIGHT_FROM or h < NIGHT_TO


def sessions(points: List[Point]) -> List[List[Point]]:
    """Ladevorgänge: vom Anstecken (lädt = 1) über weitere Lade-Meldungen bis zur ersten Meldung danach
    (Abstecken). Diese letzte Meldung zeigt, wie weit es gekommen ist."""
    out, cur = [], None
    for p in points:
        t, pct, ch = p
        if ch == 1:
            if cur and t - cur[-1][0] > SESSION_MAX_H * 3600:
                out.append(cur)
                cur = None
            if cur is None:
                cur = [p]
            else:
                cur.append(p)
        elif cur is not None:
            if t - cur[-1][0] <= SESSION_MAX_H * 3600 and pct >= cur[-1][1] - 2:
                cur.append(p)                 # Abstecken: Endstand gehört noch dazu
            out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    return out


def _gain(curve: List[float], level: float, hours: float, factor: float = 1.0,
          stop: float = 100.0) -> Tuple[float, float]:
    """Laden entlang der Kurve: (Stand nach `hours`, verbrauchte Stunden bis `stop`, falls früher erreicht)."""
    used = 0.0
    while hours - used > 1e-9 and level < stop - 1e-9:
        b = _band(level)
        rate = max(0.5, curve[b] * factor)
        edge = min(stop, (b + 1) * BAND)
        need = (edge - level) / rate
        if used + need >= hours:
            return level + rate * (hours - used), hours
        used += need
        level = edge
    return min(level, stop), used


def _hours(curve: List[float], start: float, end: float, factor: float = 1.0) -> float:
    h, level = 0.0, start
    while level < end - 1e-9:
        b = _band(level)
        edge = min(end, (b + 1) * BAND)
        h += (edge - level) / max(0.5, curve[b] * factor)
        level = edge
    return h


def _is_hold(p1: float, p2: float, dt_h: float, night: bool) -> bool:
    return night and HOLD_LO <= p1 <= HOLD_HI and p2 - p1 <= 2 and dt_h >= 0.75


def learn(points: List[Point], now: float) -> Dict[str, Any]:
    ses = sessions(points)
    curve = list(PRIOR)
    pairs = []                                   # (p1, p2, dt_h, Gewicht, Sitzung)
    hold_seen, hold_chance, releases, maxima = 0, 0, [], []
    for si, s in enumerate(ses):
        night = is_night(s[0][0])
        top = max(p[1] for p in s)
        if (s[-1][0] - s[0][0]) / 3600 >= 3:
            maxima.append(top)
        held = False
        for (t1, p1, _), (t2, p2, _) in zip(s, s[1:]):
            dt_h = (t2 - t1) / 3600
            if dt_h <= 0:
                continue
            if _is_hold(p1, p2, dt_h, night):
                held = True
                continue
            if p2 > p1 and p1 < 100 and (p2 - p1) / dt_h <= 150:
                w = 0.5 ** ((now - t2) / 86400 / HALF_LIFE_D)
                pairs.append((p1, p2, dt_h, w, si))
        if night and top >= 79:
            hold_chance += 1
            if held:
                hold_seen += 1
                # Wann ging es nach dem Halt weiter? Erster deutliche Anstieg über 84 %.
                for (t1, p1, _), (t2, p2, _) in zip(s, s[1:]):
                    if HOLD_LO <= p1 <= HOLD_HI and p2 > HOLD_HI + 1:
                        back = _hours(curve, max(p1, 80), p2)
                        moment = datetime.fromtimestamp(t2 - back * 3600)
                        releases.append(moment.hour + moment.minute / 60 + (24 if moment.hour < 12 else 0))
                        break
    # Ladekurve: Zeit jeder Messung anteilig auf die 5-%-Stücke verteilen (nach der aktuellen Kurve),
    # dreimal wiederholen, damit sich die Verteilung einpendelt.
    sess_factor: Dict[int, List[Tuple[float, float]]] = {}
    for _ in range(3):
        pct = [PRIOR_H * c for c in curve]
        hrs = [PRIOR_H] * NBANDS
        for p1, p2, dt_h, w, si in pairs:
            pred = _hours(curve, p1, p2)
            if pred <= 0:
                continue
            k = dt_h / pred
            if k > 3:            # viel langsamer als gewohnt → wohl Pause/Halt dazwischen, nicht fürs Tempo
                continue
            lvl = float(p1)
            while lvl < p2 - 1e-9:
                b = _band(lvl)
                edge = min(p2, (b + 1) * BAND)
                part = (edge - lvl) / max(0.5, curve[b]) * k
                pct[b] += (edge - lvl) * w
                hrs[b] += part * w
                lvl = edge
        new = [pct[i] / hrs[i] for i in range(NBANDS)]
        # glätten und nach oben hin nicht schneller werden lassen (ein Akku lädt gegen Ende immer langsamer)
        new = [(new[max(0, i - 1)] + 2 * new[i] + new[min(NBANDS - 1, i + 1)]) / 4 for i in range(NBANDS)]
        for i in range(NBANDS - 2, -1, -1):
            new[i] = max(new[i], new[i + 1])
        curve = new
    # Tempo je Ladevorgang im Vergleich zur Kurve → Netzteil nachts / tagsüber
    for p1, p2, dt_h, w, si in pairs:
        pred = _hours(curve, p1, p2)
        if pred > 0 and dt_h / pred <= 3:
            sess_factor.setdefault(si, []).append((pred / dt_h, p2 - p1))
    def median_factor(night: bool) -> Optional[float]:
        vals = []
        for si, lst in sess_factor.items():
            if is_night(ses[si][0][0]) == night:
                tot = sum(g for _, g in lst)
                vals.append(math.exp(sum(math.log(f) * g for f, g in lst) / tot))
        if len(vals) < 2:
            return None
        vals.sort()
        return max(0.4, min(2.5, vals[len(vals) // 2]))
    hold = None
    if hold_chance >= 2 and hold_seen / hold_chance >= 0.5:
        rel = sorted(releases)
        hold = {"level": 80, "release": rel[len(rel) // 2] % 24 if rel else 5.0, "share": round(hold_seen / hold_chance, 2)}
    cap = None
    if len(maxima) >= 3:
        recent = maxima[-6:]
        if max(recent) <= 85 and sum(1 for m in recent if 77 <= m <= 82) >= len(recent) * 0.7:
            cap = round(sorted(recent)[len(recent) // 2])
    # Gewohnte Schlafenszeit (Anstecken am Abend) und Aufstehzeit (Abstecken am Morgen) – Werktag/Wochenende
    habits: Dict[str, List[float]] = {"bed_wd": [], "bed_we": [], "wake_wd": [], "wake_we": []}
    for s in ses:
        if not is_night(s[0][0]) or (s[-1][0] - s[0][0]) / 3600 < 3:
            continue
        a, z = datetime.fromtimestamp(s[0][0]), datetime.fromtimestamp(s[-1][0])
        bed_day = a if a.hour >= 12 else datetime.fromtimestamp(s[0][0] - 86400)
        kind = "we" if bed_day.weekday() >= 4 else "wd"           # Fr/Sa-Abend → Wochenende
        habits["bed_" + kind].append(a.hour + a.minute / 60 + (24 if a.hour < 12 else 0))
        if 3 <= z.hour < 14:
            habits["wake_" + ("we" if z.weekday() >= 5 else "wd")].append(z.hour + z.minute / 60)
    def med(v):
        v = sorted(v[-14:])
        return round(v[len(v) // 2], 2) if len(v) >= 2 else None
    routine = {k: med(v) for k, v in habits.items()}
    model = {"curve": [round(c, 1) for c in curve], "sessions": len(ses), "pairs": len(pairs), "routine": routine,
             "night_factor": median_factor(True), "day_factor": median_factor(False), "hold": hold, "cap": cap}
    model["accuracy"] = _backtest(model, ses)
    return model


def _session_factor(model: Dict[str, Any], session: List[Point], night: bool) -> float:
    """Tempo dieses Ladevorgangs: Ausgangswert je nach Tageszeit (Netzteil), verfeinert durch seine Meldungen."""
    base = model.get("night_factor" if night else "day_factor") or 1.0
    obs_log, gained = 0.0, 0.0
    for (t1, p1, _), (t2, p2, _) in zip(session, session[1:]):
        dt_h = (t2 - t1) / 3600
        if dt_h <= 0 or p2 <= p1 or _is_hold(p1, p2, dt_h, night):
            continue
        pred = _hours(model["curve"], p1, p2)
        if pred > 0 and dt_h / pred <= 3:
            obs_log += math.log(max(0.3, min(3.0, pred / dt_h))) * (p2 - p1)
            gained += p2 - p1
    if not gained:
        return base
    w = gained / (gained + 8)                       # nach ~8 % geladen zählt die eigene Messung schon gleich viel
    return max(0.4, min(2.5, math.exp((1 - w) * math.log(base) + w * obs_log / gained)))


def predict(model: Dict[str, Any], level: float, ts: float, hours: float, night: bool, factor: float) -> float:
    """Stand nach `hours` Std ab `level` (Meldung um `ts`) – mit Halt bei 80 % und Ladegrenze."""
    curve, hold, cap = model["curve"], model.get("hold"), model.get("cap")
    stop = cap or 100
    t, end = ts, ts + hours * 3600
    while t < end - 1 and level < stop:
        step = min(STEP_H * 3600, end - t)
        if hold and night and level >= hold["level"] - 0.5 and _before_release(t, hold["release"]):
            t += step
            continue
        level, _ = _gain(curve, level, step / 3600, factor, stop)
        t += step
    return min(level, stop)


def _before_release(ts: float, release: float) -> bool:
    d = datetime.fromtimestamp(ts)
    h = d.hour + d.minute / 60
    if h >= 12:                       # abends/vor Mitternacht: Freigabe kommt erst am nächsten Morgen
        return True
    return h < release


def hours_until(model: Dict[str, Any], level: float, ts: float, target: float, night: bool, factor: float,
                limit_h: float = 24) -> Optional[float]:
    stop = model.get("cap") or 100
    if target > stop + 0.01:
        return None
    t, h = ts, 0.0
    while h < limit_h:
        if level >= target - 0.01:
            return h
        nxt = predict(model, level, t, STEP_H, night, factor)
        level, t, h = nxt, t + STEP_H * 3600, h + STEP_H
    return None


def _backtest(model: Dict[str, Any], ses: List[List[Point]]) -> Optional[float]:
    """Wie genau traf das Modell frühere Ladevorgänge? (je Meldung den nächsten Stand vorhergesagt)"""
    errs = []
    for s in ses[-12:]:
        night = is_night(s[0][0])
        for i in range(1, len(s)):
            (t1, p1, _), (t2, p2, _) = s[i - 1], s[i]
            dt_h = (t2 - t1) / 3600
            if dt_h < 0.25 or p1 >= 100:
                continue
            f = _session_factor(model, s[:i], night)
            errs.append(abs(predict(model, p1, t1, dt_h, night, f) - p2))
    return round(sum(errs) / len(errs), 1) if len(errs) >= 3 else None


def estimate(model: Dict[str, Any], points: List[Point], reported: float, ts: float, now: float) -> Dict[str, Any]:
    """Lädt gerade: Stand jetzt, wann voll (bzw. bis zur Grenze), Halt bei 80 % – für Anzeige und Siri."""
    current: List[Point] = []
    for p in reversed([p for p in points if p[0] <= ts + 1]):
        if p[2] != 1:
            break
        current.insert(0, p)
    start = current[0][0] if current else ts
    night = is_night(start)
    factor = _session_factor(model, current, night)
    age_h = max(0.0, (now - ts) / 3600)
    level = predict(model, float(reported), ts, age_h, night, factor)
    stop = model.get("cap") or 100
    eta = hours_until(model, level, now, stop, night, factor)
    to80 = hours_until(model, level, now, 80, night, factor) if level < 79.5 else None
    holding = bool(model.get("hold") and not model.get("cap") and night and level >= 79.5
                   and _before_release(now, model["hold"]["release"]))
    b = _band(level)
    return {"level": level, "eta": eta, "eta80": to80, "factor": round(factor, 2), "night": night,
            "holding": holding, "rate": round(model["curve"][b] * factor, 1) if not holding and level < stop else 0.0,
            "cap": model.get("cap"), "release": model["hold"]["release"] if model.get("hold") else None}


def clock(h: float) -> str:
    h %= 24
    return f"{int(h)}:{int(round(h % 1 * 60)):02d}".replace(":60", ":59")


def summary(model: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Gelernte Ladekurve in Worten – für Dashboard, BIG GET und Wochenrückblick."""
    if not model or model.get("pairs", 0) < 3:
        return None
    curve = model["curve"]
    out = {"sessions": model["sessions"], "accuracy": model.get("accuracy"), "cap": model.get("cap"),
           "to80": _hours(curve, 20, 80), "to100": _hours(curve, 80, 100) if not model.get("cap") else None,
           "hold": model.get("hold") if not model.get("cap") else None, "night": model.get("night_factor"), "day": model.get("day_factor"),
           "fast": round(sum(curve[4:16]) / 12), "slow": round(sum(curve[16:]) / 4)}
    n, d = out["night"], out["day"]
    out["chargers"] = None
    if n and d and max(n, d) / min(n, d) >= 1.25:
        out["chargers"] = ("tagsüber" if d > n else "nachts") + _tr(" ≈ {v0} % schneller", v0=round(max(n, d) / min(n, d) * 100 - 100))
    return out


def summary_text(model: Optional[Dict[str, Any]]) -> str:
    from services.battery_stats import _duration_text
    s = summary(model)
    if not s:
        return ""
    parts = [f"20→80 % ≈ {_duration_text(s['to80'])}"]
    if s["to100"]:
        parts.append(f"80→100 % ≈ {_duration_text(s['to100'])}")
    if s["cap"]:
        parts.append(_tr("Ladegrenze {v0} %", v0=s['cap']))
    if s["hold"] and not s["cap"]:
        parts.append(_tr("nachts Halt bei 80 % bis ≈ {v0}", v0=clock(s['hold']['release'])))
    if s["chargers"]:
        parts.append(_tr("Netzteil {v0}", v0=s['chargers']))
    text = _tr("Ladekurve: ") + " · ".join(parts)
    if s["accuracy"] is not None:
        text += _tr(" · Lade-Schätzung ±{v0} %", v0=str(s['accuracy']).replace('.', ','))
    return text


def routine(model: Optional[Dict[str, Any]], when: Optional[datetime] = None) -> Dict[str, float]:
    """Gewohnte Schlafens- und Aufstehzeit für den heutigen Abend (Stunden; nach Mitternacht > 24)."""
    when = when or datetime.now()
    r = (model or {}).get("routine") or {}
    evening = when if when.hour >= 12 else datetime.fromtimestamp(when.timestamp() - 86400)
    weekend_night = evening.weekday() >= 4
    morning_weekend = (evening.weekday() + 1) % 7 >= 5
    bed = r.get("bed_we" if weekend_night else "bed_wd") or r.get("bed_wd") or r.get("bed_we") or 23.0
    wake = r.get("wake_we" if morning_weekend else "wake_wd") or r.get("wake_wd") or r.get("wake_we") or 7.0
    return {"bed": bed, "wake": wake, "learned": bool(r.get("bed_wd") or r.get("bed_we"))}
