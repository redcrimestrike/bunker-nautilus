"""V1.5.3: kein vorgegebener Wetterort, Leitsprüche selbst wählbar (keine fest eingebauten Sprüche)."""
import importlib

H = {"X-MyWeb": "1"}


def test_no_default_weather_place(monkeypatch):
    import config
    monkeypatch.delenv("MYWEB_WEATHER_PLACES", raising=False)
    assert config._places("") == []
    from services import weather
    monkeypatch.setattr(weather, "LOCATIONS", [])
    monkeypatch.setattr(weather, "open_meteo", lambda *a, **k: (_ for _ in ()).throw(AssertionError("kein Abruf ohne Ort")))
    assert weather._fetch() == [] and weather._fetch_week() == []


def test_no_builtin_mottos_and_own_mottos(client, tmp_path, monkeypatch):
    import config
    from services import envfile
    from routers import setup as setup_router
    env = tmp_path / ".env"; env.write_text("MYWEB_USERNAME=x\n")
    monkeypatch.setattr(envfile, "ENV_PATH", env)
    monkeypatch.setattr(config, "MOTTOS", [])
    page = client.get("/?skip=1").text
    assert "Curiosi" not in page and 'class="mottos"' not in page
    monkeypatch.setattr(setup_router.threading, "Timer", lambda *a, **k: type("T", (), {"start": lambda s: None})())
    r = client.post("/setup/basics", json={"name": "Alex", "timezone": "Europe/Vienna", "mottos": ["Mobilis in mobili", "A | B"]}, headers=H)
    assert r.status_code == 200
    assert 'MYWEB_MOTTOS="Mobilis in mobili | A B"' in env.read_text()
    monkeypatch.setattr(config, "MOTTOS", ["Mobilis in mobili"])
    assert "Mobilis in mobili" in client.get("/?skip=1").text


def test_weather_can_be_cleared(client, tmp_path, monkeypatch):
    from services import envfile
    env = tmp_path / ".env"; env.write_text("MYWEB_WEATHER_PLACES=Berlin:52.5200:13.4050\n")
    monkeypatch.setattr(envfile, "ENV_PATH", env)
    assert client.post("/setup/weather", json={"places": []}, headers=H).status_code == 200
    assert "Berlin" not in env.read_text()
