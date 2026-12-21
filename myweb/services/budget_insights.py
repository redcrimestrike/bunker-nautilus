"""Haushaltsbuch – Analysen: Hochrechnung, Vergleiche, Fixkosten, Auffälliges, Verlauf und verständliche Hinweise.

Alles wird aus der Tabelle „expenses“ berechnet – nichts verlässt den Pi.
"""
import csv
import io
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import config
from database import get_db
from services import budget

try:                                    # öffentliche Fassung: zweisprachig
    from services.i18n import t as _tr
except ImportError:                     # private Fassung: nur Deutsch
    def _tr(text: str, **values: Any) -> str:
        return text.format(**values) if values else text

def _en() -> bool:
    try:
        from services.i18n import lang
        return lang() == "en"
    except Exception:
        return False


WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
WEEKDAYS_LONG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _months_back(first: date, n: int) -> date:
    y, m = first.year, first.month - n
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1)


def _next_month(first: date) -> date:
    return (first.replace(day=28) + timedelta(days=4)).replace(day=1)


def _rows(since: date, until: date) -> List[Dict[str, Any]]:
    with get_db() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, cents, kind, category, note, day FROM expenses WHERE day >= ? AND day < ? ORDER BY day, id",
            (since.isoformat(), until.isoformat()))]


def _label(first: date) -> str:
    return f"{_tr(budget.MONTHS[first.month - 1])} {first.year}"


def _short(first: date) -> str:
    return _tr(budget.MONTHS[first.month - 1])[:3]


def note_key(note: str) -> str:
    """Erkennungswort eines Eintrags: das erste richtige Wort, ohne Zahlen („Billa 12“ → „billa“)."""
    words = re.findall(r"[a-zäöüß][a-zäöüß&\-]{2,}", (note or "").lower())
    return words[0] if words else ""


# ---------- Lernen: Kategorie aus früheren Einträgen ----------

def learned_category(note: str) -> Optional[str]:
    """Hast Du denselben Laden/dasselbe Wort schon einmal eingetragen (oder korrigiert), gilt diese Kategorie wieder."""
    key = note_key(note)
    if not key:
        return None
    try:
        with get_db() as conn:
            rows = conn.execute("SELECT category, note FROM expenses WHERE kind = 'aus' AND lower(note) LIKE ? "
                                "ORDER BY day DESC, id DESC LIMIT 30", (f"%{key}%",)).fetchall()
    except Exception:
        return None
    cats = Counter(r["category"] for r in rows if note_key(r["note"]) == key)
    if not cats:
        return None
    best, n = cats.most_common(1)[0]
    return best if n >= max(1, round(sum(cats.values()) * 0.6)) else None


# ---------- Fixkosten / Abos ----------

def recurring(today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Was in mindestens 3 der letzten 4 Monate mit ähnlichem Betrag vorkam (±20 %)."""
    today = today or date.today()
    first = today.replace(day=1)
    since = _months_back(first, 4)
    by_key: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for e in _rows(since, _next_month(first)):
        if e["kind"] != "aus":
            continue
        key = note_key(e["note"])
        if key:
            by_key[key][e["day"][:7]].append(e)
    out = []
    for key, months in by_key.items():
        if len(months) < 3:
            continue
        amounts = [sum(x["cents"] for x in items) for items in months.values()]
        med = statistics.median(amounts)
        if med <= 0 or any(abs(a - med) > med * 0.2 for a in amounts):
            continue
        last = max(e["day"] for items in months.values() for e in items)
        sample = next(iter(months.values()))[-1]
        this_month = today.strftime("%Y-%m") in months
        out.append({"name": sample["note"] or _tr(sample["category"]), "category": _tr(sample["category"]),
                    "icon": budget.ICONS.get(sample["category"], "🏷️"), "cents": int(med), "euro": budget.euro(int(med)),
                    "months": len(months), "last": last, "paid_this_month": this_month})
    out.sort(key=lambda r: -r["cents"])
    return out


# ---------- Monatsanalyse ----------

def insights(month: Optional[str] = None, today: Optional[date] = None) -> Dict[str, Any]:
    today = today or date.today()
    month = month or today.strftime("%Y-%m")
    first, nxt = budget._month_bounds(month)
    current = month == today.strftime("%Y-%m")
    if first > today:
        raise budget.BudgetError(_tr("Dieser Monat liegt in der Zukunft."))
    days_in = (nxt - first).days
    days_gone = today.day if current else days_in
    rows = _rows(first, nxt)
    out_rows = [e for e in rows if e["kind"] == "aus"]
    spent = sum(e["cents"] for e in out_rows)
    income = sum(e["cents"] for e in rows if e["kind"] == "ein")

    # Durchschnitt der drei Monate davor (ganze Monate) – für faire Vergleiche
    hist_first = _months_back(first, 3)
    hist = [e for e in _rows(hist_first, first) if e["kind"] == "aus"]
    hist_months = len({e["day"][:7] for e in hist}) or 0
    avg_month = round(sum(e["cents"] for e in hist) / hist_months) if hist_months else 0
    hist_cat: Dict[str, int] = defaultdict(int)          # ganze Vormonate
    hist_cat_part: Dict[str, int] = defaultdict(int)     # Vormonate nur bis zum selben Tag – fairer Vergleich mitten im Monat
    for e in hist:
        hist_cat[e["category"]] += e["cents"]
        if int(e["day"][8:10]) <= days_gone:
            hist_cat_part[e["category"]] += e["cents"]

    # Hochrechnung: Fixkosten zählen einmal, der Rest wird aufs Monatsende hochgerechnet
    fixed_keys = {note_key(r["name"]) for r in recurring(today)} if current else set()
    fixed_now = sum(e["cents"] for e in out_rows if note_key(e["note"]) in fixed_keys)
    variable = spent - fixed_now
    forecast = spent if not current else round(fixed_now + variable / max(days_gone, 1) * days_in)
    limit = round(config.BUDGET_LIMIT * 100)
    pace = None
    if limit:
        expected = round(limit * days_gone / days_in)
        left = limit - spent
        days_left = max(days_in - days_gone, 0) + (1 if current else 0)
        pace = {"limit": limit, "expected": expected, "ahead": spent - expected,
                "per_day_left": round(left / days_left) if current and days_left and left > 0 else 0,
                "forecast_over": forecast - limit, "percent": round(spent * 100 / limit)}

    # Kategorien mit Vergleich zum Durchschnitt
    by_cat: Dict[str, int] = defaultdict(int)
    for e in out_rows:
        by_cat[e["category"]] += e["cents"]
    cats = []
    for name, cents in sorted(by_cat.items(), key=lambda x: -x[1]):
        avg = round(hist_cat.get(name, 0) / hist_months) if hist_months else 0
        # mitten im Monat mit dem vergleichen, was in den Vormonaten bis zum selben Tag ausgegeben war
        avg_part = (round(hist_cat_part.get(name, 0) / hist_months) if hist_months else 0) if current else avg
        change = round((cents - avg_part) * 100 / avg_part) if avg_part else None
        cats.append({"name": _tr(name), "key": name, "icon": budget.ICONS.get(name, "🏷️"), "cents": cents,
                     "euro": budget.euro(cents), "percent": round(cents * 100 / spent) if spent else 0,
                     "avg": avg, "avg_euro": budget.euro(avg) if avg else "", "change": change,
                     "count": sum(1 for e in out_rows if e["category"] == name)})

    # Wochentage (Durchschnitt pro Tag dieser Art im Monat)
    wd_sum = [0] * 7
    wd_days = [0] * 7
    d = first
    while d < nxt and d <= today:
        wd_days[d.weekday()] += 1
        d += timedelta(days=1)
    for e in out_rows:
        wd_sum[date.fromisoformat(e["day"]).weekday()] += e["cents"]
    weekdays = [{"label": _tr(WEEKDAYS[i]), "long": _tr(WEEKDAYS_LONG[i]),
                 "cents": round(wd_sum[i] / wd_days[i]) if wd_days[i] else 0} for i in range(7)]

    # Tag für Tag (kumuliert) für die Kurve
    daily = [0] * days_in
    for e in out_rows:
        daily[int(e["day"][8:10]) - 1] += e["cents"]
    running, cumulative = 0, []
    for i in range(days_in):
        running += daily[i]
        cumulative.append(running if (not current or i < days_gone) else None)

    # 12 Monate Verlauf
    trend = []
    for k in range(11, -1, -1):
        f = _months_back(first, k)
        rs = _rows(f, _next_month(f))
        trend.append({"label": _short(f), "month": f.strftime("%Y-%m"),
                      "out": sum(e["cents"] for e in rs if e["kind"] == "aus"),
                      "in": sum(e["cents"] for e in rs if e["kind"] == "ein")})

    # Größte Posten & Auffälliges (deutlich teurer als sonst in derselben Kategorie)
    top = sorted(out_rows, key=lambda e: -e["cents"])[:5]
    med_by_cat: Dict[str, float] = {}
    pool: Dict[str, List[int]] = defaultdict(list)
    for e in hist + out_rows:
        pool[e["category"]].append(e["cents"])
    for name, vals in pool.items():
        if len(vals) >= 4:
            med_by_cat[name] = statistics.median(vals)
    unusual = [e for e in out_rows if e["category"] in med_by_cat and e["cents"] >= max(med_by_cat[e["category"]] * 3, 2000)]
    unusual = sorted(unusual, key=lambda e: -e["cents"])[:5]

    def entry(e: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": e["id"], "note": e["note"] or _tr(e["category"]), "category": _tr(e["category"]),
                "icon": budget.ICONS.get(e["category"], "🏷️"), "euro": budget.euro(e["cents"]),
                "day": f"{e['day'][8:10]}.{e['day'][5:7]}."}

    rec = recurring(today) if current else []
    result = {
        "month": month, "label": _label(first), "current": current,
        "prev_month": _months_back(first, 1).strftime("%Y-%m"),
        "next_month": _next_month(first).strftime("%Y-%m") if _next_month(first) <= today else None,
        "spent": spent, "income": income, "balance": income - spent,
        "spent_euro": budget.euro(spent), "income_euro": budget.euro(income), "balance_euro": budget.euro(income - spent, sign=True),
        "per_day": round(spent / max(days_gone, 1)), "per_day_euro": budget.euro(round(spent / max(days_gone, 1))),
        "forecast": forecast, "forecast_euro": budget.euro(forecast),
        "avg_month": avg_month, "avg_month_euro": budget.euro(avg_month) if avg_month else "",
        "savings_rate": round((income - spent) * 100 / income) if income else None,
        "count": len(out_rows), "days_gone": days_gone, "days_in": days_in,
        "pace": pace, "categories": cats, "weekdays": weekdays, "cumulative": cumulative, "trend": trend,
        "top": [entry(e) for e in top], "unusual": [entry(e) for e in unusual],
        "recurring": rec, "recurring_total": budget.euro(sum(r["cents"] for r in rec)) if rec else "",
    }
    result["tips"] = _tips(result)
    return result


def _tips(r: Dict[str, Any]) -> List[str]:
    """Kurze, verständliche Hinweise – das Wichtigste zuerst, höchstens fünf."""
    tips: List[str] = []
    pace = r["pace"]
    if r["current"] and pace:
        if pace["forecast_over"] > 0:
            tips.append(_tr("⚠️ Bei diesem Tempo landest Du bei etwa {f} – {o} über Deinem Budget.",
                            f=r["forecast_euro"], o=budget.euro(pace["forecast_over"])))
        elif pace["ahead"] < 0:
            tips.append(_tr("✅ Du liegst {a} unter dem Plan – weiter so.", a=budget.euro(-pace["ahead"])))
        if pace["per_day_left"]:
            tips.append(_tr("💶 Bis Monatsende kannst Du noch etwa {d} pro Tag ausgeben.", d=budget.euro(pace["per_day_left"])))
    elif r["current"] and r["avg_month"] and r["spent"]:
        diff = r["forecast"] - r["avg_month"]
        if abs(diff) > r["avg_month"] * 0.1:
            tips.append(_tr("📈 Hochgerechnet gibst Du diesen Monat {d} {w} aus als im Schnitt.",
                            d=budget.euro(abs(diff)), w=_tr("mehr") if diff > 0 else _tr("weniger")))
    for c in r["categories"]:
        if c["change"] is not None and c["change"] >= 40 and c["cents"] >= 2000:
            tips.append(_tr("{i} {n}: {p} % mehr als sonst um diese Zeit.", i=c["icon"], n=c["name"], p=c["change"]))
            break
    for c in r["categories"]:
        if c["change"] is not None and c["change"] <= -40 and c["avg"] >= 2000:
            tips.append(_tr("{i} {n}: {p} % weniger als sonst – schön!", i=c["icon"], n=c["name"], p=-c["change"]))
            break
    if r["savings_rate"] is not None and r["income"]:
        tips.append(_tr("💰 Sparquote: {p} % Deiner Einnahmen bleiben übrig.", p=r["savings_rate"]) if r["savings_rate"] >= 0
                    else _tr("💸 Diesen Monat mehr ausgegeben als eingenommen ({b}).", b=r["balance_euro"]))
    if r["recurring"]:
        open_fix = [x for x in r["recurring"] if not x["paid_this_month"]]
        if open_fix:
            tips.append(_tr("🔁 Noch nicht gebucht, aber sonst jeden Monat: {n}.", n=", ".join(x["name"] for x in open_fix[:3])))
    wd = max(r["weekdays"], key=lambda w: w["cents"])
    if wd["cents"] and r["count"] >= 8:
        tips.append(_tr("📅 Am meisten gibst Du an {d}en aus (Ø {e} pro Tag).", d=wd["long"], e=budget.euro(wd["cents"])))
    return tips[:5]


# ---------- Einträge: suchen, bearbeiten, exportieren ----------

def search(query: str = "", category: str = "", limit: int = 100, month: str = "") -> List[Dict[str, Any]]:
    sql = "SELECT id, cents, kind, category, note, day FROM expenses WHERE 1=1"
    args: List[Any] = []
    if month:
        first, nxt = budget._month_bounds(month)
        sql += " AND day >= ? AND day < ?"
        args += [first.isoformat(), nxt.isoformat()]
    if query.strip():
        sql += " AND lower(note) LIKE ?"
        args.append(f"%{query.strip().lower()}%")
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY day DESC, id DESC LIMIT ?"
    args.append(max(1, min(limit, 500)))
    with get_db() as conn:
        rows = [dict(r) for r in conn.execute(sql, args)]
    for e in rows:
        e["icon"] = budget.ICONS.get(e["category"], "🏷️")
        e["category_label"] = _tr(e["category"])
        e["euro"] = budget.euro(e["cents"])
    return rows


def update(entry_id: int, amount: Any = None, category: str = "", note: Optional[str] = None,
           day: Optional[str] = None, kind: str = "") -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM expenses WHERE id = ?", (entry_id,)).fetchone()
        if not row:
            raise budget.BudgetError(_tr("Eintrag nicht gefunden"))
        cents = budget.parse_amount(amount) if amount not in (None, "") else row["cents"]
        if cents <= 0:
            raise budget.BudgetError(_tr("Der Betrag muss größer als 0 sein."))
        new_day = row["day"]
        if day:
            try:
                d = date.fromisoformat(day)
            except ValueError:
                raise budget.BudgetError(_tr("Datum bitte als JJJJ-MM-TT"))
            if d > date.today():
                raise budget.BudgetError(_tr("Das Datum liegt in der Zukunft."))
            new_day = d.isoformat()
        new_kind = kind if kind in ("aus", "ein") else row["kind"]
        new_cat = budget._known_category(category) if category.strip() else row["category"]
        new_note = (note if note is not None else row["note"]).strip()[:200]
        conn.execute("UPDATE expenses SET cents = ?, kind = ?, category = ?, note = ?, day = ? WHERE id = ?",
                     (cents, new_kind, new_cat, new_note, new_day, entry_id))
    return {"status": "ok", "message": _tr("Gespeichert ✓")}


def categories() -> List[Dict[str, str]]:
    names = [c[0] for c in budget.CATEGORIES] + [budget.OTHER[0], budget.INCOME[0]]
    with get_db() as conn:
        names += [r["category"] for r in conn.execute("SELECT DISTINCT category FROM expenses") if r["category"] not in names]
    return [{"key": n, "label": _tr(n), "icon": budget.ICONS.get(n, "🏷️")} for n in names]


def export_csv(month: Optional[str] = None) -> str:
    """Alle Einträge (oder ein Monat) als CSV für Excel/Numbers – deutsch mit Semikolon und Komma, englisch mit Komma und Punkt."""
    if month:
        first, nxt = budget._month_bounds(month)
        rows = _rows(first, nxt)
    else:
        rows = _rows(date(2000, 1, 1), date.today() + timedelta(days=1))
    buf = io.StringIO()
    en = _en()
    w = csv.writer(buf, delimiter="," if en else ";")
    w.writerow([_tr("Datum"), _tr("Art"), _tr("Kategorie"), _tr("Notiz"), _tr("Betrag (€)")])
    for e in rows:
        sign = "-" if e["kind"] == "aus" else ""
        w.writerow([e["day"], _tr("Ausgabe") if e["kind"] == "aus" else _tr("Einnahme"), _tr(e["category"]), e["note"],
                    f"{sign}{e['cents'] // 100}{'.' if en else ','}{e['cents'] % 100:02d}"])
    return "\ufeff" + buf.getvalue()           # BOM, damit Excel die Umlaute richtig liest
