"""Module ein- und ausschalten, entfernen – und dass ein ausgeschaltetes Modul wirklich überall verschwindet."""
H = {"X-MyWeb": "1"}


def test_defaults_and_page(client):
    from services import modules
    st = {m["key"]: m for m in modules.state()}
    assert st["akku"]["on"] and st["wetter"]["on"] and not st["terminal"]["on"]     # Terminal ist anfangs aus
    assert client.get("/module").status_code == 200
    assert len(client.get("/modules").json()["modules"]) == len(modules.MODULES)


def test_switch_off_hides_everywhere(client):
    from routers import shortcuts
    from services import modules, report
    client.post("/battery", json={"device": "Test-iPhone", "battery": 50})
    assert client.put("/modules/akku", json={"on": False}).status_code == 403          # nur aus der App heraus
    assert client.put("/modules/akku", json={"on": False}, headers=H).json()["on"] is False
    assert client.get("/battery").status_code == 404                                   # Schnittstelle aus
    html = client.get("/?r=1").text
    assert 'id="geraete"' not in html and 'href="#geraete"' not in html and 'id="notizen"' in html
    assert not modules.job_on("Schätzproben") and modules.job_on("Erinnerungen")
    assert not any(label.startswith("🔋") for label, _ in shortcuts.get_items())
    assert "🔋 GERÄTE" not in report.morning_report()
    # wieder an: alles ist zurück, die Daten sind noch da
    client.put("/modules/akku", json={"on": True}, headers=H)
    assert any(d["device"] == "Test-iPhone" for d in client.get("/battery").json())
    assert 'id="geraete"' in client.get("/?r=1").text


def test_remove_deletes_data(client):
    client.post("/notes", json={"text": "Geheimer Plan"})
    assert client.get("/notes").json()
    r = client.post("/modules/notizen/remove", json={"confirm": "nein"}, headers=H)
    assert r.status_code == 422                                                        # Sicherheitswort fehlt
    r = client.post("/modules/notizen/remove", json={"confirm": "entfernen"}, headers=H)
    assert r.status_code == 200 and r.json()["deleted"] >= 1
    assert client.get("/notes").status_code == 404
    client.put("/modules/notizen", json={"on": True}, headers=H)
    assert client.get("/notes").json() == []                                           # startet leer
    assert client.put("/modules/gibtsnicht", json={"on": True}, headers=H).status_code == 404


def test_terminal_needs_module(client):
    from services import modules
    assert not modules.terminal_on()
    assert client.get("/terminal").status_code in (403, 404)
