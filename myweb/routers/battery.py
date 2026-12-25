"""Endpunkte für Akkustände der Geräte."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from auth import require_auth
from database import get_db
import config
from services.alerts import battery_percent, check_battery
from services import geraete
from services.i18n import t as _tr
from services import myway

router = APIRouter(prefix="/battery", tags=["battery"], dependencies=[Depends(require_auth)])

YES = {"1", "true", "ja", "yes", "wahr", "an", "lädt", "laedt", "wird geladen", "charging", "verbunden"}
NO = {"0", "false", "nein", "no", "falsch", "aus", "entlädt", "akku", "nicht verbunden", "unplugged"}


class BatteryReport(BaseModel):
    device: str = Field(min_length=1, max_length=100)
    battery: Union[str, float, int]
    # optional – ohne Zeitstempel gilt "jetzt"
    timestamp: Optional[str] = None
    # optional – lädt das Gerät gerade? (true/false, "Ja"/"Nein" …)
    charging: Optional[Union[bool, str, int]] = None
    # optional – was die Meldung ausgelöst hat (Eingabe der Automation): "schwelle", "auf Video", "zu Video" …
    trigger: Optional[Union[str, int, float]] = None

    @field_validator("device")
    @classmethod
    def strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError(_tr("darf nicht leer sein"))
        return value

    @field_validator("battery")
    @classmethod
    def check_battery_value(cls, value: Union[str, float, int]) -> str:
        if battery_percent(value) is None:
            raise ValueError(_tr("enthält keine Zahl, z. B. 71 oder „71 %“"))
        return str(value).strip()[:20]

    @field_validator("timestamp")
    @classmethod
    def check_timestamp(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(_tr("muss ISO-8601 sein, z. B. 2026-09-27T17:58:00+02:00"))
        if parsed.tzinfo is None:
            parsed = parsed.astimezone()        # ohne Zeitzone → Zeitzone des Pi
        return parsed.isoformat()

    @field_validator("trigger")
    @classmethod
    def clean_trigger(cls, value) -> Optional[str]:
        from services.battery_stats import clean_tag
        return clean_tag(value)

    @field_validator("charging")
    @classmethod
    def check_charging(cls, value) -> Optional[bool]:
        if value is None or isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in YES:
            return True
        if text in NO:
            return False
        return None


def latest_per_device() -> List[Dict[str, Any]]:
    """Neueste Meldung pro Gerät."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT device, battery, timestamp, ts, charging, tag FROM (
                SELECT device, battery, timestamp, ts, charging, tag,
                       ROW_NUMBER() OVER (PARTITION BY device ORDER BY ts DESC, id DESC) AS rn
                FROM device_status
            )
            WHERE rn = 1
            ORDER BY device COLLATE NOCASE
            """
        ).fetchall()
    return [dict(row) for row in rows]


# So viele Punkte pro Gerät reichen für ein scharfes Diagramm – mehr belastet nur den Pi.
MAX_POINTS = 400


def battery_history(hours: int) -> Dict[str, Any]:
    """Akkustände der letzten `hours` Stunden, pro Gerät als [Zeit in ms, Prozent, lädt]."""
    now = datetime.now(timezone.utc).timestamp()
    start = now - hours * 3600
    with get_db() as conn:
        rows = conn.execute(
            "SELECT device, battery, ts, charging FROM device_status WHERE ts >= ? ORDER BY ts, id", (start,)
        ).fetchall()
        # Je Gerät die letzte Meldung VOR dem Zeitraum – damit die Linie am linken Rand
        # einsteigt, statt mitten im Diagramm in der Luft zu beginnen.
        before = conn.execute(
            """
            SELECT device, battery, ts, charging FROM (
                SELECT device, battery, ts, charging,
                       ROW_NUMBER() OVER (PARTITION BY device ORDER BY ts DESC, id DESC) AS rn
                FROM device_status WHERE ts < ? AND ts >= ?
            ) WHERE rn = 1
            """,
            (start, start - 48 * 3600),
        ).fetchall()
        # Alle Geräte (nicht nur die im Zeitraum), damit jedes immer dieselbe Farbe behält.
        all_devices = [r["device"] for r in conn.execute(
            "SELECT DISTINCT device FROM device_status ORDER BY device COLLATE NOCASE"
        ).fetchall()]

    points: Dict[str, List[List[float]]] = {}
    in_range = {row["device"] for row in rows}
    for row in list(before) + list(rows):
        if row["device"] not in in_range:   # nur Geräte, die im Zeitraum auch gemeldet haben
            continue
        percent = battery_percent(row["battery"])
        if percent is None or row["ts"] is None:
            continue
        point = [row["ts"] * 1000, percent]
        if row["charging"] is not None:
            point.append(int(row["charging"]))
        points.setdefault(row["device"], []).append(point)

    devices = []
    for name, series in points.items():
        if len(series) > MAX_POINTS:  # gleichmäßig ausdünnen, letzten Punkt behalten
            step = len(series) / MAX_POINTS
            series = [series[int(i * step)] for i in range(MAX_POINTS - 1)] + [series[-1]]
        devices.append({"device": name, "points": series})
    return {
        "hours": hours,
        "threshold": myway.get("BATTERY_ALERT_THRESHOLD"),
        "all_devices": all_devices,
        "names": geraete.names(),
        "devices": devices,
    }


@router.get("/history")
def get_battery_history(hours: int = Query(24, ge=1, le=24 * 90)) -> Dict[str, Any]:
    return battery_history(hours)


def _previous(device: str, before: Optional[float] = None):
    """(Prozent, lädt) der Meldung direkt davor – oder (None, None)."""
    with get_db() as conn:
        row = conn.execute("SELECT battery, charging FROM device_status WHERE device = ? AND ts <= ? "
                           "ORDER BY ts DESC, id DESC LIMIT 1",
                           (device, before if before is not None else 1e12)).fetchone()
    return (battery_percent(row["battery"]), row["charging"]) if row else (None, None)


def _carry_charging(percent: Optional[int], previous: Optional[int], prev_charging: Optional[int]) -> Optional[int]:
    """Kein Ladezustand mitgeschickt? Vom letzten Mal übernehmen, solange der Akku dazu passt.

    Die Automation "Ladegerät verbunden" meldet "lädt" – folgende Akkustand-Meldungen ohne Angabe
    gelten weiter als "lädt", bis der Akku sinkt (dann wurde wohl unbemerkt abgesteckt).
    """
    if prev_charging is None or percent is None or previous is None:
        return None
    if prev_charging == 1:
        return 1 if percent >= previous else None
    return 0 if percent <= previous else None


MERGE_WINDOW_S = 120        # gleiche Meldung innerhalb von 2 Minuten = Doppelmeldung
RISE_MIN = 2                # so viel Prozent mehr als vorher = es wurde zwischendurch geladen
RISE_WINDOW_S = 30 * 60


def _is_app(tag: Optional[str]) -> bool:
    return bool(tag) and tag.split(" ", 1)[0] in ("auf", "zu")


def _last_row(device: str, ts: float) -> Optional[Dict[str, Any]]:
    """Letzte gespeicherte Meldung bis zu diesem Zeitpunkt (mit id, Prozent, Ladezustand, Auslöser)."""
    with get_db() as conn:
        row = conn.execute("SELECT id, battery, ts, charging, tag FROM device_status WHERE device = ? AND ts <= ? "
                           "ORDER BY ts DESC, id DESC LIMIT 1", (device, ts)).fetchone()
    if not row:
        return None
    out = dict(row)
    out["percent"] = battery_percent(row["battery"])
    return out


def _mergeable(last: Dict[str, Any], percent: Optional[int], tag: Optional[str], ts: float) -> bool:
    """Doppelmeldung? Gleicher Akkustand kurz hintereinander – und es geht kein wichtiger Auslöser verloren
    (Antwort auf eine Schätzprobe, Schwelle, Stromsparmodus bleiben eigene Meldungen)."""
    if percent is None or last["percent"] != percent or not 0 <= ts - last["ts"] <= MERGE_WINDOW_S:
        return False
    if not tag or tag == last["tag"]:
        return True
    return _is_app(tag) and (_is_app(last["tag"]) or not last["tag"])


@router.post("")
def add_battery(report: BatteryReport, background: BackgroundTasks, request: Request) -> Dict[str, Any]:
    timestamp = report.timestamp or datetime.now().astimezone().isoformat(timespec="seconds")
    try:                                   # von welcher Tailscale-Adresse kommt das Gerät? (für das Nutzungs-Signal)
        from services import activity
        activity.remember_ip(report.device, request.client.host if request.client else None)
    except Exception:
        pass
    ts = datetime.fromisoformat(timestamp).timestamp()
    previous, prev_charging = _previous(report.device, before=ts)
    percent = battery_percent(report.battery)
    charging = int(report.charging) if report.charging is not None else \
        _carry_charging(percent, previous, prev_charging)
    last = _last_row(report.device, ts)
    if last and _mergeable(last, percent, report.trigger, ts):
        # Doppelmeldung (gleicher Akkustand, < 2 Min): nicht neu speichern, nur Ladezustand/App-Auslöser nachziehen
        merged_tag = report.trigger if report.trigger and (not last["tag"] or _is_app(last["tag"])) else last["tag"]
        merged_charging = charging if report.charging is not None else last["charging"]
        with get_db() as conn:
            conn.execute("UPDATE device_status SET charging = ?, tag = ? WHERE id = ?", (merged_charging, merged_tag, last["id"]))
        try:
            from services import battery_probe
            battery_probe.on_report(report.device, percent, last["ts"],
                                    bool(merged_charging) if merged_charging is not None else None, merged_tag)
        except Exception:
            pass
        return {"status": "ok", "percent": percent, "merged": True,
                "message": _tr("{v0}: {percent} % – gleiche Meldung wie eben, zusammengelegt.", v0=geraete.name(report.device), percent=percent)}
    if charging != 1 and last and last["percent"] is not None and percent is not None \
            and percent - last["percent"] >= RISE_MIN and 0 <= ts - last["ts"] <= RISE_WINDOW_S:
        # Akku ist seit der letzten Meldung gestiegen → in der Zwischenzeit wurde geladen
        with get_db() as conn:
            conn.execute("UPDATE device_status SET charging = 1 WHERE id = ?", (last["id"],))
        if report.charging is None:
            charging = 1
    with get_db() as conn:
        conn.execute(
            "INSERT INTO device_status (device, battery, timestamp, ts, charging, tag) VALUES (?, ?, ?, ?, ?, ?)",
            (report.device, report.battery, timestamp, ts, charging, report.trigger),
        )
    # Benachrichtigungen im Hintergrund, damit der Kurzbefehl nicht warten muss – aber nur für frische
    # Meldungen: eine nachgereichte alte Meldung (z. B. mit Zeitstempel von gestern) soll nicht warnen.
    fresh = datetime.now(timezone.utc).timestamp() - ts < 2 * 3600
    if fresh:
        background.add_task(check_battery, report.device, report.battery, timestamp,
                            None if charging is None else bool(charging), previous)
    state = _tr(" ⚡ lädt") if charging else ""
    if report.trigger:
        state += f" ({report.trigger})"
    try:
        from services import battery_probe   # hier importiert: vermeidet Zirkelbezug
        probe = battery_probe.on_report(report.device, percent, ts, bool(charging) if charging is not None else None,
                                        report.trigger)
    except Exception:
        probe = None
    if probe and probe.get("disturbed"):
        state += _tr(" – Schätzprobe zählt nicht (zwischendurch geladen)")
    elif probe and probe.get("error") is not None:
        miss = abs(probe["error"])
        state += _tr(" – Schätzprobe: ") + (_tr("genau getroffen 🎯") if miss < 1 else _tr("{v0} % daneben", v0=format(miss, '.0f')))
        if not probe.get("by_hand"):
            state += _tr(" (automatische Meldung)")
    return {"status": "ok", "percent": percent, "message": _tr("{v0}: {percent} %{state} gespeichert.", v0=geraete.name(report.device), percent=percent, state=state)}


@router.get("")
def get_battery() -> List[Dict[str, Any]]:
    return latest_per_device()


def prune(days: int = 400) -> int:
    """Uralte Meldungen wegräumen (Diagramm zeigt höchstens 90 Tage, Auswertung 30)."""
    cutoff = datetime.now(timezone.utc).timestamp() - days * 86400
    with get_db() as conn:
        return conn.execute("DELETE FROM device_status WHERE ts < ?", (cutoff,)).rowcount


# ---------- Akkustandschätzung (Schätzproben) ----------

class ProbeSettings(BaseModel):
    device: str = Field(min_length=1, max_length=100)
    enabled: bool = False
    times: str = Field(default="", max_length=200)


class ProbeNow(BaseModel):
    device: str = Field(min_length=1, max_length=100)


@router.get("/probe")
def probe_settings() -> List[Dict[str, Any]]:
    from services import battery_probe
    return battery_probe.settings()


@router.post("/probe")
def probe_save(body: ProbeSettings) -> Dict[str, Any]:
    from services import battery_probe
    return battery_probe.save(body.device, body.enabled, body.times)


@router.post("/probe/now")
def probe_now(body: ProbeNow, request: Request) -> Dict[str, Any]:
    """Probe sofort verschicken (Knopf „Jetzt testen“)."""
    from services import battery_probe
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))
    return battery_probe.request(body.device, "test " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


# ---------- Geräte: Anzeigename, falsch zugeordnete Meldungen ----------

class DeviceName(BaseModel):
    device: str = Field(min_length=1, max_length=100)
    name: str = Field(default="", max_length=200)


class SortOut(BaseModel):
    device: str = Field(min_length=1, max_length=100)
    ids: List[int] = Field(min_length=1, max_length=geraete.SHOW)
    target: Optional[str] = Field(default=None, min_length=1, max_length=100)      # ohne Ziel = löschen


def _device_call(fn, *args) -> Dict[str, Any]:
    try:
        return fn(*args)
    except geraete.DeviceError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/geraet/name")
def device_rename(body: DeviceName) -> Dict[str, Any]:
    return _device_call(geraete.rename, body.device, body.name)


@router.get("/geraet/meldungen")
def device_reports(device: str = Query(min_length=1, max_length=100)) -> Dict[str, Any]:
    return _device_call(geraete.reports, device)


@router.post("/geraet/meldungen")
def device_sort_out(body: SortOut) -> Dict[str, Any]:
    return _device_call(geraete.sort_out, body.device, body.ids, body.target)
