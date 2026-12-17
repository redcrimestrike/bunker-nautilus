"""Akkumeldungen: Doppelmeldungen zusammenlegen, Ladezustand korrigieren."""
from datetime import datetime, timedelta


def _rows(dev="Merge-iPhone"):
    import database
    with database.get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT battery, charging, tag FROM device_status WHERE device = ? ORDER BY ts, id", (dev,))]


def _send(client, minutes_ago, pct, charging=None, trigger=None, dev="Merge-iPhone"):
    ts = (datetime.now().astimezone() - timedelta(minutes=minutes_ago)).isoformat()
    body = {"device": dev, "battery": pct, "timestamp": ts}
    if charging is not None:
        body["charging"] = charging
    if trigger:
        body["trigger"] = trigger
    r = client.post("/battery", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_duplicates_are_merged_but_important_tags_stay(client):
    _send(client, 60, 83, trigger="auf video")
    assert _send(client, 59.9, 83, trigger="zu video").get("merged")       # App auf/zu im selben Augenblick
    assert _send(client, 59.8, 83).get("merged")                            # ohne Auslöser, gleicher Stand
    assert not _send(client, 59.7, 83, trigger="schwelle").get("merged")    # Schwelle bleibt eigene Meldung
    assert not _send(client, 50, 83).get("merged")                          # 10 Min später: neue Meldung
    rows = _rows()
    assert [r["tag"] for r in rows] == ["zu video", "schwelle", None]


def test_contradicting_charging_latest_wins_and_rise_means_charging(client):
    _send(client, 40, 34, charging=False)
    assert _send(client, 39.9, 34, charging=True).get("merged")
    assert _rows()[-1]["charging"] == 1
    _send(client, 30, 47, charging=False)        # Kabel vermutlich gerade ab – bleibt „lädt nicht“ …
    _send(client, 25, 50, charging=False)        # … aber der Akku stieg weiter: dazwischen wurde geladen
    rows = _rows()
    assert rows[-2]["charging"] == 1 and rows[-1]["charging"] == 0
    _send(client, 20, 52)                        # ohne Angabe und gestiegen → lädt
    assert _rows()[-1]["charging"] == 1
