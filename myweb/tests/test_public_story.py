"""Öffentliche Fassung des Storymodus: versiegelt, ohne God-Mode, ohne Klartext und ohne verräterische Wörter."""
import base64
import gzip
import hashlib
import hmac
import json
import re

import config

BASE = config.BASE_DIR
REPO = BASE.parent
FILES = ["static/story/engine.js", "static/story/ereignisse.js", "static/story/art2.js", "static/story/meer.js", "static/story/teil2.css", "templates/bord.html", "routers/story.py", "services/story.py", "config.py"]
# Fingerabdrücke (SHA-256, gekürzt) von Wörtern, die Geheimnisse verraten würden – die Wörter selbst stehen nirgends
SPOILER = {"287355057b47d093e23c", "dee546399cca9db69254", "1a61aeadab025b257fa2", "dccbc91ab25596d3d650",
           "bf148ad9d6aa08633868", "0fe564c52ec041a382b6", "29d222050474ffec3384",
           # geheime Abzeichen außerhalb der Geschichte (eins ist absichtlich als Spur im Assistenten zu sehen)
           "efd82bdfdd785be7ec61", "2f07c837f6fbfb83a4d8", "3a64f2a023c514375fd9"}


def _bundle():
    return json.loads((BASE / "story" / "nautilus.sealed").read_text(encoding="utf-8"))


def _unseal(key: bytes, box):
    """Gegenstück zu static/story/siegel.js (nur zum Prüfen der Kette)."""
    nonce, ct, tag = (base64.b64decode(box[k]) for k in ("n", "c", "t"))
    hm = lambda k, m: hmac.new(k, m, hashlib.sha256).digest()  # noqa: E731
    if not hmac.compare_digest(hm(hm(key, b"mac"), nonce + ct)[:16], tag):
        return None
    ek, stream, i = hm(key, b"enc"), bytearray(), 0
    while len(stream) < len(ct):
        stream += hashlib.sha256(ek + nonce + i.to_bytes(4, "big")).digest()
        i += 1
    return json.loads(gzip.decompress(bytes(a ^ b for a, b in zip(ct, stream))))


def test_no_godmode_in_public_repo():
    for rel in FILES:
        text = (BASE / rel).read_text(encoding="utf-8")
        assert not re.search(r"god", text, re.I), f"God-Mode-Rest in {rel}"


def test_story_only_sealed():
    assert sorted(p.name for p in (BASE / "story").iterdir() if p.name != "__pycache__") == [
        "nautilus.en.sealed", "nautilus.sealed", "nautilus2.en.sealed", "nautilus2.sealed"]
    assert not (BASE / "tools" / "seal_story.py").exists()
    b = _bundle()
    assert b["format"] == "nautilus-siegel-1" and len(b["kammern"]) >= 8
    for box in b["kammern"].values():
        assert set(box) == {"n", "c", "t"}


def test_second_part_opens_and_has_its_own_save(client):
    b = json.loads((BASE / "story" / "nautilus2.sealed").read_text(encoding="utf-8"))
    basis = b["basis"]
    assert basis["teil"] == 2 and basis["salt"] != _bundle()["basis"]["salt"] and set(b["kammern"]) == set(basis["kette"])
    key, szenen, ereignisse = hashlib.sha256(("Nautilus · Deeper than ever · " + basis["salt"]).encode()).digest(), 0, 0
    for kid in basis["kette"]:
        p = _unseal(key, b["kammern"][kid])
        assert p is not None, f"Kette reißt bei {kid}"
        szenen, ereignisse = szenen + len(p["welt"]["szenen"]), ereignisse + len(p["welt"]["ereignisse"])
        nxt = list(p["schluessel"].values())
        key = base64.b64decode(nxt[0]) if nxt else None
    assert szenen > 300 and ereignisse == 20
    assert client.get("/bord?teil=2", follow_redirects=False).status_code == 303 and client.get("/story/world?teil=2").status_code == 403
    assert "🔒" in client.post("/shortcuts/get", json={"text": "📖 Story-Fortschritt"}).text
    assert client.put("/story/save", json={"v": 1, "szene": "x", "enden": ["neu"]}).json()["teil2"] is True      # erstes Ende öffnet Teil 2
    assert "🔒" not in client.post("/shortcuts/get", json={"text": "📖 Story-Fortschritt"}).text
    assert client.get("/bord?teil=2").status_code == 200 and client.get("/bord?teil=3").status_code == 404
    assert client.put("/story/save", json={"v": 1, "szene": "x", "enden": ["neu"]}).status_code == 200
    assert client.put("/story/save?teil=2", json={"v": 1, "szene": "y"}).status_code == 200
    assert client.get("/story/save").json()["save"]["szene"] == "x" and client.get("/story/save?teil=2").json()["save"]["szene"] == "y"
    assert client.get("/story/world?teil=2").json()["vorher"]["enden"] == ["neu"]
    html = client.get("/").text
    assert "/bord?teil=2" in html and "A story 2" in html


def test_chain_opens_and_uses_captain_placeholder():
    b = _bundle()
    basis = b["basis"]
    key = hashlib.sha256(("Nautilus · Deeper than ever · " + basis["salt"]).encode()).digest()
    texts = []
    for kid in basis["kette"]:
        p = _unseal(key, b["kammern"][kid])
        assert p is not None, f"Kette reißt bei {kid}"
        texts.append(json.dumps(p, ensure_ascii=False))
        nxt = list(p["schluessel"].values())
        key = base64.b64decode(nxt[0]) if nxt else None
    assert any("{name}" in t for t in texts)
    hidden = [k for k in b["kammern"] if k not in basis["kette"]]
    assert len(hidden) >= 2                                   # verborgene Kammern: ohne Wort nicht zu öffnen
    for k in hidden:
        assert _unseal(hashlib.sha256(b"").digest(), b["kammern"][k]) is None


def test_no_spoiler_words_anywhere():
    hits = []
    for p in REPO.rglob("*"):
        if ".git" in p.parts or "__pycache__" in p.parts or not p.is_file() or p.suffix in {".png", ".jpg", ".mp4", ".woff2", ".ico"}:
            continue
        try:
            text = p.read_text(encoding="utf-8").lower()
        except (UnicodeDecodeError, OSError):
            continue
        for w in set(re.findall(r"[a-zäöüß_]{6,}", text)):
            if hashlib.sha256(w.encode()).hexdigest()[:20] in SPOILER:
                hits.append(str(p.relative_to(REPO)))
    assert not hits, f"Verräterische Wörter in: {sorted(set(hits))}"


def test_geheime_abzeichen_versiegelt():
    """Die Fund-Kästchen liegen nur verschlüsselt vor – ohne die richtige Handlung öffnet sich keins."""
    from services import funde
    b = _bundle()
    liste = b["funde"]["liste"]
    assert liste and b["basis"]["funde_gesamt"] == len(liste)
    assert all(re.fullmatch(r"[0-9a-f]{24}", fid) for fid in liste)
    salt = b["basis"]["salt"]
    for cand in ("aufgabe:einkaufen", "aufgabe:einkaufen@12:00", "notiz:hallo", "ausgabe:100", "gewohnheit:sport"):
        key = funde.derive(cand, salt)
        assert funde.fund_id(key) not in liste
    any_box = next(iter(liste.values()))
    assert funde.open_box(funde.derive("notiz:falsch", salt), any_box) is None


def test_fund_normalisierung():
    from services import funde
    assert funde.candidate("aufgabe", "  Hallo,   WELT! ", "08:15") == "aufgabe:hallo welt@08:15"
    assert funde.candidate("aufgabe", "", "08:15") == "aufgabe@08:15"
    assert funde.norm("💧 Wasser trinken") == "wasser trinken"


def test_spiel_bekommt_keine_fundkaestchen(client):
    assert "funde" not in client.get("/story/world").json()


def test_english_edition_has_the_same_chambers_and_opens():
    for name in ("nautilus", "nautilus2"):
        de, en = (json.loads((BASE / "story" / f"{name}{x}.sealed").read_text(encoding="utf-8")) for x in ("", ".en"))
        assert list(de["kammern"]) == list(en["kammern"]) and de["basis"]["enden_alle"] == en["basis"]["enden_alle"]
        key = hashlib.sha256(("Nautilus · Deeper than ever · " + en["basis"]["salt"]).encode()).digest()
        for kid in en["basis"]["kette"]:
            p = _unseal(key, en["kammern"][kid])
            assert p is not None, f"{name}: Kette reißt bei {kid}"
            assert not re.search(r"[äöüßÄÖÜ„]", json.dumps([[s.get("text", ""), [o["text"] for o in s.get("opts", [])]] for z in p["welt"]["szenen"].values()
                                                             for s in z["steps"] if s["t"] in ("say", "choice")], ensure_ascii=False))
            nxt = list(p["schluessel"].values())
            key = base64.b64decode(nxt[0]) if nxt else None


def test_story_follows_the_interface_language(client):
    from services import i18n
    de = client.get("/story/world").json()["basis"]
    try:
        i18n.set_lang("en")
        en = client.get("/story/world").json()["basis"]
    finally:
        i18n.set_lang("de")
    assert en["salt"] == de["salt"] and en["enden"] != de["enden"]
    assert client.get("/story/world").json()["basis"]["enden"] == de["enden"]


def test_every_game_text_has_an_english_version():
    table = json.loads((BASE / "i18n" / "en.json").read_text(encoding="utf-8"))
    for f in ("engine.js", "ereignisse.js"):
        src = (BASE / "static" / "story" / f).read_text(encoding="utf-8")
        keys = {json.loads('"' + k + '"') for k in re.findall(r'\bT\("((?:[^"\\]|\\.)*)"', src)}
        assert keys and not keys - set(table), f"{f}: ohne englische Fassung: {sorted(keys - set(table))[:5]}"
