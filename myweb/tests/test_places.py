"""Tests für Fußstapfen (Standorte, Orte, Löschen, Benennen), Kurzbefehle und die Berichte."""
from datetime import datetime, timedelta

HOME, WORK = (48.2082, 16.3738), (48.1951, 16.3485)


def _seed(client, days=6):
    now = datetime.now().astimezone().replace(minute=0, second=0, microsecond=0)
    for d in range(days, 0, -1):
        day = now - timedelta(days=d)
        for h, p, street in ((7, HOME, "Urbangasse 4"), (9, WORK, "Mariahilfer Straße 120"), (12, WORK, "Mariahilfer Straße 120"),
                             (16, WORK, "Mariahilfer Straße 120"), (19, HOME, "Urbangasse 4"), (23, HOME, "Urbangasse 4")):
            r = client.post("/location", json={"lat": p[0], "lon": p[1], "accuracy": 10, "address": street, "city": "Berlin",
                                               "country": "Österreich", "ts": day.replace(hour=h).isoformat()})
            assert r.status_code == 200, r.text


def test_add_validates_and_parses_german_numbers(client):
    r = client.post("/location", json={"lat": "48,2082", "lon": "16,3738", "city": "Berlin"})
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert client.post("/location", json={"lat": 48.2082, "lon": 16.3738}).json().get("skipped")   # doppelt in 45 s
    assert client.post("/location", json={"lat": 123, "lon": 16}).status_code == 422
    assert client.post("/location", json={"lon": 16}).status_code == 422
    assert client.post("/location", json={"location": "48.30, 16.40"}).status_code == 200
    assert client.post("/location", data={"lat": "48.31", "lon": "16.41"}).status_code == 200   # auch als Formular


def test_places_visits_names_and_text(client):
    _seed(client)
    st = client.get("/location/state").json()
    names = [p["name"] for p in st["places"]]
    assert st["place_count"] == 2 and any(n.startswith("Zuhause") for n in names)
    assert any("Mariahilfer" in n for n in names)
    home = next(p for p in st["places"] if p["name"].startswith("Zuhause"))
    assert home["visits"] >= 6
    g = client.get("/location/globe").json()
    assert len(g["places"]) == 2 and g["paths"] and all(0 < p["size"] <= 1 for p in g["places"])
    work = next(p for p in g["places"] if "Mariahilfer" in p["name"])
    assert client.post("/location/name", json={"name": "Arbeit", "place": work["key"]}).status_code == 200
    assert any(p["name"] == "Arbeit" for p in client.get("/location/state").json()["places"])
    txt = client.get("/location/text").text
    assert "Häufigste Orte" in txt and "Arbeit" in txt
    assert client.post("/location/unname", json={"place": work["key"]}).status_code == 200


def test_delete_points_day_place(client):
    _seed(client, days=3)
    days = client.get("/location/days").json()
    assert len(days) == 3
    pts = client.get(f"/location/points?day={days[0]['day']}").json()
    r = client.post("/location/delete", json={"ids": [pts[0]["id"], pts[1]["id"]]}).json()
    assert r["deleted"] == 2
    r = client.post("/location/delete", json={"day": days[1]["day"]}).json()
    assert r["deleted"] == 6
    work = next(p for p in client.get("/location/globe").json()["places"] if "Mariahilfer" in p["name"])
    assert client.post("/location/delete", json={"place": work["key"]}).json()["deleted"] >= 2
    assert not any("Mariahilfer" in p["name"] for p in client.get("/location/state").json()["places"])
    assert client.post("/location/delete", json={}).status_code == 422


def test_name_current_place_via_big_post(client):
    from routers import shortcuts
    client.post("/location", json={"lat": 48.2155, "lon": 16.39})
    item = next(i for i in shortcuts.post_items() if i[0] == "📍 Ort benennen")
    assert "Fitnessstudio" in item[2](["Fitnessstudio"], "")
    labels = [label for label, _ in shortcuts.get_items()]
    assert "📍 Wo war ich?" in labels


def test_page_and_dashboard(client):
    _seed(client, days=2)
    assert "Fußstapfen" in client.get("/fussstapfen").text
    html = client.get("/?r=1").text
    assert "loc-box" in html and "/fussstapfen" in html


def test_reports_up_to_date(client):
    _seed(client, days=2)
    client.post("/habits", json={"text": "📖 Lesen"})
    from services import evening, report, shorttext, weekly
    m = report.morning_report()
    assert "⚓ AN BORD" in m and "🎯 GEWOHNHEITEN" in m and "Freezer" in m and "📍 GESTERN UNTERWEGS" in m
    e = evening.evening_report()
    assert "⚓ AN BORD" in e and "Tauchgang" in e
    # Woche mit dem gestrigen Tag (dort liegen Probedaten) – sonst schlägt der Test an einem Montag fehl
    from datetime import date as _d
    w = weekly.weekly_report(_d.today() - timedelta(days=1))
    assert "⚓ AN BORD" in w and "📍 UNTERWEGS" in w
    o = shorttext.overview()
    assert "⚓" in o and "📍" in o
