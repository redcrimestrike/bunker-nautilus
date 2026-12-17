"""Updates über Veröffentlichungen (GitHub-Releases): erkennen, Text, „noch keine da“, Automatik-Standard."""
import io
import json
import urllib.error


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_github(release=None, sha="a" * 40, os_version="V9.9.9"):
    calls = []

    def urlopen(req, timeout=0):
        url = req.full_url
        calls.append(url)
        if url.endswith("/releases/latest"):
            if release is None:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return _Resp(json.dumps(release).encode())
        if "/commits/" in url:
            return _Resp(sha.encode())
        if "bunkeros.json" in url:
            hist = [{"version": os_version, "text": "Neu", "details": ["Punkt"]}, {"version": "V1.1.1", "text": "Alt"}]
            return _Resp(json.dumps({"version": os_version, "history": hist}).encode())
        raise AssertionError("unerwartete Abfrage: " + url)
    return urlopen, calls


def test_release_channel_finds_release(client, monkeypatch):
    import config
    from services import updater
    monkeypatch.setattr(config, "UPDATE_CHANNEL", "release")
    fake, calls = _fake_github({"tag_name": "V9.9.9", "name": "V9.9.9 – Schönere Nautilus", "published_at": "2026-12-09"})
    monkeypatch.setattr(updater.urllib.request, "urlopen", fake)
    monkeypatch.setattr(updater, "current_version", lambda: {"sha": "b" * 40})
    info = updater.check(force=True)
    assert info["channel"] == "release" and info["update_available"]
    assert info["latest"]["tag"] == "V9.9.9" and info["latest"]["sha"] == "a" * 40
    assert info["latest"]["message"] == "Schönere Nautilus"           # Versionsnummer nicht doppelt
    assert info["os_latest"] == "V9.9.9"
    assert any("ref=V9.9.9" in u for u in calls)                       # Versionsverlauf genau dieser Veröffentlichung
    assert not any("/commits?" in u for u in calls)                    # nicht der Entwickler-Branch


def test_no_release_yet_is_not_an_update(client, monkeypatch):
    import config
    from services import updater
    monkeypatch.setattr(config, "UPDATE_CHANNEL", "release")
    fake, _ = _fake_github(None)
    monkeypatch.setattr(updater.urllib.request, "urlopen", fake)
    info = updater.check(force=True)
    assert not info["update_available"] and "noch keine Veröffentlichung" in info["error"]


def test_auto_default_depends_on_channel(client, monkeypatch):
    import config
    from services import updater
    monkeypatch.setattr(config, "UPDATE_CHANNEL", "release")
    assert updater.auto_enabled() is False                             # Standard: Update per Knopf
    updater.set_auto(True)
    assert updater.auto_enabled() is True
    from database import meta_set
    meta_set("auto_update", None)
    monkeypatch.setattr(config, "UPDATE_CHANNEL", "branch")
    assert updater.auto_enabled() is True


def test_dashboard_explains_button(client, monkeypatch):
    import config
    monkeypatch.setattr(config, "UPDATE_CHANNEL", "release")
    assert "Jetzt aktualisieren" in client.get("/?r=1").text
