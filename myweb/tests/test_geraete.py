"""Geräte umbenennen (nur die Anzeige) und falsch zugeordnete Akkumeldungen aussortieren."""
from datetime import datetime, timedelta

from database import get_db, meta_get, meta_set

ALT, NEU = "iPhone", "iPhone 16e"


def _melde(client, geraet, vor_min, prozent, **mehr):
    ts = (datetime.now().astimezone() - timedelta(minutes=vor_min)).isoformat()
    r = client.post("/battery", json={"device": geraet, "battery": prozent, "timestamp": ts, **mehr})
    assert r.status_code == 200, r.text
    return r.json()


def _name(client, geraet, name):
    return client.post("/battery/geraet/name", json={"device": geraet, "name": name})


def _zwei(client):
    for i in range(6):
        _melde(client, ALT, 300 - i * 40, 80 - i * 4)
        _melde(client, NEU, 295 - i * 40, 60 - i * 4)


def test_anzeigename_ueberall_schluessel_bleibt(client):
    from routers import shortcuts
    from services import battery_stats, evening, report, shorttext
    battery_stats.forget()
    _zwei(client)
    assert _name(client, NEU, "  Reise   Handy 📱 ").json()["name"] == "Reise Handy 📱"
    assert _melde(client, NEU, 0, 38)["message"].startswith("Reise Handy 📱: 38 %")        # meldet sich weiter mit dem alten Namen
    with get_db() as conn:
        assert {r["device"] for r in conn.execute("SELECT DISTINCT device FROM device_status")} >= {ALT, NEU}
    for text in (report.battery_text(), report.health_text(), evening._batteries(), shorttext.overview(), shorttext.battery(), shortcuts._probe_text()):
        assert "Reise Handy 📱" in text and NEU not in text, text
    seite = client.get("/").text
    assert '<span class="device-title">Reise Handy 📱</span>' in seite and f'data-geraet="{NEU}"' in seite
    assert client.get("/battery/history").json()["names"] == {NEU: "Reise Handy 📱"}
    assert "Reise Handy 📱" in client.get("/statistik").text
    # leer = wieder der gemeldete Name
    assert _name(client, NEU, "").json()["name"] == NEU
    assert meta_get("geraete_namen") is None


def test_name_wird_geprueft(client):
    _zwei(client)
    assert _name(client, "gibts nicht", "x").status_code == 422
    assert _name(client, NEU, "x" * 41).status_code == 422
    assert _name(client, NEU, ALT.lower()).status_code == 422            # so heißt schon das andere
    assert _name(client, ALT, "Altes Handy").status_code == 200
    assert _name(client, NEU, "altes handy").status_code == 422
    assert _name(client, NEU, "👨‍👩‍👧 Handy").json()["name"] == "👨‍👩‍👧 Handy"
    assert _name(client, NEU, "<b>x</b>").status_code == 200
    assert "<b>x</b>" not in client.get("/").text


def test_mitteilungen_mit_anzeigename(client, monkeypatch):
    from services import alerts
    gesendet = []
    monkeypatch.setattr(alerts, "notify", lambda titel, text, **k: gesendet.append(titel + text) or ["ntfy"])
    monkeypatch.setattr(alerts, "channels", lambda: ["ntfy"])
    _zwei(client)
    _name(client, NEU, "Reise Handy 📱")
    _melde(client, NEU, 0, 5)
    assert gesendet and "Reise Handy 📱" in gesendet[0] and NEU not in gesendet[0]


def test_schaetzprobe_nach_anzeigename(client, monkeypatch):
    from routers import shortcuts
    from services import battery_probe
    monkeypatch.setattr(battery_probe, "notify", lambda *a, **k: [])
    _zwei(client)
    _name(client, NEU, "Reise Handy 📱")
    monkeypatch.setattr(shortcuts, "_probe_devices", lambda: [ALT, NEU])
    antwort = shortcuts._probe_pick(["reise handy"], None)
    assert "Reise Handy 📱" in antwort and antwort.count("Schätzprobe") == 1


def test_big_post_fragt_nach_dem_geraet(client, monkeypatch):
    """Fall 66: Sind die Schätzproben nur bei einem Gerät an, wurde ungefragt dieses genommen."""
    from services import battery_probe
    monkeypatch.setattr(battery_probe, "notify", lambda *a, **k: [])
    with get_db() as conn:
        conn.execute("DELETE FROM device_status")
    wahl = "🔋 Akkustandschätzung"
    fragen = lambda: client.post("/shortcuts/post/questions", json={"text": wahl}).text
    _melde(client, ALT, 30, 80)
    battery_probe.save(ALT, True, "09:00")
    assert fragen() == ""                                         # nur ein Gerät: nichts zu fragen
    _melde(client, NEU, 5, 60)
    _melde(client, "Uralt", 60 * 24 * 20, 50)
    assert f"{NEU} · {ALT}" in fragen() and "Uralt" not in fragen()
    antwort = client.post("/shortcuts/post", json={"text": wahl, "answers": NEU}).text
    assert NEU in antwort and antwort.count("Schätzprobe") == 1


def test_meldungen_verschieben_und_loeschen(client):
    from services import battery_probe
    _zwei(client)
    liste = client.get("/battery/geraet/meldungen", params={"device": NEU}).json()
    assert len(liste["reports"]) == 6 and {"device": ALT, "name": ALT} in liste["others"]
    ids = [r["id"] for r in liste["reports"]]
    ts = liste["reports"][0]["ts"]
    battery_probe._ensure()
    with get_db() as conn:
        conn.execute("INSERT INTO battery_probes (device, slot, ts, status, answered_ts, actual, error) VALUES (?, 's', ?, 'beantwortet', ?, 40, 30)", (NEU, ts - 60, ts))
    meta_set(f"battery_factor:{NEU}", "1.900")
    r = client.post("/battery/geraet/meldungen", json={"device": NEU, "ids": ids[:2], "target": ALT})
    assert r.status_code == 200 and r.json()["count"] == 2
    assert client.post("/battery/geraet/meldungen", json={"device": NEU, "ids": ids[2:3]}).json()["count"] == 1
    zahl = {d: len(client.get("/battery/geraet/meldungen", params={"device": d}).json()["reports"]) for d in (ALT, NEU)}
    assert zahl == {ALT: 8, NEU: 3}
    assert battery_probe.accuracy(NEU)["mean_error"] is None and battery_probe.factor(NEU) == 1.0
    # fremde Meldungen, unbekanntes Ziel, dasselbe Gerät: nichts passiert
    fremd = client.get("/battery/geraet/meldungen", params={"device": ALT}).json()["reports"][-1]["id"]
    for falsch in ({"ids": [fremd]}, {"ids": ids[3:4], "target": "nix"}, {"ids": ids[3:4], "target": NEU}, {"ids": []}):
        assert client.post("/battery/geraet/meldungen", json={"device": NEU, **falsch}).status_code == 422
    assert len(client.get("/battery/geraet/meldungen", params={"device": ALT}).json()["reports"]) == 8


def test_fenster_auch_englisch(client):
    from services import i18n
    _zwei(client)
    try:
        i18n.set_lang("en")
        seite = client.get("/").text
        assert "Name in the Bunker" in seite and "Sort out battery reports" in seite and "Akkumeldungen aussortieren" not in seite
        assert "Another device is already called" in _name(client, NEU, ALT).json()["detail"]
    finally:
        i18n.set_lang("de")
