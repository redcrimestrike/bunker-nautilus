"""Diagnose-Befehl sofort ausführen und die Antwort ins Diagnose-Issue auf GitHub schreiben (ohne Warten auf die Brücke).

Aufruf am Pi (im Projektordner):   venv/bin/python tools/diag.py akku
                venv/bin/python tools/diag.py akku 72 iPhone
                venv/bin/python tools/diag.py diagnose 6
Am Bildschirm erscheint nur, ob es geklappt hat – keine Daten, keine Schlüssel. Die Antwort steht dann im Issue.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import diagnose  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print("Bitte einen Befehl angeben, z. B.:  tools/diag.py akku")
        return 1
    command = "/" + " ".join(sys.argv[1:]).lstrip("/")
    text = diagnose.answer(command)
    if text is None:
        print("Unbekannter Befehl. Möglich sind die Befehle aus /hilfe, z. B. akku, diagnose, probleme, logs, start.")
        return 1
    if not diagnose.configured():
        print("Die Diagnose-Brücke ist nicht eingerichtet (DIAG-Schlüssel fehlt in der .env).")
        return 1
    try:
        number = diagnose._issue()
        diagnose._post(number, f"**Am Pi ausgeführt:** `{command}`\n\n{text}")
    except Exception as exc:
        print("Senden an GitHub hat nicht geklappt:", diagnose.redact(str(exc))[:200])
        return 1
    print(f"✅ Gesendet: Antwort auf {command} steht jetzt im Diagnose-Issue #{number}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
