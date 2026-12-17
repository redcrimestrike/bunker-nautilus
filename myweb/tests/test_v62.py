"""Tests für V6.2: Haushaltsbuch mit Datum, Kisten überall, intelligentes Menü, An Bord, Startmessung."""
from datetime import date, timedelta

import pytest


def test_budget_dates():
    from services import budget
    today = date(2026, 12, 5)                          # Samstag
    p = lambda t: budget.parse_day(t, today)
    assert p("gestern 4 Kaffee")[0] == today - timedelta(days=1)
    assert p("am 3.12. 18 Kino") == (date(2026, 12, 3), "18 Kino")
    assert p("3.12. Billa 40")[0] == date(2026, 12, 3)
    assert p("28.12. Billa 40")[0] == date(2025, 12, 28)            # ohne Jahr in der Zukunft → voriges Jahr
    assert p("01.11.2026 Miete 700")[0] == date(2026, 11, 1)
    assert p("vor 5 Tagen 9 Pizza")[0] == date(2026, 11, 30)
    assert p("Montag 4 Kaffee")[0] == date(2026, 11, 30)
    assert p("Samstag 4 Kaffee")[0] == date(2026, 11, 28)           # gleicher Wochentag → vor einer Woche
    assert p("3.12 Kaffee") == (today, "3.12 Kaffee")               # ohne Schlusspunkt bleibt es ein Betrag
    with pytest.raises(budget.BudgetError):
        p("31.11. Kino 8")
    with pytest.raises(budget.BudgetError):
        p("01.01.2030 Kino 8")


def test_budget_add_past_day(client):
    r = client.post("/budget", json={"text": "gestern 4,20 Kaffee"}).json()
    assert r["day"] == (date.today() - timedelta(days=1)).isoformat() and "für gestern" in r["message"]
    r = client.post("/budget", json={"text": "9 Pizza", "day": (date.today() - timedelta(days=10)).isoformat()}).json()
    assert r["day"] == (date.today() - timedelta(days=10)).isoformat()
    assert client.post("/budget", json={"text": "9 Pizza", "day": (date.today() + timedelta(days=3)).isoformat()}).status_code == 422


def test_chests_everywhere_fixed_and_capped(client, monkeypatch):
    from services import habits
    monkeypatch.setitem(habits.FIND_CHANCE, "aufgabe", 1.0)          # für den Test: immer ein Fund
    assert habits.maybe_chest("aufgabe", "1")
    assert habits.maybe_chest("aufgabe", "1") is None                  # derselbe Eintrag nicht zweimal
    assert habits.maybe_chest("aufgabe", "2")
    assert habits.maybe_chest("aufgabe", "3") is None                  # höchstens 2 am Tag
    monkeypatch.setitem(habits.FIND_CHANCE, "aufgabe", 0.0)
    assert habits.maybe_chest("aufgabe", "99") is None


def test_task_done_can_bring_chest(client, monkeypatch):
    from services import habits
    monkeypatch.setitem(habits.FIND_CHANCE, "aufgabe", 1.0)
    client.post("/tasks", json={"text": "Testaufgabe"})
    tid = client.get("/tasks").json()[0]["id"]
    r = client.post(f"/tasks/{tid}/done", json={"done": True}).json()
    assert r["status"] == "ok" and r.get("chest") is True and "Schatzkiste" in r["message"]


def test_nav_orders_by_use(client):
    from services import layout
    keys = layout.NAV_KEYS
    first = [n["key"] for n in layout.nav(keys)]
    assert first[:3] == ["geraete", "aufgaben", "wetter"]             # ohne Nutzung: gewohnte Reihenfolge
    for _ in range(6):
        layout.visit("notizen")
    order = [n["key"] for n in layout.nav(keys)]
    assert order.index("notizen") < 3                                  # oft geöffnet → unten in der Leiste
    assert "advent" not in [n["key"] for n in layout.nav([k for k in keys if k != "advent"])]


def test_dashboard_has_anbord_and_same_depth(client):
    import re
    html = client.get("/?r=1").text
    assert 'id="anbord"' in html and 'data-nav="anbord"' in html
    depths = set(re.findall(r"🌊 <b>([\d.]+ m)</b>", html))
    assert len(depths) == 1                                            # überall dieselbe Tiefe


def test_startlog_and_diag(client):
    from services import diagnose
    assert "Noch keine Startmessung" in diagnose.answer("/start")
    r = client.post("/system/startlog", json={"sw": True, "marks": [["kopf", 12], ["startbild", 30]], "paint": 41, "fcp": 41,
                                              "css": 20, "css_cached": True, "ua": "17.5", "response": 9},
                    headers={"X-MyWeb": "1"})
    assert r.status_code == 200
    txt = diagnose.answer("/start")
    assert "startbild 30" in txt and "17.5" in txt
