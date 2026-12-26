"""Schlaue Kurzbefehle: Die Menüs für „BIG GET“ und „BIG POST“ kommen vom Pi.

Neue Funktionen tauchen so automatisch im iPhone-Menü auf – der Kurzbefehl muss nie umgebaut werden.

BIG GET:   GET  /shortcuts/get            → Menüzeilen
           POST /shortcuts/get   {"text": Auswahl}                       → Antwort als Text
BIG POST:  GET  /shortcuts/post           → Menüzeilen
           POST /shortcuts/post/questions {"text": Auswahl}              → Fragen (je Zeile eine, evtl. leer)
           POST /shortcuts/post/title     {"text": Auswahl}              → Titel fürs Eingabe-Fenster (auch get/command)
           POST /shortcuts/post  {"text": Auswahl, "answers": "…", "clipboard": "…"} → Bestätigung als Text
           (oder als Formular mit zusätzlichem Datei-Feld "datei" – dann Header „X-MyWeb: 1“)
BIG COMMAND: GET /shortcuts/command          → Menüzeilen (Pi-Verwaltung: Update, Neustart, Modi, Terminal, Tests)
           POST /shortcuts/command/questions {"text": Auswahl}              → Fragen
           POST /shortcuts/command  {"text": Auswahl, "answers": "…"}       → Ergebnis als Text
Alle Menüs sind alphabetisch sortiert (Symbole am Anfang zählen nicht).
Dateien: BIG GET zeigt die neuesten Dateien als Menüpunkte (Antippen öffnet sie),
BIG POST hat „📷 Foto auf den Pi“ und „📁 Datei auf den Pi“.
Fehler kommen absichtlich als normaler Text zurück, damit Siri sie vorlesen kann.
"""
import logging
import re
from typing import Callable, Dict, List, Tuple

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ValidationError, Field

from auth import require_auth
import config
from routers import clipboard as clipboard_router
from routers.files import _send as send_file
from routers import notes as notes_router
from routers import power as power_router
from routers import tasks as tasks_router
from datetime import datetime

from services import myway
from services import budget, evening, files, modules, habits, highscores, places, rain, report, shorttext, watch, weather_alerts, weekly
from services.scheduler import send_report
from services import geraete
from services.i18n import t as _tr

log = logging.getLogger("myweb")
router = APIRouter(prefix="/shortcuts", tags=["shortcuts"], dependencies=[Depends(require_auth)])


class ChoiceIn(BaseModel):
    text: str = Field(default="", max_length=200)
    answers: str = Field(default="", max_length=20000)
    clipboard: str = Field(default="", max_length=100000)


# ---------- BIG GET ----------

def _clip() -> str:
    clips = clipboard_router.recent_clips(1)
    return clips[0]["text"] if clips else _tr("Das Pi-Clipboard ist leer.")


def _sort_key(label: str) -> str:
    """Alphabetisch nach dem Wort – Symbole vorne zählen nicht, Umlaute wie ihr Grundbuchstabe."""
    text = re.sub(r"^[^\wÄÖÜäöüß]+", "", _tr(label)).casefold()
    return text.translate(str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"}))


def alpha(items):
    return sorted(items, key=lambda item: _sort_key(item[0]))


OVERVIEW = "⭐ Überblick"
# BIG GET mit Frage: Menüpunkt → (Fragen, Antwort aus den Eingaben)
GET_ASK: Dict[str, Tuple[List[str], Callable[[List[str]], str]]] = {}


def get_items() -> List[Tuple[str, Callable[[], str]]]:
    """BIG GET – wenige Punkte, jeder liefert alles zu seinem Thema."""
    items = [
        ("🔋 Akku", shorttext.battery),
        ("✅ Aufgaben", shorttext.tasks),
        ("📋 Clipboard holen", _clip),
        ("📁 Dateien", files.files_text),
        ("🎯 Gewohnheiten", habits.habits_text),
        ("💶 Haushaltsbuch", budget.summary_text),
        ("🏆 Highscores", highscores.text),
        ("📬 Mails", shorttext.mails),
        ("🗒️ Notizen", lambda: report.notes_text(limit=50)),
        ("📰 Tagesbericht", shorttext.daily_report),
        ("📈 Statistik", shorttext.statistik),
        ("🩺 Fehlerbericht", shorttext.fehlerbericht),
        ("🧾 Versionsverlauf", shorttext.versions),
        ("🌤️ Wetter", shorttext.weather),
        ("📊 Wochenrückblick", weekly.weekly_report),
        ("⚓ An Bord", shorttext.anbord),
        ("📖 Story-Fortschritt", shorttext.story_progress),
        ("📍 Wo war ich?", places.text),
        ("⚙️ My Own Way", myway.summary_text),
    ]
    if datetime.now().month == 12:
        items.append(("🎄 Adventkalender", shorttext.adventkalender))
    if _pihole_on():
        items.append(("🛡️ Werbeblocker", _pihole_text))
    # Überblick zuerst, dann alphabetisch; neueste Dateien am Ende (Antippen öffnet sie)
    return modules.keep_items([(OVERVIEW, shorttext.overview)] + alpha(items) +
                              [(f"📥 {f['name']}", _file_opener(f["id"])) for f in files.list_files(FILES_IN_MENU)])


def get_legacy() -> List[Tuple[str, Callable[[], str]]]:
    """Frühere Menüpunkte – stehen nicht mehr im Menü, funktionieren aber weiter (feste Kurzbefehle, Siri)."""
    return modules.keep_items([
        ("Morgenbericht", report.morning_report), ("Abendbericht", evening.evening_report),
        ("Erinnerungen", tasks_router.reminders_text), ("Regen-Radar", rain.status_text),
        ("Wetterwarnungen", weather_alerts.warnings_text), ("Akkustand", report.battery_text),
        ("Akku-Gesundheit", report.health_text), ("Neue Mails", report.inbox_text),
        ("Neueste Mail", report.latest_mail_text), ("Akkustandschätzung", _probe_text),
        ("Werbeblocker", _pihole_text), ("Überblick", shorttext.overview),
    ])


def _pihole_on() -> bool:
    from services import pihole
    return pihole.configured()


FILES_IN_MENU = 5


def _probe_text() -> str:
    """Schätzung jetzt, Treffsicherheit und Korrekturfaktor je Gerät."""
    from routers.battery import latest_per_device
    from services import battery_probe, battery_stats
    entries = {e["device"]: e for e in latest_per_device()}
    lines = []
    for st in battery_probe.settings():
        live = battery_stats.live(entries[st["device"]]) if st["device"] in entries else {}
        line = f"🎯 {geraete.name(st['device'])}: ≈{live.get('now', '?')} %"
        if live.get("text"):
            line += f" – {live['text']}"
        line += _tr("\n   Proben {v0}", v0=_tr('an (') + st['times'] + ')' if st['enabled'] else 'aus')
        if st.get("mean_error") is not None:
            line += _tr(" · im Schnitt {v0} % daneben {v1}", v0=str(st['mean_error']).replace('.', ','), v1=battery_probe._probes_label(st))
        if abs(st.get("factor", 1.0) - 1.0) >= 0.02:
            line += f" · Korrektur ×{st['factor']:.2f}".replace(".", ",")
        lines.append(line)
    return "\n".join(lines) or _tr("Noch keine Geräte gemeldet.")


def _pihole_text() -> str:
    from services import pihole
    return pihole.status_text()


def _pihole(enabled: bool, minutes=None):
    def run(_a, _c):
        from services import pihole
        try:
            return pihole.set_blocking(enabled, minutes)["message"]
        except pihole.PiholeError as exc:
            return f"⚠️ {exc}"
    return run


def _heat_text(*_args) -> str:
    from services.system import load_text
    return power_router.power.status_text() + "\n" + load_text()        # so viele neueste Dateien erscheinen in BIG GET


def _file_opener(file_id: int):
    def run():
        entry = files.get(file_id)
        if not entry:
            return _tr("Diese Datei gibt es nicht mehr.")
        return send_file(entry)
    return run


# ---------- BIG POST ----------
# (Bezeichnung, Fragen, Aktion(Antworten, Zwischenablage) → Bestätigung)

def _answer(answers: List[str], i: int) -> str:
    return answers[i].strip() if i < len(answers) else ""


def _task(a, _c):
    return tasks_router.add_task(tasks_router.TaskIn(text=_answer(a, 0)))["message"]


def _task_remind(a, _c):
    return tasks_router.add_task(tasks_router.TaskIn(text=_answer(a, 0), remind=_answer(a, 1)))["message"]


def _note(a, _c):
    notes_router.add_note(notes_router.NoteIn(text="\n".join(a).strip()))
    return _tr("Notiz gespeichert. 🗒️")


def _clip_send(_a, c):
    if not c.strip():
        return _tr("Die Zwischenablage am iPhone ist leer.")
    clipboard_router.add_clip(clipboard_router.ClipIn(text=c, device="iPhone"))
    return _tr("Zwischenablage liegt jetzt am Pi. 📋")


def _money(a, _c):
    return budget.add(_answer(a, 0))["message"]


def _report(_a, _c):
    send_report()
    return _tr("Morgenbericht ist unterwegs ins Postfach. ☀️")


def _evening(_a, _c):
    evening.send()
    return _tr("Abendbericht ist unterwegs ins Postfach. 🌙")


def _weekly(_a, _c):
    weekly.send()
    return _tr("Wochenrückblick ist unterwegs ins Postfach. 📊")


def _terminal(a, _c):
    from routers.terminal import QUICK_COMMANDS
    from services.terminal import run_once
    if not modules.terminal_on():
        return _tr("Das Terminal ist abgeschaltet (MYWEB_TERMINAL).")
    command = "\n".join(a).strip()
    quick = QUICK_COMMANDS.get(_norm(command).replace("ä", "ae"))
    if quick:
        command = quick[1]
    return f"$ {command}\n" + run_once(command)


def _test_push(_a, _c):
    from services import notify
    if not notify.push_configured():
        return _tr("ntfy ist noch nicht eingerichtet (MYWEB_NTFY_TOPIC fehlt).")
    notify.push(_tr("🔔 Nautilus-Test"), _tr("Push-Mitteilungen funktionieren! (über BIG POST)"), tags=["tada"])
    return _tr("Test-Mitteilung ist unterwegs. 🔔")


def _test_probe(_a, _c):
    from datetime import datetime
    from services import battery_probe, notify
    if not notify.push_configured():
        return _tr("ntfy ist noch nicht eingerichtet (MYWEB_NTFY_TOPIC fehlt).")
    sample = {"now": 50, "reported": 62, "age_hours": 2.5, "rate": -4.8, "charging": False}
    notify.push(_tr("Akkustandschätzung (Test)"), battery_probe.probe_message("Testgerät", sample, datetime.now()),
                tags=["battery"], click=battery_probe.shortcut_url())
    return _tr("Test wie Akkustandschätzung ist unterwegs. 🔋")


def _probe_now(device: str):
    def run(_a, _c):
        from datetime import datetime
        from services import battery_probe
        res = battery_probe.request(device, "kurzbefehl " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        est = f"≈{res['predicted']} %" if res.get("predicted") is not None else _tr("noch keine Schätzung")
        return _tr("🔋 {device}: Schätzprobe verschickt ({est}) – Mitteilung antippen, Antwort zählt 90 Min.", device=geraete.name(device), est=est)
    return run


PROBE_DAYS = 14


def _probe_devices() -> List[str]:
    """Geräte zur Auswahl, zuletzt gemeldete zuerst. Ob die regelmäßigen Schätzproben an sind, spielt hier keine Rolle:
    Sonst käme bei nur einem eingeschalteten Gerät gar keine Frage. Lange stille Geräte fehlen (außer alle sind still)."""
    import time
    from routers.battery import latest_per_device
    rows = sorted(latest_per_device(), key=lambda d: -(d["ts"] or 0))
    fresh = [d["device"] for d in rows if d["ts"] and time.time() - d["ts"] < PROBE_DAYS * 86400]
    return fresh or [d["device"] for d in rows]


def _power(mode: str):
    def run(_a, _c):
        return power_router.set_power(power_router.ModeIn(mode=mode))["message"]
    return run


def _habit(habit_id: int):
    def run(_a, _c):
        return "🎯 " + habits.check(habit_id)["message"]
    return run


PHOTO, FILE = "📷 Foto auf den Pi", "📁 Datei auf den Pi"


NO_WORDS = {"", "-", "nein", "n", "no", "kein", "keine", "ohne", "0"}


def _task_any(a, _c):
    """Aufgabe – mit Erinnerung, wenn bei der zweiten Frage etwas steht."""
    remind = _answer(a, 1)
    if remind.lower() in NO_WORDS:
        return "✅ " + tasks_router.add_task(tasks_router.TaskIn(text=_answer(a, 0)))["message"]
    return "🔔 " + tasks_router.add_task(tasks_router.TaskIn(text=_answer(a, 0), remind=remind))["message"]


def _habit_check(a, _c):
    name = _answer(a, 0)
    left = habits.open_today()
    if not name and len(left) == 1:
        name = left[0]["name"]          # nur eine offen → die ist gemeint
    if not name:
        return _tr("Welche Gewohnheit? Offen: ") + (", ".join(h["name"] for h in left) or _tr("keine mehr 🎉"))
    return "🎯 " + habits.check_by_name(name)["message"]


def _habit_question() -> str:
    left = [h["name"] for h in habits.open_today()]
    if len(left) == 1:
        return _tr("„{v0}“ abhaken? (leer = ja)", v0=left[0])
    return _tr("Welche Gewohnheit? (") + (", ".join(left) if left else _tr("heute ist schon alles erledigt")) + ")"


def _habit_new(a, _c):
    """➕ Neue Gewohnheit: Name, Tage, Erinnerungen, Warum."""
    name = _answer(a, 0)
    if not name:
        return _tr("Bitte einen Namen angeben – z. B. „📖 Lesen“.")
    return "🎯 " + habits.create(name, _answer(a, 1), _answer(a, 2), _answer(a, 3))["message"]


def _score_question() -> str:
    names = [b["title"] for b in highscores.state()["boards"][:12]]      # zuletzt gespielte zuerst
    return _tr("Welches Spiel? {v0}", v0=" · ".join(names))


def _score_add(a, _c):
    """🏆 Highscore eintragen: Spiel, Ergebnis, Notiz."""
    word = _answer(a, 0)
    boards = highscores.state()["boards"]
    hits = highscores.find(word) if word else boards[:1] if len(boards) == 1 else []
    if not hits:
        return _tr("„{word}“ kenne ich nicht.", word=word) + "\n" + _score_question()
    if len(hits) > 1:
        return _tr("„{word}“ passt auf mehrere: {v1}. Bitte genauer.", word=word, v1=", ".join(b["title"] for b in hits))
    try:
        return highscores.add(hits[0]["id"], _answer(a, 1), _answer(a, 2))["message"]
    except highscores.ScoreError as exc:
        return f"⚠️ {exc}"


def _score_new(a, _c):
    """🏆 Neues Highscore-Spiel: Name, Untertyp, Einheit oder „Zeit“, Richtung. Gibt es das Spiel schon, kommt nur der Untertyp dazu."""
    name, sub, unit, less = (_answer(a, i) for i in range(4))
    kind = "zeit" if _norm(unit) in ("zeit", "time") else "zahl" if unit else ""
    less = _norm(less)
    better = "weniger" if less in ("ja", "j", "yes", "y", "weniger", "less") else "mehr" if less else ""
    unit = "" if kind == "zeit" else unit
    try:
        parent = next((g for g in highscores.state()["games"] if _norm(g["name"]) == _norm(name) and _norm(name)), None)
        if parent and sub:
            return highscores.create(sub, parent["id"], unit, better, kind)["message"]
        made = highscores.create(name, None, unit, better, kind)
        return highscores.create(sub, made["id"])["message"] if sub else made["message"]
    except highscores.ScoreError as exc:
        return f"⚠️ {exc}"


def _freeze_question() -> str:
    st = habits.state(award=False)
    if not st["rescues"]:
        return _tr("Welche Gewohnheit? (leer = automatisch) – Vorrat {v0}/{v1}, gerade ist keine Serie gerissen", v0=st['freezers'], v1=st['freezer_max'])
    opts = ", ".join(_tr("{v0} ({v1}, {v2} Tage)", v0=r['name'], v1=r['label'], v2=r['streak']) for r in st["rescues"])
    return _tr("Welche Serie retten? {opts} (leer = die längste) – Vorrat {v1}/{v2}", opts=opts, v1=st['freezers'], v2=st['freezer_max'])


def _freeze(a, _c):
    word = _answer(a, 0)
    habit_id = None
    if word:
        h = habits.find(word)
        if h is None:
            return _tr("„{word}“ kenne ich nicht.", word=word)
        habit_id = h["id"]
    return habits.use_freezer(habit_id)["message"]


def _send_report(a, _c):
    which = _norm(_answer(a, 0))
    if which.startswith(("w", "sonntag")):
        return _weekly(a, _c)
    if which.startswith(("m", "früh", "frueh")):
        return _report(a, _c)
    if which.startswith(("a", "tag", "e", "night")):
        return _evening(a, _c)
    # leer → passend zur Tageszeit
    return _evening(a, _c) if datetime.now().hour >= 14 else _report(a, _c)


def _probe_pick(a, _c):
    """Schätzprobe für das genannte Gerät – oder für alle."""
    devices = _probe_devices()
    word = _norm(_answer(a, 0))
    chosen = devices if not word or word == "alle" else \
        [d for d in devices if _norm(geraete.name(d)) == word] or [d for d in devices if _norm(d) == word] \
        or [d for d in devices if word in _norm(geraete.name(d)) or word in _norm(d)]
    if not chosen:
        return _tr("„{v0}“ kenne ich nicht. Geräte: {v1}", v0=_answer(a, 0), v1=', '.join(geraete.name(d) for d in devices))
    return "\n".join(_probe_now(d)(a, _c) for d in chosen)


def post_items() -> List[Tuple[str, List[str], Callable]]:
    """BIG POST – Eintragen & Senden. Fragen mit „(leer = …)“ dürfen leer bleiben."""
    items: List[Tuple[str, List[str], Callable]] = [
        ("✅ Aufgabe", ["Welche Aufgabe?", "Erinnern? z. B. morgen 9, in 30 min, Freitag 18 Uhr (leer = ohne Erinnerung)"],
         _task_any),
        ("💶 Ausgabe / Einnahme", ["Betrag und wofür? (z. B. 12,50 Mittagessen – Einnahmen mit + davor: +50 Flohmarkt – für früher: gestern, am 3.12., vor 5 Tagen, Montag)"], _money),
        ("🗒️ Notiz", ["Was soll in die Notiz?"], _note),
        ("📍 Ort benennen", ["Wie heißt der Ort, an dem Du gerade bist? (z. B. Fitnessstudio)"],
         lambda a, _c: places.name_place(_answer(a, 0))["message"]),
        ("📋 Clipboard senden", [], _clip_send),
        (PHOTO, [], None),     # Datei kommt im Formularfeld "datei" mit
        (FILE, [], None),
        ("📨 Bericht senden", ["Welcher Bericht? morgen · abend · woche (leer = passend zur Tageszeit)"], _send_report),
    ]
    items.append(("➕ Neue Gewohnheit", ["Name mit Emoji? (z. B. 📖 Lesen)",
                                         "An welchen Tagen? z. B. Mo-Fr, Mo,Mi,Fr, Wochenende (leer = täglich)",
                                         "Erinnerungen? z. B. 07:30, 20:00 (leer = keine eigenen)",
                                         "Warum ist Dir das wichtig? Steht dann in den Erinnerungen (leer = überspringen)"], _habit_new))
    if habits.list_habits():
        items.append(("🎯 Gewohnheit abhaken", [_habit_question()], _habit_check))
        items.append(("🧊 Streak-Freezer einsetzen", [_freeze_question()], _freeze))
    items.append(("🏆 Neues Highscore-Spiel", ["Wie heißt das Spiel? (z. B. ♟️ Schach)", "Untertyp? z. B. Ohne Hinsehen (leer = keiner)",
                                               "Einheit? z. B. Punkte, Elo – oder „Zeit“ (leer = keine)",
                                               "Ist weniger besser? ja / nein (leer = mehr ist besser, bei Zeit weniger)"], _score_new))
    if highscores.state()["boards"]:
        items.append(("🏆 Highscore eintragen", [_score_question(), "Ergebnis? (Zahl oder Zeit, z. B. 1250 oder 1:23,4)", "Notiz? (leer = keine)"], _score_add))
    devices = _probe_devices()
    if len(devices) == 1:
        items.append(("🔋 Akkustandschätzung", [], _probe_now(devices[0])))
    elif devices:
        items.append(("🔋 Akkustandschätzung", [_tr("Welches Gerät? {v0} (leer = alle)", v0=' · '.join(geraete.name(d) for d in devices))], _probe_pick))
    return modules.keep_items(alpha(items))


def post_legacy() -> List[Tuple[str, List[str], Callable]]:
    """Frühere Menüpunkte – nicht mehr im Menü, funktionieren aber weiter."""
    items: List[Tuple[str, List[str], Callable]] = [
        ("Aufgabe mit Erinnerung", ["Welche Aufgabe?", "Wann erinnern?"], _task_remind),
        ("Morgenbericht senden", [], _report), ("Abendbericht senden", [], _evening),
        ("Wochenrückblick senden", [], _weekly),
    ]
    if modules.is_on("gewohnheiten"):
        items += [(f"{h['name']} abhaken", [], _habit(h["id"])) for h in habits.list_habits()]
    if modules.is_on("akku"):
        items += [(f"Akkustandschätzung: {d}", [], _probe_now(d)) for d in _probe_devices()]
    return modules.keep_items(items)


# ---------- BIG COMMAND: Pi-Verwaltung ----------

def _text_item(fn):
    return lambda _a, _c: fn()


def _update(_a, _c):
    import time
    from services import updater
    info = updater.check(force=True)
    if info["error"] and not info["latest"]:
        return f"⚠️ {info['error']}"
    if not info["update_available"]:
        cur = info["current"] or {}
        return _tr("✅ Schon aktuell: {v0} {v1} ({v2})", v0=_os(info)['name'], v1=_os(info)['version'], v2=cur.get('sha', '')[:7])
    try:
        updater.start(push=True)
    except RuntimeError as exc:
        return f"⚠️ {exc}"
    # bis 40 s auf das Ergebnis warten – länger hält ein Kurzbefehl ungern durch
    for _ in range(40):
        time.sleep(1)
        job = updater.status()
        if job["error"] or job["finished"]:
            break
    job = updater.status()
    latest = info["latest"]
    if job["error"]:
        return _tr("⚠️ Update abgebrochen: {v0}", v0=job['error'])
    target = info.get("os_latest") or latest["sha"][:7]
    if job["finished"]:
        return (f"⬆️ {_os(info)['version']} → {target}" + _pending_text(info) + _tr("\nFertig! Nautilus startet jetzt neu und ist in etwa 20 Sekunden wieder da."))
    return (_tr("⬆️ Update auf {target} läuft noch ({v1}).\nDu bekommst eine Mitteilung, sobald es fertig ist.", target=target, v1=(job['log'] or ['…'])[-1]))


def _os(info) -> dict:
    """Installierte BunkerOS-Version – auch wenn die Update-Prüfung sie nicht mitliefert."""
    from services import updater
    return info.get("os") or updater.bunkeros()


def _pending_text(info) -> str:
    """Mehrere Updates dazwischen? Die werden alle gemeinsam eingespielt."""
    p = info.get("os_pending") or []
    if not p:
        return ""
    from services.shorttext import history_entry
    head = _tr("\n{v0} Updates auf einmal:\n", v0=len(p)) if len(p) > 1 else "\n"
    return head + "\n".join(history_entry(h) for h in p[:6])


def _update_check(_a, _c):
    from services import updater
    info = updater.check(force=True)
    cur, new = info["current"] or {}, info["latest"] or {}
    lines = [_tr("Installiert: {v0} {v1}", v0=_os(info)['name'], v1=_os(info)['version']) + f" ({cur.get('sha', '?')[:7]})"]
    if info["error"]:
        lines.append(f"⚠️ {info['error']}")
    elif info["update_available"]:
        lines.append(_tr("Neu verfügbar: {v0} – {v1}", v0=info.get('os_latest') or new['sha'][:7], v1=new['message']) + _pending_text(info))
        lines.append(_tr("→ „⬆️ Nautilus aktualisieren“ wählen."))
    else:
        lines.append(_tr("✅ Das ist die neueste Version."))
    return "\n".join(lines)


def _update_log(_a, _c):
    from services import updater
    job = updater.status()
    if not job["log"]:
        return _tr("Seit dem letzten Start lief kein Update.")
    return "\n".join(job["log"][-15:])


def _auszeit(a, _c):
    """🔌 Pi wird abgedreht: ansagen oder zurücknehmen."""
    from services import auszeit
    return auszeit.announce(not _norm(_answer(a, 0)).startswith(("nein", "doch", "nicht", "zurück", "no", "cancel")))["message"]


def _restart(_a, _c):
    import os
    import signal
    import threading
    # systemd startet Nautilus nach dem Beenden automatisch wieder (Restart=always)
    threading.Timer(2.0, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
    return _tr("🔄 Nautilus startet neu – in etwa 20 Sekunden wieder erreichbar.")


MODE_WORDS = {"auto": "auto", "automatik": "auto", "kühl": "kuehl", "kuehl": "kuehl", "kuhl": "kuehl", "kalt": "kuehl",
              "ausgewogen": "ausgewogen", "mittel": "ausgewogen", "leistung": "leistung", "volleleistung": "leistung",
              "voll": "leistung", "schnell": "leistung", "brutal": "brutal", "brutaleskühlen": "brutal",
              "notfall": "brutal", "normal": "normal", "notfallbeenden": "normal", "ende": "normal", "beenden": "normal",
              # Englisch
              "cool": "kuehl", "cold": "kuehl", "balanced": "ausgewogen", "performance": "leistung", "full": "leistung",
              "fast": "leistung", "emergency": "brutal", "end": "normal", "stopemergency": "normal"}


def _mode(a, _c):
    word = _norm(_answer(a, 0))
    if not word:
        return shorttext.block(_tr("🌡️ MODUS"), power_router.power.status_text(),
                               _tr("Ändern: auto · kühl · ausgewogen · leistung · brutal · normal"))
    mode = MODE_WORDS.get(word) or next((m for w, m in MODE_WORDS.items() if w.startswith(word) or word.startswith(w)), None)
    if mode is None:
        return _tr("„{v0}“ kenne ich nicht. Möglich: auto · kühl · ausgewogen · leistung · brutal · normal", v0=_answer(a, 0))
    return "🌡️ " + power_router.set_power(power_router.ModeIn(mode=mode))["message"]


def _adblock(a, _c):
    word = _norm(_answer(a, 0))
    digits = re.sub(r"\D", "", word)
    if not word or word.startswith("stat"):
        return _pihole_text()
    if word in ("an", "ein", "einschalten", "aktiv", "start", "weiter", "on", "enable", "resume"):
        return _pihole(True)(a, _c)
    if word in ("aus", "ausschalten", "stopp", "stop", "off", "disable"):
        return _pihole(False)(a, _c)
    if digits or word.startswith("pause"):
        return _pihole(False, max(1, min(int(digits or 5), 24 * 60)))(a, _c)
    return _tr("„{v0}“ kenne ich nicht. Möglich: status · pause 5 · pause 30 · an · aus", v0=_answer(a, 0))


def _test_any(a, _c):
    return _test_probe(a, _c) if _norm(_answer(a, 0)).startswith(("a", "sch", "probe", "b", "est")) else _test_push(a, _c)


def _updates(_a, _c):
    """Versionsstand – samt Protokoll des letzten Updates, falls eines lief."""
    text = _update_check(_a, _c)
    log = _update_log(_a, _c)
    return shorttext.block(_tr("🔍 UPDATES"), text, (_tr("— Letztes Update —\n") + log) if "kein Update" not in log else "")


def _auto_update(a, _c):
    from services import updater
    word = _norm(_answer(a, 0))
    if word in ("an", "ein", "einschalten", "ja", "on", "yes", "enable"):
        updater.set_auto(True)
    elif word in ("aus", "ausschalten", "nein", "off", "no", "disable"):
        updater.set_auto(False)
    elif word:
        return _tr("⚠️ Bitte „an“ oder „aus“ eingeben (oder leer lassen).")
    on = updater.auto_enabled()
    head = _tr("🤖 AUTO-UPDATE: ") + (_tr("AN") if on else _tr("AUS"))
    text = (_tr("Der Pi sieht alle 10 Minuten auf GitHub nach und spielt neue Versionen sofort selbst ein – rund um die Uhr. Danach kommt eine Mitteilung mit allen Neuerungen.")
            if on else _tr("Updates kommen nur, wenn Du sie selbst startest („⬆️ Nautilus aktualisieren“ oder im Dashboard)."))
    return shorttext.block(head, text, _tr("Installiert: {v0} {v1}", v0=_os({})['name'], v1=_os({})['version']))


def command_items() -> List[Tuple[str, List[str], Callable]]:
    """BIG Command – den Pi verwalten."""
    items: List[Tuple[str, List[str], Callable]] = [
        ("⬆️ Nautilus aktualisieren", [], _update),
        ("🔍 Updates suchen", [], _updates),
        ("🤖 Auto-Update", ["Automatische Updates: an oder aus? (leer = nur anzeigen)"], _auto_update),
        ("🔄 Nautilus neu starten", [], _restart),
        ("🌡️ Modus ändern", ["Welcher Modus? auto · kühl · ausgewogen · leistung · brutal · normal (leer = nur anzeigen)"], _mode),
        ("🖥️ Pi-Status", [], _text_item(shorttext.pi_status)),
        ("💻 Terminal-Befehl", ["Welcher Befehl? (z. B. uptime – oder ein Schnellbefehl: status, logs, temp, "
                               "speicher, prozesse, waerme, tailscale)"], _terminal),
        ("🔌 Pi wird abgedreht", ["Ansagen? (leer = ja, damit danach keine Neustart-Meldung kommt · nein = doch nicht)"], _auszeit),
        ("🔔 Test-Mitteilung", ["normal oder akku? (leer = normal)"], _test_any),
    ]
    if _pihole_on():
        items.append(("🛡️ Werbeblocker", ["status · pause 5 · pause 30 · an · aus (leer = Status)"], _adblock))
    return modules.keep_items(alpha(items))


def command_legacy() -> List[Tuple[str, List[str], Callable]]:
    """Frühere Menüpunkte – nicht mehr im Menü, funktionieren aber weiter."""
    return modules.keep_items([
        ("Nach Updates suchen", [], _update_check), ("Update-Protokoll", [], _update_log),
        ("Temperatur & Last", [], _heat_text), ("Wächter", [], _text_item(watch.summary_text)),
        ("Werbeblocker: Status", [], _text_item(_pihole_text)),
        ("Werbeblocker: 5 Min pausieren", [], _pihole(False, 5)), ("Werbeblocker: 30 Min pausieren", [], _pihole(False, 30)),
        ("Werbeblocker: einschalten", [], _pihole(True)), ("Test wie Akkustandschätzung", [], _test_probe),
        ("Modus: Auto", [], _power("auto")), ("Modus: Kühl", [], _power("kuehl")),
        ("Modus: Ausgewogen", [], _power("ausgewogen")), ("Modus: Volle Leistung", [], _power("leistung")),
        ("Modus: Brutales Kühlen", [], _power("brutal")), ("Modus: Notfall beenden", [], _power("normal")),
    ])


# ---------- Auswahl wiederfinden ----------

def _norm(label: str) -> str:
    """Ohne Symbole/Leerzeichen vergleichen – falls das iPhone etwas anders zurückschickt."""
    return re.sub(r"[^\wäöüß]+", "", label.lower())


def _find(items, choice: str):
    """Findet den Menüpunkt – egal ob das iPhone die deutsche oder die übersetzte Beschriftung zurückschickt."""
    choice = choice.strip()
    for item in items:
        if choice in (item[0], _tr(item[0])):
            return item
    wanted = _norm(choice)
    for item in items:
        if wanted and wanted in (_norm(item[0]), _norm(_tr(item[0]))):
            return item
    return None


def _text(value: str) -> PlainTextResponse:
    return PlainTextResponse(value)


@router.get("/get", response_class=PlainTextResponse)
def get_menu() -> str:
    return "\n".join(_tr(label) for label, _ in get_items())


@router.post("/get/questions", response_class=PlainTextResponse)
def get_questions(body: ChoiceIn) -> str:
    """Fragen zu einem BIG-GET-Punkt (je Zeile eine) – leer, wenn der Punkt keine Eingabe braucht."""
    ask = _find([(k, v) for k, v in GET_ASK.items()], body.text)
    return "\n".join(_tr(q) for q in ask[1][0]) if ask else ""


@router.post("/get", response_class=PlainTextResponse)
def get_run(body: ChoiceIn):
    item = _find(get_items(), body.text) or _find(get_legacy(), body.text)
    if item is None:
        return _tr("„{v0}“ kenne ich nicht.", v0=body.text)
    ask = GET_ASK.get(item[0])
    if ask is not None:
        answers = body.answers.replace("\r\n", "\n").split("\n") if body.answers.strip() else []
        if not answers:
            return (ask[1]([]) + _tr("\n\nTipp: Im Kurzbefehl BIG GET fehlt noch der Schritt, der die Frage stellt („/shortcuts/get/questions“) – bis dahin geht es über BIG POST → „📚 Hab ich …?“."))
        try:
            return ask[1](answers)
        except Exception as exc:
            return _tr("⚠️ Das hat nicht geklappt: {exc}", exc=exc)
    try:
        return item[1]()     # Text – oder bei „📥 …“ die Datei selbst
    except Exception as exc:
        return _tr("⚠️ Das hat nicht geklappt: {v0}", v0=getattr(exc, 'detail', None) or exc)


@router.get("/post", response_class=PlainTextResponse)
def post_menu() -> str:
    return "\n".join(_tr(label) for label, _, _ in post_items())


@router.get("/command", response_class=PlainTextResponse)
def command_menu() -> str:
    return "\n".join(_tr(label) for label, _, _ in command_items())


@router.post("/command/questions", response_class=PlainTextResponse)
def command_questions(body: ChoiceIn) -> str:
    item = _find(command_items(), body.text) or _find(command_legacy(), body.text)
    return "\n".join(_tr(q) for q in item[1]) if item else ""


@router.post("/command", response_class=PlainTextResponse)
async def command_run(request: Request) -> str:
    body, _upload = await _read_body(request)
    item = _find(command_items(), body.text) or _find(command_legacy(), body.text)
    return await run_in_threadpool(_post_action, item, body)


def _title(label: str, questions: List[str]) -> str:
    """Titel für die Eingabe-Fenster im Kurzbefehl: was gerade gefragt wird – z. B. „✅ Aufgabe (2 Fragen):“ + Zeilenumbruch.
    Doppelpunkt und Zeilenumbruch kommen gleich mit – im Kurzbefehl lässt sich zwischen zwei Variablen keiner einfügen."""
    n = len(questions)
    return _tr(label) + (_tr(" ({n} Fragen)", n=n) if n > 1 else "") + ":\n"


@router.post("/get/title", response_class=PlainTextResponse)
def get_title(body: ChoiceIn) -> str:
    """Titel zur BIG-GET-Auswahl – im Kurzbefehl als Variable „Titel“ speichern und in „Nach Eingabe fragen“ einsetzen."""
    item = _find(get_items(), body.text) or _find(get_legacy(), body.text)
    ask = _find([(k, v) for k, v in GET_ASK.items()], body.text)
    return _title(item[0] if item else body.text.strip(), ask[1][0] if ask else [])


@router.post("/post/title", response_class=PlainTextResponse)
def post_title(body: ChoiceIn) -> str:
    item = _find(post_items(), body.text) or _find(post_legacy(), body.text)
    return _title(item[0] if item else body.text.strip(), item[1] if item else [])


@router.post("/command/title", response_class=PlainTextResponse)
def command_title(body: ChoiceIn) -> str:
    item = _find(command_items(), body.text) or _find(command_legacy(), body.text)
    return _title(item[0] if item else body.text.strip(), item[1] if item else [])


@router.post("/post/questions", response_class=PlainTextResponse)
def post_questions(body: ChoiceIn) -> str:
    item = _find(post_items(), body.text) or _find(post_legacy(), body.text)
    return "\n".join(_tr(q) for q in item[1]) if item else ""


async def _read_body(request: Request):
    """JSON (wie bisher) oder Formular mit Datei-Feld "datei"."""
    kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind in ("multipart/form-data", "application/x-www-form-urlencoded"):
        if request.headers.get("x-myweb") != "1":
            raise HTTPException(status_code=403, detail=_tr("Header „X-MyWeb: 1“ fehlt."))
        try:
            form = await request.form()
        except AssertionError:   # Zusatzpaket python-multipart fehlt noch
            raise HTTPException(status_code=500, detail=_tr("Für Datei-Uploads fehlt ein Paket – Bunker: Nautilus bitte aktualisieren."))
        upload = form.get("datei")
        fields = {k: (v if isinstance(v, str) else "") for k, v in form.items() if k != "datei"}
        request.state.upload_info = ("formular", "fehlt" if upload is None else
                                     ("text-leer" if isinstance(upload, str) and not upload.strip() else
                                      "text" if isinstance(upload, str) else "datei"), sorted(form.keys()))
        return _choice({k: fields.get(k, "") for k in ("text", "answers", "clipboard")}), \
            (upload if upload is not None and not isinstance(upload, str) else None)
    if kind not in ("application/json", "") and request.headers.get("x-myweb") != "1":
        # text/plain & Co. kann jede Webseite ohne Rückfrage schicken – das nehmen wir nicht an
        raise HTTPException(status_code=415, detail=_tr("Bitte als JSON senden (Anfragetext „JSON“)."))
    try:
        data = await request.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):            # z. B. eine Liste statt eines Wörterbuchs → wie leer behandeln
        data = {}
    request.state.upload_info = ("json", "fehlt", sorted(data.keys()))
    return _choice({k: str(data.get(k) or "") for k in ("text", "answers", "clipboard")}), None


def _choice(fields: dict) -> ChoiceIn:
    """Eingaben prüfen – zu lange Texte ergeben eine verständliche Meldung statt eines Absturzes."""
    try:
        return ChoiceIn(**fields)
    except ValidationError as exc:
        name = str((exc.errors() or [{}])[0].get("loc", ["?"])[0])
        raise HTTPException(status_code=422, detail=_tr("„{name}“ ist zu lang.", name=name))


async def _store_upload(upload) -> str:
    """Datei aus dem Kurzbefehl in die Ablage legen."""
    if upload is None:
        return _tr("Keine Datei ausgewählt.")
    temp = files.new_temp()
    written = 0
    try:
        with open(temp, "wb") as out:
            while chunk := await upload.read(1024 * 1024):
                written += len(chunk)
                if written > files.max_bytes():
                    return _tr("⚠️ Datei zu groß (höchstens {v0} MB).", v0=config.FILES_MAX_MB)
                out.write(chunk)
        if files.free_bytes() - written < files.KEEP_FREE_BYTES:
            return _tr("⚠️ Zu wenig Platz auf der SD-Karte.")
        mime = (upload.content_type or "").split(";")[0].strip().lower()
        if mime in ("", "application/octet-stream"):
            mime = files.guess_mime(upload.filename or "") or "application/octet-stream"
        return files.store(temp, upload.filename or "", mime, "iPhone")["message"]
    except files.FileError as exc:
        return f"⚠️ {exc}"
    finally:
        temp.unlink(missing_ok=True)
        await upload.close()


def _upload_problem(choice: str, info) -> str:
    """Foto/Datei kam nicht als Datei an – genau sagen, was im Kurzbefehl anders sein muss."""
    kind, datei, keys = info
    log.warning("BIG POST %s ohne Datei: Anfrage=%s, Feld datei=%s, Felder=%s", choice, kind, datei, ",".join(keys)[:200])
    what = _tr("das Foto") if choice == PHOTO else _tr("die Datei")
    if kind == "json":
        return (_tr("⚠️ {v0} kam nicht mit: Der Kurzbefehl hat als JSON gesendet. Für „{choice}“ muss im letzten „Inhalte von URL abrufen“ der Anfragetext „Formular“ sein (Felder text, answers, clipboard und datei).", v0=what.capitalize(), choice=choice))
    if datei == "fehlt":
        return (_tr("⚠️ {v0} kam nicht mit: Im Formular fehlt das Feld „datei“. Im letzten „Inhalte von URL abrufen“ ein Feld datei vom Typ „Datei“ mit der Variable Datei anlegen.", v0=what.capitalize()))
    if datei == "text-leer":
        return (_tr("⚠️ {v0} kam leer an: Die Variable Datei war leer. Wird sie im Zweig „{choice}“ wirklich auf das ausgewählte ", v0=what.capitalize(), choice=choice) + (_tr("Foto") if choice == PHOTO else _tr("Dokument")) + _tr(" gesetzt?"))
    return (_tr("⚠️ {v0} kam als Text an, nicht als Datei. Im letzten „Inhalte von URL abrufen“ beim Feld datei den Typ „Datei“ statt „Text“ wählen (Feld lange drücken bzw. auf den Typ tippen).", v0=what.capitalize()))


@router.post("/post", response_class=PlainTextResponse)
async def post_run(request: Request) -> str:
    body, upload = await _read_body(request)
    item = _find(post_items(), body.text) or _find(post_legacy(), body.text)
    if item is not None and item[0] in (PHOTO, FILE):
        if upload is None:
            return _upload_problem(item[0], getattr(request.state, "upload_info", ("?", "fehlt", [])))
        return await _store_upload(upload)
    return await run_in_threadpool(_post_action, item, body)


def _post_action(item, body: ChoiceIn) -> str:
    if item is None:
        return _tr("„{v0}“ kenne ich nicht.", v0=body.text)
    answers = body.answers.replace("\r\n", "\n").split("\n") if body.answers else []
    if len(item[1]) > 1 and len(answers) > len(item[1]):
        # mehrzeilige erste Antwort → alles bis auf die letzten Antworten gehört zur ersten
        extra = len(answers) - len(item[1]) + 1
        answers = ["\n".join(answers[:extra])] + answers[extra:]
    # Fragen mit „(leer = …)“ dürfen leer bleiben; fehlt die Antwort auf eine Pflichtfrage, wird abgebrochen
    required = [i for i, q in enumerate(item[1]) if "(leer" not in q and "(empty" not in q]
    if required and not any(_answer(answers, i) for i in required):
        return _tr("Abgebrochen – keine Eingabe.")
    try:
        return item[2](answers, body.clipboard)
    except HTTPException as exc:
        return f"⚠️ {exc.detail}"
    except (budget.BudgetError, habits.HabitError) as exc:
        return f"⚠️ {exc}"
    except ValueError as exc:   # z. B. Pflichtfeld leer
        return _tr("⚠️ Eingabe ungültig: {v0}", v0=str(exc).splitlines()[0])
    except Exception as exc:
        return _tr("⚠️ Das hat nicht geklappt: {exc}", exc=exc)
