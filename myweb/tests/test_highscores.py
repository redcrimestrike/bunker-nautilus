"""Highscore-Checker: Spiele, Untertypen, Rekorde, Tracker, Berichte und BIGs."""
from datetime import date, timedelta

import pytest

HEUTE = date.today()


def _spiel(client, name, **mehr):
    r = client.post("/highscores/board", json={"name": name, **mehr})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _eintrag(client, brett, wert, vor=0, notiz=""):
    r = client.post("/highscores/entry", json={"board": brett, "value": wert, "note": notiz, "day": (HEUTE - timedelta(days=vor)).isoformat()})
    assert r.status_code == 200, r.text
    return r.json()


def _brett(client, brett):
    return next(b for g in client.get("/highscores/state").json()["games"] for b in g["boards"] if b["id"] == brett)


@pytest.mark.parametrize("text,art,wert", [
    ("1250", "zahl", 1250), ("1.250", "zahl", 1250), ("1.250,5", "zahl", 1250.5), ("12,5 Punkte", "zahl", 12.5), ("12.5", "zahl", 12.5),
    ("-3", "zahl", -3), ("−3", "zahl", -3), ("0", "zahl", 0), ("1:23,4", "zeit", 83.4), ("1:02:03", "zeit", 3723), ("45", "zeit", 45), ("45,25 s", "zeit", 45.25),
    ("3 min 20 s", "zeit", 200), ("1 h 5 min", "zeit", 3900), ("90:05", "zeit", 5405)])
def test_ergebnis_lesen(text, art, wert):
    from services import highscores
    assert highscores.parse(text, art) == wert


@pytest.mark.parametrize("text,art", [("", "zahl"), ("viel", "zahl"), ("1:75", "zeit"), ("schnell", "zeit"), ("", "zeit"), ("9" * 30, "zahl"), ("nan", "zahl")])
def test_unsinn_wird_abgelehnt(text, art):
    from services import highscores
    with pytest.raises(highscores.ScoreError):
        highscores.parse(text, art)


def test_anzeige():
    from services import highscores
    zeit, elo = {"kind": "zeit", "unit": ""}, {"kind": "zahl", "unit": "Elo"}
    assert [highscores.show(v, zeit) for v in (45.25, 83.4, 59.999, 3723, 200)] == ["45,25 s", "1:23,4 min", "1:00 min", "1:02:03 h", "3:20 min"]
    assert highscores.show(1250.5, elo) == "1.250,5 Elo" and highscores.show(100, {"kind": "zahl", "unit": ""}) == "100"


def test_spiel_mit_untertyp_und_rekorden(client):
    schach = _spiel(client, "♟️ Schach", unit="Elo")
    blind = _spiel(client, "Ohne Hinsehen", parent=schach)
    assert _brett(client, blind)["title"] == "♟️ Schach › Ohne Hinsehen" and _brett(client, blind)["unit"] == "Elo"    # erbt vom Spiel
    erster = _eintrag(client, schach, "1200", vor=5)
    assert erster["first"] and erster["record"]
    assert "Neuer Rekord" in _eintrag(client, schach, "1250", vor=3)["message"]
    daneben = _eintrag(client, schach, "1210")
    assert not daneben["record"] and "fehlen 40 Elo" in daneben["message"]
    assert "eingestellt" in _eintrag(client, schach, "1.250")["message"]
    assert not _eintrag(client, schach, "1220", vor=4)["record"]              # nachgetragen, inzwischen überboten
    b = _brett(client, schach)
    assert b["best"]["value"] == 1250 and b["best"]["days"] == 3 and b["count"] == 5 and len(b["chart"]) == 5
    assert _brett(client, blind)["count"] == 0                                 # eigener Rekord je Untertyp
    # Rekord löschen: der nächstbeste zählt wieder
    top = next(e for e in b["entries"] if e["top"])
    assert client.delete(f"/highscores/entry/{top['id']}").status_code == 200
    assert _brett(client, schach)["best"]["days"] == 0


def test_zeit_weniger_ist_besser(client):
    lauf = _spiel(client, "🏃 5 km", kind="zeit")
    _eintrag(client, lauf, "28:10", vor=2)
    assert _eintrag(client, lauf, "27:45,5")["record"]
    b = _brett(client, lauf)
    assert b["better"] == "weniger" and b["best"]["text"] == "27:45,5 min"


def test_entwicklung(client):
    brett = _spiel(client, "Tetris")
    for i, wert in enumerate([10] * 5 + [20] * 5):
        _eintrag(client, brett, wert, vor=20 - i)
    assert _brett(client, brett)["trend"] == "besser" and _brett(client, brett)["average"] == "20"


def test_pruefungen_und_loeschen(client):
    a = _spiel(client, "Darts")
    sub = _spiel(client, "Links", parent=a)
    neu = lambda **k: client.post("/highscores/board", json=k).status_code
    assert neu(name="darts") == 422 and neu(name=" ") == 422 and neu(name="x", parent=sub) == 422 and neu(name="x", parent=999) == 422
    assert neu(name="Links") == 200                                            # gleicher Name als eigenes Spiel ist erlaubt
    morgen = (HEUTE + timedelta(days=1)).isoformat()
    ein = lambda **k: client.post("/highscores/entry", json={"board": sub, "value": "5", **k}).status_code
    assert ein(day=morgen) == 422 and ein(day="gestern") == 422 and ein(value="abc") == 422 and ein(board=999) == 422
    assert client.put(f"/highscores/board/{sub}", json={"name": "Linke Hand", "unit": "Punkte", "better": "weniger"}).status_code == 200
    assert _brett(client, sub)["name"] == "Linke Hand" and _brett(client, sub)["better"] == "weniger"
    _eintrag(client, sub, 5)
    assert client.delete(f"/highscores/board/{a}").json()["deleted"] == 1
    assert all(g["name"] != "Darts" for g in client.get("/highscores/state").json()["games"])


def test_seiten(client):
    assert "Noch keine Highscores" in client.get("/highscores").text
    a = _spiel(client, "<b>Fies</b>")
    _eintrag(client, a, 3, notiz="<i>x</i>", vor=1)
    _eintrag(client, a, 4)
    for url in ("/highscores", "/"):
        seite = client.get(url).text
        assert "&lt;b&gt;Fies&lt;/b&gt;" in seite and "<b>Fies</b>" not in seite and "<i>x</i>" not in seite
    assert 'id="highscores"' in client.get("/").text


def test_bigs(client):
    from routers import shortcuts
    post = lambda wahl, *antworten: client.post("/shortcuts/post", json={"text": wahl, "answers": "\n".join(antworten)}).text
    menue = lambda: client.get("/shortcuts/post").text.split("\n")
    assert "🏆 Neues Highscore-Spiel" in menue() and "🏆 Highscore eintragen" not in menue()
    assert "Schach › Blind" in post("🏆 Neues Highscore-Spiel", "Schach", "Blind", "", "")
    assert "Schach › Blitz" in post("🏆 Neues Highscore-Spiel", "schach", "Blitz", "Zeit", "")
    assert "gibt es schon" in post("🏆 Neues Highscore-Spiel", "Schach", "", "", "")
    assert "Schach › Blind" in client.post("/shortcuts/post/questions", json={"text": "🏆 Highscore eintragen"}).text
    assert "7" in post("🏆 Highscore eintragen", "schach blind", "7", "im Zug")
    assert "Schach: 9" in post("🏆 Highscore eintragen", "Schach", "9", "")     # genauer Name geht vor
    assert "passt auf mehrere" in post("🏆 Highscore eintragen", "bli", "3")
    assert "kenne ich nicht" in post("🏆 Highscore eintragen", "Halma", "3") and "⚠️" in post("🏆 Highscore eintragen", "Schach", "viel")
    text = client.post("/shortcuts/get", json={"text": "🏆 Highscores"}).text
    assert "Schach › Blind: 7" in text and "🏆 Highscores" in [n for n, _ in shortcuts.get_items()]


def test_berichte(client):
    from services import evening, highscores, shorttext, weekly
    assert "HIGHSCORES" not in evening.evening_report()
    a = _spiel(client, "Kegeln")
    _eintrag(client, a, 50, vor=60)
    _eintrag(client, a, 40)
    assert "bestes Ergebnis 40" in highscores.report(HEUTE, HEUTE) and highscores.overview_line() == ""
    _eintrag(client, a, 80)
    assert "neuer Rekord (vorher 50)" in evening.evening_report()
    assert "Kegeln 80" in shorttext.overview()
    assert "🏆 HIGHSCORES" in weekly.weekly_report()


def test_modul_und_englisch(client):
    from services import evening, highscores, i18n, modules, shorttext
    a = _spiel(client, "Kegeln")
    _eintrag(client, a, 50, vor=1)
    _eintrag(client, a, 1250.5)
    try:
        i18n.set_lang("en")
        seite = client.get("/highscores").text
        assert "New game" in seite and "Trag Deine Ergebnisse" not in seite and "1,250.5" in seite
        assert "New record today" in shorttext.overview()
        assert highscores.parse("12,000", "zahl") == 12000 and highscores.parse("12,5", "zahl") == 12.5
        assert "🏆 Add high score" in client.get("/shortcuts/post").text
        i18n.set_lang("de")
        modules.set_on("highscores", False)
        assert client.get("/highscores").status_code == 404 and 'id="highscores"' not in client.get("/").text
        assert "🏆" not in client.get("/shortcuts/post").text + client.get("/shortcuts/get").text + shorttext.overview() + evening.evening_report()
        modules.set_on("highscores", True)
        assert modules.remove("highscores")["deleted"] == 3
    finally:
        i18n.set_lang("de")
        modules.set_on("highscores", True)
