"""SQLite-Zugriff (nur Standardbibliothek, keine ORM-Abhängigkeit)."""
import sqlite3
from contextlib import contextmanager
from typing import Iterator, Optional

from config import DB_PATH

# Neue Tabellen (z. B. für /weather oder /email) einfach hier ergänzen.
SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS device_status (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        device    TEXT NOT NULL,
        battery   TEXT NOT NULL,
        timestamp TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_device_status_device ON device_status (device, id)",
    # Merkt sich pro Gerät, ob schon eine Akku-Warnung verschickt wurde.
    """
    CREATE TABLE IF NOT EXISTS battery_alerts (
        device TEXT PRIMARY KEY,
        low    INTEGER NOT NULL DEFAULT 0
    )
    """,
    # Kleine Schlüssel/Wert-Ablage, z. B. wann der Morgenbericht zuletzt verschickt wurde.
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    # CPU-Temperatur alle 5 Minuten (7 Tage), für "Temperatur & Betrieb"
    "CREATE TABLE IF NOT EXISTS temps (ts INTEGER NOT NULL, temp REAL NOT NULL, governor TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS idx_temps_ts ON temps (ts)",
    """
    CREATE TABLE IF NOT EXISTS notes (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        text       TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tasks (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        text       TEXT NOT NULL,
        done       INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        done_at    TEXT
    )
    """,
    # Haushaltsbuch: Beträge in Cent (Ausgaben positiv, Einnahmen mit kind = 'ein')
    """
    CREATE TABLE IF NOT EXISTS expenses (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        cents      INTEGER NOT NULL,
        kind       TEXT NOT NULL DEFAULT 'aus',
        category   TEXT NOT NULL,
        note       TEXT NOT NULL DEFAULT '',
        day        TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_expenses_day ON expenses (day)",
    # Highscores: Spiele (parent_id = Untertyp von …) und ihre Ergebnisse (Zeiten in Sekunden)
    """
    CREATE TABLE IF NOT EXISTS highscore_boards (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        parent_id  INTEGER,
        name       TEXT NOT NULL,
        unit       TEXT NOT NULL DEFAULT '',
        better     TEXT NOT NULL DEFAULT 'mehr',
        kind       TEXT NOT NULL DEFAULT 'zahl',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS highscore_entries (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        board_id   INTEGER NOT NULL,
        value      REAL NOT NULL,
        note       TEXT NOT NULL DEFAULT '',
        day        TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_highscore_board ON highscore_entries (board_id, day, id)",
    # Gewohnheiten und ein Eintrag pro erledigtem Tag
    """
    CREATE TABLE IF NOT EXISTS habits (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL,
        emoji      TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS habit_log (
        habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
        day      TEXT NOT NULL,
        PRIMARY KEY (habit_id, day)
    )
    """,
    # Gewohnheiten: Ereignisse (Meilensteine, verdiente und eingesetzte Streak-Freezer) – Grundlage für Vorrat und Bonus
    """
    CREATE TABLE IF NOT EXISTS habit_events (
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        ts       TEXT NOT NULL,
        kind     TEXT NOT NULL,
        habit_id INTEGER,
        day      TEXT,
        amount   INTEGER NOT NULL DEFAULT 0,
        detail   TEXT NOT NULL DEFAULT ''
    )
    """,
    # Gewohnheiten: Schatzkisten (gefunden beim Abhaken, an Meilensteinen und für Wochen-Herausforderungen)
    """
    CREATE TABLE IF NOT EXISTS habit_chests (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        key        TEXT NOT NULL UNIQUE,
        ts         TEXT NOT NULL,
        day        TEXT NOT NULL,
        source     TEXT NOT NULL,
        tier_start INTEGER NOT NULL DEFAULT 0,
        opened_at  TEXT,
        tier       INTEGER,
        steps      TEXT NOT NULL DEFAULT '',
        reward_m   INTEGER NOT NULL DEFAULT 0,
        freezer    INTEGER NOT NULL DEFAULT 0,
        item       TEXT NOT NULL DEFAULT ''
    )
    """,
    # Fußstapfen: Standorte vom iPhone (Kurzbefehl-Automation) – bleiben für immer, gezielt löschbar (services/places.py)
    """
    CREATE TABLE IF NOT EXISTS locations (
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        ts       TEXT NOT NULL,
        lat      REAL NOT NULL,
        lon      REAL NOT NULL,
        acc      REAL,
        address  TEXT NOT NULL DEFAULT '',
        city     TEXT NOT NULL DEFAULT '',
        country  TEXT NOT NULL DEFAULT '',
        source   TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_locations_ts ON locations (ts)",
    # Selbst vergebene Ortsnamen („Zuhause“, „Fitnessstudio“) – gelten für alle Punkte im Umkreis
    """
    CREATE TABLE IF NOT EXISTS place_names (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL,
        lat        REAL NOT NULL,
        lon        REAL NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    # Storymode „Nautilus Deeper than ever: A story“ – ein Spielstand (JSON), siehe services/story.py
    """
    CREATE TABLE IF NOT EXISTS story_save (
        id         INTEGER PRIMARY KEY CHECK (id = 1),
        data       TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    # Spielstände der weiteren Teile („A story 2“) – Teil 1 bleibt unverändert in story_save
    "CREATE TABLE IF NOT EXISTS story_saves (teil INTEGER PRIMARY KEY, data TEXT NOT NULL, updated_at TEXT NOT NULL)",
    # Internet-Wächter: eine Prüfung pro Minute (14 Tage)
    "CREATE TABLE IF NOT EXISTS net_checks (ts INTEGER NOT NULL, ok INTEGER NOT NULL, ms REAL)",
    "CREATE INDEX IF NOT EXISTS idx_net_checks_ts ON net_checks (ts)",
    # Sicherheitswächter: Anmeldungen und Fehlversuche (30 Tage)
    """
    CREATE TABLE IF NOT EXISTS security_events (
        ts     INTEGER NOT NULL,
        kind   TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_security_events_ts ON security_events (ts)",
    # Datei-Ablage (die Dateien selbst liegen im Ordner "ablage")
    """
    CREATE TABLE IF NOT EXISTS files (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL,
        stored     TEXT NOT NULL,
        size       INTEGER NOT NULL,
        mime       TEXT NOT NULL,
        device     TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clipboard (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        text       TEXT NOT NULL,
        device     TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
]


# (Tabelle, Spalte, Definition) – werden beim Start ergänzt, falls sie fehlen.
ADDED_COLUMNS = [
    ("tasks", "remind_at", "TEXT"),                          # Erinnerung (lokale Zeit)
    ("tasks", "reminded", "INTEGER NOT NULL DEFAULT 0"),     # Push schon verschickt?
    ("device_status", "ts", "REAL"),                         # Unix-Zeit (schnell sortier- und suchbar)
    ("device_status", "charging", "INTEGER"),                # 1 = lädt, 0 = Akkubetrieb, leer = unbekannt
    ("device_status", "tag", "TEXT"),                        # Auslöser der Meldung: "schwelle", "auf video", "zu video" …
    # Gewohnheiten 2.0
    ("habits", "days", "TEXT NOT NULL DEFAULT '1234567'"),   # geplante Wochentage (1 = Mo … 7 = So)
    ("habits", "reminders", "TEXT NOT NULL DEFAULT ''"),     # Erinnerungszeiten „07:30,20:00“
    ("habits", "why", "TEXT NOT NULL DEFAULT ''"),           # „Mein Warum“ – steht in den Erinnerungen
    ("habit_log", "kind", "TEXT NOT NULL DEFAULT 'done'"),   # 'done' = erledigt, 'freeze' = mit Streak-Freezer überbrückt
    ("habit_log", "at", "TEXT"),                             # Uhrzeit des Abhakens (für Tagesmissionen)
]

# Indizes auf nachgerüstete Spalten – erst nach dem Nachrüsten anlegen
LATE_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_device_status_ts ON device_status (ts)",
    "CREATE INDEX IF NOT EXISTS idx_device_status_device_ts ON device_status (device, ts)",
]


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    # Mit WAL sicher und deutlich schonender für die SD-Karte (weniger Schreib-Synchronisationen)
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Öffnet eine Verbindung, committet bei Erfolg und schließt sie danach."""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        # WAL schont die SD-Karte und erlaubt gleichzeitiges Lesen während Schreibzugriffen.
        conn.execute("PRAGMA journal_mode=WAL")
        for statement in SCHEMA:
            conn.execute(statement)
        # Spalten, die später dazugekommen sind, in bestehenden Datenbanken nachrüsten
        for table, column, definition in ADDED_COLUMNS:
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        # Unix-Zeit für ältere Akku-Meldungen nachtragen (einmalig)
        conn.execute("UPDATE device_status SET ts = (julianday(timestamp) - 2440587.5) * 86400 WHERE ts IS NULL")
        for statement in LATE_INDEXES:
            conn.execute(statement)


def meta_get(key: str) -> Optional[str]:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def meta_set(key: str, value: Optional[str]) -> None:
    with get_db() as conn:
        if value is None:
            conn.execute("DELETE FROM meta WHERE key = ?", (key,))
        else:
            conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
