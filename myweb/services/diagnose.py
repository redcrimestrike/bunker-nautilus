"""Fehlerbericht und Log-Schnittstelle – nur lesen, nichts ändern.

1. Eigenes Fehlerprotokoll: Warnungen und Fehler von Bunker Nautilus landen zusätzlich in `logs/nautilus.log`
   (zwei Dateien zu je 512 KB, rotierend), damit sie auch nach einem Neustart noch da sind.
2. Bericht: Version, Laufzeit, Temperatur, Speicher, Dienste, Wächter-Status und die Warnungen/Fehler der
   letzten Stunden – bereinigt: Passwörter, Tokens, Mailadressen und Absender von Mails werden unkenntlich gemacht.
3. Brücke über GitHub (optional, MYWEB_DIAG_TOKEN): Der Pi schaut alle 2 Minuten in ein Issue seines (privaten)
   Repositorys. Steht dort ein neuer Kommentar mit einem der festen Befehle, antwortet er mit dem Bericht:
       /diagnose                 → ganzer Bericht (24 Std)
       /logs [stunden] [wort]    → nur Log-Zeilen, z. B. „/logs 6 Mail“
       /hilfe                    → diese Liste
   Es gibt bewusst keine anderen Befehle: Die Schnittstelle kann nur lesen. Der Token braucht nur das Recht
   „Issues: Lesen und Schreiben“ für dieses eine Repository – an den Code kommt er nicht heran.
"""
import json
import logging
import logging.handlers
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from database import meta_get, meta_set
from services import geraete

log = logging.getLogger("myweb")

LOG_DIR = config.BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "nautilus.log"
CHECK_EVERY = 2 * 60
MARKER = "<!-- bunker-nautilus-diagnose -->"
ISSUE_TITLE = "🩺 Pi-Diagnose (Bunker Nautilus)"
MAX_COMMENT = 60000                     # GitHub erlaubt 65 536 Zeichen je Kommentar
_state = {"last": 0.0, "set_up": False}


# ---------- Eigenes Fehlerprotokoll ----------

def setup_logging() -> None:
    """Warnungen/Fehler zusätzlich in eine Datei schreiben – das Journal bekommt sie weiterhin."""
    if _state["set_up"]:
        return
    _state["set_up"] = True
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    app = logging.getLogger("myweb")
    app.setLevel(logging.INFO)
    if not any(isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stderr for h in app.handlers):
        console = logging.StreamHandler(sys.stderr)       # wie bisher ins Journal (sonst schweigt es, sobald ein Handler existiert)
        console.setLevel(logging.WARNING)
        console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        app.addHandler(console)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=512 * 1024, backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setLevel(logging.WARNING)
    handler.setFormatter(fmt)
    # Von uvicorn nur echte Fehler (Abstürze in Anfragen mit Traceback), von Nautilus alle Warnungen
    handler.addFilter(lambda r: r.name.startswith("myweb") or r.levelno >= logging.ERROR)
    app.addHandler(handler)
    logging.getLogger("uvicorn.error").addHandler(handler)   # dieselbe Datei, ein Handler → saubere Rotation


# ---------- Bereinigen ----------

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_SECRET_KEYS = re.compile(r"PASS|TOKEN|SECRET|KEY|TOPIC|PIN", re.I)


def _secrets() -> List[str]:
    values = set()
    for key, value in os.environ.items():
        if key.startswith("MYWEB_") and _SECRET_KEYS.search(key) and value and len(value.strip()) >= 4:
            values.add(value.strip())
    for acc in getattr(config, "MAIL_ACCOUNTS", []) or []:
        for field in ("password", "user"):
            if acc.get(field) and len(str(acc[field])) >= 4:
                values.add(str(acc[field]))
    return sorted(values, key=len, reverse=True)


def redact(text: str) -> str:
    """Passwörter, Tokens, Mailadressen und Mail-Absender entfernen."""
    for secret in _secrets():
        text = text.replace(secret, "«geheim»")
    text = _EMAIL.sub("«Mailadresse»", text)
    text = re.sub(r"(📬\s*)[^\n:]+", r"\1«Absender»", text)
    text = re.sub(r"(Bearer|token)\s+[A-Za-z0-9_\-.]{12,}", r"\1 «geheim»", text, flags=re.I)
    return text


# ---------- Bericht ----------

_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\w+) ([\w.]+): (.*)$")


def log_lines(hours: float = 24, word: str = "", limit: int = 200) -> List[str]:
    """Warn-/Fehlerzeilen der letzten Stunden aus dem eigenen Protokoll (neueste zuletzt)."""
    since = datetime.now() - timedelta(hours=hours)
    lines: List[str] = []
    for path in (Path(str(LOG_FILE) + ".1"), LOG_FILE):
        try:
            content = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        keep = False
        for line in content:
            m = _LINE.match(line)
            if m:
                try:
                    keep = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S") >= since
                except ValueError:
                    keep = False
            if keep and (not word or word.lower() in line.lower()):
                lines.append(line)
    return lines[-limit:]


# ---------- Meldungen einordnen ----------
# Nautilus schreibt auch ganz normale Ereignisse als „Warnung“ ins Protokoll (z. B. „Push gesendet“).
# Für den Bericht wird jede Zeile eingeordnet: Problem (echter Fehler), Hinweis (hat gehakt, aber der Pi hat
# sich selbst geholfen) oder Ereignis (normaler Betrieb – wird nur gezählt).
_TROUBLE = re.compile(r"fehlgeschlagen|Fehler|nicht möglich|nicht gestartet|nicht gesendet|abgebrochen|unvollständig|"
                      r"ungültig|Traceback|Exception|Timeout|timed out|refused|denied|Errno", re.I)
_HINTS = [re.compile(r"weiche auf .* aus"), re.compile(r"^Tailscale")]
_EVENTS = [                                                           # (Muster, Gruppe – None = nicht mitzählen)
    (re.compile(r"^Push gesendet"), "📲 Mitteilungen verschickt"),
    (re.compile(r"^Mail gesendet an"), "✉️ Mails verschickt"),
    (re.compile(r"^Terminal-Sitzung gestartet"), "💻 Terminal geöffnet"),
    (re.compile(r"^Terminal-Sitzung"), None),
    (re.compile(r"^Automatisches Update auf"), "⬆️ Updates installiert"),
    (re.compile(r"^Update: "), None),
    (re.compile(r"^Brutales Kühlen AN"), "🧊 Brutales Kühlen eingeschaltet"),
    (re.compile(r"^(Brutales Kühlen AUS|Taktmodus)"), None),
    (re.compile(r"^(Aufgeräumt|Akkustandschätzung: neue|Diagnose beantwortet)"), None),
]


def classify(level: str, msg: str):
    """→ ("problem" | "hint" | "event", Gruppe)"""
    if level in ("ERROR", "CRITICAL") or (_TROUBLE.search(msg) and not any(h.search(msg) for h in _HINTS)):
        return "problem", None
    if any(h.search(msg) for h in _HINTS):
        return "hint", None
    for pattern, group in _EVENTS:
        if pattern.search(msg):
            return "event", group
    return "problem", None                                            # Unbekanntes lieber zeigen als verschweigen


def _grouped(entries: List[tuple]) -> List[tuple]:
    """Gleiche Meldungen zusammenfassen → [(Anzahl, zuletzt HH:MM, Text)], neueste zuerst."""
    groups: Dict[str, List[Any]] = {}
    for when, text in entries:
        key = re.sub(r"\d+", "#", text)[:140]
        g = groups.setdefault(key, [0, when, text])
        g[0] += 1
        g[1], g[2] = when, text
    rows = sorted(groups.values(), key=lambda g: g[1], reverse=True)
    return [(n, when[11:16] if when[:10] == datetime.now().strftime("%Y-%m-%d") else f"{when[8:10]}.{when[5:7]}. {when[11:16]}", text[:240])
            for n, when, text in rows]


def _num(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _run(cmd: List[str], timeout: int = 8) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (out.stdout or out.stderr or "").strip()
    except Exception as exc:
        return f"({type(exc).__name__})"


def _services() -> List[str]:
    rows = []
    for unit in ("myweb", "pihole-FTL", "tailscaled"):
        state = (_run(["systemctl", "is-active", unit], 4) or "?").splitlines()[0]
        if len(state) > 20:
            state = "nicht abfragbar"
        rows.append(f"{unit}: {state}")
    return rows


def exit_node() -> str:
    """Tailscale-Exit-Node: „freigegeben“, „angeboten – Freigabe fehlt“, „aus“ (oder nicht abfragbar)."""
    forward = (_read_file("/proc/sys/net/ipv4/ip_forward") or "").strip() == "1"
    try:
        status = json.loads(_run(["tailscale", "status", "--json"], 6) or "{}")
    except ValueError:
        return "nicht abfragbar"
    self_ = status.get("Self") or {}
    prefs = _run(["tailscale", "debug", "prefs"], 6)
    offered = "0.0.0.0/0" in prefs
    if self_.get("ExitNodeOption") or (offered and "0.0.0.0/0" in json.dumps(self_.get("AllowedIPs") or [])):
        return "freigegeben ✓" + ("" if forward else " – aber IP-Weiterleitung ist aus (siehe docs/Exit-Node.md)")
    if offered:
        return "angeboten – Freigabe in der Tailscale-Admin-Konsole fehlt noch"
    return "aus"


def dns_check() -> Dict[str, Any]:
    """Antwortet Pi-hole – lokal und über die Tailscale-Adresse? Von wem nimmt er Anfragen an?
    Für Tailscale-Geräte (iPhone mit „Use Tailscale DNS“) muss er Anfragen von „allen“ annehmen (Permit all origins)."""
    from services import pihole
    out: Dict[str, Any] = {}

    def probe(host: str) -> str:
        start = time.monotonic()
        ok = pihole.dns_ok(host, timeout=2)
        return f"✓ {round((time.monotonic() - start) * 1000)} ms" if ok else "✗ keine Antwort"
    out["local"] = probe("127.0.0.1")
    ts_ip = (_run(["tailscale", "ip", "-4"], 5) or "").splitlines()[0:1]
    ts_ip = ts_ip[0].strip() if ts_ip and re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ts_ip[0].strip()) else ""
    out["ts_ip"] = ts_ip
    out["tailscale"] = probe(ts_ip) if ts_ip else "– (Tailscale-Adresse unbekannt)"
    mode = ""
    try:
        if pihole.configured():
            data = pihole._api("GET", "/api/config/dns/listeningMode")
            mode = str(((data or {}).get("config") or {}).get("dns", {}).get("listeningMode", ""))
    except Exception:
        mode = ""
    if not mode:
        toml = _read_file("/etc/pihole/pihole.toml") or ""
        m = re.search(r'^\s*listeningMode\s*=\s*"(\w+)"', toml, re.M)
        mode = m.group(1) if m else ""
    out["mode"] = mode.upper()
    words = {"ALL": "von allen ✓ (passt für Tailscale)", "LOCAL": "nur aus dem Heimnetz ✗ – Tailscale-Geräte werden abgewiesen",
             "SINGLE": "nur über eine Schnittstelle ✗ – Tailscale-Geräte werden nicht beantwortet",
             "BIND": "nur über eine Schnittstelle ✗ – Tailscale-Geräte werden nicht beantwortet", "NONE": "eigene Einstellung (dnsmasq)"}
    out["mode_text"] = words.get(out["mode"], "unbekannt")
    ts_bad = bool(ts_ip) and not out["tailscale"].startswith("✓")
    out["ok"] = not pihole.configured() or (out["local"].startswith("✓") and not ts_bad and out["mode"] in ("ALL", "NONE", ""))
    return out


_BLOCKED = ("GRAVITY", "DENYLIST", "REGEX", "EXTERNAL_BLOCKED", "SPECIAL_DOMAIN", "BLACKLIST", "BLOCKED")
_APPLE = ["captive.apple.com", "www.apple.com", "gateway.icloud.com", "mask.icloud.com", "mask-h2.icloud.com",
          "doh.dns.apple.com", "ocsp.apple.com", "time.apple.com"]


def _resolve(name: str, host: str = "127.0.0.1", timeout: float = 2) -> str:
    """Fragt Pi-hole nach einer IPv4-Adresse: „1.2.3.4“, „blockiert“ (0.0.0.0), „nicht gefunden“ oder „keine Antwort“."""
    import socket
    import struct
    qid = int(time.time() * 1000 + len(name)) & 0xFFFF
    packet = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    packet += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, (host, 53))
            data, _ = sock.recvfrom(2048)
    except OSError:
        return "keine Antwort"
    rcode, answers = data[3] & 0x0F, struct.unpack(">H", data[6:8])[0]
    if rcode == 3:
        return "nicht gefunden"
    if rcode == 5:
        return "abgewiesen (REFUSED)"
    pos = 12
    while data[pos]:                                                   # Frage überspringen
        pos += data[pos] + 1
    pos += 5
    for _ in range(answers):
        if data[pos] & 0xC0 == 0xC0:
            pos += 2
        else:
            while data[pos]:
                pos += data[pos] + 1
            pos += 1
        rtype, _, _, rdlen = struct.unpack(">HHIH", data[pos:pos + 10])
        pos += 10
        if rtype == 1 and rdlen == 4:
            ip = ".".join(str(b) for b in data[pos:pos + 4])
            return "blockiert (0.0.0.0)" if ip == "0.0.0.0" else ip
        pos += rdlen
    return "leere Antwort" if rcode == 0 else f"Fehler {rcode}"


def dns_text(minutes: int = 30) -> str:
    """/dns – kommen die Anfragen der Geräte bei Pi-hole an, und was passiert mit ihnen?"""
    from services import activity, pihole
    md = [f"## 🧭 DNS-Check (Pi-hole) – letzte {minutes} Min"]
    d = dns_check()
    md.append(f"**Pi-hole:** {_dns_line(d)}")
    rows = []
    for name in _APPLE:
        res = _resolve(name)
        rows.append(f"| {name} | {'❌ ' if 'blockiert' in res or 'keine' in res or 'abgewiesen' in res else '✅ '}{res} |")
    md.append("### 🍎 Wichtige Apple-Adressen\n_captive.apple.com prüft, ob es Internet gibt; mask(-h2).icloud.com ist iCloud Private Relay._\n\n"
              "| Adresse | Antwort von Pi-hole |\n|---|---|\n" + "\n".join(rows))
    if not pihole.configured():
        md.append("_Pi-hole-Zugang (MYWEB_PIHOLE_URL) fehlt – Geräte-Anfragen nicht abrufbar._")
        return redact("\n\n".join(md))
    known = {ip: dev for dev, ip in activity.device_ips().items()}
    clients = []
    try:
        top = pihole._api("GET", "/api/stats/top_clients?count=20") or {}
        clients = [(c.get("ip", ""), c.get("name") or "", c.get("count", 0)) for c in top.get("clients") or []]
    except Exception as exc:
        md.append(f"_Geräteliste nicht abrufbar: {exc}_")
    for ip in known:
        if ip and ip not in [c[0] for c in clients]:
            clients.append((ip, "", 0))
    now = time.time()
    table = []
    detail = []
    for ip, name, count in clients:
        label = known.get(ip) or name or ip
        try:
            q = pihole._api("GET", f"/api/queries?client_ip={ip}&from={int(now - minutes * 60)}&until={int(now)}&length=200") or {}
            queries = q.get("queries") or []
        except Exception:
            queries = []
        blocked = sum(1 for x in queries if any(b in str(x.get("status", "")).upper() for b in _BLOCKED))
        last = max((x.get("time", 0) for x in queries), default=0)
        table.append(f"| {label} | {ip} | {len(queries)} | {blocked} | {datetime.fromtimestamp(last):%H:%M:%S} |" if last else
                     f"| {label} | {ip} | 0 | 0 | – |")
        if ip.startswith("100.") and queries:
            lines = []
            for x in sorted(queries, key=lambda x: x.get("time", 0), reverse=True)[:15]:
                st = str(x.get("status", "?")).upper()
                word = "🚫 blockiert" if any(b in st for b in _BLOCKED) else "✅ beantwortet" if st in ("FORWARDED", "CACHE", "CACHE_STALE", "RETRIED", "RETRIED_DNSSEC", "IN_PROGRESS") else st.lower()
                lines.append(f"| {datetime.fromtimestamp(x.get('time', 0)):%H:%M:%S} | {x.get('domain', '?')} | {word} |")
            detail.append(f"#### {label} ({ip}) – letzte Anfragen\n| Zeit | Adresse | Ergebnis |\n|---|---|---|\n" + "\n".join(lines))
    md.append("### 📱 Anfragen je Gerät\n_Geräte mit 100.x-Adresse fragen über Tailscale. Steht beim iPhone 0, kommen seine Anfragen gar nicht beim Pi an._\n\n"
              "| Gerät | Adresse | Anfragen | davon blockiert | zuletzt |\n|---|---|---:|---:|---|\n" + "\n".join(table))
    md += detail
    return redact("\n\n".join(md))


def _dns_line(d) -> str:
    return (f"lokal {d['local']} · über Tailscale-Adresse {d['tailscale']} · nimmt Anfragen an: {d['mode_text']}")


# ---------- Tailscale beobachten ----------
# Jede Minute: Ist Tailscale am Pi gesund, sind die Geräte verbunden (direkt oder über einen Umweg-Server „DERP“)?
# Änderungen landen im Fehlerprotokoll (als Hinweis „Tailscale: …“) – so gibt es bei Störungen eine Zeitleiste.
_ts_state: Dict[str, Any] = {"last": 0.0, "health": None, "peers": {}}


def tailscale_snapshot() -> Dict[str, Any]:
    raw = _run(["tailscale", "status", "--json"], 8)
    try:
        st = json.loads(raw)
    except ValueError:
        return {"ok": False, "error": raw[:120]}
    self_ = st.get("Self") or {}
    peers = []
    for p in (st.get("Peer") or {}).values():
        name = (p.get("HostName") or p.get("DNSName") or "?").split(".")[0]
        ips = p.get("TailscaleIPs") or []
        peers.append({
            "name": name, "ip": next((i for i in ips if "." in i), ips[0] if ips else ""), "os": p.get("OS", ""),
            "online": bool(p.get("Online")), "relay": p.get("Relay") or "", "direct": bool(p.get("CurAddr")),
            "last_seen": p.get("LastSeen") or "", "handshake": p.get("LastHandshake") or "",
            "rx": int(p.get("RxBytes") or 0), "tx": int(p.get("TxBytes") or 0),
        })
    return {"ok": True, "state": st.get("BackendState", "?"), "health": [str(h) for h in st.get("Health") or []],
            "derp": self_.get("Relay") or "", "peers": peers}


def _ago(stamp: str) -> str:
    try:
        t = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if t.year < 2000:
            return "nie"
        return t.astimezone().strftime("%d.%m. %H:%M:%S")
    except (ValueError, AttributeError):
        return "–"


def _way(p: Dict[str, Any]) -> str:
    if not p["online"]:
        return "offline"
    return "direkt" if p["direct"] else (f"über Umweg-Server {p['relay']}" if p["relay"] else "verbunden")


def watch_tailscale() -> None:
    """Vom Zeitplan jede Minute aufgerufen – schreibt nur Änderungen ins Protokoll."""
    if _ts_state["last"] and time.monotonic() - _ts_state["last"] < 55:
        return
    _ts_state["last"] = time.monotonic()
    snap = tailscale_snapshot()
    if not snap.get("ok"):
        return
    health = sorted(snap["health"])
    if _ts_state["health"] is not None and health != _ts_state["health"]:
        new = [h for h in health if h not in _ts_state["health"]]
        gone = [h for h in _ts_state["health"] if h not in health]
        for h in new:
            log.warning("Tailscale-Warnung am Pi: %s", h[:200])
        if gone and not health:
            log.warning("Tailscale am Pi wieder ohne Warnungen")
    _ts_state["health"] = health
    # Nur „online/offline“ mitschreiben: Der Wechsel zwischen „direkt“ und „über Umweg-Server“ ist normal
    # (ohne laufenden Verkehr zeigt Tailscale die Direktverbindung nicht an) und machte das Protokoll unlesbar.
    for p in snap["peers"]:
        now_online = p["online"]
        before = _ts_state["peers"].get(p["name"])
        if before is not None and before != now_online:
            if now_online:
                log.warning("Tailscale: %s wieder online (%s)", p["name"], _way(p))
            else:
                log.warning("Tailscale: %s offline (letzter Kontakt %s)", p["name"], _ago(p["handshake"]))
        _ts_state["peers"][p["name"]] = now_online


def tailscale_text(hours: float = 6) -> str:
    """/tailscale – Zustand am Pi, Geräte, Verlauf der Verbindungen und Meldungen des Tailscale-Dienstes."""
    snap = tailscale_snapshot()
    md = ["## 🔗 Tailscale am Pi"]
    if not snap.get("ok"):
        md.append(f"Nicht abfragbar: {snap.get('error', '?')}")
        return redact("\n\n".join(md))
    md.append(f"**Zustand:** {snap['state']} · Heimat-Umweg-Server: {snap['derp'] or '–'}  \n"
              f"**Warnungen:** {'; '.join(snap['health']) if snap['health'] else 'keine ✓'}  \n**Exit-Node:** {exit_node()}")
    rows = [f"| {p['name']} | {p['ip']} | {p['os']} | {_way(p)} | {_ago(p['handshake'])} | {_ago(p['last_seen']) if not p['online'] else 'jetzt'} | "
            f"{round(p['rx'] / 1e6, 1)} / {round(p['tx'] / 1e6, 1)} MB |" for p in sorted(snap["peers"], key=lambda p: p["name"])]
    md.append("### 📱 Geräte\n_„Direkt“ ist am besten; „über Umweg-Server“ geht auch, ist aber langsamer. Letzter Kontakt = letzte verschlüsselte Begrüßung._\n\n"
              "| Gerät | Adresse | System | Verbindung | letzter Kontakt | zuletzt online | empfangen / gesendet |\n|---|---|---|---|---|---|---|\n" + "\n".join(rows))
    timeline = [ln for ln in log_lines(hours, "Tailscale", limit=60)]
    md.append(f"### 🕒 Verlauf (letzte {int(hours)} Std)\n" + ("```text\n" + "\n".join(timeline) + "\n```" if timeline else
              "_Keine Änderungen aufgezeichnet (die Aufzeichnung läuft ab BunkerOS V4.1.2)._"))
    journal = _run(["journalctl", "-u", "tailscaled", "--since", f"-{int(hours)}h", "--no-pager", "-o", "short-iso", "-p", "warning", "-n", "40"], 10)
    jl = [ln for ln in journal.splitlines() if ln and not ln.startswith("-- ")]
    if jl:
        md.append("<details><summary>Meldungen des Tailscale-Dienstes</summary>\n\n```text\n" + "\n".join(jl[-40:]).replace("```", "ˋˋˋ") + "\n```\n</details>")
    return redact("\n\n".join(md))


def _read_file(path: str) -> Optional[str]:
    try:
        return Path(path).read_text()
    except OSError:
        return None


def _journal(hours: float) -> List[str]:
    """Abstürze und Neustarts des Dienstes laut Systemjournal (falls lesbar)."""
    out = _run(["journalctl", "-u", "myweb", "--since", f"-{int(hours)}h", "--no-pager", "-o", "short-iso",
                "-p", "err", "-n", "40"], 10)
    lines = [ln for ln in out.splitlines() if ln and not ln.startswith("-- ")]
    restarts = _run(["journalctl", "-u", "myweb", "--since", f"-{int(hours)}h", "--no-pager", "-o", "cat",
                     "-g", "Started|Main process exited|Failed with result"], 10)
    starts = sum(1 for ln in restarts.splitlines() if "Started" in ln)
    crashes = sum(1 for ln in restarts.splitlines() if "exited" in ln or "Failed" in ln)
    head = [f"Dienst gestartet: {starts}× · unerwartet beendet: {crashes}×"] if restarts and "(" not in restarts[:1] else []
    return head + lines[-25:]


def collect(hours: float = 24) -> Dict[str, Any]:
    """Alles für den Bericht einsammeln (noch unbereinigt – erst die Ausgabe wird bereinigt)."""
    from services import mail_watch, system, updater
    from utils import duration
    data: Dict[str, Any] = {"hours": hours, "now": datetime.now()}
    try:
        s = system.get_status()
        mem = s.get("memory") or {}
        temp = s.get("cpu_temp")
        data["pi"] = {
            "host": s["hostname"],
            "temp": temp, "temp_word": ("–" if temp is None else "normal" if temp < 60 else "warm" if temp < 70 else "heiß"),
            "ram": mem.get("percent"), "ram_total": mem.get("total_mb"),
            "disk_free": s["disk"]["free_gb"], "disk_pct": s["disk"]["free_percent"],
            "up": duration(s["uptime_seconds"] or 0, dative=True), "app_up": duration(s["myweb_uptime_seconds"] or 0, dative=True),
            "db": s["db_size_mb"], "warnings": s.get("warnings") or [],
        }
    except Exception as exc:
        data["pi"] = {"error": type(exc).__name__}
    names = {"myweb": "Nautilus", "pihole-FTL": "Pi-hole", "tailscaled": "Tailscale"}
    data["exit"] = exit_node()
    try:
        data["dns"] = dns_check()
    except Exception as exc:
        data["dns"] = {"local": "?", "tailscale": "?", "mode": "", "mode_text": f"nicht prüfbar ({type(exc).__name__})", "ok": True}
    data["services"] = [(names.get(row.split(":")[0], row), row.split(": ", 1)[1] if ": " in row else "?") for row in _services()]
    try:
        info = updater.bunkeros()
        data["version"] = info.get("version", "?")
        data["auto"] = updater.auto_enabled()
    except Exception:
        data["version"], data["auto"] = "?", None
    try:
        data["mail"] = mail_watch.status()
    except Exception as exc:
        data["mail"] = {"error": type(exc).__name__}
    problems, hints, events = [], [], {}
    lines = log_lines(hours, limit=5000)
    for line in lines:
        m = _LINE.match(line)
        if not m:
            continue
        kind, group = classify(m.group(2), m.group(4))
        if kind == "problem":
            problems.append((m.group(1), m.group(4)))
        elif kind == "hint":
            hints.append((m.group(1), m.group(4)))
        elif group:
            events[group] = events.get(group, 0) + 1
    data["problems"], data["hints"], data["events"] = _grouped(problems), _grouped(hints), events
    data["problem_count"] = len(problems)
    data["journal"] = _journal(hours)
    data["lines"] = lines[-40:]
    starts = crashes = 0
    if data["journal"] and data["journal"][0].startswith("Dienst gestartet"):
        nums = re.findall(r"(\d+)×", data["journal"][0])
        if len(nums) == 2:
            starts, crashes = int(nums[0]), int(nums[1])
    data["starts"], data["crashes"] = starts, crashes
    # Gesamturteil
    down = [n for n, state in data["services"] if state in ("inactive", "failed", "deactivating")]   # „nicht abfragbar“ ist kein Ausfall
    pi = data["pi"]
    red = []
    if down:
        red.append(" und ".join(down) + (" läuft" if len(down) == 1 else " laufen") + " nicht")
    if crashes:
        red.append(f"Nautilus ist {crashes}× abgestürzt")
    if not data["dns"].get("ok", True):
        red.append("DNS über Pi-hole klappt nicht für alle Geräte (siehe Dienste → DNS)")
    if pi.get("temp") is not None and pi["temp"] >= 75:
        red.append(f"Pi ist sehr heiß ({_num(pi['temp'])} °C)")
    if pi.get("disk_pct") is not None and pi["disk_pct"] < 10:
        red.append("Speicher fast voll")
    if red:
        data["verdict"] = ("🔴", "Achtung: " + "; ".join(red))
    elif data["problems"] or pi.get("warnings"):
        n = len(data["problems"]) + len(pi.get("warnings") or [])
        data["verdict"] = ("⚠️", f"{n} {'Problem' if n == 1 else 'Probleme'} in den letzten {int(hours)} Std – Details unten")
    else:
        data["verdict"] = ("✅", f"Alles in Ordnung – keine Probleme in den letzten {int(hours)} Std")
    return data


def _service_line(data) -> str:
    words = {"inactive": "aus", "failed": "ausgefallen", "activating": "startet", "deactivating": "stoppt"}
    def one(name, state):
        if state == "active":
            return f"✅ {name}"
        if state in words:
            return f"{'⏳' if state == 'activating' else '❌'} {name} ({words[state]})"
        return f"❔ {name} (nicht abfragbar)"
    return " · ".join(one(n, st) for n, st in data["services"])


def _mail_line(m) -> str:
    if m.get("error"):
        return f"nicht lesbar ({m['error']})"
    if not m.get("on"):
        return "aus"
    text = f"an · zuletzt geprüft {m.get('checked', '–')} · letzte Mitteilung {m.get('sent', '–')}"
    return text + (f" · ⚠️ {m['error']}" if m.get("error") else "")


def _events_line(events: Dict[str, int]) -> str:
    return " · ".join(f"{g.split(' ', 1)[0]} {n}× {g.split(' ', 1)[1]}" for g, n in sorted(events.items(), key=lambda e: -e[1]))


def report(hours: float = 24, compact: bool = False) -> str:
    """Fehlerbericht als Text (für BIG GET und als Grundlage) – bereinigt."""
    d = collect(hours)
    pi, out = d["pi"], []
    icon, verdict = d["verdict"]
    out.append(f"{icon} {verdict}")
    if "error" in pi:
        out.append(f"🖥️ Pi: Status nicht lesbar ({pi['error']})")
    else:
        temp = f"{_num(pi['temp'])} °C ({pi['temp_word']})" if pi["temp"] is not None else "– °C"
        out.append("🖥️ Pi\n" + f"{temp} · RAM {pi['ram']} % belegt · {_num(pi['disk_free'])} GB frei\n"
                   f"läuft seit {pi['up']} · Nautilus seit {pi['app_up']} · BunkerOS {d['version']}"
                   + "".join(f"\n⚠️ {w}" for w in pi["warnings"]))
    out.append("🧩 Dienste\n" + _service_line(d) + f"\nExit-Node: {d['exit']}\nDNS: {_dns_line(d['dns'])}" + (f"\nAbstürze: {d['crashes']}" if d["crashes"] else ""))
    out.append("🔔 Wächter\n" + f"Mail-Wächter: {_mail_line(d['mail'])}\n"
               f"Auto-Update: {'an' if d['auto'] else 'aus' if d['auto'] is not None else '–'}")
    limit = 6 if compact else 25
    if d["problems"]:
        out.append(f"❌ Probleme ({len(d['problems'])})\n" + "\n".join(f"• {n}× {text} – zuletzt {when}" for n, when, text in d["problems"][:limit]))
    if d["hints"]:
        out.append(f"ℹ️ Hinweise ({len(d['hints'])})\n" + "\n".join(f"• {n}× {text} – zuletzt {when}" for n, when, text in d["hints"][:limit]))
    if d["events"]:
        out.append("📋 Sonst passiert\n" + _events_line(d["events"]))
    if not compact and d["lines"]:
        out.append("Letzte Log-Zeilen:\n" + "\n".join(d["lines"]))
    return redact("\n\n".join(out))


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def report_markdown(hours: float = 24, only_problems: bool = False) -> str:
    """Fehlerbericht für GitHub: Überschriften, Tabellen, Log-Zeilen aufklappbar – bereinigt."""
    d = collect(hours)
    pi, md = d["pi"], []
    icon, verdict = d["verdict"]
    md.append(f"## 🩺 Fehlerbericht{' – nur Probleme' if only_problems else ''}")
    md.append(f"**{icon} {verdict}**  \n_BunkerOS {d['version']} · {pi.get('host', '?')} · {d['now']:%d.%m.%Y %H:%M} · Zeitraum {int(hours)} Std_")
    if not only_problems:
        if "error" in pi:
            md.append(f"### 🖥️ Pi\nStatus nicht lesbar ({pi['error']})")
        else:
            temp = f"{_num(pi['temp'])} °C ({pi['temp_word']})" if pi["temp"] is not None else "–"
            rows = [("Temperatur", temp), ("Arbeitsspeicher", f"{pi['ram']} % belegt von {pi['ram_total']} MB"),
                    ("Speicherplatz", f"{_num(pi['disk_free'])} GB frei ({pi['disk_pct']} %)"),
                    ("Laufzeit", f"Pi seit {pi['up']} · Nautilus seit {pi['app_up']}"), ("Datenbank", f"{_num(pi['db'])} MB")]
            rows += [("⚠️ Warnung", w) for w in pi["warnings"]]
            md.append("### 🖥️ Pi\n| | |\n|---|---|\n" + "\n".join(f"| {k} | {_cell(v)} |" for k, v in rows))
        md.append("### 🧩 Dienste\n" + _service_line(d) + f"  \nExit-Node: {d['exit']}  \nDNS (Pi-hole): {_dns_line(d['dns'])}  \nNautilus gestartet: {d['starts']}× · abgestürzt: {d['crashes']}×")
        md.append("### 🔔 Wächter\n" + f"- Mail-Wächter: {_mail_line(d['mail'])}\n"
                  f"- Auto-Update: {'an' if d['auto'] else 'aus' if d['auto'] is not None else '–'}")
    if d["problems"]:
        md.append(f"### ❌ Probleme ({len(d['problems'])})\n| Anzahl | Zuletzt | Meldung |\n|---:|---|---|\n"
                  + "\n".join(f"| {n}× | {when} | {_cell(text)} |" for n, when, text in d["problems"][:30]))
    else:
        md.append("### ❌ Probleme\nKeine ✨")
    if d["hints"]:
        md.append("### ℹ️ Hinweise\n_Hat kurz gehakt, der Pi hat sich aber selbst geholfen._\n\n| Anzahl | Zuletzt | Meldung |\n|---:|---|---|\n"
                  + "\n".join(f"| {n}× | {when} | {_cell(text)} |" for n, when, text in d["hints"][:20]))
    if d["events"] and not only_problems:
        md.append("### 📋 Normaler Betrieb\n" + "\n".join(f"- {g.split(' ', 1)[0]} {n}× {g.split(' ', 1)[1]}"
                                                         for g, n in sorted(d["events"].items(), key=lambda e: -e[1])))
    journal = [ln for ln in d["journal"] if not ln.startswith("Dienst gestartet")]
    if journal:
        md.append("<details><summary>Systemjournal (Fehler)</summary>\n\n```text\n" + "\n".join(journal) + "\n```\n</details>")
    lines = d["lines"]
    if only_problems:
        lines = [ln for ln in lines if (m := _LINE.match(ln)) and classify(m.group(2), m.group(4))[0] != "event"]
    if lines:
        md.append(f"<details><summary>Letzte Log-Zeilen ({len(lines)})</summary>\n\n```text\n" + "\n".join(lines).replace("```", "ˋˋˋ") + "\n```\n</details>")
    return redact("\n\n".join(md))


def logs_text(hours: float = 24, word: str = "") -> str:
    lines = log_lines(hours, word, limit=300)
    head = f"## 📜 Log-Zeilen der letzten {hours:g} Std" + (f" mit „{word}“" if word else "")
    body = "\n".join(lines).replace("```", "ˋˋˋ") if lines else "keine ✨"
    return redact(f"{head}\n{len(lines)} Zeilen (Warnungen und Fehler, neueste unten)\n\n```text\n{body}\n```")


HELP = ("## 🩺 Befehle für den Pi\n"
        "Je ein Kommentar, der Befehl steht in der ersten Zeile. Der Pi antwortet innerhalb von etwa 2 Minuten.\n\n"
        "| Befehl | Antwort |\n|---|---|\n"
        "| `/diagnose` | ganzer Fehlerbericht der letzten 24 Std |\n"
        "| `/diagnose 6` | dasselbe für 6 Std (1–168) |\n"
        "| `/probleme` | nur Probleme und Hinweise, mit den passenden Log-Zeilen |\n"
        "| `/logs` | alle Warn- und Fehlerzeilen der letzten 24 Std |\n"
        "| `/logs 6 Mail` | nur 6 Std und nur Zeilen mit „Mail“ |\n"
        "| `/tailscale` | Tailscale am Pi: Geräte, direkt oder über Umweg, Verlauf der Verbindungen (`/tailscale 24` = 24 Std) |\n"
        "| `/dns` | DNS-Check: kommen die Anfragen der Geräte bei Pi-hole an, was wird blockiert (`/dns 60` = 60 Min) |\n"
        "| `/start` | Startmessungen der App: wann Seitenkopf, Startbild, Seite und erstes Bild zu sehen waren (weißer Blitz?) |\n"
        "| `/akku` | Akkumeldungen der ausgewählten Geräte (Schätzprobe an) der letzten 48 Std: jede Meldung, Lücken, Proben |\n"
        "| `/akku 72 iPhone` | 72 Std (1–336), nur Geräte, deren Name „iPhone“ enthält (`/akku 24 alle` = alle Geräte) |\n"
        "| `/hilfe` | diese Liste |\n\n"
        "Die Schnittstelle kann nur lesen – andere Befehle gibt es nicht. Passwörter, Tokens, Mailadressen und "
        "Absender werden vor dem Senden unkenntlich gemacht.")


def start_text() -> str:
    """/start – die letzten App-Starts (gemessen am iPhone): Zeiten in ms ab dem Antippen der App."""
    try:
        log = json.loads(meta_get("startlog") or "[]")
    except ValueError:
        log = []
    if not log:
        return "Noch keine Startmessung – einmal die App vom Home-Bildschirm neu öffnen und 10 Sekunden warten."
    rows = ["| Zeit | SW | Antwort | erstes Bild | Inhalt | CSS | Marken | iOS |", "|---|---|---|---|---|---|---|---|"]
    for e in log:
        marks = " · ".join(f"{m[0]} {m[1]}" for m in e.get("marks") or [])
        css = f"{e.get('css')}{' (Speicher)' if e.get('css_cached') else ''}" if e.get("css") is not None else "–"
        rows.append(f"| {str(e.get('at', ''))[5:16].replace('T', ' ')} | {'ja' if e.get('sw') else 'nein'} | {e.get('response') or '–'} | "
                    f"{e.get('paint') or '–'} | {e.get('fcp') or '–'} | {css} | {marks} | {e.get('ua') or '?'} |")
    return "## 📱 Startmessungen der App (ms ab Antippen)\n\n" + "\n".join(rows) + \
        "\n\n„erstes Bild“ = erster gezeichneter Frame, „startbild“ = Logo-Bild geschrieben, „seite“ = Inhalt vom Pi da."


def battery_text(hours: float = 48, name: str = "") -> str:
    """/akku – alle Akkumeldungen der gewählten Geräte: wann, wie viel, lädt, Auslöser, Lücken und Schätzproben."""
    from database import get_db
    from services import battery_probe
    now = time.time()
    since = now - hours * 3600
    try:
        sets = {s["device"]: s for s in battery_probe.settings()}
    except Exception:
        sets = {}
    with get_db() as conn:
        devices = [r["device"] for r in conn.execute("SELECT DISTINCT device FROM device_status ORDER BY device COLLATE NOCASE")]
    if name.lower() == "alle":
        chosen = devices
    elif name:
        chosen = [d for d in devices if name.lower() in d.lower() or name.lower() in geraete.name(d).lower()]
    else:
        chosen = [d for d in devices if sets.get(d, {}).get("enabled")] or devices
    if not chosen:
        return f"Kein Gerät gefunden{f' mit „{name}“' if name else ''}. Bekannte Geräte: " + (", ".join(devices) or "keine")
    fmt = lambda ts: datetime.fromtimestamp(ts).strftime("%a %d.%m. %H:%M").replace("Mon", "Mo").replace("Tue", "Di") \
        .replace("Wed", "Mi").replace("Thu", "Do").replace("Fri", "Fr").replace("Sat", "Sa").replace("Sun", "So")
    out = [f"## 🔋 Akkumeldungen der letzten {_num(hours, 0)} Std",
           f"Stand {datetime.now().strftime('%d.%m. %H:%M')} · Geräte: {', '.join(chosen)}"]
    for dev in chosen:
        with get_db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT ts, battery, charging, tag FROM device_status WHERE device = ? AND ts >= ? ORDER BY ts", (dev, since))]
            before = conn.execute("SELECT ts FROM device_status WHERE device = ? AND ts < ? ORDER BY ts DESC LIMIT 1",
                                  (dev, since)).fetchone()
            try:
                probes = [dict(r) for r in conn.execute(
                    "SELECT slot, ts, status, via, predicted, actual, error FROM battery_probes WHERE device = ? AND ts >= ? ORDER BY ts",
                    (dev, since))]
            except Exception:
                probes = []
        st = sets.get(dev, {})
        out.append(f"\n### {dev}" + (f" (heißt im Bunker „{geraete.name(dev)}“)" if geraete.name(dev) != dev else ""))
        out.append(f"Schätzprobe: {'an' if st.get('enabled') else 'aus'}" + (f" · Uhrzeiten {st.get('times')}" if st.get("enabled") else ""))
        if not rows:
            out.append("⚠️ Keine einzige Meldung in diesem Zeitraum." + (f" Letzte Meldung: {fmt(before['ts'])}." if before else ""))
        else:
            gaps, prev = [], before["ts"] if before else None
            table = ["| Zeit | Akku | lädt | Auslöser | seit vorher |", "|---|---|---|---|---|"]
            for r in rows:
                gap = (r["ts"] - prev) / 3600 if prev else None
                if gap is not None and gap >= 3:
                    gaps.append((prev, r["ts"], gap))
                mark = "" if gap is None else (f"**{_num(gap)} h** ⚠️" if gap >= 3 else f"{_num(gap)} h" if gap >= 1 else f"{gap * 60:.0f} min")
                table.append(f"| {fmt(r['ts'])} | {r['battery']} | {'⚡' if r['charging'] == 1 else '–' if r['charging'] == 0 else '?'} | "
                             f"{r['tag'] or '–'} | {mark} |")
                prev = r["ts"]
            tail_gap = (now - rows[-1]["ts"]) / 3600
            per_day = len(rows) / max(hours / 24, 1)
            out.append(f"{len(rows)} Meldungen (≈ {_num(per_day)} pro Tag) · letzte vor {_num(tail_gap)} h"
                       + (" ⚠️" if tail_gap >= 3 else ""))
            if gaps:
                out.append("Lücken ab 3 Std: " + "; ".join(f"{fmt(a)} → {fmt(b)} ({_num(g)} h)" for a, b, g in gaps[-12:]))
            tags = {}
            for r in rows:
                tags[r["tag"] or "ohne Auslöser"] = tags.get(r["tag"] or "ohne Auslöser", 0) + 1
            out.append("Auslöser: " + ", ".join(f"{k} {v}×" for k, v in sorted(tags.items(), key=lambda x: -x[1])))
            if len(table) > 152:
                table = table[:2] + ["| … | | | | ältere weggelassen |"] + table[-150:]
            out.append("\n" + "\n".join(table))
        if probes:
            counts = {}
            for p in probes:
                counts[p["status"]] = counts.get(p["status"], 0) + 1
            out.append("\nSchätzproben: " + ", ".join(f"{k} {v}×" for k, v in counts.items()))
            out.append("| Uhrzeit | Status | wie | geschätzt | echt | daneben |\n|---|---|---|---|---|---|")
            for p in probes[-40:]:
                out.append(f"| {p['slot']} | {p['status']} | {p['via'] or '–'} | {p['predicted'] if p['predicted'] is not None else '–'} | "
                           f"{p['actual'] if p['actual'] is not None else '–'} | {_num(p['error']) if p['error'] is not None else '–'} |")
    return redact("\n".join(out))


def answer(command: str) -> Optional[str]:
    """Erste Zeile eines Kommentars → Antwort als Markdown (None = kein Befehl)."""
    first = command.strip().splitlines()[0] if command.strip() else ""
    m = re.match(r"^\s*/(diagnose|probleme|logs|dns|tailscale|start|akku|hilfe|help)\b(.*)$", first, re.I)
    if not m:
        return None
    name, rest = m.group(1).lower(), m.group(2).split()
    hours = 24.0
    if rest and re.fullmatch(r"\d{1,3}", rest[0]):
        hours = float(min(168, max(1, int(rest.pop(0)))))
    word = rest[0] if rest and re.fullmatch(r"[\wäöüÄÖÜß.\-]{1,30}", rest[0]) else ""
    if name == "diagnose":
        return report_markdown(hours)
    if name == "probleme":
        return report_markdown(hours, only_problems=True)
    if name == "logs":
        return logs_text(hours, word)
    if name == "tailscale":
        return tailscale_text(hours if m.group(2).strip() else 6)
    if name == "start":
        return start_text()
    if name == "akku":
        args = m.group(2).split()
        hrs = 48.0
        if args and re.fullmatch(r"\d{1,3}", args[0]):
            hrs = float(min(336, max(1, int(args.pop(0)))))
        return battery_text(hrs, " ".join(args)[:40])
    if name == "dns":
        return dns_text(int(min(240, max(5, hours if rest or m.group(2).strip() else 30))))
    return HELP


# ---------- Brücke über ein GitHub-Issue ----------

def configured() -> bool:
    return bool(config.DIAG_TOKEN and config.DIAG_REPO)


def _api(method: str, path: str, body: Optional[dict] = None) -> Any:
    req = urllib.request.Request(f"https://api.github.com/repos/{config.DIAG_REPO}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "Nautilus-Diagnose",
                                          "Authorization": f"Bearer {config.DIAG_TOKEN}",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    if body is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read() or b"null")


def _issue() -> int:
    """Nummer des Diagnose-Issues: aus der .env, gemerkt oder gesucht – sonst einmalig anlegen."""
    if config.DIAG_ISSUE:
        return int(config.DIAG_ISSUE)
    known = meta_get("diag_issue")
    if known and known.isdigit():
        return int(known)
    for issue in _api("GET", "/issues?state=open&per_page=100") or []:
        if issue.get("title") == ISSUE_TITLE and "pull_request" not in issue:
            meta_set("diag_issue", str(issue["number"]))
            return int(issue["number"])
    issue = _api("POST", "/issues", {"title": ISSUE_TITLE, "body": MARKER + "\nHier antwortet der Pi auf Diagnose-Befehle.\n\n" + HELP})
    meta_set("diag_issue", str(issue["number"]))
    return int(issue["number"])


def _post(number: int, text: str) -> None:
    if len(text) > MAX_COMMENT:
        text = text[:MAX_COMMENT] + "\n\n… (gekürzt)"
    _api("POST", f"/issues/{number}/comments", {"body": f"{MARKER}\n{text}"})


def tick() -> None:
    if not configured():
        return
    if _state["last"] and time.monotonic() - _state["last"] < CHECK_EVERY:
        return
    _state["last"] = time.monotonic()
    try:
        number = _issue()
        since = meta_get("diag_since")
        if not since:                                   # beim ersten Mal nur merken – alte Kommentare nicht beantworten
            meta_set("diag_since", datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"))
            meta_set("diag_last_id", "0")
            return
        last_id = int(meta_get("diag_last_id") or 0)
        comments = _api("GET", f"/issues/{number}/comments?since={since}&per_page=50") or []
        for c in sorted(comments, key=lambda c: c["id"]):
            if c["id"] <= last_id or MARKER in (c.get("body") or ""):
                continue
            last_id = c["id"]
            meta_set("diag_last_id", str(last_id))
            meta_set("diag_since", c.get("created_at") or since)
            text = answer(c.get("body") or "")
            if text is not None:
                _post(number, text)
                log.info("Diagnose beantwortet (Kommentar %s)", c["id"])
        meta_set("diag_status", json.dumps({"checked": datetime.now().strftime("%d.%m. %H:%M"), "issue": number, "error": ""}))
    except Exception as exc:
        meta_set("diag_status", json.dumps({"checked": datetime.now().strftime("%d.%m. %H:%M"), "error": redact(str(exc))[:200]}))
        log.warning("Diagnose-Brücke: %s", redact(str(exc)))
