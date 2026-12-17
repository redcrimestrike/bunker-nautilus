"""Testumgebung: eigene, leere Datenbank pro Test, erkennbar unechte Zugangsdaten – nie die echten vom Pi.

Aufruf (im Projektordner):  venv/bin/python -m pytest tests -q   (pytest einmalig: venv/bin/pip install pytest)
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="nautilus-test-"))
# Vor dem ersten Import von config setzen – Werte aus einer vorhandenen .env werden dadurch nicht verwendet
os.environ["MYWEB_USERNAME"] = "testnutzer"
os.environ["MYWEB_PASSWORD"] = "testpasswort-unecht"
os.environ["MYWEB_DB_PATH"] = str(_TMP / "start.db")
os.environ["MYWEB_FILES_DIR"] = str(_TMP / "ablage")          # Test-Uploads nie in die echte Ablage
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

FAKE_TOKEN = "bn_TEST_unecht_nur_fuer_tests_0000"
AUTH = ("testnutzer", "testpasswort-unecht")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import database
    from fastapi.testclient import TestClient
    import main
    from services import api_tokens
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.init_db()
    api_tokens._ensure()
    with database.get_db() as conn:
        conn.execute("INSERT INTO api_tokens (name, hash, created_at) VALUES ('Test', ?, '2026-01-01T00:00:00+00:00')",
                     (api_tokens._hash(FAKE_TOKEN),))
    api_tokens._reset()
    c = TestClient(main.app)      # ohne „with“: kein Zeitplan, keine Netzabfragen
    c.headers.update({"Authorization": f"Bearer {FAKE_TOKEN}"})
    yield c
    api_tokens._reset()
