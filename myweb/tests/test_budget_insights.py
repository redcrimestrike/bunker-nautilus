"""Haushaltsbuch-Analyse: Fixkosten erkennen, aus Korrekturen lernen, Hochrechnung, Bearbeiten, Suche, Export."""
from datetime import date, timedelta

from database import get_db
from services import budget, budget_insights as bi

H = {"X-MyWeb": "1"}


def _add(day: date, cents: int, category: str, note: str, kind: str = "aus") -> None:
    with get_db() as conn:
        conn.execute("INSERT INTO expenses (cents, kind, category, note, day, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (cents, kind, category, note, day.isoformat(), "2026-01-01T00:00:00+00:00"))


def _seed(today: date) -> None:
    first = today.replace(day=1)
    for k in range(0, 4):                                   # dieser + 3 Vormonate
        m = bi._months_back(first, k)
        _add(m + timedelta(days=1), 1299, "Freizeit", "Netflix Abo")
        _add(m + timedelta(days=2), 4000 + k * 100, "Lebensmittel", "Billa Einkauf")
        _add(m + timedelta(days=4), 1200, "Essen & Trinken", "Mittagessen")
        _add(m, 200000, "Einnahmen", "Gehalt", "ein")
    _add(first, 25000, "Essen & Trinken", "Restaurant Geburtstag")    # auffällig teuer


def test_analyse_rechnet_und_erkennt_fixkosten(client):
    today = date.today()
    _seed(today)
    a = bi.insights(today=today)
    assert a["current"] and a["spent"] > 0 and a["income"] == 200000
    names = [r["name"] for r in a["recurring"]]
    assert "Netflix Abo" in names                       # gleicher Betrag in 4 Monaten
    assert any(e["note"].startswith("Restaurant") for e in a["unusual"])
    assert a["forecast"] >= a["spent"]
    assert len(a["trend"]) == 12 and a["trend"][-1]["month"] == today.strftime("%Y-%m")
    assert a["tips"] and len(a["tips"]) <= 5
    assert client.get("/budget/analyse").status_code == 200
    prev = bi._months_back(today.replace(day=1), 1).strftime("%Y-%m")
    assert client.get(f"/budget/analyse?month={prev}").status_code == 200
    future = bi._next_month(today.replace(day=1)).strftime("%Y-%m")
    assert client.get(f"/budget/insights?month={future}").status_code == 422


def test_lernt_kategorie_aus_korrektur(client):
    _add(date.today(), 999, "Sonstiges", "Hornbach Schrauben")
    entry = client.get("/budget/search?q=hornbach").json()["entries"][0]
    r = client.put(f"/budget/{entry['id']}", headers=H, json={"category": "Wohnen"})
    assert r.status_code == 200, r.text
    assert budget.guess_category("Hornbach Farbe") == "Wohnen"       # gelernt
    out = client.post("/budget", json={"text": "15 Hornbach Dübel"}).json()
    assert out["category"] == "Wohnen"


def test_bearbeiten_pruefen(client):
    _add(date.today(), 500, "Sonstiges", "Test")
    eid = client.get("/budget/search?q=test").json()["entries"][0]["id"]
    assert client.put(f"/budget/{eid}", json={"amount": "7"}).status_code == 403          # nur aus Nautilus
    assert client.put(f"/budget/{eid}", headers=H, json={"amount": "0"}).status_code == 422
    future = (date.today() + timedelta(days=3)).isoformat()
    assert client.put(f"/budget/{eid}", headers=H, json={"day": future}).status_code == 422
    assert client.put("/budget/999999", headers=H, json={"amount": "1"}).status_code == 404
    assert client.put(f"/budget/{eid}", headers=H, json={"amount": "7,50", "note": "Geändert", "kind": "ein"}).status_code == 200
    e = client.get("/budget/search?q=geändert").json()["entries"][0]
    assert e["cents"] == 750 and e["kind"] == "ein"


def test_export_csv(client):
    _add(date.today(), 1234, "Lebensmittel", "Brot; Milch")
    r = client.get("/budget/export.csv")
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    assert "-12,34" in r.text and '"Brot; Milch"' in r.text
