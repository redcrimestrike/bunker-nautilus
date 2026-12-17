"""BIG POST: Foto/Datei auf den Pi (klare Fehlermeldungen) und Titel für die Eingabe-Fenster."""

PHOTO = "📷 Foto auf den Pi"
H = {"X-MyWeb": "1"}


def test_photo_as_json_explains_form(client):
    r = client.post("/shortcuts/post", json={"text": PHOTO})
    assert r.status_code == 200 and "als JSON gesendet" in r.text and "Formular" in r.text


def test_photo_field_missing_or_text(client):
    r = client.post("/shortcuts/post", data={"text": PHOTO, "answers": ""}, headers=H)
    assert "Feld „datei“" in r.text
    r = client.post("/shortcuts/post", data={"text": PHOTO, "datei": "IMG_0001.HEIC"}, headers=H)
    assert "als Text an" in r.text and "Typ „Datei“" in r.text
    r = client.post("/shortcuts/post", data={"text": PHOTO, "datei": ""}, headers=H)
    assert "leer an" in r.text


def test_photo_as_file_is_stored(client):
    jpg = b"\xff\xd8\xff\xe0" + b"0" * 200
    r = client.post("/shortcuts/post", data={"text": PHOTO}, files={"datei": ("IMG_0001.JPG", jpg, "image/jpeg")}, headers=H)
    assert r.status_code == 200 and "⚠️" not in r.text, r.text


def test_titles_for_input_windows(client):
    assert client.post("/shortcuts/post/title", json={"text": "💶 Ausgabe / Einnahme"}).text == "💶 Ausgabe / Einnahme:\n"
    assert client.post("/shortcuts/post/title", json={"text": "✅ Aufgabe"}).text == "✅ Aufgabe (2 Fragen):\n"
    assert client.post("/shortcuts/get/title", json={"text": "📚 Hab ich …?"}).text.startswith("📚 Hab ich")
    assert client.post("/shortcuts/command/title", json={"text": "🔍 Updates suchen"}).text == "🔍 Updates suchen:\n"
