"""Pi wird abgedreht: Ansage, ordentliches Herunterfahren, keine Neustart-Meldung. Dazu: ntfy-Thema fürs neue Handy."""
import time
from datetime import datetime, timedelta

import pytest

from database import get_db, meta_get, meta_set


@pytest.fixture()
def start(monkeypatch):
    """Tut so, als wäre der Pi vor einer Minute hochgefahren und davor `aus` Stunden aus gewesen. Gibt die Meldungen zurück."""
    from services import extra_alerts

    def run(aus: float = 5):
        gesendet = []
        with open("/proc/uptime") as f:
            uptime = float(f.read().split()[0])
        jetzt = time.time()
        monkeypatch.setattr(extra_alerts, "_boot_checked", False)
        monkeypatch.setattr(extra_alerts, "_planned", None)
        monkeypatch.setattr(extra_alerts, "channels", lambda: ["push"])
        monkeypatch.setattr(extra_alerts, "notify", lambda t, *a, **k: gesendet.append(t) or ["push"])
        monkeypatch.setattr(extra_alerts.time, "time", lambda: jetzt)
        monkeypatch.setattr("builtins.open", lambda *a, _o=open, **k: __import__("io").StringIO("60.0 1.0") if a and a[0] == "/proc/uptime" else _o(*a, **k))
        meta_set("boot_time", str(jetzt - 40 * 86400))
        with get_db() as conn:
            conn.execute("DELETE FROM temps")
            conn.execute("INSERT INTO temps (ts, temp) VALUES (?, 50)", (int(jetzt - 60 - aus * 3600),))
        extra_alerts.boot_notice()
        assert uptime and abs(float(meta_get("boot_time")) - (jetzt - 60)) < 5
        return gesendet
    return run


def _angesagt_vor(stunden):
    meta_set("auszeit_angesagt", str(time.time() - stunden * 3600))


def test_ohne_ansage_kommt_die_meldung(client, start):
    meta_set("auszeit_angesagt", None)
    meta_set("auszeit_sauber", None)
    assert start() == ["🔄 Der Pi wurde neu gestartet"]


def test_angesagt_bleibt_still_und_gilt_nur_einmal(client, start):
    _angesagt_vor(5.2)                                    # angesagt, 12 Minuten später abgedreht, 5 Stunden aus
    assert start(aus=5) == []
    assert start(aus=5) == ["🔄 Der Pi wurde neu gestartet"]


def test_tagelang_aus_ist_auch_in_ordnung(client, start):
    _angesagt_vor(24 * 9 + 1)
    assert start(aus=24 * 9) == []


def test_alte_ansage_deckt_keinen_stromausfall(client, start):
    _angesagt_vor(60)                                     # vor 60 Stunden angesagt, aber dann doch nicht abgedreht
    assert start(aus=1) == ["🔄 Der Pi wurde neu gestartet"]


def test_ordentlich_heruntergefahren(client, start, monkeypatch):
    from services import auszeit
    antwort = lambda text: monkeypatch.setattr(auszeit.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": text})())
    meta_set("auszeit_sauber", None)
    antwort("running\n")
    auszeit.note_stop()                                   # nur Nautilus neu gestartet (Update)
    assert meta_get("auszeit_sauber") is None
    antwort("stopping\n")
    auszeit.note_stop()
    assert meta_get("auszeit_sauber")
    assert start(aus=0.01) == []


def test_big_command_und_knopf(client):
    from services import auszeit
    wahl = "🔌 Pi wird abgedreht"
    assert wahl in client.get("/shortcuts/command").text
    cmd = lambda a="": client.post("/shortcuts/command", json={"text": wahl, "answers": a}).text
    assert "Ist notiert" in cmd() and auszeit.state()["active"]
    assert "bleibt an" in cmd("nein") and not auszeit.state()["active"]
    assert "Ist notiert" in cmd("ja, abdrehen")
    assert "Doch nicht" in client.get("/").text
    assert client.post("/system/auszeit?an=false").json()["active"] is False
    meta_set("auszeit_angesagt", str(time.time() - 13 * 3600))
    assert not auszeit.state()["active"]


def test_stille_geraete_nicht_gleich_nach_dem_einschalten(client, monkeypatch):
    from services import scheduler
    gesendet = []
    monkeypatch.setattr(scheduler, "notify", lambda t, *a, **k: gesendet.append(t) or ["push"])
    monkeypatch.setattr(scheduler, "channels", lambda: ["push"])
    monkeypatch.setattr(scheduler.myway, "get", lambda k, _o=scheduler.myway.get: 12 if k == "SILENT_HOURS" else _o(k))
    alt = (datetime.now().astimezone() - timedelta(hours=30)).isoformat()
    client.post("/battery", json={"device": "Stilles Gerät", "battery": 50, "timestamp": alt})
    monkeypatch.setattr(scheduler, "_uptime", lambda: 600.0)
    scheduler.check_silent_devices()
    assert not any("Stilles Gerät" in t for t in gesendet)
    monkeypatch.setattr(scheduler, "_uptime", lambda: 13 * 3600.0)
    scheduler.check_silent_devices()
    assert any("Stilles Gerät" in t for t in gesendet)


def test_ntfy_thema_nur_auf_knopfdruck(client, monkeypatch):
    import config
    monkeypatch.setattr(config, "NTFY_TOPIC", "geheimes-thema-xyz")
    seite = client.get("/").text
    assert "Neues Handy verbinden" in seite and "geheimes-thema-xyz" not in seite
    d = client.get("/system/ntfy", headers={"X-MyWeb": "1"}).json()
    assert d["topic"] == "geheimes-thema-xyz" and d["own_server"] is False
    monkeypatch.setattr(config, "NTFY_TOPIC", "")
    assert client.get("/system/ntfy", headers={"X-MyWeb": "1"}).status_code == 409


def test_auf_englisch(client):
    from services import i18n
    try:
        i18n.set_lang("en")
        assert "🔌 Pi will be switched off" in client.get("/shortcuts/command").text
        cmd = lambda a: client.post("/shortcuts/command", json={"text": "🔌 Pi will be switched off", "answers": a}).text
        assert "Noted" in cmd("yes") and "stays on" in cmd("no")
        seite = client.get("/").text
        assert "Pi will be switched off" in seite and "Sag vorher Bescheid, wenn Du" not in seite
    finally:
        i18n.set_lang("de")
