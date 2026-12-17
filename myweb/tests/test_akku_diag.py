"""Diagnose-Befehl /akku: Akkumeldungen mit Lücken, Auslösern und Gerätefilter."""
from datetime import datetime, timedelta


def test_akku_report(client):
    from services import diagnose
    now = datetime.now().astimezone()
    for h, pct, tag in ((30, 80, "schwelle"), (29, 78, None), (20, 60, "auf Video"), (2, 41, None)):
        r = client.post("/battery", json={"device": "Test-iPhone", "battery": pct, "trigger": tag,
                                          "timestamp": (now - timedelta(hours=h)).isoformat()})
        assert r.status_code == 200, r.text
    client.post("/battery", json={"device": "Test-PC", "battery": "51 %", "timestamp": (now - timedelta(hours=1)).isoformat()})
    text = diagnose.answer("/akku 48 iphone")
    assert "Test-iPhone" in text and "Test-PC" not in text
    assert "4 Meldungen" in text and "Lücken ab 3 Std" in text and "⚠️" in text and "schwelle" in text
    assert "Test-PC" in diagnose.answer("/akku 24 alle")
    assert "Kein Gerät" in diagnose.answer("/akku gibtsnicht")
    assert "/akku" in diagnose.answer("/hilfe")
