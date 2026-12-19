"""Zustand des Raspberry Pi – liest direkt aus /proc und /sys, ohne Zusatzpakete."""
import os
import shutil
import socket
import subprocess
import time
from typing import Any, Dict, List, Optional

from config import DB_PATH
from services.i18n import t as _tr

TEMP_WARN = 75.0      # °C – ab 80 °C drosselt der Pi
DISK_WARN_PERCENT = 10  # Warnung, wenn weniger frei ist
MEM_WARN_PERCENT = 90

_START_TIME = time.time()

# Bits von "vcgencmd get_throttled"
_THROTTLE_NOW = {0: "Unterspannung", 1: "Takt begrenzt", 2: "gedrosselt", 3: "Temperaturlimit"}
_THROTTLE_PAST = {16: "Unterspannung", 17: "Takt begrenzt", 18: "gedrosselt", 19: "Temperaturlimit"}


def _read(path: str) -> Optional[str]:
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def _cpu_temp() -> Optional[float]:
    from services.power import cpu_temp     # gemeinsame, geglättete Messung (gleicher Wert überall)
    return cpu_temp()


def _memory() -> Optional[Dict[str, float]]:
    raw = _read("/proc/meminfo")
    if not raw:
        return None
    info = {}
    for line in raw.splitlines():
        key, _, rest = line.partition(":")
        info[key] = int(rest.split()[0]) if rest.split() else 0
    total = info.get("MemTotal", 0) / 1024
    available = info.get("MemAvailable", 0) / 1024
    if not total:
        return None
    used = total - available
    return {"total_mb": round(total), "used_mb": round(used), "percent": round(used / total * 100)}


def _uptime() -> Optional[float]:
    raw = _read("/proc/uptime")
    return float(raw.split()[0]) if raw else None


def _throttled() -> Optional[Dict[str, List[str]]]:
    """Stromversorgung/Drosselung – nur auf dem Pi verfügbar."""
    try:
        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3)
        value = int(out.stdout.strip().split("=")[1], 16)
    except Exception:
        return None
    return {
        "now": [text for bit, text in _THROTTLE_NOW.items() if value & (1 << bit)],
        "since_boot": [text for bit, text in _THROTTLE_PAST.items() if value & (1 << bit)],
    }


def get_status() -> Dict[str, Any]:
    disk = shutil.disk_usage("/")
    load1, load5, _ = os.getloadavg()
    status: Dict[str, Any] = {
        "hostname": socket.gethostname(),
        "cpu_temp": _cpu_temp(),
        "load": round(load1, 2),
        "load_percent": round(load5 / (os.cpu_count() or 1) * 100),
        "memory": _memory(),
        "disk": {
            "total_gb": round(disk.total / 1e9, 1),
            "free_gb": round(disk.free / 1e9, 1),
            "free_percent": round(disk.free / disk.total * 100),
        },
        "uptime_seconds": _uptime(),
        "myweb_uptime_seconds": round(time.time() - _START_TIME),
        "db_size_mb": round(DB_PATH.stat().st_size / 1e6, 2) if DB_PATH.exists() else 0,
        "power": _throttled(),
        "cpu_load": load_info(),
    }
    status["warnings"] = _warnings(status)
    return status


def _warnings(s: Dict[str, Any]) -> List[str]:
    warnings = []
    if s["cpu_temp"] is not None and s["cpu_temp"] >= TEMP_WARN:
        warnings.append(_tr("CPU ist sehr warm ({v0} °C)", v0=format(s['cpu_temp'], '.0f')))
    if s["disk"]["free_percent"] < DISK_WARN_PERCENT:
        warnings.append(_tr("SD-Karte fast voll (nur {v0} GB frei)", v0=s['disk']['free_gb']))
    if s["memory"] and s["memory"]["percent"] >= MEM_WARN_PERCENT:
        warnings.append(_tr("Arbeitsspeicher fast voll ({v0} %)", v0=s['memory']['percent']))
    if s["power"] and s["power"]["now"]:
        warnings.append(_tr("Stromversorgung: ") + ", ".join(s["power"]["now"]) + _tr(" – Netzteil prüfen"))
    elif s["power"] and "Unterspannung" in s["power"]["since_boot"]:
        warnings.append(_tr("Seit dem Start gab es Unterspannung – Netzteil/Kabel prüfen"))
    return warnings


# ---------- Wer heizt? CPU-Verbrauch von Nautilus und den größten Prozessen ----------
# Wird vom Hintergrund-Zeitplan etwa alle 30 s aufgerufen; der Vergleich zweier Messungen ergibt
# die Auslastung dazwischen. Nur /proc und /sys – kostet am Pi 3 wenige Millisekunden.

_TICKS = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
_CORES = os.cpu_count() or 1
_last_sample: Optional[Dict[str, Any]] = None
_load: Dict[str, Any] = {"nautilus": None, "top": [], "at": None}


def _own_cpu_seconds() -> Optional[float]:
    """CPU-Zeit des ganzen Dienstes (inkl. Terminal-Shell & Co.) – aus der cgroup, sonst nur dieser Prozess."""
    try:
        rel = next(l.split(":", 2)[2] for l in _read("/proc/self/cgroup").splitlines() if l.startswith("0::"))
        if rel.strip() in ("", "/"):
            raise ValueError(_tr("keine eigene cgroup"))     # sonst wäre es die CPU-Zeit des ganzen Systems
        for line in open(f"/sys/fs/cgroup{rel.strip()}/cpu.stat"):
            if line.startswith("usage_usec"):
                return int(line.split()[1]) / 1e6
    except Exception:
        pass
    try:
        fields = _read("/proc/self/stat").rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / _TICKS
    except Exception:
        return None


def _process_ticks() -> Dict[int, tuple]:
    out: Dict[int, tuple] = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat") as f:
                raw = f.read()
            comm = raw[raw.index("(") + 1: raw.rindex(")")]
            fields = raw.rsplit(")", 1)[1].split()
            out[int(name)] = (comm, int(fields[11]) + int(fields[12]))
        except (OSError, ValueError, IndexError):
            continue
    return out


def sample_load() -> None:
    """Neue Messung; berechnet den Verbrauch seit der letzten."""
    global _last_sample
    now = time.monotonic()
    sample = {"t": now, "own": _own_cpu_seconds(), "procs": _process_ticks()}
    prev = _last_sample
    _last_sample = sample
    if not prev or now - prev["t"] < 5:
        return
    wall = (now - prev["t"]) * _CORES
    if sample["own"] is not None and prev["own"] is not None:
        _load["nautilus"] = round(max(0.0, sample["own"] - prev["own"]) / wall * 100, 1)
    usage: Dict[str, float] = {}
    for pid, (comm, ticks) in sample["procs"].items():
        before = prev["procs"].get(pid)
        if before and before[0] == comm and ticks >= before[1]:
            usage[comm] = usage.get(comm, 0.0) + (ticks - before[1]) / _TICKS
    top = sorted(usage.items(), key=lambda x: -x[1])[:4]
    _load["top"] = [(name, round(sec / wall * 100, 1)) for name, sec in top if sec / wall * 100 >= 0.5]
    _load["at"] = time.time()


def load_info() -> Dict[str, Any]:
    """Letzte Messung: Anteil von Nautilus an der CPU und die größten Verbraucher (in % der ganzen CPU)."""
    return dict(_load)


def load_text() -> str:
    info = load_info()
    if info["nautilus"] is None:
        return _tr("Last-Messung läuft noch (braucht etwa eine Minute nach dem Start).")
    text = _tr("Nautilus selbst: {v0} % der CPU", v0=str(info['nautilus']).replace('.', ','))
    if info["top"]:
        text += _tr("\nGrößte Verbraucher: ") + ", ".join(f"{n} {str(p).replace('.', ',')} %" for n, p in info["top"])
    return text
