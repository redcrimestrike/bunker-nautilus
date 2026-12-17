"""Tests für Adventkalender, Geburtstag und Tauchgang (Tagesaufgaben, Ausrüstung, Logbuch)."""
from datetime import date

import pytest


class _Day(date):
    """date mit festem „heute“ – für Tests an bestimmten Kalendertagen."""
    fixed = date(2026, 12, 5)

    @classmethod
    def today(cls):
        return cls.fixed


@pytest.fixture()
def on_day(monkeypatch):
    from services import advent, birthday

    def set_day(d: date):
        _Day.fixed = d
        monkeypatch.setattr(advent, "date", _Day)
        monkeypatch.setattr(birthday, "date", _Day)
    return set_day


def _chests():
    from database import get_db
    with get_db() as conn:
        return [r["key"] for r in conn.execute("SELECT key FROM habit_chests")]


def _events(kind):
    from database import get_db
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM habit_events WHERE kind = ?", (kind,))]


# ---------- Adventkalender ----------

def test_advent_doors(client, on_day):
    from services import advent, habits
    on_day(date(2026, 12, 6))
    assert len(advent.DOORS) == 24
    st = advent.state()
    assert st["active"] and st["day"] == 6 and st["opened"] == 0
    assert [d["day"] for d in st["doors"] if d["can"]] == [1, 2, 3, 4, 5, 6]
    r = client.post("/advent/6/open")
    assert r.status_code == 200 and r.json()["day"] == 6 and not r.json()["already"]
    assert any("Schatzkiste" in g for g in r.json()["gifts"])          # Nikolaus bringt eine Kiste
    again = client.post("/advent/6/open").json()
    assert again["already"] and again["gifts"] == []                  # zweimal öffnen bringt nichts doppelt
    assert len(_events("advent")) == 1 and _chests() == ["advent:2026:6"]
    assert client.post("/advent/7/open").status_code == 422          # Zukunft bleibt zu
    assert client.post("/advent/25/open").status_code == 422
    assert client.post("/advent/2/open").status_code == 200          # verpasste nachholen
    assert habits.state(award=False)["depth"] >= advent.DOORS[5][2] + advent.DOORS[1][2]


def test_advent_outside_december(client, on_day):
    from services import advent
    on_day(date(2026, 11, 30))
    assert not advent.state()["active"]
    assert client.post("/advent/1/open").status_code == 422
    assert "1. Dezember" in advent.today_text()
    assert advent.teaser() is None


def test_advent_christmas_and_big_text(client, on_day):
    from services import advent
    on_day(date(2026, 12, 24))
    text = advent.today_text()
    assert "Türchen 24" in text and "Freezer" in text and "1/24" in text
    on_day(date(2026, 12, 27))
    assert "noch nicht geöffnet" in advent.today_text()


# ---------- Geburtstag ----------

def test_birthday_parse():
    from services import birthday, habits
    assert birthday.parse("14.03.") == "03-14"
    assert birthday.parse("4.3.1995") == "1995-03-04"
    assert birthday.parse("1995-03-14") == "1995-03-14"
    assert birthday.parse("14,3") == "03-14"                          # iPhone-Zahlenfeld hat nur ein Komma
    assert birthday.parse("14/03/1995") == birthday.parse("14 3 1995") == "1995-03-14"
    assert birthday.parse("  ") is None
    for bad in ("31.02.", "abc", "14", "14.03.1800"):
        with pytest.raises(habits.HabitError):
            birthday.parse(bad)


def test_birthday_gifts(client, on_day):
    from services import birthday
    on_day(date(2026, 12, 5))
    assert client.post("/birthday", json={"date": "05.12.1995"}).json()["birthday"]["label"] == "05.12.1995"
    st = client.get("/birthday").json()
    assert st["today"] and not st["opened"] and st["age"] == 31
    assert birthday.greeting() == "🎂 Alles Gute zum 31. Geburtstag"
    r = client.post("/birthday/open").json()
    assert not r["already"] and "31. Geburtstag" in r["message"] and len(r["gifts"]) == 4
    assert client.post("/birthday/open").json()["already"]
    ev = _events("birthday")
    assert len(ev) == 1 and ev[0]["amount"] == birthday.GIFT_METERS
    assert "geburtstag:2026" in _chests()
    from services import habits
    assert any(b["key"] == "birthday" and b["have"] for b in habits.state(award=False)["badges"])


def test_birthday_not_today_and_leap_day(client, on_day):
    from services import birthday
    on_day(date(2026, 12, 5))
    client.post("/birthday", json={"date": "06.12."})
    assert client.post("/birthday/open").status_code == 422
    birthday.set_birthday("29.02.")
    on_day(date(2027, 2, 28))
    assert birthday.is_today()                                       # kein Schaltjahr → am 28. feiern
    on_day(date(2028, 2, 28))
    assert not birthday.is_today()
    assert client.post("/birthday", json={"date": ""}).json()["birthday"] is None


# ---------- Tauchgang ----------

def test_dive_state_and_texts(client):
    from services import dive
    r = client.get("/dive").json()
    assert {"quests", "complete", "streak", "equipment", "bonus"} <= set(r)
    assert len(r["equipment"]) == len(dive.EQUIPMENT)
    assert all(0 <= e["progress"] <= 100 for e in r["equipment"])
    assert "Ausrüstung" in client.get("/dive/text").text
    page = client.get("/logbuch")
    assert page.status_code == 200 and "Tauch-Logbuch" in page.text


def test_dive_quests_award_once(client):
    from services import dive
    client.post("/habits", json={"text": "Lesen"})
    hid = client.get("/habits").json()[0]["id"]
    client.post("/habits/check", json={"text": "Lesen"})
    st = dive.state(award=True)
    q = next((x for x in st["quests"] if x["key"] in ("habits_all", "habit_one")), None)
    assert q and q["done"]
    n = len(_events("quest"))
    assert n >= 1
    dive.state(award=True)
    assert len(_events("quest")) == n                                # Bonus nur einmal je Tag
    assert hid


def test_big_get_items(client, monkeypatch):
    from routers import shortcuts
    labels = [label for label, _ in shortcuts.get_items()]
    assert "⚓ An Bord" in labels and "🤿 Taucher-Status" not in labels


def test_dive_quests_stay_fixed_for_the_day(client):
    """Die drei Tagesaufgaben dürfen sich nicht ändern, wenn später am Tag z. B. eine Kiste auftaucht."""
    from datetime import date as d
    from database import get_db
    from services import dive
    first = [q["key"] for q in dive.state(award=False)["quests"]]
    with get_db() as conn:
        conn.execute("INSERT INTO habit_chests (key, ts, day, source, tier_start) VALUES ('t', '2026-01-01T00:00:00', ?, 'zufall', 0)",
                     (d.today().isoformat(),))
    client.post("/habits", json={"text": "Neue Gewohnheit"})
    assert [q["key"] for q in dive.state(award=False)["quests"]] == first


def test_back_links_land_on_card(client):
    assert 'href="/#gewohnheiten"' in client.get("/logbuch").text
