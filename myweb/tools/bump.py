#!/usr/bin/env python3
"""BunkerOS-Versionsnummer erhöhen:  python3 tools/bump.py groß|mittel|klein "Kurztitel" "Punkt 1" "Punkt 2" …

Schema Vx.y.z – x, y, z ≥ 1 (seit Dezember 2026 dürfen y und z auch über 9 gehen, kein Übertrag mehr).
  groß   → x + 1, y = 1, z = 1
  mittel → y + 1, z = 1
  klein  → z + 1
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "bunkeros.json"


def parse(v: str):
    m = re.fullmatch(r"V(\d+)\.(\d+)\.(\d+)", v.strip())
    if not m:
        raise ValueError(f"Keine gültige BunkerOS-Version: {v!r}")
    return [int(x) for x in m.groups()]


def bump(v: str, size: str) -> str:
    x, y, z = parse(v)
    if size == "groß":
        x, y, z = x + 1, 1, 1
    elif size == "mittel":
        y, z = y + 1, 1
    elif size == "klein":
        z += 1
    else:
        raise ValueError("Größe: groß, mittel oder klein")
    return f"V{x}.{y}.{z}"


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    data = json.loads(FILE.read_text())
    new = bump(data["version"], sys.argv[1])
    data["version"] = new
    data["history"].insert(0, {"version": new, "date": date.today().isoformat(), "size": sys.argv[1],
                               "text": sys.argv[2], "details": sys.argv[3:]})
    data["history"] = data["history"][:40]
    FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(new)
