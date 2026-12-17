"""Sicherung zum Herunterladen und Deinstallations-Skript."""
import io
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

H = {"X-MyWeb": "1"}
ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "uninstall.sh"


def _basic(client):
    client.headers.pop("Authorization", None)
    from conftest import AUTH
    client.auth = AUTH
    return client


def test_sicherung_zip(client, tmp_path, monkeypatch):
    import config
    ablage = tmp_path / "ablage"
    (ablage / "fotos").mkdir(parents=True)
    (ablage / "fotos" / "bild.txt").write_text("hallo")
    monkeypatch.setattr(config, "FILES_DIR", ablage)
    c = _basic(client)
    r = c.get("/system/sicherung", headers=H)
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert {"LIESMICH.txt", "nautilus.db", "ablage/fotos/bild.txt"} <= names
    assert not any(n.endswith(".env") for n in names)
    assert z.read("nautilus.db")[:15] == b"SQLite format 3"


def test_sicherung_nicht_mit_schluessel(client):
    assert client.get("/system/sicherung", headers=H).status_code == 403      # Kurzbefehl-Schlüssel reicht nicht


def test_sicherung_nur_aus_nautilus(client):
    assert _basic(client).get("/system/sicherung").status_code == 403


def test_dashboard_zeigt_entfernen(client):
    r = _basic(client).get("/")
    assert r.status_code == 200
    assert "tools/uninstall.sh" in r.text and "Nautilus entfernen" in r.text


def test_uninstall_syntax():
    assert subprocess.run(["bash", "-n", str(SCRIPT)]).returncode == 0


def test_uninstall_probelauf_loescht_nichts(tmp_path):
    home = tmp_path / "home"
    app = home / "bunker-nautilus" / "myweb"
    (app / "tools").mkdir(parents=True)
    (home / "bunker-nautilus" / ".git").mkdir()
    (home / "bunker-nautilus" / "install.sh").write_text("")
    for f in ("main.py", "myweb.service"):
        (app / f).write_text("")
    (app / "myweb.db").write_text("x")
    shutil.copy(SCRIPT, app / "tools" / "uninstall.sh")
    env = dict(os.environ, HOME=str(home))
    r = subprocess.run(["bash", str(app / "tools" / "uninstall.sh"), "--probe"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Probelauf beendet" in r.stdout
    assert str(home / "bunker-nautilus") in r.stdout          # der ganze Ordner wäre dran
    assert (app / "myweb.db").exists()                       # … wurde aber nicht angerührt


def test_uninstall_verweigert_fremden_ordner(tmp_path):
    (tmp_path / "tools").mkdir()
    shutil.copy(SCRIPT, tmp_path / "tools" / "uninstall.sh")
    r = subprocess.run(["bash", str(tmp_path / "tools" / "uninstall.sh"), "--probe"],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "kein Bunker: Nautilus" in r.stdout
