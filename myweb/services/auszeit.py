"""Pi wird abgedreht: vorher ansagen, dann kommt nach dem Einschalten keine Meldung „Der Pi wurde neu gestartet“.

Zwei Wege zählen als geplant:
- angesagt (BIG Command „🔌 Pi wird abgedreht“ oder System-Karte). Gilt, wenn der Pi innerhalb von 12 Stunden danach ausgeht –
  ein Stromausfall Tage später wird also trotzdem gemeldet. Nach dem Einschalten ist die Ansage verbraucht.
- ordentlich heruntergefahren oder neu gestartet (sudo shutdown / reboot): merkt Nautilus beim Beenden selbst.
"""
import logging
import subprocess
import time
from typing import Any, Dict, Optional

from database import get_db, meta_get, meta_set
from services.i18n import t as _tr

log = logging.getLogger("myweb")
ANNOUNCED, CLEAN = "auszeit_angesagt", "auszeit_sauber"
VALID_S = 12 * 3600


def _stamp(key: str) -> float:
    try:
        return float(meta_get(key) or 0)
    except ValueError:
        return 0.0


def announce(on: bool = True) -> Dict[str, Any]:
    meta_set(ANNOUNCED, str(time.time()) if on else None)
    if not on:
        return {**state(), "message": _tr("🔌 Alles klar, der Pi bleibt an. Einen Neustart melde ich wieder wie gewohnt.")}
    return {**state(), "message": _tr("🔌 Ist notiert: Nach dem Einschalten kommt keine Neustart-Meldung.\nDas gilt, wenn Du ihn in den nächsten 12 Stunden abdrehst. Am schonendsten ist es, ihn vorher herunterzufahren (sudo shutdown -h now) und zu warten, bis die grüne Lampe aus ist.")}


def state() -> Dict[str, Any]:
    left = _stamp(ANNOUNCED) + VALID_S - time.time()
    return {"active": 0 < left <= VALID_S}


def note_stop() -> None:
    """Beim Beenden von Nautilus: Fährt gerade der ganze Pi herunter? Dann war es Absicht und kein Stromausfall."""
    try:
        res = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True, timeout=3)
        if res.stdout.strip() == "stopping":
            meta_set(CLEAN, str(time.time()))
    except Exception:
        pass


def _last_alive(before: float) -> Optional[float]:
    """Letztes Lebenszeichen vor diesem Start (die Temperatur wird laufend aufgezeichnet)."""
    with get_db() as conn:
        row = conn.execute("SELECT MAX(ts) AS ts FROM temps WHERE ts < ?", (int(before),)).fetchone()
    return float(row["ts"]) if row and row["ts"] else None


def was_planned(booted: float) -> bool:
    """Nach dem Hochfahren: War das Ausschalten geplant? Der Vermerk ist danach verbraucht."""
    announced, clean = _stamp(ANNOUNCED), _stamp(CLEAN)
    meta_set(ANNOUNCED, None)
    meta_set(CLEAN, None)
    off = _last_alive(booted)
    # Der Pi hat keine eigene Uhr: Gleich nach dem Start kann die Zeit noch falsch sein, daher nur Abstände vor dem Ausschalten prüfen
    if clean and (off is None or clean > off - 600):
        return True
    return bool(announced) and (off is None or off - announced < VALID_S)
