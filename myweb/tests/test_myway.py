"""„My Own Way“: eigene Einstellungen gelten nur, solange das Modul an ist – Logo/Startanimation bleiben, wie sie sind."""
import config
from services import modules, myway, notify

H = {"X-MyWeb": "1"}


def test_standard_aus_und_werte_wie_vorgesehen(client):
    assert modules.is_on("myway") is False
    assert client.get("/myway").status_code == 404           # Seite nur, wenn das Modul an ist
    assert myway.get("REPORT_TIME") == config.REPORT_TIME
    assert myway.get("WEEKLY_DAY") == 6
    assert myway.level("akku", 4) == 4


def test_einstellungen_speichern_und_anwenden(client):
    modules.set_on("myway", True)
    assert client.get("/myway").status_code == 200
    r = client.put("/myway", headers=H, json={
        "values": {"REPORT_TIME": "06:45", "EVENING_TIME": "aus", "WEEKLY_DAY": "4", "QUIET_HOURS": "23-6",
                   "BATTERY_ALERT_THRESHOLD": "15", "BATTERY_FULL_PUSH": "aus", "CHARGE_REMINDER": "auto"},
        "levels": {"akku": "leiser", "mail": "aus", "wetter": "lauter"}, "intro_off": True})
    assert r.status_code == 200, r.text
    assert myway.get("REPORT_TIME") == "06:45"
    assert myway.get("EVENING_TIME") == "aus"
    assert myway.get("WEEKLY_DAY") == 4
    assert myway.get("QUIET_HOURS") == "23-6"
    assert myway.get("BATTERY_ALERT_THRESHOLD") == 15
    assert myway.get("BATTERY_FULL_PUSH") is False
    assert myway.level("akku", 4) == 3 and myway.level("wetter", 4) == 5 and myway.level("mail", 3) is None
    assert myway.level("", 3) == 3                              # Mitteilungen ohne Art bleiben unverändert
    assert myway.intro_off() is True
    assert 'data-intro", "off"' in client.get("/").text         # Startanimation für alle Geräte aus
    # „Gar nicht“ verschickt wirklich nichts
    assert notify.notify("Test", "x", kind="mail") == []
    # Ausschalten: wieder alles wie vorgesehen, gespeichert bleibt es trotzdem
    modules.set_on("myway", False)
    assert myway.get("REPORT_TIME") == config.REPORT_TIME and myway.intro_off() is False
    modules.set_on("myway", True)
    assert myway.get("REPORT_TIME") == "06:45"


def test_unsinnige_eingaben(client):
    modules.set_on("myway", True)
    for values in ({"REPORT_TIME": "25:00"}, {"QUIET_HOURS": "abends"}, {"BATTERY_ALERT_THRESHOLD": "99"},
                   {"LOGO": "x"}, {"WEEKLY_DAY": "9"}):
        assert client.put("/myway", headers=H, json={"values": values}).status_code == 422, values
    assert client.put("/myway", headers=H, json={"levels": {"akku": "super"}}).status_code == 422
    assert client.put("/myway", json={"values": {}}).status_code == 403            # nur aus Nautilus heraus


def test_big_get_nur_ansehen(client):
    from routers import shortcuts
    labels = [label for label, _ in shortcuts.get_items()]
    assert "⚙️ My Own Way" not in labels                       # Modul aus → nicht im Menü
    modules.set_on("myway", True)
    labels = [label for label, _ in shortcuts.get_items()]
    assert "⚙️ My Own Way" in labels
    text = client.post("/shortcuts/get", json={"text": "⚙️ My Own Way"}).text
    assert "MY OWN WAY" in text and "Startanimation" in text


def test_zuruecksetzen(client):
    modules.set_on("myway", True)
    client.put("/myway", headers=H, json={"values": {"REPORT_TIME": "05:00"}, "levels": {}, "intro_off": False})
    assert client.post("/myway/reset", headers=H).status_code == 200
    assert myway.get("REPORT_TIME") == config.REPORT_TIME
