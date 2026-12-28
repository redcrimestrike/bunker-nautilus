"""Fußstapfen: Standorte vom iPhone (Kurzbefehl-Automation) → häufige Orte, Besuche, Wege – und die 3D-Weltkugel.

Das iPhone schickt regelmäßig POST /location {"lat", "lon", "accuracy", "address", "city", "country"} (Adresse ermittelt
das iPhone selbst – die Koordinaten gehen an keinen fremden Dienst). Alles bleibt für immer, lässt sich aber gezielt
löschen (einzelne Punkte, ganze Tage, alle Punkte an einem Ort).

Orte werden nicht gespeichert, sondern immer aus den Punkten berechnet: Punkte im Umkreis von RADIUS Metern bilden einen
Ort. Ein Besuch = aufeinanderfolgende Punkte am selben Ort. Selbst vergebene Namen (place_names) gelten für alle Orte im
Umkreis von NAME_RADIUS um den benannten Punkt.
"""
import math
import re
import threading
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from database import get_db
from services.i18n import t as _tr
from utils import thousands, num

RADIUS = 150                  # m – Punkte so nah beieinander gehören zum selben Ort
NAME_RADIUS = 200             # m – ein Name gilt für Orte in diesem Umkreis
VISIT_GAP = timedelta(hours=3)          # längere Lücke = neuer Besuch
POINT_TIME_MAX = timedelta(minutes=90)  # so viel Zeit zählt höchstens pro Punkt (bis zum nächsten)
MIN_VISITS, MIN_MINUTES = 2, 45         # ab hier ist es ein „Ort“ (sonst nur Durchreise)
TRAIL_MAX = 6000              # so viele Punkte höchstens für die Spur auf der Weltkugel
JUMP_KM = 300                 # größerer Sprung (Flug) = Spur unterbrechen

_lock = threading.Lock()
_cache: Dict[str, Any] = {"key": None, "data": None}


class PlaceError(ValueError):
    pass


# ---------- Hilfen ----------

def _num(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace("−", "-").replace(" ", "")
    if t.count(",") == 1 and "." not in t:
        t = t.replace(",", ".")            # deutsches iPhone: „48,2082“
    try:
        return float(t)
    except ValueError:
        return None


def km(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def _clean(v: Any, n: int = 160) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _parse_ts(v: Any) -> datetime:
    now = datetime.now().astimezone()
    if not v:
        return now
    try:
        ts = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except ValueError:
        raise PlaceError(_tr("Zeit bitte als ISO-Datum (JJJJ-MM-TTTHH:MM), oder weglassen."))
    ts = ts if ts.tzinfo else ts.astimezone()
    if ts > now + timedelta(minutes=5):
        raise PlaceError(_tr("Die Zeit liegt in der Zukunft."))
    return ts.astimezone()


# ---------- Speichern ----------

def add(data: Dict[str, Any], source: str = "iphone") -> Dict[str, Any]:
    """Einen Standort speichern. Akzeptiert lat/lon (auch „48,2“), oder "location": "48.2, 16.3"."""
    if not isinstance(data, dict):
        raise PlaceError(_tr("Bitte ein JSON-Objekt mit lat und lon schicken."))
    lat, lon = _num(data.get("lat", data.get("latitude"))), _num(data.get("lon", data.get("lng", data.get("longitude"))))
    if (lat is None or lon is None) and data.get("location"):
        parts = re.findall(r"-?\d+(?:[.,]\d+)?", str(data["location"]))
        if len(parts) >= 2:
            lat, lon = _num(parts[0]), _num(parts[1])
    if lat is None or lon is None:
        raise PlaceError(_tr("lat und lon fehlen (Breiten- und Längengrad)."))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        raise PlaceError(_tr("Die Koordinaten sind ungültig."))
    acc = _num(data.get("accuracy", data.get("acc")))
    ts = _parse_ts(data.get("ts") or data.get("time"))
    street = _clean(data.get("address") or data.get("street"))
    city, country = _clean(data.get("city"), 80), _clean(data.get("country"), 60)
    with _lock, get_db() as conn:
        last = conn.execute("SELECT ts, lat, lon FROM locations ORDER BY ts DESC, id DESC LIMIT 1").fetchone()
        if last:
            gap = abs((datetime.fromisoformat(last["ts"]) - ts).total_seconds())
            if gap < 45 and km(last["lat"], last["lon"], lat, lon) < 0.02:
                return {"status": "ok", "skipped": True, "message": _tr("📍 Schon gespeichert (gerade eben, gleicher Ort).")}
        cur = conn.execute("INSERT INTO locations (ts, lat, lon, acc, address, city, country, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (ts.isoformat(timespec="seconds"), round(lat, 6), round(lon, 6), acc, street, city, country, source[:20]))
        new_id = cur.lastrowid
    st = state()
    here = st["last"]["place"] if st.get("last") else None
    return {"status": "ok", "id": new_id, "message": _tr("📍 Gespeichert{v0}.", v0=' – ' + here if here else '')}


# ---------- Orte berechnen ----------

def _points() -> List[Dict[str, Any]]:
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT id, ts, lat, lon, acc, address, city, country FROM locations ORDER BY ts, id")]


def _names() -> List[Dict[str, Any]]:
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT id, name, lat, lon FROM place_names ORDER BY id")]


def _cache_key() -> Tuple:
    with get_db() as conn:
        a = conn.execute("SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m, COALESCE(MIN(id), 0) AS lo FROM locations").fetchone()
        b = conn.execute("SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m, COALESCE(GROUP_CONCAT(name, '|'), '') AS s FROM place_names").fetchone()
    return (a["n"], a["m"], a["lo"], b["n"], b["m"], b["s"], date.today().isoformat())


def _cluster(points: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Gierige Gruppierung über ein Raster (schnell genug auch für viele tausend Punkte am Pi)."""
    cell = RADIUS / 111_000 * 1.5
    grid: Dict[Tuple[int, int], List[int]] = {}
    clusters: List[Dict[str, Any]] = []
    for p in points:
        gx, gy = int(math.floor(p["lat"] / cell)), int(math.floor(p["lon"] / cell))
        best, best_d = None, None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for ci in grid.get((gx + dx, gy + dy), ()):
                    c = clusters[ci]
                    d = km(c["lat"], c["lon"], p["lat"], p["lon"]) * 1000
                    if d <= RADIUS and (best_d is None or d < best_d):
                        best, best_d = ci, d
        if best is None:
            clusters.append({"lat": p["lat"], "lon": p["lon"], "n": 1, "points": [p]})
            grid.setdefault((gx, gy), []).append(len(clusters) - 1)
            p["_c"] = len(clusters) - 1
        else:
            c = clusters[best]
            c["n"] += 1
            c["lat"] += (p["lat"] - c["lat"]) / c["n"]          # Mittelpunkt wandert mit
            c["lon"] += (p["lon"] - c["lon"]) / c["n"]
            c["points"].append(p)
            p["_c"] = best
    return clusters


def _km(v: float) -> str:
    return (num(v) if v < 100 else thousands(round(v))) + " km"


def _fmt_h(minutes: float) -> str:
    if minutes < 60:
        return _tr("{v0} Min", v0=int(round(minutes)))
    h = minutes / 60
    return f"{num(h, 1)} h" if h < 10 else f"{int(round(h))} h"


def compute() -> Dict[str, Any]:
    """Orte, Besuche, Spur – zwischengespeichert, bis neue Punkte oder Namen dazukommen."""
    key = _cache_key()
    if _cache["key"] == key:
        return _cache["data"]
    points = _points()
    names = _names()
    clusters = _cluster(points)
    for i, p in enumerate(points):
        p["_dt"] = datetime.fromisoformat(p["ts"])
    # Zeit je Punkt (bis zum nächsten, höchstens POINT_TIME_MAX) und Besuche
    for c in clusters:
        c.update(visits=0, minutes=0.0, first=None, last=None, night=0, visit_list=[])
    prev_c = None
    for i, p in enumerate(points):
        c = clusters[p["_c"]]
        nxt = points[i + 1]["_dt"] if i + 1 < len(points) else None
        span = min(nxt - p["_dt"], POINT_TIME_MAX) if nxt else timedelta(minutes=15)
        c["minutes"] += max(span.total_seconds(), 0) / 60
        c["first"] = c["first"] or p["ts"]
        c["last"] = p["ts"]
        if p["_dt"].hour >= 22 or p["_dt"].hour < 6:
            c["night"] += 1
        new_visit = prev_c != p["_c"] or (i and p["_dt"] - points[i - 1]["_dt"] > VISIT_GAP)
        if new_visit:
            c["visits"] += 1
            c["visit_list"].append([p["ts"], p["ts"]])
        else:
            c["visit_list"][-1][1] = p["ts"]
        prev_c = p["_c"]
    # Namen und Ort-Status
    places = []
    for idx, c in enumerate(clusters):
        named = None
        for nm in names:
            d = km(nm["lat"], nm["lon"], c["lat"], c["lon"]) * 1000
            if d <= NAME_RADIUS and (named is None or d < named[1]):
                named = (nm, d)
        streets = Counter(p["address"] for p in c["points"] if p["address"])
        cities = Counter(p["city"] for p in c["points"] if p["city"])
        city = cities.most_common(1)[0][0] if cities else ""
        auto = (streets.most_common(1)[0][0] + (f", {city}" if city else "")) if streets else city
        c.update(idx=idx, key=f"{c['lat']:.4f},{c['lon']:.4f}", name_id=named[0]["id"] if named else None,
                 name=named[0]["name"] if named else auto, named=bool(named), city=city,
                 is_place=c["visits"] >= MIN_VISITS or c["minutes"] >= MIN_MINUTES)
        if c["is_place"]:
            places.append(c)
    # Zuhause erraten, falls nicht benannt: die meisten Nachtpunkte
    if places and not any(p["named"] and p["name"].lower() == "zuhause" for p in places):
        home = max(places, key=lambda p: (p["night"], p["minutes"]))
        if home["night"] >= 3 and not home["named"]:
            home["name"], home["home_guess"] = _tr("Zuhause (vermutlich)"), True
    places.sort(key=lambda p: (-p["visits"], -p["minutes"]))
    for n, p in enumerate(places, start=1):
        if not p["name"]:
            p["name"] = f"Ort {n}"
    data = {"points": points, "clusters": clusters, "places": places, "names": names}
    _cache.update(key=key, data=data)
    return data


def _place_of(p: Dict[str, Any], data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    c = data["clusters"][p["_c"]]
    return c if c["is_place"] else None


def _label(p: Dict[str, Any], data: Dict[str, Any]) -> str:
    c = _place_of(p, data)
    if c:
        return c["name"]
    return p["address"] + (f", {p['city']}" if p["city"] and p["address"] else p["city"]) if (p["address"] or p["city"]) else "unterwegs"


# ---------- Auswertungen ----------

def _ago(ts: str) -> str:
    sec = (datetime.now().astimezone() - datetime.fromisoformat(ts)).total_seconds()
    if sec < 90:
        return _tr("gerade eben")
    if sec < 3600:
        return _tr("vor {v0} Min", v0=int(sec // 60))
    if sec < 86400:
        return _tr("vor {v0} Std", v0=int(sec // 3600))
    days = int(sec // 86400)
    return _tr("vor 1 Tag") if days == 1 else _tr("vor {v0} Tagen", v0=days)


def day_stats(day: date, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    data = data or compute()
    pts = [p for p in data["points"] if p["_dt"].date() == day]
    dist, by_place = 0.0, Counter()
    for i, p in enumerate(pts):
        if i and p["_dt"] - pts[i - 1]["_dt"] < VISIT_GAP:
            d = km(pts[i - 1]["lat"], pts[i - 1]["lon"], p["lat"], p["lon"])
            if d < JUMP_KM:
                dist += d
        c = _place_of(p, data)
        nxt = pts[i + 1]["_dt"] if i + 1 < len(pts) else None
        span = min(nxt - p["_dt"], POINT_TIME_MAX) if nxt else timedelta(minutes=15)
        by_place[c["name"] if c else "unterwegs"] += span.total_seconds() / 60
    return {"day": day.isoformat(), "points": len(pts), "km": round(dist, 1),
            "places": [{"name": n, "minutes": round(m), "label": _fmt_h(m)} for n, m in by_place.most_common() if n != "unterwegs"],
            "on_the_road": round(by_place.get("unterwegs", 0))}


def state() -> Dict[str, Any]:
    data = compute()
    pts = data["points"]
    if not pts:
        return {"configured": False, "count": 0, "places": [], "last": None}
    last = pts[-1]
    week_ago = (datetime.now().astimezone() - timedelta(days=7)).isoformat()
    new = [p for p in data["places"] if p["first"] >= week_ago]
    return {"configured": True, "count": len(pts), "first": pts[0]["ts"][:10],
            "last": {"place": _label(last, data), "ago": _ago(last["ts"]), "ts": last["ts"], "lat": last["lat"], "lon": last["lon"]},
            "places": [{"key": p["key"], "name": p["name"], "visits": p["visits"], "hours": _fmt_h(p["minutes"]),
                        "named": p["named"], "lat": round(p["lat"], 5), "lon": round(p["lon"], 5)} for p in data["places"][:50]],
            "place_count": len(data["places"]), "new_this_week": [p["name"] for p in new][:5],
            "today": day_stats(date.today(), data), "countries": sorted({p["country"] for p in pts if p["country"]})}


def globe() -> Dict[str, Any]:
    """Daten für die Weltkugel: Orte (Kugeln), Spur (Linien), letzter Standort."""
    data = compute()
    pts = data["points"]
    step = max(1, math.ceil(len(pts) / TRAIL_MAX))
    paths, cur = [], []
    for i in range(0, len(pts), step):
        p = pts[i]
        if cur:
            q = cur[-1]
            if km(q[0], q[1], p["lat"], p["lon"]) > JUMP_KM or p["_dt"] - q[2] > timedelta(days=2):
                if len(cur) > 1:
                    paths.append([[a, b] for a, b, _ in cur])
                cur = []
        cur.append((p["lat"], p["lon"], p["_dt"]))
    if len(cur) > 1:
        paths.append([[a, b] for a, b, _ in cur])
    top = max((p["visits"] for p in data["places"]), default=1)
    return {"places": [{"key": p["key"], "name": p["name"], "lat": p["lat"], "lon": p["lon"], "visits": p["visits"],
                        "hours": _fmt_h(p["minutes"]), "first": p["first"][:10], "last": p["last"][:10],
                        "home": p["name"].lower().startswith("zuhause"), "named": p["named"],
                        "size": round(math.sqrt(p["visits"] / top), 3)} for p in data["places"]],
            "paths": paths, "last": state().get("last"), "count": len(pts)}


def days(limit: int = 60) -> List[Dict[str, Any]]:
    data = compute()
    by: Dict[str, int] = Counter(p["ts"][:10] for p in data["points"])
    return [{"day": d, "points": n} for d, n in sorted(by.items(), reverse=True)[:limit]]


def points_of(day: Optional[str] = None, place: Optional[str] = None) -> List[Dict[str, Any]]:
    data = compute()
    out = []
    for p in reversed(data["points"]):
        if day and p["ts"][:10] != day:
            continue
        if place and data["clusters"][p["_c"]]["key"] != place:
            continue
        out.append({"id": p["id"], "ts": p["ts"], "time": p["ts"][11:16], "day": p["ts"][:10], "place": _label(p, data),
                    "lat": p["lat"], "lon": p["lon"]})
        if len(out) >= 500:
            break
    return out


# ---------- Löschen & Benennen ----------

def delete(ids: Optional[List[int]] = None, day: Optional[str] = None, place: Optional[str] = None) -> Dict[str, Any]:
    if ids:
        targets = [int(i) for i in ids if str(i).isdigit()][:5000]
    elif day:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise PlaceError(_tr("Tag bitte als JJJJ-MM-TT."))
        targets = [p["id"] for p in compute()["points"] if p["ts"][:10] == day]
    elif place:
        data = compute()
        targets = [p["id"] for p in data["points"] if data["clusters"][p["_c"]]["key"] == place]
    else:
        raise PlaceError(_tr("Was soll gelöscht werden? (Punkte, ein Tag oder ein Ort)"))
    if not targets:
        return {"status": "ok", "deleted": 0, "message": _tr("Nichts zu löschen.")}
    with _lock, get_db() as conn:
        n = 0
        for i in range(0, len(targets), 500):
            chunk = targets[i:i + 500]
            n += conn.execute(f"DELETE FROM locations WHERE id IN ({','.join('?' * len(chunk))})", chunk).rowcount
    return {"status": "ok", "deleted": n, "message": _tr("🗑️ {n} {v1} gelöscht.", n=n, v1=_tr('Punkt') if n == 1 else _tr('Punkte'))}


def name_place(name: str, place: Optional[str] = None, lat: Any = None, lon: Any = None) -> Dict[str, Any]:
    """Ort benennen – einen berechneten Ort (place = Schlüssel), Koordinaten oder (ohne Angabe) den letzten Standort."""
    name = _clean(name, 60)
    if not name:
        raise PlaceError(_tr("Wie soll der Ort heißen?"))
    note = ""
    if place:
        c = next((c for c in compute()["clusters"] if c["key"] == place), None)
        if not c:
            raise PlaceError(_tr("Diesen Ort gibt es nicht (mehr)."))
        la, lo = c["lat"], c["lon"]
    elif lat is not None and lon is not None:
        la, lo = _num(lat), _num(lon)
        if la is None or lo is None:
            raise PlaceError(_tr("Koordinaten ungültig."))
    else:
        pts = compute()["points"]
        if not pts:
            raise PlaceError(_tr("Noch kein Standort gespeichert – erst die Standort-Automation am iPhone einrichten."))
        la, lo = pts[-1]["lat"], pts[-1]["lon"]
        age = (datetime.now().astimezone() - pts[-1]["_dt"]).total_seconds()
        if age > 2 * 3600:
            note = _tr(" (Achtung: der letzte Standort ist {v0} – benannt wurde dieser.)", v0=_ago(pts[-1]['ts']))
    with _lock, get_db() as conn:
        # ein vorhandener Name ganz in der Nähe wird ersetzt, statt doppelt zu stehen
        for nm in conn.execute("SELECT id, lat, lon FROM place_names").fetchall():
            if km(nm["lat"], nm["lon"], la, lo) * 1000 <= NAME_RADIUS:
                conn.execute("DELETE FROM place_names WHERE id = ?", (nm["id"],))
        conn.execute("INSERT INTO place_names (name, lat, lon, created_at) VALUES (?, ?, ?, ?)",
                     (name, round(la, 6), round(lo, 6), datetime.now().astimezone().isoformat(timespec="seconds")))
    return {"status": "ok", "message": _tr("📍 Ort benannt: {name}{note}", name=name, note=note)}


def unname(place: str) -> Dict[str, Any]:
    c = next((c for c in compute()["clusters"] if c["key"] == place), None)
    if not c or not c.get("name_id"):
        raise PlaceError(_tr("Dieser Ort hat keinen eigenen Namen."))
    with _lock, get_db() as conn:
        conn.execute("DELETE FROM place_names WHERE id = ?", (c["name_id"],))
    return {"status": "ok", "message": _tr("Name entfernt.")}


# ---------- Texte (Kurzbefehle, Berichte) ----------

def text() -> str:
    """BIG GET „📍 Wo war ich?“"""
    st = state()
    if not st["configured"]:
        return (_tr("📍 Noch keine Standorte. Richte am iPhone die Automation „Standort an den Pi“ ein – Anleitung auf der Seite 🌍 Fußstapfen (Dashboard → Geräte)."))
    out = [_tr("📍 Zuletzt: {v0} ({v1})", v0=st['last']['place'], v1=st['last']['ago'])]
    t = st["today"]
    if t["points"]:
        parts = [f"{p['name']} {p['label']}" for p in t["places"][:4]]
        out.append(_tr("Heute: ") + (" · ".join(parts) if parts else _tr("nur unterwegs")) + (f" · {_km(t['km'])}" if t["km"] >= 0.5 else ""))
    y = day_stats(date.today() - timedelta(days=1))
    if y["points"]:
        out.append(_tr("Gestern: ") + (" · ".join(f"{p['name']} {p['label']}" for p in y["places"][:3]) or "unterwegs")
                   + (f" · {_km(y['km'])}" if y["km"] >= 0.5 else ""))
    if st["places"]:
        out.append(_tr("\n🏆 Häufigste Orte:\n") + "\n".join(f"{i}. {p['name']} – {p['visits']} Besuche, {p['hours']}"
                                                       for i, p in enumerate(st["places"][:5], start=1)))
    if st["new_this_week"]:
        out.append(_tr("✨ Neu entdeckt diese Woche: ") + ", ".join(st["new_this_week"]))
    out.append(_tr("\n🌍 {v0} Fußstapfen seit {v1}.{v2}.{v3} · {v4} Orte", v0=st['count'], v1=st['first'][8:10], v2=st['first'][5:7], v3=st['first'][:4], v4=st['place_count'])
               + (f" · {len(st['countries'])} {'Land' if len(st['countries']) == 1 else 'Länder'}" if st["countries"] else ""))
    return "\n".join(out)


def report_line(day: Optional[date] = None) -> Optional[str]:
    """Eine Zeile für Berichte: wo war ich an diesem Tag (Standard: gestern)."""
    day = day or date.today() - timedelta(days=1)
    try:
        s = day_stats(day)
    except Exception:
        return None
    if not s["points"]:
        return None
    parts = [f"{p['name']} {p['label']}" for p in s["places"][:3]]
    return "📍 " + (" · ".join(parts) if parts else "unterwegs") + (f" · {_km(s['km'])}" if s["km"] >= 0.5 else "")


def last_line() -> Optional[str]:
    try:
        st = state()
    except Exception:
        return None
    return f"📍 {st['last']['place']} ({st['last']['ago']})" if st.get("last") else None
