"""Tests: Update nur bei Änderungen in myweb/, Offline-Knopf."""
import io
import json


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_update_check_counts_only_myweb(client, monkeypatch):
    import config
    from services import updater
    monkeypatch.setattr(config, "UPDATE_CHANNEL", "branch")          # Entwickler-Kanal: jede Änderung in myweb/
    seen = []

    def fake(req, timeout=0):
        url = req.full_url if hasattr(req, "full_url") else req
        seen.append(url)
        if "/commits?" in url:
            return _Resp(json.dumps([{"sha": "abc123", "commit": {"message": "Programm geändert", "committer": {"date": "2026-12-06T10:00:00Z"}}}]).encode())
        raise OSError("nicht nötig")
    monkeypatch.setattr(updater.urllib.request, "urlopen", fake)
    info = updater.check(force=True)
    assert any("path=myweb" in u for u in seen)
    assert info["latest"]["sha"] == "abc123"


def test_offline_page_offers_old_address(client, monkeypatch):
    import config
    monkeypatch.setattr(config, "OLD_ADDRESS", "http://100.1.2.3:8000/")
    html = client.get("/offline").text
    assert "http://100.1.2.3:8000/" in html and "Über die alte Adresse öffnen" in html


def test_remember_device_sets_cookie_and_hides_banner():
    """Mit Passwort angemeldet → „angemeldet bleiben“ → danach geht es ohne Passwort, und der Hinweis ist weg."""
    import database
    from fastapi.testclient import TestClient
    import main
    from conftest import AUTH
    from services import login_link
    database.init_db()
    login_link.disable()
    c = TestClient(main.app)
    html = c.get("/?r=1", auth=AUTH).text
    assert 'id="remember-bar"' in html
    assert c.post("/system/remember", auth=AUTH).status_code == 403            # nur aus der App (X-MyWeb)
    r = c.post("/system/remember", auth=AUTH, headers={"X-MyWeb": "1"})
    assert r.status_code == 200 and login_link.COOKIE in r.cookies
    key = login_link.get_key()
    assert key
    c.post("/system/remember", auth=AUTH, headers={"X-MyWeb": "1"})
    assert login_link.get_key() == key                                       # vorhandener Schlüssel bleibt
    plain = TestClient(main.app)
    plain.cookies.set(login_link.COOKIE, r.cookies[login_link.COOKIE])
    page = plain.get("/?r=1")
    assert page.status_code == 200 and 'id="remember-bar"' not in page.text
