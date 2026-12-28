"""Wächter: Internet, Speicher und Sicherheit – melden sich per Push, wenn etwas nicht stimmt.

Internet:   jede Minute ein kurzer Verbindungstest. Nach einem Ausfall kommt (sobald das Netz
            wieder da ist) ein Push mit der Dauer; dauerhaft langsame Verbindung wird auch gemeldet.
Speicher:   SD-Karte fast voll, schreibgeschützt (Zeichen für eine sterbende Karte) oder Lesefehler.
Sicherheit: falsche Passwörter bei Bunker Nautilus, neue Geräte, SSH-Anmeldungen und SSH-Fehlversuche.
"""
import json
import logging
import re
import shutil
import socket
import subprocess
import threading
import time
from collections import deque
from datetime import datetime
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

import config
from database import get_db, meta_get, meta_set
from services.notify import HIGH, LOW, NORMAL, URGENT, notify
from utils import duration, num
from services.i18n import t as _tr

log = logging.getLogger("myweb")

# ---------- Internet ----------

NET_TARGETS = [("1.1.1.1", 443), ("9.9.9.9", 443), ("8.8.8.8", 53)]
NET_EVERY = 60            # Sekunden zwischen zwei Prüfungen
NET_KEEP_DAYS = 14
OUTAGE_MIN_SECONDS = 120  # kürzere Aussetzer nicht melden
SLOW_MS = 400             # so langsam …
SLOW_COUNT = 10           # … so viele Prüfungen hintereinander → Push
FAST_MS = 150             # wieder normal

_lock = threading.Lock()
_net = {"last": 0.0, "slow_run": 0, "slow_flag": False, "pruned": 0.0}


def net_probe() -> Optional[float]:
    """Verbindungsaufbau zu bekannten Servern. Antwortzeit in ms – oder None, wenn alles scheitert."""
    for host, port in NET_TARGETS:
        start = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=3):
                return round((time.monotonic() - start) * 1000, 1)
        except OSError:
            continue
    return None


def net_tick(now: Optional[float] = None) -> None:
    now = now or time.time()
    if time.monotonic() - _net["last"] < NET_EVERY - 2:
        return
    _net["last"] = time.monotonic()
    ms = net_probe()
    with get_db() as conn:
        conn.execute("INSERT INTO net_checks (ts, ok, ms) VALUES (?, ?, ?)", (int(now), int(ms is not None), ms))
        if now - _net["pruned"] > 3600:
            _net["pruned"] = now
            conn.execute("DELETE FROM net_checks WHERE ts < ?", (int(now - NET_KEEP_DAYS * 86400),))

    outage = meta_get("net_outage")
    if ms is None:
        if outage is None:
            meta_set("net_outage", str(int(now)))
        return
    if outage is not None:
        meta_set("net_outage", None)
        start = int(outage)
        length = now - start
        if length >= OUTAGE_MIN_SECONDS:
            span = _tr("{v0} bis {v1}", v0=format(datetime.fromtimestamp(start), '%H:%M'), v1=format(datetime.fromtimestamp(now), '%H:%M'))
            notify(_tr("🌐 Internet war {v0} weg", v0=duration(length)),
                   _tr("Ausfall von {span}. Jetzt wieder online ({v1} ms).", span=span, v1=format(ms, '.0f')), priority=LOW, tags=["globe_with_meridians"], kind="system")
    # dauerhaft langsam?
    if ms >= SLOW_MS:
        _net["slow_run"] += 1
        if _net["slow_run"] >= SLOW_COUNT and not _net["slow_flag"]:
            _net["slow_flag"] = True
            notify(_tr("🐢 Internet ist langsam"), _tr("Seit {v0} Minuten über {v1} ms Antwortzeit (zuletzt {v2} ms).", v0=SLOW_COUNT, v1=SLOW_MS, v2=format(ms, '.0f')),
                   priority=LOW, tags=["turtle"], kind="system")
    elif ms <= FAST_MS:
        _net["slow_run"] = 0
        _net["slow_flag"] = False


def _outages(rows: List[Any]) -> List[Dict[str, Any]]:
    """Zusammenhängende Fehlschläge → Ausfälle (ab 2 Minuten)."""
    result, start = [], None
    for r in rows:
        if not r["ok"]:
            start = start or r["ts"]
        elif start is not None:
            if r["ts"] - start >= OUTAGE_MIN_SECONDS:
                result.append({"start": start, "end": r["ts"], "seconds": r["ts"] - start})
            start = None
    if start is not None and time.time() - start >= OUTAGE_MIN_SECONDS:
        result.append({"start": start, "end": None, "seconds": time.time() - start})
    return result


def net_summary(hours: int = 24) -> Dict[str, Any]:
    since = int(time.time() - hours * 3600)
    with get_db() as conn:
        rows = conn.execute("SELECT ts, ok, ms FROM net_checks WHERE ts >= ? ORDER BY ts", (since,)).fetchall()
    if not rows:
        return {"checks": 0, "available": None, "avg_ms": None, "outages": [], "online": None, "last_ms": None}
    ok = [r for r in rows if r["ok"]]
    outages = _outages(rows)
    for o in outages:
        o["label"] = f"{datetime.fromtimestamp(o['start']):%d.%m. %H:%M} – " + \
            (f"{datetime.fromtimestamp(o['end']):%H:%M}" if o["end"] else "jetzt") + f" ({duration(o['seconds'])})"
    return {
        "checks": len(rows),
        "available": round(len(ok) * 100 / len(rows), 1),
        "avg_ms": round(sum(r["ms"] for r in ok) / len(ok)) if ok else None,
        "outages": outages[::-1],
        "online": bool(rows[-1]["ok"]),
        "last_ms": rows[-1]["ms"],
    }


# ---------- Speicher ----------

DISK_WARN_PERCENT, DISK_WARN_GB = 10, 2.0
DISK_CRIT_PERCENT, DISK_CRIT_GB = 5, 0.5
STORAGE_EVERY = 600
_storage = {"last": 0.0, "journal_since": time.time(), "journal_ok": None}
IO_ERROR = re.compile(r"(mmc\d.*(error|timeout)|I/O error|EXT4-fs error|Buffer I/O|blk_update_request)", re.I)


def _root_readonly() -> bool:
    try:
        with open("/proc/mounts") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 4 and parts[1] == "/":
                    return "ro" in parts[3].split(",")
    except OSError:
        pass
    return False


def _journal(args: List[str], since: float) -> Tuple[Optional[List[str]], str]:
    """journalctl-Zeilen seit Zeitpunkt. (None, Grund), wenn nicht lesbar."""
    try:
        res = subprocess.run(["journalctl", "--no-pager", "-q", "-o", "short-unix", f"--since=@{int(since)}", *args],
                             capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    if res.returncode != 0 or "insufficient permissions" in res.stderr.lower() or "no journal files" in res.stderr.lower():
        return None, (res.stderr.strip() or _tr("Fehlercode {v0}", v0=res.returncode))[:200]
    return [l for l in res.stdout.splitlines() if l.strip()], ""


def storage_level() -> Dict[str, Any]:
    disk = shutil.disk_usage("/")
    free_gb = disk.free / 1e9
    percent = disk.free * 100 / disk.total
    level = 2 if (percent < DISK_CRIT_PERCENT or free_gb < DISK_CRIT_GB) else \
        1 if (percent < DISK_WARN_PERCENT or free_gb < DISK_WARN_GB) else 0
    return {"free_gb": round(free_gb, 1), "free_percent": round(percent), "level": level, "readonly": _root_readonly()}


def storage_tick() -> None:
    if time.monotonic() - _storage["last"] < STORAGE_EVERY and _storage["last"]:
        return
    _storage["last"] = time.monotonic()
    s = storage_level()
    previous = int(meta_get("storage_level") or 0)
    if s["level"] > previous:
        notify(_tr("💾 SD-Karte fast voll") if s["level"] == 1 else _tr("🚨 SD-Karte ist voll"),
               _tr("Nur noch {v0} GB frei ({v1} %). Alte Dateien in der Ablage oder Logs aufräumen.", v0=s['free_gb'], v1=s['free_percent']),
               priority=HIGH if s["level"] == 1 else URGENT, tags=["floppy_disk"], kind="system")
    if s["level"] != previous:
        meta_set("storage_level", str(s["level"]))

    if s["readonly"] and meta_get("storage_readonly") is None:
        meta_set("storage_readonly", "1")
        notify(_tr("🚨 SD-Karte schreibgeschützt"),
               _tr("Das System hat die SD-Karte nur noch lesbar eingehängt – meist ein Zeichen, dass sie kaputt wird. Bitte bald sichern und tauschen."), priority=URGENT, tags=["rotating_light"], kind="system")
    elif not s["readonly"] and meta_get("storage_readonly"):
        meta_set("storage_readonly", None)

    lines, why = _journal(["-k", "-p", "err"], _storage["journal_since"])
    _storage["journal_ok"] = lines is not None
    if lines is None:
        return
    _storage["journal_since"] = time.time()
    errors = [l for l in lines if IO_ERROR.search(l)]
    if errors:
        last = float(meta_get("storage_io_alert") or 0)
        if time.time() - last > 6 * 3600:
            meta_set("storage_io_alert", str(time.time()))
            sample = errors[-1].split(":", 3)[-1].strip()[:160]
            notify(_tr("⚠️ Lesefehler auf der SD-Karte"), _tr("{v0} Fehlermeldung(en), z. B.: {sample}", v0=len(errors), sample=sample),
                   priority=HIGH, tags=["warning"], kind="system")
        record("io_error", errors[-1][-200:])


# ---------- Sicherheit ----------

FAIL_WINDOW = 600
FAIL_LIMIT = 5
LEARN_HOURS = 24          # so lange werden neue Geräte nach dem ersten Start still gelernt
SSH_EVERY = 120
KEEP_EVENTS_DAYS = 30

_fails: Deque[Tuple[float, str, str]] = deque(maxlen=500)
_known: Optional[Set[str]] = None
_sec = {"ssh_last": 0.0, "ssh_since": time.time(), "ssh_ok": None, "ssh_why": "", "fail_alert": 0.0,
        "ssh_fail_alert": 0.0, "writes": deque(maxlen=200)}
_ssh_fails: Deque[Tuple[float, str]] = deque(maxlen=500)


def record(kind: str, detail: str = "") -> None:
    """Ereignis merken – gebremst, damit ein Angriff die SD-Karte nicht vollschreibt."""
    now = time.time()
    writes = _sec["writes"]
    while writes and now - writes[0] > 600:
        writes.popleft()
    if len(writes) >= 100:
        return
    writes.append(now)
    with get_db() as conn:
        conn.execute("INSERT INTO security_events (ts, kind, detail) VALUES (?, ?, ?)", (int(now), kind, detail[:300]))


def _device_name(ip: str) -> str:
    """Tailscale-Gerätename zur IP (wenn möglich)."""
    try:
        res = subprocess.run(["tailscale", "whois", "--json", ip], capture_output=True, text=True, timeout=4)
        if res.returncode == 0:
            data = json.loads(res.stdout)
            node = data.get("Node") or {}
            name = node.get("ComputedName") or (node.get("Name") or "").split(".")[0]
            return name or ip
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return ip


def _load_known() -> Set[str]:
    global _known
    if _known is None:
        try:
            _known = set(json.loads(meta_get("security_known_ips") or "[]"))
        except ValueError:
            _known = set()
        if meta_get("security_since") is None:
            meta_set("security_since", str(time.time()))
    return _known


def login_ok(ip: Optional[str]) -> None:
    """Erfolgreiche Anmeldung bei Bunker Nautilus – neues Gerät melden (nach der Lernphase)."""
    if not ip or ip.startswith("127.") or ip == "::1" or ip == "testclient":
        return
    with _lock:
        known = _load_known()
        if ip in known:
            return
        known.add(ip)
        meta_set("security_known_ips", json.dumps(sorted(known)))
    learning = time.time() - float(meta_get("security_since") or 0) < LEARN_HOURS * 3600
    threading.Thread(target=_announce_device, args=(ip, learning), daemon=True).start()


def _announce_device(ip: str, learning: bool) -> None:
    name = _device_name(ip)
    record("new_device", f"{name} ({ip})" if name != ip else ip)
    if not learning:
        notify(_tr("🆕 Neues Gerät bei Bunker: Nautilus"), _tr("{name} ({ip}) hat sich zum ersten Mal angemeldet. Warst Du das nicht, ändere das Passwort und erzeuge einen neuen Anmelde-Link.", name=name, ip=ip),
               priority=HIGH, tags=["key"], kind="sicherheit")


def login_failed(ip: Optional[str], how: str) -> None:
    """Falsches Passwort oder ungültiger Anmelde-Link."""
    now = time.time()
    ip = ip or "?"
    with _lock:
        _fails.append((now, ip, how))
        recent = [f for f in _fails if now - f[0] <= FAIL_WINDOW]
        alert = len(recent) >= FAIL_LIMIT and now - _sec["fail_alert"] > 1800
        if alert:
            _sec["fail_alert"] = now
    record("login_fail", f"{ip} · {how}")
    if alert:
        ips = ", ".join(sorted({f[1] for f in recent}))
        threading.Thread(target=notify, args=(
            _tr("🔐 Fehlgeschlagene Anmeldungen bei Bunker Nautilus"),
            _tr("{v0} Fehlversuche in 10 Minuten von {ips}.", v0=len(recent), ips=ips)), kwargs={"priority": HIGH, "tags": ["lock"]},
            daemon=True).start()


SSH_ACCEPT = re.compile(r"Accepted (\S+) for (\S+) from (\S+)")
SSH_FAIL = re.compile(r"(?:Failed \S+ for (?:invalid user )?(\S+)|Invalid user (\S+)) from (\S+)")


def ssh_tick() -> None:
    if time.monotonic() - _sec["ssh_last"] < SSH_EVERY and _sec["ssh_last"]:
        return
    _sec["ssh_last"] = time.monotonic()
    since = _sec["ssh_since"]
    lines, why = _journal(["_COMM=sshd", "+", "_COMM=sshd-session"], since)
    _sec["ssh_ok"] = lines is not None
    _sec["ssh_why"] = why
    if lines is None:
        return
    _sec["ssh_since"] = time.time()
    now = time.time()
    for line in lines:
        m = SSH_ACCEPT.search(line)
        if m:
            method, user, ip = m.groups()
            name = _device_name(ip)
            who = f"{name} ({ip})" if name != ip else ip
            record("ssh_ok", f"{user} von {who} ({method})")
            if config.SSH_LOGIN_PUSH:
                notify(_tr("🔑 SSH-Anmeldung am Pi"), _tr("{v0} von {v1}.", v0=user, v1=who), priority=NORMAL, tags=["key"], kind="sicherheit")
            continue
        m = SSH_FAIL.search(line)
        if m:
            user = m.group(1) or m.group(2)
            ip = m.group(3)
            _ssh_fails.append((now, ip))
            record("ssh_fail", f"{user} von {ip}")
    recent = [f for f in _ssh_fails if now - f[0] <= FAIL_WINDOW]
    if len(recent) >= FAIL_LIMIT and now - _sec["ssh_fail_alert"] > 1800:
        _sec["ssh_fail_alert"] = now
        notify(_tr("🔐 SSH-Fehlversuche am Pi"), _tr("{v0} fehlgeschlagene SSH-Anmeldungen in 10 Minuten von {v1}.", v0=len(recent), v1=', '.join(sorted({f[1] for f in recent}))), priority=HIGH, tags=["lock"], kind="sicherheit")


def count_texts(counts: Dict[str, int]) -> List[str]:
    """„1 falsches Passwort“, „3 SSH-Anmeldungen“ … – für Wächter und Berichte."""
    labels = (("login_fail", _tr("falsches Passwort"), _tr("falsche Passwörter")), ("ssh_fail", _tr("SSH-Fehlversuch"), _tr("SSH-Fehlversuche")),
              ("ssh_ok", _tr("SSH-Anmeldung"), _tr("SSH-Anmeldungen")), ("new_device", _tr("neues Gerät"), _tr("neue Geräte")))
    return [f"{counts[k]} {one if counts[k] == 1 else many}" for k, one, many in labels if counts.get(k)]


def security_summary(hours: int = 24) -> Dict[str, Any]:
    since = int(time.time() - hours * 3600)
    with get_db() as conn:
        conn.execute("DELETE FROM security_events WHERE ts < ?", (int(time.time() - KEEP_EVENTS_DAYS * 86400),))
        rows = conn.execute("SELECT ts, kind, detail FROM security_events WHERE ts >= ? ORDER BY ts DESC",
                            (since,)).fetchall()
    counts: Dict[str, int] = {}
    for r in rows:
        counts[r["kind"]] = counts.get(r["kind"], 0) + 1
    labels = {"login_fail": _tr("❌ Falsches Passwort"), "ssh_fail": _tr("❌ SSH-Fehlversuch"), "ssh_ok": _tr("🔑 SSH-Anmeldung"),
              "new_device": _tr("🆕 Neues Gerät"), "io_error": _tr("⚠️ Lesefehler")}
    events = [{"time": datetime.fromtimestamp(r["ts"]).strftime("%d.%m. %H:%M"), "kind": r["kind"],
               "label": labels.get(r["kind"], r["kind"]), "detail": r["detail"]} for r in rows[:8]]
    return {"counts": counts, "events": events, "ssh_available": _sec["ssh_ok"], "ssh_why": _sec["ssh_why"],
            "known_devices": len(_load_known())}


def tick() -> None:
    """Vom Hintergrund-Zeitplan aufgerufen."""
    for name, job in ((_tr("Internet-Wächter"), net_tick), (_tr("Speicher-Wächter"), storage_tick), (_tr("SSH-Wächter"), ssh_tick)):
        try:
            job()
        except Exception as exc:
            log.warning("%s: %s", name, exc)


def summary() -> Dict[str, Any]:
    return {"net": net_summary(24), "net_week": net_summary(24 * 7), "storage": storage_level(),
            "storage_journal": _storage["journal_ok"], "security": security_summary(24)}


def summary_text() -> str:
    s = summary()
    n = s["net"]
    lines = []
    if n["checks"]:
        state = "online" if n["online"] else "OFFLINE"
        lines.append(_tr("🌐 Internet: {state}, {v1} % erreichbar (24 h)", state=state, v1=num(n['available'])) + (f", Ø {n['avg_ms']} ms" if n['avg_ms'] is not None else "") + ".")
        if n["outages"]:
            lines.append(_tr("   {v0} {v1}, zuletzt {v2}.", v0=len(n['outages']), v1=_tr('Ausfall') if len(n['outages']) == 1 else _tr('Ausfälle'), v2=n['outages'][0]['label']))
    else:
        lines.append(_tr("🌐 Internet: noch keine Messungen."))
    st = s["storage"]
    lines.append(_tr("💾 SD-Karte: {v0} GB frei ({v1} %)", v0=num(st['free_gb']), v1=st['free_percent'])
                 + (_tr(" – SCHREIBGESCHÜTZT!") if st["readonly"] else "") + ".")
    c = s["security"]["counts"]
    sec = count_texts(c)
    lines.append(_tr("🛡️ Sicherheit (24 h): ") + (", ".join(sec) if sec else _tr("alles ruhig")) + ".")
    return "\n".join(lines)
