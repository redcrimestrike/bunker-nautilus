"""Akku-Warnungen: eine Mail pro Absinken unter die Schwelle, kein Dauerfeuer."""
import logging
import re
import time
from datetime import datetime
from typing import Any, Optional

import config
from database import get_db
from services.notify import HIGH, LOW, channels, notify
from utils import readable_time
from services import geraete
from services.i18n import t as _tr
from services import myway

log = logging.getLogger("myweb")

# Erst wenn der Akku wieder so viele Prozentpunkte über der Schwelle liegt,
# wird die Warnung "zurückgesetzt" – verhindert Mails beim Pendeln um 20 %.
RESET_MARGIN = 10


def battery_percent(value: Any) -> Optional[int]:
    """"71", "71 %", "71,5", 71.0 → 71 · "0,71" / 0.71 (Anteil statt Prozent) → 71."""
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        match = re.search(r"\d+(?:[.,]\d+)?", str(value))
        if not match:
            return None
        number = float(match.group().replace(",", "."))
    if 0 < number <= 1 and not float(number).is_integer():
        number *= 100            # Kurzbefehl hat einen Anteil (0–1) geschickt
    return max(0, min(100, round(number)))


FULL_QUIET = (22, 7)     # nachts (Laden über Nacht) kein "voll"-Push


def check_full(device: str, percent: int, charging: Optional[bool], previous: Optional[int]) -> None:
    """Einmal melden, wenn ein Gerät beim Laden 100 % erreicht – Kabel kann ab."""
    if not myway.get("BATTERY_FULL_PUSH") or percent < 100 or charging is False:
        return
    if previous is None or previous >= 100:
        return                  # war schon voll oder kein Vergleich möglich
    hour = datetime.now().hour
    if hour >= FULL_QUIET[0] or hour < FULL_QUIET[1]:
        return
    key = f"battery_full:{device}"
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        if row and time.time() - float(row["value"]) < 3 * 3600:
            return
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                     (key, str(time.time())))
    notify(_tr("🔋 {device} ist voll geladen", device=geraete.name(device)), _tr("100 % erreicht – das Ladekabel kann ab."), priority=LOW, tags=["battery"], kind="akku")


def check_battery(device: str, battery: str, timestamp: str,
                  charging: Optional[bool] = None, previous: Optional[int] = None) -> None:
    """Wird nach jeder neuen Akku-Meldung im Hintergrund aufgerufen."""
    percent = battery_percent(battery)
    if percent is None:
        return
    check_full(device, percent, charging, previous)
    threshold = myway.get("BATTERY_ALERT_THRESHOLD")

    with get_db() as conn:
        row = conn.execute("SELECT low FROM battery_alerts WHERE device = ?", (device,)).fetchone()
        already_warned = bool(row and row["low"])

        if percent >= threshold + RESET_MARGIN and already_warned:
            conn.execute("UPDATE battery_alerts SET low = 0 WHERE device = ?", (device,))
            return
        # hängt schon am Ladekabel → keine Warnung nötig
        if percent > threshold or already_warned or not channels() or charging:
            return
        conn.execute(
            "INSERT INTO battery_alerts (device, low) VALUES (?, 1) "
            "ON CONFLICT(device) DO UPDATE SET low = 1",
            (device,),
        )

    sent = notify(
        _tr("🪫 {device}: Akku bei {percent} %", device=geraete.name(device), percent=percent),
        _tr("Der Akku von „{device}“ ist auf {percent} % gefallen.\nGemeldet: {v2}\n\nDie nächste Warnung kommt erst, wenn das Gerät zwischendurch auf mindestens {v3} % geladen war.", device=geraete.name(device), percent=percent, v2=readable_time(timestamp), v3=threshold + RESET_MARGIN),
        priority=HIGH, tags=["battery"],
     kind="akku")
    if not sent:
        log.warning("Akku-Warnung für %s konnte nicht gesendet werden", device)
        # Beim nächsten Bericht erneut versuchen.
        with get_db() as conn:
            conn.execute("UPDATE battery_alerts SET low = 0 WHERE device = ?", (device,))
