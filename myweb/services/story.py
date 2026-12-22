"""Storymode „Nautilus Deeper than ever: A story“ – Story-Skript lesen, prüfen, Spielstand speichern.

Die Geschichte steht in myweb/story/*.txt in einer kleinen Skriptsprache (Aufbau unten). Der Pi wandelt sie in JSON um
(GET /story/world), das Spiel im Browser (static/story/engine.js) spielt sie ab. Der Spielstand liegt als JSON in der
Tabelle story_save. Das Spiel ist eigenständig: nichts aus dem echten Leben fließt hinein – nur Spiel-Abzeichen und
freigeschaltete Enden erscheinen bei „An Bord“ (summary()).

Teil 2 („… A story 2“) liegt in story/teil2/*.txt bzw. story/nautilus2.sealed und hat einen eigenen Spielstand
(Tabelle story_saves). Er kennt zusätzlich:
  @@ereignis id | Art | Titel | Daten | Text | Abzeichen      Spannungsereignis (Geschicklichkeit, static/story/ereignisse.js)
  @@begegnung id | Bedingung | szene | Chance in Prozent       kann unterwegs auf der Seekarte passieren
  ereignis id -> gelungen [/ misslungen]                       ohne „misslungen“ versucht man es noch einmal
  zeit Sekunden -> ziel                                        direkt vor Antworten: Entscheidung unter Zeitdruck
  @fx name                                                     Bühneneffekt (beben, blitz, dunkel, alarm, riss, …)
  figur [stimmung]: Text                                       Gesichtsausdruck (angst, froh, ernst, traurig, wut, staunen)
  Wirkung „rumpf +1|-1|voll“, Bedingung „rumpf >= 2“           Zustand der Hülle; Ziel „fahrt“ = Reise fortsetzen

Skriptsprache (eine Anweisung pro Zeile, „//“ = Kommentar):
  @@figur id | Name | Rolle | Farbe | Merkmal          Figuren (Merkmal fürs Porträt: muetze, brille, kopfhoerer, …)
  @@kapitel N | Titel                                   Kapitel
  @@quest id | Titel | Ziel [| Bedingung]               Aufträge (Ziel änderbar mit „ziel id Text“); mit Bedingung hakt
                                                       sich der Auftrag in älteren Spielständen von selbst ab
  @@akt Nummer | erstes Kapitel                       Akte (das erste Kapitel eines Akts bekommt eine große Akt-Karte)
  @@nachholen Bedingung | szene                        ältere Spielstände: trifft die Bedingung zu, spielt die Brücke
                                                       diese Szene (z. B. ein Akt, der beim Spielen noch fehlte)
  @@ort id | Name | Zone | x,y | Kosten | Szene | Bedingung     Orte auf der Seekarte (sichtbar nach „ort id“)
  @@rätsel id | Art | Titel | Daten | Hinweis 1 | Hinweis 2 | Lösung | Abzeichen
     Art „schloss“: Lösungswort ist der Schlüssel einer versiegelten Kammer – es steht nach dem Versiegeln nirgends mehr
  @@kodex id | Name | Kategorie | Text
  @@abzeichen id | Symbol | Name | Beschreibung
  @@ende id | Name | Hinweis
  @@gegenstand id | Name | Symbol | Text [| dietrich]   „dietrich“: öffnet Zahlenschlösser
  @@bauteil id | Name | Symbol | Kosten in Teilen | Bedingung | Text | Wirkung   (Werkstatt; Bedingung „gebaut x“)
  @@ladestation ort | Bedingung        Hier lädt die Nautilus (Fahrtkosten richten sich nach der Entfernung auf der Seekarte)
  @@ende id | Name | Hinweis | versteckt   „versteckt“: erscheint erst, wenn es freigeschaltet ist
  @@bord Stufe | Stichwort, Stichwort | Antwort   Freies Gespräch mit BORD (Stufe = eingebaute BORD-Bauteile)
  Wirkung „spielende“: Spiel ist aus (Spielstand wird zurückgesetzt, Abzeichen/Enden bleiben).
  Bedingung „heimweg >= 1“: so viel Energie bleibt nach der Fahrt zur nächsten Ladestation übrig.
  Szene „gestrandet“: startet das Spiel selbst, wenn keine Ladestation mehr erreichbar ist.
  @@leerlauf figur | Text                               Satz, wenn eine Figur gerade nichts Neues zu sagen hat
  @@start szene
  === szene                                             neue Szene; danach Kopf-Angaben:
     @bg bild · @musik stimmung · @bei figur · @station funk|labor|maschine · @thema Titel · @wenn Bedingung · @einmal
  figur: Text   ·   du: Text (der Kapitän; {name} = sein Name)   ·   ~ Erzähltext
  * Antwort [wenn Bedingung] -> ziel ! Wirkung; Wirkung
  ! Wirkung; Wirkung        ? Bedingung -> ziel        -> ziel        rätsel id -> ziel        @sfx klang   @bg bild   @musik stimmung
  Ziel „brücke“ = zurück zur Brücke. Endet eine Szene ohne Sprung, geht es ebenfalls zur Brücke.
  Wirkungen: flag x · kein x · vertrauen figur +1 · item x · weg x · energie +2|-1|voll · quest x · erledigt x · ziel x Text
             kodex x · abzeichen x · ende x · weiter szene|- · ort x · kapitel N
  Bedingungen (mit & verknüpft): flag x · nicht x · item x · vertrauen figur >= 2 · energie >= 1 · besucht szene
             gelöst rätsel · kapitel >= 2 · quest x · erledigt x
"""
import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import config
from database import get_db
from services.i18n import lang, t as _tr

STORY_DIR = config.BASE_DIR / "story"
TITLE = "Nautilus Deeper than ever: A story"
TITLES = {1: TITLE, 2: "Nautilus Deeper than ever: A story 2"}
PARTS = (1, 2)
EVENT_KINDS = ("flucht", "schleich", "lecks", "druck", "schweigen", "labyrinth")
FX = {"beben", "blitz", "dunkel", "hell", "alarm", "ruhe", "riss", "stille", "puls", "wasser"}
MOODS = {"angst", "froh", "ernst", "traurig", "wut", "staunen", "müde"}
SAVE_MAX = 400_000                      # Bytes – ein Spielstand ist normalerweise ein paar KB
SAVE_VERSION = 1

_lock = threading.Lock()
_cache: Dict[int, Dict[str, Any]] = {}


class StoryError(ValueError):
    pass


# ---------- Skript lesen ----------

COND_OPS = (">=", "<=", "!=", ">", "<", "=")
EFFECT_WORDS = {"flag", "kein", "vertrauen", "item", "weg", "energie", "quest", "erledigt", "ziel", "kodex", "abzeichen",
                "ende", "weiter", "ort", "kapitel", "teile", "energiemax", "spielende", "rumpf"}
COND_WORDS = {"flag", "nicht", "item", "vertrauen", "energie", "besucht", "gelöst", "kapitel", "quest", "erledigt",
              "gebaut", "teile", "heimweg", "besuche", "rumpf"}
HEAD = {"bg", "musik", "bei", "station", "thema", "wenn", "einmal"}
SPECIAL_TARGETS = {"brücke", "fahrt"}


def _cond(text: str, where: str) -> List[List[Any]]:
    out = []
    for part in [p.strip() for p in (text or "").split("&") if p.strip()]:
        words = part.split()
        if words[0] not in COND_WORDS:
            raise StoryError(f"{where}: unbekannte Bedingung „{part}“")
        if words[0] in ("vertrauen", "energie", "kapitel", "teile", "heimweg", "besuche", "rumpf"):
            m = re.match(r"^(vertrauen\s+(\w+)|besuche\s+([\wäöüß-]+)|energie|kapitel|teile|heimweg|rumpf)\s*(>=|<=|!=|>|<|=)\s*(-?\d+)$", part)
            if not m:
                raise StoryError(f"{where}: Bedingung „{part}“ – erwartet z. B. „vertrauen ida >= 2“")
            out.append([words[0], m.group(2) or m.group(3) or "", m.group(4), int(m.group(5))])
        else:
            if len(words) != 2:
                raise StoryError(f"{where}: Bedingung „{part}“ braucht genau einen Namen")
            out.append([words[0], words[1]])
    return out


def _effects(text: str, where: str) -> List[List[Any]]:
    out = []
    for part in [p.strip() for p in (text or "").split(";") if p.strip()]:
        words = part.split()
        w = words[0]
        if w not in EFFECT_WORDS:
            raise StoryError(f"{where}: unbekannte Wirkung „{part}“")
        if w == "spielende":
            out.append([w, ""])
            continue
        if w == "vertrauen":
            if len(words) != 3 or not re.match(r"^[+-]\d+$", words[2]):
                raise StoryError(f"{where}: „{part}“ – erwartet „vertrauen figur +1“")
            out.append([w, words[1], int(words[2])])
        elif w in ("energie", "rumpf"):
            if len(words) != 2 or not (words[1] == "voll" or re.match(r"^[+-]\d+$", words[1])):
                raise StoryError(f"{where}: „{part}“ – erwartet „{w} +2“, „{w} -1“ oder „{w} voll“")
            out.append([w, words[1] if words[1] == "voll" else int(words[1])])
        elif w in ("teile", "energiemax"):
            if len(words) != 2 or not re.match(r"^[+-]\d+$", words[1]):
                raise StoryError(f"{where}: „{part}“ – erwartet z. B. „{w} +2“")
            out.append([w, int(words[1])])
        elif w == "ziel":
            if len(words) < 3:
                raise StoryError(f"{where}: „{part}“ – erwartet „ziel quest Neuer Text“")
            out.append([w, words[1], part.split(None, 2)[2]])
        elif w == "kapitel":
            if len(words) != 2 or not words[1].isdigit():
                raise StoryError(f"{where}: „{part}“ – erwartet „kapitel 2“")
            out.append([w, int(words[1])])
        else:
            if len(words) != 2:
                raise StoryError(f"{where}: „{part}“ braucht genau einen Namen")
            out.append([w, words[1]])
    return out


def _fields(line: str, n: int, where: str) -> List[str]:
    parts = [p.strip() for p in line.split("|")]
    if len(parts) < n:
        raise StoryError(f"{where}: zu wenige Angaben (erwartet {n}, durch „|“ getrennt)")
    return parts


def parse(texts: List[Tuple[str, str]], title: str = TITLE) -> Dict[str, Any]:
    """[(Dateiname, Inhalt), …] → Welt (Figuren, Orte, Rätsel, …, Szenen)."""
    world: Dict[str, Any] = {"title": title, "figuren": {}, "kapitel": {}, "quests": {}, "nachholen": [], "akte": [], "orte": {}, "raetsel": {},
                             "kodex": {}, "abzeichen": {}, "enden": {}, "gegenstaende": {}, "bauteile": {}, "ladestationen": {}, "bordchat": [], "leerlauf": {}, "ereignisse": {}, "begegnungen": [],
                             "start": None, "szenen": {}}
    for fname, content in texts:
        scene = None
        for no, raw in enumerate(content.splitlines(), start=1):
            where = f"{fname}:{no}"
            line = raw.strip()
            if not line or line.startswith("//"):
                continue
            if line.startswith("@@"):
                kind, _, rest = line[2:].partition(" ")
                rest = rest.strip()
                if kind == "figur":
                    i, name, rolle, farbe, merkmal = _fields(rest, 5, where)[:5]
                    world["figuren"][i] = {"name": name, "rolle": rolle, "farbe": farbe, "merkmal": merkmal}
                elif kind == "kapitel":
                    n, titel = _fields(rest, 2, where)[:2]
                    world["kapitel"][str(int(n))] = titel
                elif kind == "quest":
                    f = _fields(rest, 3, where)
                    world["quests"][f[0]] = {"titel": f[1], "ziel": f[2], "auto": _cond(f[3] if len(f) > 3 else "", where)}
                elif kind == "akt":
                    nr, ab = _fields(rest, 2, where)[:2]
                    world["akte"].append({"nr": int(nr), "ab": int(ab)})
                elif kind == "nachholen":
                    bed, ziel = _fields(rest, 2, where)[:2]
                    world["nachholen"].append({"wenn": _cond(bed, where), "szene": ziel})
                elif kind == "ort":
                    i, name, zone, xy, kosten, szene, *bed = _fields(rest, 6, where)
                    x, y = (float(v) for v in xy.split(","))
                    world["orte"][i] = {"name": name, "zone": zone, "x": x, "y": y, "kosten": int(kosten), "szene": szene,
                                        "wenn": _cond(bed[0] if bed else "", where)}
                elif kind == "rätsel":
                    f = _fields(rest, 7, where)
                    world["raetsel"][f[0]] = {"art": f[1], "titel": f[2], "daten": f[3], "hinweise": [f[4], f[5]],
                                              "loesung": f[6], "abzeichen": f[7] if len(f) > 7 else ""}
                elif kind == "ereignis":
                    f = _fields(rest, 5, where)
                    world["ereignisse"][f[0]] = {"art": f[1], "titel": f[2], "daten": f[3], "text": f[4], "abzeichen": f[5] if len(f) > 5 else ""}
                elif kind == "begegnung":
                    i, bed, szene, chance = _fields(rest, 4, where)[:4]
                    world["begegnungen"].append({"id": i, "wenn": _cond(bed, where), "szene": szene, "chance": int(chance)})
                elif kind == "kodex":
                    i, name, kat, text = _fields(rest, 4, where)[:4]
                    world["kodex"][i] = {"name": name, "kategorie": kat, "text": text}
                elif kind == "abzeichen":
                    f = _fields(rest, 4, where)
                    world["abzeichen"][f[0]] = {"symbol": f[1], "name": f[2], "text": f[3], "versteckt": len(f) > 4 and f[4] == "versteckt"}
                elif kind == "gegenstand":
                    f = _fields(rest, 4, where)
                    world["gegenstaende"][f[0]] = {"name": f[1], "symbol": f[2], "text": f[3]}
                    if len(f) > 4 and f[4] == "dietrich":       # öffnet Zahlenschlösser (ohne Rätselabzeichen)
                        world["gegenstaende"][f[0]]["dietrich"] = True
                elif kind == "bauteil":
                    f = _fields(rest, 7, where)
                    world["bauteile"][f[0]] = {"name": f[1], "symbol": f[2], "kosten": int(f[3]), "wenn": _cond(f[4], where),
                                               "text": f[5], "eff": _effects(f[6], where)}
                elif kind == "ende":
                    f = _fields(rest, 3, where)
                    world["enden"][f[0]] = {"name": f[1], "hinweis": f[2], "versteckt": len(f) > 3 and f[3] == "versteckt"}
                elif kind == "ladestation":
                    f = _fields(rest, 1, where)
                    world["ladestationen"][f[0]] = _cond(f[1] if len(f) > 1 else "", where)
                elif kind == "bord":
                    stufe, keys, answer = _fields(rest, 3, where)[:3]
                    words = [k.strip().lower() for k in keys.split(",") if k.strip()]
                    if not words or not stufe.isdigit():
                        raise StoryError(f"{where}: erwartet „@@bord Stufe | Stichwort, Stichwort | Antwort“")
                    world["bordchat"].append({"stufe": int(stufe), "w": words, "a": answer})
                elif kind == "leerlauf":
                    who, text = _fields(rest, 2, where)[:2]
                    world["leerlauf"].setdefault(who, []).append(text)
                elif kind == "start":
                    world["start"] = rest
                else:
                    raise StoryError(f"{where}: unbekannte Angabe „@@{kind}“")
                continue
            if line.startswith("==="):
                sid = line[3:].strip()
                if not re.match(r"^[\wäöüß-]+$", sid):
                    raise StoryError(f"{where}: ungültiger Szenenname „{sid}“")
                if sid in world["szenen"]:
                    raise StoryError(f"{where}: Szene „{sid}“ gibt es doppelt")
                scene = {"id": sid, "bg": "", "musik": "", "bei": "", "station": "", "thema": "", "wenn": [],
                         "einmal": False, "steps": [], "src": where}
                world["szenen"][sid] = scene
                continue
            if scene is None:
                raise StoryError(f"{where}: Text außerhalb einer Szene (fehlt „=== name“?)")
            steps = scene["steps"]
            if line.startswith("@"):
                key, _, val = line[1:].partition(" ")
                val = val.strip()
                if key == "sfx":
                    steps.append({"t": "sfx", "name": val})
                elif key == "fx":
                    steps.append({"t": "fx", "name": val})
                elif key in ("bg", "musik") and steps:
                    steps.append({"t": key, "name": val})
                elif key == "wenn":
                    scene["wenn"] = _cond(val, where)
                elif key == "einmal":
                    scene["einmal"] = True
                elif key in HEAD:
                    scene[key] = val
                else:
                    raise StoryError(f"{where}: unbekannte Angabe „@{key}“")
            elif line.startswith("*"):
                body = line[1:].strip()
                left, sep, right = body.rpartition("->")
                if not sep:
                    raise StoryError(f"{where}: Antwort ohne Ziel („-> ziel“)")
                target, _, eff = right.partition("!")
                cond = []
                m = re.search(r"\[wenn\s+([^\]]+)\]\s*$", left.strip())
                if m:
                    cond = _cond(m.group(1), where)
                    left = left.strip()[:m.start()]
                opt = {"text": left.strip(), "to": target.strip(), "wenn": cond, "eff": _effects(eff, where)}
                if steps and steps[-1]["t"] == "choice":
                    steps[-1]["opts"].append(opt)
                else:
                    steps.append({"t": "choice", "opts": [opt]})
            elif line.startswith("!"):
                steps.append({"t": "eff", "eff": _effects(line[1:], where)})
            elif line.startswith("?"):
                cond, sep, target = line[1:].rpartition("->")
                if not sep:
                    raise StoryError(f"{where}: „?“ ohne Ziel")
                steps.append({"t": "jump", "to": target.strip(), "wenn": _cond(cond, where)})
            elif line.startswith("->"):
                steps.append({"t": "jump", "to": line[2:].strip(), "wenn": []})
            elif line.startswith("rätsel "):
                m = re.match(r"^rätsel\s+(\S+)\s*->\s*(\S+)$", line)
                if not m:
                    raise StoryError(f"{where}: erwartet „rätsel id -> ziel“")
                steps.append({"t": "puzzle", "id": m.group(1), "to": m.group(2)})
            elif line.startswith("ereignis "):
                m = re.match(r"^ereignis\s+(\S+)\s*->\s*(\S+)(?:\s*/\s*(\S+))?$", line)
                if not m:
                    raise StoryError(f"{where}: erwartet „ereignis id -> ziel“ oder „ereignis id -> ziel / misslungen“")
                steps.append({"t": "event", "id": m.group(1), "to": m.group(2), "fehl": m.group(3) or ""})
            elif re.match(r"^zeit\s+\d", line):
                m = re.match(r"^zeit\s+(\d+)\s*->\s*(\S+)$", line)
                if not m:
                    raise StoryError(f"{where}: erwartet „zeit 8 -> ziel“")
                steps.append({"t": "zeit", "sek": int(m.group(1)), "to": m.group(2)})
            elif line.startswith("~"):
                steps.append({"t": "say", "who": "", "text": line[1:].strip()})
            else:
                m = re.match(r"^([a-zäöü_]+)(?:\s*\[(\w+)\])?:\s*(.+)$", line)
                if not m:
                    raise StoryError(f"{where}: unverständliche Zeile „{line[:60]}“")
                steps.append({"t": "say", "who": m.group(1), "text": m.group(3), **({"mood": m.group(2)} if m.group(2) else {})})
    return world


def validate(world: Dict[str, Any]) -> List[str]:
    """Alle Verweise prüfen: Ziele, Figuren, Rätsel, Orte … – leer = alles in Ordnung."""
    problems: List[str] = []
    sz = world["szenen"]
    names = {"kodex": world["kodex"], "abzeichen": world["abzeichen"], "ende": world["enden"], "ort": world["orte"],
             "quest": world["quests"], "erledigt": world["quests"], "ziel": world["quests"],
             "item": world["gegenstaende"], "weg": world["gegenstaende"]}

    def target_ok(t: str, where: str):
        if t not in sz and t not in SPECIAL_TARGETS:
            problems.append(f"{where}: Ziel „{t}“ gibt es nicht")

    def check_cond(c, where):
        for item in c:
            if item[0] == "vertrauen" and item[1] not in world["figuren"]:
                problems.append(f"{where}: Figur „{item[1]}“ unbekannt")
            if item[0] == "gelöst" and item[1] not in world["raetsel"]:
                problems.append(f"{where}: Rätsel „{item[1]}“ unbekannt")
            if item[0] in ("besucht", "besuche") and item[1] not in sz:
                problems.append(f"{where}: Szene „{item[1]}“ unbekannt")
            if item[0] == "item" and item[1] not in world["gegenstaende"]:
                problems.append(f"{where}: Gegenstand „{item[1]}“ unbekannt")
            if item[0] == "gebaut" and item[1] not in world["bauteile"]:
                problems.append(f"{where}: Bauteil „{item[1]}“ unbekannt")
            if item[0] in ("quest", "erledigt") and item[1] not in world["quests"]:
                problems.append(f"{where}: Auftrag „{item[1]}“ unbekannt")

    def check_eff(e, where):
        for item in e:
            k = item[0]
            if k in names and item[1] not in names[k]:
                problems.append(f"{where}: {k} „{item[1]}“ unbekannt")
            if k == "vertrauen" and item[1] not in world["figuren"]:
                problems.append(f"{where}: Figur „{item[1]}“ unbekannt")
            if k == "weiter" and item[1] != "-" and item[1] not in sz:
                problems.append(f"{where}: weiter „{item[1]}“ – Szene unbekannt")
            if k == "kapitel" and str(item[1]) not in world["kapitel"]:
                problems.append(f"{where}: Kapitel {item[1]} unbekannt")

    if not world["start"] or world["start"] not in sz:
        problems.append(f"Startszene „{world['start']}“ fehlt")
    for o in world["orte"].values():
        if o["szene"] not in sz:
            problems.append(f"Ort {o['name']}: Szene „{o['szene']}“ fehlt")
    done = {e[1] for s in sz.values() for st in s["steps"] for e in (st.get("eff", []) if st["t"] == "eff" else
            [x for o in st.get("opts", []) for x in o["eff"]]) if e[0] == "erledigt"}
    done |= {e[1] for b in world["bauteile"].values() for e in b["eff"] if e[0] == "erledigt"}
    for q in world["quests"]:
        if q not in done:
            problems.append(f"Auftrag „{q}“ wird nirgends abgeschlossen (erledigt {q})")
    for q, info in world["quests"].items():
        check_cond(info.get("auto", []), "Auftrag " + q)
    for n in world["nachholen"]:
        check_cond(n["wenn"], "Nachholen " + n["szene"])
        if not n["wenn"]:
            problems.append(f"Nachholen „{n['szene']}“: Bedingung fehlt")
        target_ok(n["szene"], "Nachholen")
    for o, c in world["ladestationen"].items():
        if o not in world["orte"]:
            problems.append(f"Ladestation „{o}“: Ort unbekannt")
        check_cond(c, "Ladestation " + o)
    if world["ladestationen"] and "gestrandet" not in sz:
        problems.append("Es gibt Ladestationen, aber keine Szene „gestrandet“")
    for b in world["bauteile"].values():
        check_cond(b["wenn"], "Bauteil " + b["name"])
        check_eff(b["eff"], "Bauteil " + b["name"])
    for e in world["ereignisse"].values():
        problems += check_event(e)
        if e["abzeichen"] and e["abzeichen"] not in world["abzeichen"]:
            problems.append(f"Ereignis {e['titel']}: Abzeichen „{e['abzeichen']}“ unbekannt")
    for b in world["begegnungen"]:
        check_cond(b["wenn"], "Begegnung " + b["id"])
        target_ok(b["szene"], "Begegnung " + b["id"])
        if not 1 <= b["chance"] <= 100:
            problems.append(f"Begegnung {b['id']}: Chance 1–100")
    for r in world["raetsel"].values():
        if r["art"] == "ventile":
            try:
                size, presses = r["daten"].split(":")
                n, state = int(size), 0
                for i in (int(x) for x in presses.split(",") if x.strip()):
                    x, y = i % n, i // n
                    state ^= 1 << i
                    state ^= (1 << (i - 1) if x > 0 else 0) ^ (1 << (i + 1) if x < n - 1 else 0)
                    state ^= (1 << (i - n) if y > 0 else 0) ^ (1 << (i + n) if y < n - 1 else 0)
                if not state:
                    problems.append(f"Rätsel {r['titel']}: startet schon gelöst – die Räder heben sich gegenseitig auf")
            except ValueError:
                problems.append(f"Rätsel {r['titel']}: Daten „{r['daten']}“ – erwartet z. B. „4:1,2,5“")
        problems += _check_new_puzzle(r)
        if r["art"] == "schloss" and len(re.sub(r"[^A-Za-z]", "", r["loesung"])) < 5:
            problems.append(f"Rätsel {r['titel']}: ein Schloss braucht ein Lösungswort mit mindestens 5 Buchstaben")
        if r["art"] not in ("morse", "ventile", "code", "frequenz", "klang", "schiebe", "rohre", "sonar", "schloss"):
            problems.append(f"Rätsel {r['titel']}: Art „{r['art']}“ unbekannt")
        if r["abzeichen"] and r["abzeichen"] not in world["abzeichen"]:
            problems.append(f"Rätsel {r['titel']}: Abzeichen „{r['abzeichen']}“ unbekannt")
    for s in sz.values():
        where = s["src"]
        check_cond(s["wenn"], where)
        if s["bei"] and s["bei"] not in world["figuren"]:
            problems.append(f"{where}: @bei „{s['bei']}“ unbekannt")
        for st in s["steps"]:
            if st["t"] == "say" and st["who"] and st["who"] not in ("du",) and st["who"] not in world["figuren"]:
                problems.append(f"{where}: Sprecher „{st['who']}“ unbekannt")
            if st.get("mood") and st["mood"] not in MOODS:
                problems.append(f"{where}: Stimmung „{st['mood']}“ unbekannt")
            if st["t"] == "fx" and st["name"] not in FX:
                problems.append(f"{where}: Effekt „{st['name']}“ unbekannt")
            if st["t"] == "event":
                target_ok(st["to"], where)
                if st["fehl"]:
                    target_ok(st["fehl"], where)
                if st["id"] not in world["ereignisse"]:
                    problems.append(f"{where}: Ereignis „{st['id']}“ unbekannt")
            if st["t"] == "zeit":
                target_ok(st["to"], where)
                i = s["steps"].index(st)
                if i + 1 >= len(s["steps"]) or s["steps"][i + 1]["t"] != "choice":
                    problems.append(f"{where}: nach „zeit“ müssen Antworten kommen")
            if st["t"] == "choice":
                for o in st["opts"]:
                    target_ok(o["to"], where)
                    check_cond(o["wenn"], where)
                    check_eff(o["eff"], where)
            if st["t"] == "jump":
                target_ok(st["to"], where)
                check_cond(st["wenn"], where)
            if st["t"] == "eff":
                check_eff(st["eff"], where)
            if st["t"] == "puzzle":
                target_ok(st["to"], where)
                if st["id"] not in world["raetsel"]:
                    problems.append(f"{where}: Rätsel „{st['id']}“ unbekannt")
    # Erreichbarkeit: von der Startszene, den Orten, Themen und „weiter“ aus
    reach, todo = set(), [world["start"]] if world["start"] in sz else []
    todo += [o["szene"] for o in world["orte"].values() if o["szene"] in sz]
    todo += [s["id"] for s in sz.values() if s["thema"]]
    todo += ["gestrandet"] if "gestrandet" in sz else []
    todo += [s for s in sz if s.startswith("kapsel")]                # Zeitkapsel: Einstieg über den Funkspruch im Menü
    todo += [n["szene"] for n in world["nachholen"]] + [b["szene"] for b in world["begegnungen"]]
    todo += ["rumpfbruch"] if "rumpfbruch" in sz else []                # springt das Spiel selbst an: Hülle auf null
    todo += [e[1] for b in world["bauteile"].values() for e in b["eff"] if e[0] == "weiter" and e[1] != "-"]
    while todo:
        sid = todo.pop()
        if sid in reach or sid not in sz:
            continue
        reach.add(sid)
        for st in sz[sid]["steps"]:
            for t in ([o["to"] for o in st.get("opts", [])] + ([st["to"]] if "to" in st else []) + ([st["fehl"]] if st.get("fehl") else [])):
                todo.append(t)
            effs = st.get("eff", []) if st["t"] == "eff" else [e for o in st.get("opts", []) for e in o["eff"]]
            todo += [e[1] for e in effs if e[0] == "weiter" and e[1] != "-"]
    for sid in sz:
        if sid not in reach:
            problems.append(f"Szene „{sid}“ ist nie erreichbar")
    return problems


def check_event(e: Dict[str, Any]) -> List[str]:
    """Daten eines Spannungsereignisses: flucht/lecks/druck „Sekunden:Stärke“, schleich „Schritte:Tempo“,
    schweigen „Sekunden“, labyrinth „Breite:Höhe:Startwert:Tempo“."""
    t = f"Ereignis {e['titel']}"
    if e["art"] not in EVENT_KINDS:
        return [f"{t}: Art „{e['art']}“ unbekannt"]
    try:
        v = [float(x) for x in e["daten"].split(":")]
    except ValueError:
        return [f"{t}: Daten „{e['daten']}“ unverständlich"]
    if len(v) != {"schweigen": 1, "labyrinth": 4}.get(e["art"], 2) or min(v) <= 0:
        return [f"{t}: Daten „{e['daten']}“ passen nicht zur Art {e['art']}"]
    if e["art"] == "labyrinth" and not (5 <= v[0] <= 9 and 5 <= v[1] <= 11):
        return [f"{t}: Labyrinth 5–9 breit, 5–11 hoch"]
    return []


SEALED = {1: STORY_DIR / "nautilus.sealed", 2: STORY_DIR / "nautilus2.sealed"}
# Englische Fassung: dieselben Kammern, Schlüssel und Szenen, nur mit englischen Texten – ein Spielstand passt in beiden Sprachen
SEALED_EN = {1: STORY_DIR / "nautilus.en.sealed", 2: STORY_DIR / "nautilus2.en.sealed"}
_bundle: Dict[str, Dict[str, Any]] = {}


def _sealed_file(teil: int) -> Path:
    return SEALED_EN[teil] if lang() == "en" and SEALED_EN[teil].exists() else SEALED[teil]


def has_part(teil: int) -> bool:
    return teil in SEALED and SEALED[teil].exists()


def unlocked(teil: int) -> bool:
    """Teil 2 öffnet sich mit dem ersten gefundenen Ende in Teil 1. Wer Teil 2 schon begonnen hat, darf weiterspielen."""
    return teil == 1 or bool((get_save(1) or {}).get("enden")) or get_save(teil) is not None


def load_bundle(teil: int = 1) -> Dict[str, Any]:
    """Die versiegelte Geschichte (tools/seal_story.py im privaten Repo): Basis + verschlüsselte Kammern.
    Der Server kennt die Inhalte nicht – er reicht sie nur weiter; geöffnet wird im Browser."""
    try:
        path = _sealed_file(teil)
        key = path.stat().st_mtime
    except (OSError, KeyError):
        raise StoryError("Die versiegelte Geschichte fehlt.")
    with _lock:
        if _bundle.get(path.name, {}).get("key") != key:
            _bundle[path.name] = {"key": key, "data": json.loads(path.read_text(encoding="utf-8"))}
        return _bundle[path.name]["data"]


def fingerprint(salt: str, ident: str) -> str:
    import hashlib
    return hashlib.sha256(f"{salt}:{ident}".encode()).hexdigest()[:16]


def source_files(teil: int = 1) -> List[Path]:
    """Klartext-Skripte (nur im privaten Repo): Teil 1 direkt in story/, Teil 2 in story/teil2/."""
    return sorted((STORY_DIR if teil == 1 else STORY_DIR / f"teil{teil}").glob("*.txt"))


def load_world(teil: int = 1) -> Dict[str, Any]:
    files = source_files(teil)
    key = tuple((f.name, f.stat().st_mtime) for f in files)
    with _lock:
        if _cache.get(teil, {}).get("key") == key:
            return _cache[teil]["world"]
        world = parse([(f.name, f.read_text(encoding="utf-8")) for f in files], TITLES[teil])
        for s in world["szenen"].values():
            s.pop("src", None)
        _cache[teil] = {"key": key, "world": world}
        return world


# ---------- Spielstand ----------

def get_save(teil: int = 1) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute("SELECT data, updated_at FROM story_save WHERE id = 1" if teil == 1 else
                           "SELECT data, updated_at FROM story_saves WHERE teil = ?", () if teil == 1 else (teil,)).fetchone()
    if not row:
        return None
    try:
        data = json.loads(row["data"])
    except ValueError:
        return None
    data["_gespeichert"] = row["updated_at"]
    return data


def put_save(data: Any, teil: int = 1) -> Dict[str, Any]:
    if not isinstance(data, dict) or data.get("v") != SAVE_VERSION:
        raise StoryError("Ungültiger Spielstand.")
    data.pop("_gespeichert", None)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode()) > SAVE_MAX:
        raise StoryError("Spielstand zu groß.")
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    war_zu = teil == 1 and has_part(2) and not unlocked(2)
    with get_db() as conn:
        if teil == 1:
            conn.execute("INSERT INTO story_save (id, data, updated_at) VALUES (1, ?, ?) "
                         "ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at", (raw, now))
        else:
            conn.execute("INSERT INTO story_saves (teil, data, updated_at) VALUES (?, ?, ?) "
                         "ON CONFLICT(teil) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at", (teil, raw, now))
    out = {"status": "ok", "gespeichert": now}
    if war_zu and data.get("enden"):
        out["teil2"] = True                              # das erste Ende: Teil 2 ist ab jetzt offen
    if _all_endings_reward(data.get("enden") or [], teil):
        out["kiste"] = True
    return out


def _all_endings_reward(got: List[str], teil: int = 1) -> bool:
    """Alle Enden gefunden? Dann einmalig eine echte Schatzkiste in der Tauch-Welt (mindestens episch, kann beim
    Öffnen noch steigen) – die einzige Verbindung der Geschichte zum echten Bunker. Gibt True beim ersten Mal."""
    try:
        basis = load_bundle(teil)["basis"]
        if not got or not set(basis["enden_alle"]) <= {fingerprint(basis["salt"], e) for e in got}:
            return False
        from datetime import date
        from services import habits
        with get_db() as conn:
            if not habits._add_chest(conn, "story:alle_enden" if teil == 1 else f"story{teil}:alle_enden", "story", 2, date.today()):
                return False
        try:
            from services.notify import NORMAL, notify
            notify(_tr("🏆 Nautilus – alle Enden gefunden!"), _tr("Für Dich liegt eine epische Schatzkiste bei den Gewohnheiten. Dreimal antippen – vielleicht wird sie noch wertvoller."), priority=NORMAL, tags=["trophy"], kind="feste")
        except Exception:
            pass
        return True
    except Exception:
        return False


def reset_save(teil: int = 1) -> Dict[str, Any]:
    """Neues Spiel – Abzeichen und freigeschaltete Enden bleiben (sie gehören zu „An Bord“)."""
    old = get_save(teil) or {}
    keep = {"v": SAVE_VERSION, "neu": True, "abzeichen": old.get("abzeichen", []), "enden": old.get("enden", []),
            "einstellungen": old.get("einstellungen", {}), "kammern": old.get("kammern", {}), "anzeige": old.get("anzeige", {})}
    put_save(keep, teil)
    return {"status": "ok"}


def carry_over() -> Dict[str, Any]:
    """Was Teil 2 aus Teil 1 übernimmt: gefundene Enden, Name und Einstellungen – der Spielstand selbst bleibt unberührt."""
    old = get_save(1) or {}
    flags = old.get("flags") or {}
    e = old.get("einstellungen") or {}
    return {"enden": [x for x in old.get("enden") or [] if isinstance(x, str)][:20],
            "flags": [f for f in ("crew_fritz", "crew_hedda", "grahl_gebrochen", "grahl_gefesselt") if flags.get(f)],
            "einstellungen": {k: e[k] for k in ("ton", "tempo", "auto", "name", "lautlos") if k in e}}


def summary(teil: int = 1) -> Dict[str, Any]:
    """Für „An Bord“: Fortschritt, Spiel-Abzeichen und Enden. Der Server kennt die versiegelten Inhalte nicht:
    Namen kommen aus dem, was das Spiel beim Freischalten im Spielstand vermerkt (anzeige), Zählwerte aus der Basis."""
    basis = load_bundle(teil)["basis"]
    save = get_save(teil) or {}
    shown = save.get("anzeige") or {}
    sb, se = shown.get("abzeichen") or {}, shown.get("enden") or {}
    badges = [{"id": b, "symbol": sb[b][0], "name": sb[b][1], "text": sb[b][2]} for b in save.get("abzeichen", []) if b in sb]
    hidden_badges = sum(1 for b in save.get("abzeichen", []) if b in sb and len(sb[b]) > 3 and sb[b][3])
    got = save.get("enden", [])
    got_fp = {fingerprint(basis["salt"], e): e for e in got}
    endings = [{"id": e["fp"], "frei": e["fp"] in got_fp, "name": e["name"] if e["fp"] in got_fp else "???", "hinweis": e["hinweis"]}
               for e in basis["enden"]]
    visible_fp = {e["fp"] for e in basis["enden"]}
    endings += [{"id": fp, "frei": True, "name": se.get(i, "???"), "hinweis": _tr("Ein verstecktes Ende.")}
                for fp, i in got_fp.items() if fp not in visible_fp]
    chapter = int(save.get("kapitel") or 0)
    kodex = len(save.get("kodex", []))
    return {"title": TITLES[teil], "teil": teil, "begonnen": bool(save.get("szene") or save.get("hub")), "kapitel": chapter,
            "kapitel_titel": shown.get("kapitel") or ("Prolog" if save.get("szene") else ""),
            "abzeichen": badges, "abzeichen_gesamt": basis["abzeichen_gesamt"] + hidden_badges,
            "enden": endings, "enden_frei": sum(1 for e in endings if e["frei"]),
            "offen": unlocked(teil), "komplett": len(got) >= basis["enden_gesamt"], "zuletzt": save.get("_gespeichert"),
            "kodex": kodex, "kodex_gesamt": max(basis["kodex_gesamt"], kodex),
            "geheim": bool(basis.get("geheimnisse")) and len(got) < basis["enden_gesamt"]}


PIPE_MASKS = {"-": 10, "I": 5, "L": 3, "J": 9, "7": 12, "F": 6, "^": 11, "v": 14, "<": 13, ">": 7, "+": 15, ".": 0}


def _check_new_puzzle(r: Dict[str, Any]) -> List[str]:
    """Daten der neuen Rätselarten prüfen – jedes Rätsel muss lösbar und eindeutig sein."""
    art, d, t = r["art"], r["daten"], r["titel"]
    try:
        if art == "klang":
            seq = [int(x) for x in d.split(",")]
            if len(seq) < 4 or not all(1 <= v <= 7 for v in seq):
                return [f"Rätsel {t}: Klangfolge braucht mindestens 4 Töne zwischen 1 und 7"]
        elif art == "schiebe":
            n, seed, moves, *_ = d.split(":")
            if not (3 <= int(n) <= 4) or int(moves) < 10 or int(seed) < 1:
                return [f"Rätsel {t}: Schiebebild erwartet „3:Startwert:Züge:Bild“ (3–4 Felder, mindestens 10 Züge)"]
        elif art == "rohre":
            io, layout = d.split(":")
            a, b = (int(x) for x in io.split(">"))
            rows = layout.split("/")
            if len({len(x) for x in rows}) != 1 or any(c not in PIPE_MASKS for x in rows for c in x):
                return [f"Rätsel {t}: Leitungen – alle Reihen gleich lang, nur die Zeichen {''.join(PIPE_MASKS)}"]
            h, w = len(rows), len(rows[0])
            m = [[PIPE_MASKS[c] for c in x] for x in rows]
            if not (0 <= a < h and 0 <= b < h) or not m[a][0] & 8:
                return [f"Rätsel {t}: Leitungen – Einlass passt nicht zum ersten Rohr"]
            seen, todo, ok = {(0, a)}, [(0, a)], False
            while todo:
                x, y = todo.pop()
                if x == w - 1 and y == b and m[y][x] & 2:
                    ok = True
                for bit, dx, dy, opp in ((1, 0, -1, 4), (2, 1, 0, 8), (4, 0, 1, 1), (8, -1, 0, 2)):
                    nx, ny = x + dx, y + dy
                    if m[y][x] & bit and 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen and m[ny][nx] & opp:
                        seen.add((nx, ny))
                        todo.append((nx, ny))
            if not ok:
                return [f"Rätsel {t}: Leitungen – die Lösung führt nicht vom Einlass zum Auslass"]
        elif art == "sonar":
            n, tg, bs = d.split(":")
            n = int(n)
            tx, ty = (int(v) for v in tg.split(","))
            buoys = [tuple(int(v) for v in q.split(",")) for q in bs.split(";")]
            if len(buoys) < 2 or not all(0 <= x < n and 0 <= y < n for x, y in buoys + [(tx, ty)]):
                return [f"Rätsel {t}: Sonar – Ziel und Bojen müssen im Feld liegen"]
            dist = [abs(x - tx) + abs(y - ty) for x, y in buoys]
            fits = [(x, y) for x in range(n) for y in range(n) if (x, y) not in buoys and
                    all(abs(x - bx) + abs(y - by) == dd for (bx, by), dd in zip(buoys, dist))]
            if fits != [(tx, ty)]:
                return [f"Rätsel {t}: Sonar – das Ziel ist nicht eindeutig ({len(fits)} passende Felder)"]
    except (ValueError, IndexError):
        return [f"Rätsel {t}: Daten „{d}“ unverständlich"]
    return []
