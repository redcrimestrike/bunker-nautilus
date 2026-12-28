"""Funde aus dem großen Bugcheck vom 28. Dezember 2026."""
import smtplib
import subprocess
from datetime import date, datetime
from pathlib import Path

import pytest

from conftest import AUTH

BIG = 10 ** 30
HEAD = {"X-MyWeb": "1"}


@pytest.mark.parametrize("method,path", [
    ("DELETE", f"/notes/{BIG}"), ("DELETE", f"/tasks/{BIG}"), ("DELETE", f"/budget/{BIG}"),
    ("DELETE", f"/highscores/entry/{BIG}"), ("DELETE", f"/habits/{BIG}"), ("GET", f"/files/{BIG}"),
    ("DELETE", f"/clipboard/{BIG}")])
def test_riesige_nummer_ist_kein_serverfehler(client, method, path):
    client.headers.pop("Authorization")
    r = client.request(method, path, auth=AUTH, headers=HEAD)
    assert r.status_code == 422, (path, r.text)
    assert "zu groß" in r.text


def test_highscore_echte_zahl_mit_drei_stellen():
    from services import highscores
    assert highscores.parse(12.125, "zahl") == 12.125
    assert highscores.parse("1.250", "zahl") == 1250
    assert highscores.parse(83.4, "zeit") == 83.4
    with pytest.raises(highscores.ScoreError):
        highscores.parse(float("nan"), "zahl")


def test_29_februar_ohne_jahr():
    from services import budget, when
    with pytest.raises(when.WhenError):
        when.parse("29.2. 9:00", datetime(2028, 3, 5))
    with pytest.raises(budget.BudgetError):
        budget.parse_day("29.2. Kino 5", date(2028, 1, 5))


def test_bericht_wird_nach_netzausfall_nachgeholt(client, monkeypatch):
    from database import meta_get
    from services import notify
    clock = [1000.0]
    monkeypatch.setattr(notify.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(notify, "_tries", {})
    calls = []

    def kaputt():
        calls.append(1)
        raise OSError("kein Netz")

    today = date.today().isoformat()
    notify.send_report_once("probe", kaputt)
    assert meta_get("probe") == ""
    notify.send_report_once("probe", kaputt)            # gleich danach: noch Pause
    assert len(calls) == 1
    clock[0] += 601
    notify.send_report_once("probe", lambda: calls.append("ok"))
    assert calls == [1, "ok"] and meta_get("probe") == today


def test_bericht_gibt_nach_drei_versuchen_oder_falschem_passwort_auf(client, monkeypatch):
    from database import meta_get
    from services import notify
    clock = [1000.0]
    monkeypatch.setattr(notify.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(notify, "_tries", {})
    today = date.today().isoformat()

    def kaputt():
        raise OSError("kein Netz")

    def passwort():
        raise smtplib.SMTPAuthenticationError(535, b"nein")

    for _ in range(3):
        notify.send_report_once("probe", kaputt)
        clock[0] += 601
    assert meta_get("probe") == today
    notify.send_report_once("probe2", passwort)
    assert meta_get("probe2") == today


def test_alte_erinnerungs_merker_werden_aufgeraeumt(client):
    from database import meta_get, meta_set
    from services import scheduler
    today = date.today().isoformat()
    meta_set("habit_rem:1:2026-01-01:07:30", "1")
    meta_set(f"habit_rem:1:{today}:07:30", "1")
    scheduler.daily_cleanup()
    assert meta_get("habit_rem:1:2026-01-01:07:30") is None
    assert meta_get(f"habit_rem:1:{today}:07:30") == "1"


@pytest.mark.parametrize("fehler", ["code", "zeit"])
def test_update_ohne_pakete_stellt_alten_stand_wieder_her(client, tmp_path, monkeypatch, fehler):
    from services import updater
    base = tmp_path / "pi"
    base.mkdir()
    (base / "main.py").write_text("alt = 1\n")
    (base / "requirements.txt").write_text("alt\n")
    neu = {"main.py": "neu = 1\n", "requirements.txt": "neu\n", "dazu.py": "x = 1\n"}

    def download(_sha, staging):
        staging.mkdir(parents=True)
        for name, text in neu.items():
            (staging / name).write_text(text)
        return [Path(n) for n in neu]

    def pip(*_a, **_k):
        if fehler == "zeit":
            raise subprocess.TimeoutExpired("pip", 1800)
        return subprocess.CompletedProcess("pip", 1, "", "kein Netz")

    monkeypatch.setattr(updater, "BASE", base)
    monkeypatch.setattr(updater, "WORK_DIR", base / ".update")
    monkeypatch.setattr(updater, "VERSION_FILE", base / ".version")
    monkeypatch.setattr(updater, "_download", download)
    monkeypatch.setattr(updater.subprocess, "run", pip)
    monkeypatch.setattr(updater, "_push_result", lambda *_: None)
    monkeypatch.setattr(updater, "_job", {"running": True, "log": [], "error": None, "finished": None})
    updater._run({"sha": "abc1234", "message": "Test"})
    assert (base / "main.py").read_text() == "alt = 1\n"
    assert (base / "requirements.txt").read_text() == "alt\n"      # nächster Versuch installiert wieder
    assert not (base / "dazu.py").exists() and not (base / ".version").exists()
    assert updater._job["error"] and not updater._job["running"]


def test_einzahl_in_den_sicherheitszahlen():
    from services import watch
    assert watch.count_texts({"login_fail": 1, "ssh_ok": 2}) == ["1 falsches Passwort", "2 SSH-Anmeldungen"]


def test_dashboard_wartet_nicht_auf_haengende_dienste(monkeypatch):
    import threading
    import time
    from services import cache
    monkeypatch.setattr(cache, "FIRST_WAIT", 0.05)
    monkeypatch.setattr(cache, "FREEZE_CHECK", None)
    frei = threading.Event()
    c = cache.TTLCache(60, lambda: frei.wait(5) and "da", "Probe")
    start = time.monotonic()
    with cache.prefer_stale():
        assert c.get() is None and "geladen" in c.error
    assert time.monotonic() - start < 2
    frei.set()
    c._worker.join(2)
    assert c.get() == "da" and c.error is None


# ---------- nur hier: Einrichtungs-Assistent, „My Own Way“, zwei Sprachen ----------

def test_assistent_mit_tailscale_ohne_anmeldung(client, monkeypatch):
    from services import setup
    monkeypatch.setattr(setup.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(setup, "_run", lambda *_a, **_k: "")
    assert setup.tailscale() | {"locked": False} == {"installed": True, "ip": "", "name": "", "locked": False, "url": ""}
    assert client.get("/einrichtung").status_code == 200


def test_pihole_adresse_ohne_http_und_kaputte_eingaben(client, monkeypatch):
    from services import envfile, setup
    assert setup._pihole_url("pi.hole/") == "http://pi.hole" and setup._pihole_url("") == "http://127.0.0.1"
    monkeypatch.setattr(setup.urllib.request, "urlopen", lambda *_a, **_k: (_ for _ in ()).throw(OSError("aus")))
    r = client.post("/setup/pihole", headers=HEAD, json={"url": "pi.hole", "password": "x"})
    assert r.status_code == 422 and "Pi-hole" in r.json()["detail"]
    monkeypatch.setattr(envfile, "update", lambda *_a: (_ for _ in ()).throw(envfile.EnvError("Ungültiger Wert")))
    assert client.post("/setup/weather", headers=HEAD, json={"places": [{"name": "A\nB", "lat": 1, "lon": 1}]}).status_code == 422


def test_my_own_way_mit_ausgeschalteter_nachtruhe(client, monkeypatch):
    import config
    from services import modules, myway, notify
    modules.set_on("myway", True)
    monkeypatch.setattr(config, "QUIET_HOURS", "aus")
    monkeypatch.setattr(config, "REPORT_TIME", "7:30")
    page = client.get("/myway")
    assert page.status_code == 200 and 'value="07:30"' in page.text and "🌙 Nachtruhe: aus" in myway.summary_text()
    monkeypatch.setattr(config, "QUIET_HOURS", "22-7")
    assert client.put("/myway", headers=HEAD, json={"values": {"QUIET_HOURS": "aus"}}).status_code == 200
    assert myway.get("QUIET_HOURS") == "aus" and notify.quiet_now() is False
    assert client.put("/myway", headers=HEAD, json={"values": {"RAIN_HOURS": "aus"}}).status_code == 422


def test_regen_radar_ueber_mitternacht(client, monkeypatch):
    from services import myway, rain
    for value, wach, ruhig in (("20-8", 23, 12), ("7-22", 12, 23)):
        monkeypatch.setattr(myway, "get", lambda _n, v=value: v)
        assert not rain._quiet(datetime(2026, 5, 1, wach)) and rain._quiet(datetime(2026, 5, 1, ruhig))


def test_jeder_text_der_oberflaeche_hat_eine_englische_fassung():
    import ast
    import json
    import re
    base = Path(__file__).resolve().parent.parent
    table = json.loads((base / "i18n" / "en.json").read_text(encoding="utf-8"))
    keys = {}
    for f in [*base.glob("*.py"), *(base / "routers").glob("*.py"), *(base / "services").glob("*.py")]:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_tr" and n.args
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                keys[n.args[0].value] = f.name
    for f in [*(base / "templates").glob("*.html"), *(base / "static").glob("*.js")]:
        for m in re.finditer(r'(?<![\w.$])(?:_|T)\(\s*"((?:[^"\\]|\\.)*)"', f.read_text(encoding="utf-8")):
            keys[json.loads('"' + m[1].replace("\\'", "'") + '"')] = f.name
    missing = {k: f for k, f in keys.items() if re.search(r"[A-Za-zÄÖÜäöüß]{3}", k) and k not in table}
    assert len(keys) > 1000 and not missing, missing
