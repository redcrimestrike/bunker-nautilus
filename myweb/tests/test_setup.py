"""Einrichtungs-Assistent: .env sicher ändern, Weiterleitung bei neuer Installation, Schritte und Abschluss."""
import os
import stat

import pytest

H = {"X-MyWeb": "1"}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from services import envfile
    path = tmp_path / ".env"
    path.write_text("# Kommentar bleibt\nMYWEB_USERNAME=x\nMYWEB_HOST=0.0.0.0\n")
    monkeypatch.setattr(envfile, "ENV_PATH", path)
    return path


def test_envfile_update_keeps_lines_and_rejects_bad_input(env):
    from services import envfile
    envfile.update({"MYWEB_NAME": "Alex Muster", "MYWEB_HOST": "100.1.2.3"})
    text = env.read_text()
    assert "# Kommentar bleibt" in text and "MYWEB_USERNAME=x" in text
    assert 'MYWEB_NAME="Alex Muster"' in text and "MYWEB_HOST=100.1.2.3" in text and text.count("MYWEB_HOST") == 1
    assert stat.S_IMODE(os.stat(env).st_mode) == 0o600
    with pytest.raises(envfile.EnvError):
        envfile.update({"MYWEB_PASSWORD": "geht nicht"})          # Passwort ändert der Assistent nie
    with pytest.raises(envfile.EnvError):
        envfile.update({"MYWEB_NAME": "a\nMYWEB_PASSWORD=b"})     # keine eingeschmuggelten Zeilen


def test_new_install_redirects_to_wizard_until_finished(client, env, monkeypatch):
    import config
    from routers import setup as setup_router
    monkeypatch.setattr(config, "SETUP_PENDING", True)
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/einrichtung"
    assert client.get("/?skip=1&r=1").status_code == 200                    # „Später“ geht immer
    page = client.get("/einrichtung")
    assert page.status_code == 200 and "Willkommen an Bord" in page.text
    timers = []
    monkeypatch.setattr(setup_router.threading, "Timer", lambda *a, **k: timers.append(a) or type("T", (), {"start": lambda s: None})())
    assert client.post("/setup/basics", json={"name": "Alex", "timezone": "Europe/Vienna"}, headers=H).status_code == 200
    assert client.post("/setup/basics", json={"name": "Alex", "timezone": "Mars/Base"}, headers=H).status_code == 422
    assert client.post("/setup/finish", json={}).status_code == 403                # nur aus der App
    d = client.post("/setup/finish", headers=H).json()
    assert d["restart"] is True and timers                                          # Neustart angestoßen, aber nicht ausgeführt
    assert "MYWEB_SETUP=0" in env.read_text() and 'MYWEB_TIMEZONE=Europe/Vienna' in env.read_text()
    assert client.get("/", follow_redirects=False).status_code == 200              # Assistent erledigt


def test_steps_weather_modules_token_tailscale(client, env, monkeypatch):
    from services import modules, setup
    assert client.post("/setup/weather", json={"places": [{"name": "Hamburg", "lat": 53.55, "lon": 9.99}]}, headers=H).status_code == 200
    assert "MYWEB_WEATHER_PLACES=" in env.read_text() and "Hamburg:53.5500:9.9900" in env.read_text()
    assert client.post("/setup/weather", json={"places": [{"name": "X", "lat": 123, "lon": 0}]}, headers=H).status_code == 422
    assert client.post("/setup/modules", json={"values": {"wetter": False}}, headers=H).status_code == 200
    assert not modules.is_on("wetter")
    tok = client.post("/setup/token", headers=H).json()
    assert tok["token"].startswith("bn_")
    monkeypatch.setattr(setup, "tailscale", lambda: {"installed": False, "ip": "", "name": "", "locked": False, "url": ""})
    assert client.post("/setup/tailscale", headers=H).status_code == 422
    monkeypatch.setattr(setup, "tailscale", lambda: {"installed": True, "ip": "100.1.2.3", "name": "", "locked": False, "url": "http://100.1.2.3:8000/"})
    assert client.post("/setup/tailscale", headers=H).json()["url"] == "http://100.1.2.3:8000/"
    assert "MYWEB_HOST=100.1.2.3" in env.read_text()


def test_ntfy_and_place_search_validate(client, env, monkeypatch):
    from services import setup
    assert client.post("/setup/ntfy", json={"topic": "zu kurz"}, headers=H).status_code == 422
    sent = []

    class Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return '{"results": [{"name": "Graz", "admin1": "Steiermark", "country": "Österreich", "latitude": 47.07, "longitude": 15.44}]}'.encode()
    monkeypatch.setattr(setup.urllib.request, "urlopen", lambda req, timeout=0: sent.append(req) or Resp())
    assert client.post("/setup/ntfy", json={"topic": "nautilus-testkanal1"}, headers=H).status_code == 200
    assert "MYWEB_NTFY_TOPIC=nautilus-testkanal1" in env.read_text()
    res = client.get("/setup/places?q=Graz").json()
    assert res[0]["name"] == "Graz" and res[0]["region"] == "Steiermark, Österreich"
