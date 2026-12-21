"""Werbeblocker (Pi-hole v6) – Statistik, Pausieren und Ausfall-Wächter für Bunker Nautilus.

Pi-hole läuft als eigenes Programm auf demselben Pi (Installation: docs/Werbeblocker-Anleitung.md).
Bunker Nautilus spricht über die Pi-hole-API (v6) mit ihm:
  POST /api/auth {"password": …}        → Sitzung (sid), wird wiederverwendet
  GET  /api/stats/summary               → Anfragen, geblockt, Prozent, Geräte, Listengröße
  GET  /api/stats/top_domains?blocked=true&count=5
  GET/POST /api/dns/blocking            → an/aus/pausiert (mit Timer)
Zugang: MYWEB_PIHOLE_PASSWORD = App-Passwort aus Pi-hole (Einstellungen → Web interface / API).
"""
import json
import logging
import socket
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

import config
from database import meta_get, meta_set
from services.cache import TTLCache
from services.notify import HIGH, LOW, NORMAL, notify
from utils import num, thousands
from services.i18n import t as _tr

log = logging.getLogger("myweb")

_lock = threading.Lock()
_sid: Dict[str, Any] = {"sid": None, "until": 0.0}
CHECK_EVERY = 300          # Wächter: alle 5 Minuten prüfen
FAILS_BEFORE_ALERT = 2     # so oft hintereinander gescheitert → Push
_watch = {"last": 0.0, "fails": 0}


class PiholeError(RuntimeError):
    pass


def configured() -> bool:
    return bool(config.PIHOLE_URL)


def _url(path: str) -> str:
    return config.PIHOLE_URL.rstrip("/") + path


def _raw(method: str, path: str, body: Optional[Dict[str, Any]] = None, sid: Optional[str] = None,
         timeout: float = 6) -> Any:
    headers = {"Accept": "application/json", "User-Agent": "BunkerNautilus"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if sid:
        headers["X-FTL-SID"] = sid
    req = urllib.request.Request(_url(path), data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw or b"{}")


def _login() -> Optional[str]:
    """Sitzung holen (bzw. die gemerkte wiederverwenden). Ohne Passwort: Pi-hole ohne Anmeldung."""
    if not config.PIHOLE_PASSWORD:
        return None
    with _lock:
        if _sid["sid"] and time.time() < _sid["until"]:
            return _sid["sid"]
        try:
            data = _raw("POST", "/api/auth", {"password": config.PIHOLE_PASSWORD})
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 401):
                raise PiholeError(_tr("Pi-hole lehnt das Passwort ab – MYWEB_PIHOLE_PASSWORD prüfen (App-Passwort)."))
            if exc.code == 429:
                raise PiholeError(_tr("Pi-hole: zu viele Anmeldungen gerade – gleich nochmal versuchen."))
            raise PiholeError(_tr("Pi-hole antwortet mit Fehler {v0}.", v0=exc.code))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PiholeError(_tr("Pi-hole nicht erreichbar ({v0}) – läuft er? Im Nautilus-Terminal: „pihole status“.", v0=getattr(exc, 'reason', exc)))
        session = data.get("session") or {}
        if not session.get("valid"):
            raise PiholeError(_tr("Pi-hole lehnt das Passwort ab – MYWEB_PIHOLE_PASSWORD prüfen (App-Passwort)."))
        # etwas vor Ablauf erneuern; Pi-hole verlängert die Gültigkeit bei jeder Nutzung
        _sid["sid"] = session.get("sid")
        _sid["until"] = time.time() + max(60, int(session.get("validity") or 1800) - 120)
        return _sid["sid"]


def _api(method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
    """API-Aufruf mit Anmeldung; bei abgelaufener Sitzung einmal neu anmelden."""
    if not configured():
        raise PiholeError(_tr("Der Werbeblocker ist noch nicht eingerichtet (MYWEB_PIHOLE_URL)."))
    for attempt in range(2):
        sid = _login()
        try:
            return _raw(method, path, body, sid)
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and attempt == 0:
                with _lock:
                    _sid["sid"] = None          # Sitzung abgelaufen → neu anmelden
                continue
            if exc.code == 403:
                raise PiholeError(_tr("Pi-hole erlaubt das mit dem App-Passwort nicht – in Pi-hole unter Einstellungen → Alle Einstellungen → webserver.api.app_sudo einschalten."))
            raise PiholeError(_tr("Pi-hole antwortet mit Fehler {v0}.", v0=exc.code))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PiholeError(_tr("Pi-hole nicht erreichbar ({v0}) – läuft er? Im Nautilus-Terminal: „pihole status“.", v0=getattr(exc, 'reason', exc)))
    raise PiholeError(_tr("Pi-hole: Anmeldung fehlgeschlagen."))


# ---------- Status ----------

def _load() -> Dict[str, Any]:
    summary = _api("GET", "/api/stats/summary")
    blocking = _api("GET", "/api/dns/blocking")
    try:
        top = _api("GET", "/api/stats/top_domains?blocked=true&count=5").get("domains") or []
    except PiholeError:
        top = []
    q = summary.get("queries") or {}
    return {
        "queries": int(q.get("total") or 0),
        "blocked": int(q.get("blocked") or 0),
        "percent": float(q.get("percent_blocked") or 0.0),
        "clients": int((summary.get("clients") or {}).get("active") or 0),
        "list_size": int((summary.get("gravity") or {}).get("domains_being_blocked") or 0),
        "blocking": blocking.get("blocking"),           # "enabled" / "disabled" / "failed" / "unknown"
        "timer": blocking.get("timer"),                 # Sekunden bis zum Wiedereinschalten (bei Pause)
        "top": [{"domain": d.get("domain", "?"), "count": int(d.get("count") or 0)} for d in top][:5],
    }


_cache = TTLCache(60, _load, "Werbeblocker")


def status() -> Dict[str, Any]:
    """Für Dashboard & Co. – nie eine Ausnahme, stattdessen "error"."""
    if not configured():
        return {"configured": False}
    data = _cache.get()
    err = _cache.error
    if err and err.startswith("PiholeError: "):
        err = err.split(": ", 1)[1]
    base = config.PIHOLE_URL.rstrip("/")
    # Läuft Pi-hole auf demselben Pi (127.0.0.1/localhost), baut das Dashboard den Link selbst aus der
    # Adresse, unter der Nautilus gerade geöffnet ist – 127.0.0.1 wäre am iPhone das iPhone selbst.
    local = any(h in base for h in ("://127.0.0.1", "://localhost"))
    result = {"configured": True, "error": err, "admin_url": base + "/admin/", "local": local,
              "port": base.rsplit(":", 1)[1] if base.count(":") >= 2 else ""}
    if data:
        result.update(data)
        state = data.get("blocking")
        result["state"] = "aktiv" if state == "enabled" else "pausiert" if state == "disabled" and data.get("timer") \
            else "aus" if state == "disabled" else "unbekannt"
    else:
        result["state"] = "fehler"
    return result


def set_blocking(enabled: bool, minutes: Optional[int] = None) -> Dict[str, Any]:
    body: Dict[str, Any] = {"blocking": enabled}
    if not enabled and minutes:
        body["timer"] = int(minutes) * 60
    _api("POST", "/api/dns/blocking", body)
    _cache._attempted = False            # gleich frisch laden
    if enabled:
        return {"status": "ok", "message": _tr("🛡️ Werbeblocker ist wieder aktiv.")}
    if minutes:
        return {"status": "ok", "message": _tr("⏸️ Werbeblocker für {minutes} Minuten pausiert – danach geht er von selbst wieder an.", minutes=minutes)}
    return {"status": "ok", "message": _tr("⏸️ Werbeblocker ist aus (bis Du ihn wieder einschaltest).")}


def _k(n: int) -> str:
    """12345 → "12.345"."""
    return thousands(n)


def status_text() -> str:
    s = status()
    if not s.get("configured"):
        return _tr("Der Werbeblocker ist noch nicht eingerichtet (siehe Anleitung, MYWEB_PIHOLE_URL in der .env).")
    if s["state"] == "fehler":
        return _tr("⚠️ Werbeblocker: {v0}", v0=s.get('error') or _tr('nicht erreichbar'))
    label = _tr({"aktiv": "🛡️ aktiv", "pausiert": "⏸️ pausiert", "aus": "⏹️ aus"}.get(s["state"], s["state"]))
    lines = [_tr("Werbeblocker {label}", label=label) + (_tr(" (noch {v0} Min)", v0=round((s.get('timer') or 0) / 60)) if s["state"] == "pausiert" else "")]
    lines.append(_tr("Heute: {v0} von {v1} Anfragen geblockt ({v2} %)", v0=_k(s['blocked']), v1=_k(s['queries']), v2=num(s['percent'])))
    lines.append(_tr("{v0} {v1} · Sperrliste mit {v2} Adressen", v0=s['clients'], v1=_tr('Gerät') if s['clients'] == 1 else _tr('Geräte'), v2=_k(s['list_size'])))
    if s.get("top"):
        lines.append(_tr("Am häufigsten geblockt: ") + ", ".join(f"{t['domain']} ({t['count']})" for t in s["top"][:3]))
    return "\n".join(lines)


# ---------- Wächter: blockt er noch? ----------

def dns_ok(host: str = "127.0.0.1", name: str = "example.com", timeout: float = 3) -> bool:
    """Kleine DNS-Anfrage direkt an Pi-hole (Port 53) – antwortet er überhaupt?"""
    qid = int(time.time() * 1000) & 0xFFFF
    packet = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    packet += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, (host, 53))
            data, _ = sock.recvfrom(512)
        return len(data) >= 12 and struct.unpack(">H", data[:2])[0] == qid and (data[3] & 0x0F) in (0, 3)
    except OSError:
        return False


def tick() -> None:
    """Vom Hintergrund-Zeitplan: meldet, wenn der Werbeblocker ausfällt – und wenn er wieder läuft."""
    if not configured() or time.monotonic() - _watch["last"] < CHECK_EVERY:
        return
    _watch["last"] = time.monotonic()
    ok = dns_ok()
    down = meta_get("pihole_down")
    try:                                      # für die Statistik: Stand je Tag mitschreiben
        data = _cache.get()
        if data:
            from services import stats
            stats.record_adblock(data["queries"], data["blocked"])
    except Exception:
        pass
    if ok:
        _watch["fails"] = 0
        if down:
            meta_set("pihole_down", None)
            minutes = round((time.time() - float(down)) / 60)
            notify(_tr("🛡️ Werbeblocker läuft wieder"), _tr("Pi-hole beantwortet wieder Anfragen (war ca. {minutes} Min weg).", minutes=minutes),
                   priority=LOW, tags=["shield"], kind="system")
        return
    _watch["fails"] += 1
    if _watch["fails"] >= FAILS_BEFORE_ALERT and not down:
        meta_set("pihole_down", str(time.time() - CHECK_EVERY * (FAILS_BEFORE_ALERT - 1)))
        notify(_tr("🚫 Werbeblocker antwortet nicht"),
               _tr("Pi-hole beantwortet keine DNS-Anfragen. Solange er weg ist, kann es auf Deinen Geräten Internet-Probleme geben. Im Nautilus-Terminal: „pihole status“ bzw. „pihole restartdns“."),
               priority=HIGH, tags=["warning"], kind="system")


def top_list(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Balkenbreiten für die Anzeige."""
    peak = max((i["count"] for i in items), default=0) or 1
    return [{**i, "width": round(i["count"] * 100 / peak)} for i in items]


# ---------- Stärkere Sperrlisten (weniger Tracking) ----------
# HaGeZi-Listen: gepflegt, mit wenigen Fehlalarmen, im Format, das Pi-hole v6 versteht.
HAGEZI = "https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/adblock/"
RECOMMENDED = [
    {"key": "pro", "name": "Werbung & Tracking (HaGeZi Pro)", "url": HAGEZI + "pro.txt", "default": True,
     "hint": "Der große Schritt: deutlich mehr Tracker und Werbung, kaum Fehlalarme. Ersetzt die Standardliste nicht, ergänzt sie."},
    {"key": "tif", "name": "Schadseiten & Betrug (HaGeZi TIF mini)", "url": HAGEZI + "tif.mini.txt", "default": True,
     "hint": "Phishing, Schadsoftware, Betrugsseiten – klein genug für den Pi 3."},
    {"key": "windows", "name": "Windows- & Office-Telemetrie", "url": HAGEZI + "native.winoffice.txt", "default": True,
     "hint": "Datensammlung von Windows und Office. Windows-Update bleibt erreichbar."},
    {"key": "apple", "name": "Apple-Telemetrie", "url": HAGEZI + "native.apple.txt", "default": False,
     "hint": "Datensammlung von Apple-Geräten. Vorsichtig: kann selten iCloud-Funktionen stören – im Zweifel aus lassen."},
]
_gravity = {"running": False, "started": 0.0, "error": None, "done": 0.0}


def lists() -> Dict[str, Any]:
    """Welche Sperrlisten hat Pi-hole – und welche der empfohlenen fehlen noch?"""
    data = _api("GET", "/api/lists?type=block")
    have = {(x.get("address") or "").strip(): x for x in data.get("lists") or []}
    rec = [{**r, "active": r["url"] in have and bool(have[r["url"]].get("enabled", True)),
            "domains": int(have[r["url"]].get("number") or 0) if r["url"] in have else 0} for r in RECOMMENDED]
    return {"count": len(have), "recommended": rec, "gravity": dict(_gravity)}


def _run_gravity() -> None:
    try:
        _api_long("POST", "/api/action/gravity")
        _gravity["error"] = None
    except Exception as exc:              # Pi-hole meldet Fehler im Text; wir merken uns nur, dass es hakte
        _gravity["error"] = str(exc)[:200]
    finally:
        _gravity["running"], _gravity["done"] = False, time.time()
        _cache._attempted = False


def _api_long(method: str, path: str) -> None:
    """Sperrlisten neu laden dauert am Pi 3 ein paar Minuten – Antwort (Fortschrittstext) nur abwarten."""
    sid = _login()
    headers = {"User-Agent": "BunkerNautilus"}
    if sid:
        headers["X-FTL-SID"] = sid
    req = urllib.request.Request(_url(path), data=b"", method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=900) as resp:
            while resp.read(4096):
                pass
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            raise PiholeError(_tr("Pi-hole erlaubt das mit dem App-Passwort nicht – webserver.api.app_sudo einschalten."))
        raise PiholeError(_tr("Pi-hole antwortet mit Fehler {v0}.", v0=exc.code))


def add_lists(keys: List[str]) -> Dict[str, Any]:
    chosen = [r for r in RECOMMENDED if r["key"] in keys]
    if not chosen:
        raise PiholeError(_tr("Keine Liste ausgewählt."))
    current = lists()
    added = []
    for r in chosen:
        if next(x for x in current["recommended"] if x["key"] == r["key"])["active"]:
            continue
        try:
            _api("POST", "/api/lists?type=block", {"address": r["url"], "comment": f"Bunker Nautilus: {r['name']}",
                                                   "groups": [0], "enabled": True})
        except PiholeError as exc:
            if "409" not in str(exc) and "400" not in str(exc):   # gibt es schon (z. B. ausgeschaltet)
                raise
        added.append(r["name"])
    if not _gravity["running"]:
        _gravity.update(running=True, started=time.time(), error=None)
        threading.Thread(target=_run_gravity, name="pihole-gravity", daemon=True).start()
    what = ", ".join(added) if added else _tr("keine neuen (alle schon da)")
    return {"status": "ok", "message": _tr("🛡️ Hinzugefügt: {what}. Pi-hole lädt die Listen jetzt neu – das dauert am Pi 3 ein paar Minuten, solange blockt er mit den alten Listen weiter.", what=what)}


def remove_list(key: str) -> Dict[str, Any]:
    r = next((x for x in RECOMMENDED if x["key"] == key), None)
    if not r:
        raise PiholeError(_tr("Unbekannte Liste."))
    _api("DELETE", "/api/lists/" + urllib.parse.quote(r["url"], safe="") + "?type=block")
    if not _gravity["running"]:
        _gravity.update(running=True, started=time.time(), error=None)
        threading.Thread(target=_run_gravity, name="pihole-gravity", daemon=True).start()
    return {"status": "ok", "message": _tr("„{v0}“ entfernt – Pi-hole lädt die Listen neu.", v0=r['name'])}
