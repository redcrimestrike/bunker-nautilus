"""Wächter: In der öffentlichen Fassung dürfen keine persönlichen Daten stehen.

Geprüft werden alle Textdateien des Repositorys. Gesucht wird nach
- Tailscale-Adressen (100.64.0.0/10) und Tailnet-Namen (tailXXXX.ts.net),
- echten Mailadressen (Platzhalter wie deine.adresse@… sind erlaubt),
- Home-Ordnern mit Benutzernamen (/home/<name>; nur /home/pi ist erlaubt),
- einer Liste gesperrter Wörter. Die Wörter selbst stehen hier NICHT im Klartext,
  sondern nur als Fingerabdruck (SHA-256, die ersten 16 Zeichen) – sonst stünden sie ja im Repo.
"""
import hashlib
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".git", "venv", "__pycache__", "vendor", "xterm", "globe", "node_modules", ".pytest_cache"}
TEXT_SUFFIXES = {".py", ".html", ".js", ".css", ".md", ".txt", ".json", ".sh", ".service", ".example", ".svg", ".toml", ".yml", ".yaml", ""}

BLOCKED = {
    "74258916fd9a2b67", "76aa6f135f780c6c", "6b369dbad7f2b3a7", "58dac88de1ffcb9c", "d5baf3f8d45a813c",
    "d8dbf399e413f733", "6b315fd6971da1d1", "2af4e3b431496f7e", "930d8f1185a617e9", "65abec7cd01909ff",
}

TAILSCALE_IP = re.compile(r"\b100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b")
TAILNET = re.compile(r"\btail[0-9a-f]{4,}\.ts\.net\b", re.I)
MAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
MAIL_OK = re.compile(r"^(deine\.adresse|name|du|dein\.name|beispiel|test|noreply)@|@(example\.(com|org|net)|beispiel\.de|[a-z0-9-]+\.local)$", re.I)
HOME = re.compile(r"/home/([a-z_][a-z0-9_-]*)")
WORD = re.compile(r"[a-zäöüß0-9]+(?:-[a-zäöüß0-9]+)*", re.I)


def _files():
    for path in REPO.rglob("*"):
        if path.is_dir() or any(part in SKIP_DIRS for part in path.parts) or path.resolve() == Path(__file__).resolve():
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in ("LICENSE", "myweb-power"):
            try:
                yield path, path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue


def _fingerprint(word: str) -> str:
    return hashlib.sha256(word.lower().encode()).hexdigest()[:16]


def test_no_personal_data_in_public_repo():
    problems = []
    for path, text in _files():
        rel = path.relative_to(REPO)
        for m in TAILSCALE_IP.finditer(text):
            problems.append(f"{rel}: Tailscale-Adresse {m.group(0)}")
        for m in TAILNET.finditer(text):
            problems.append(f"{rel}: Tailnet-Name {m.group(0)}")
        for m in MAIL.finditer(text):
            if not MAIL_OK.search(m.group(0)):
                problems.append(f"{rel}: Mailadresse {m.group(0)}")
        for m in HOME.finditer(text):
            if m.group(1) not in ("pi", "user"):
                problems.append(f"{rel}: Home-Ordner /home/{m.group(1)}")
        seen = set()
        for m in WORD.finditer(text):
            for word in {m.group(0), *m.group(0).split("-")}:
                fp = _fingerprint(word)
                if fp in BLOCKED and (word.lower(), fp) not in seen:
                    seen.add((word.lower(), fp))
                    problems.append(f"{rel}: gesperrtes Wort (Fingerabdruck {fp})")
    assert not problems, "Persönliche Daten gefunden:\n" + "\n".join(problems[:50])


def test_guard_finds_something():
    """Gegenprobe: Der Wächter schlägt wirklich an (sonst wäre ein grüner Test wertlos)."""
    assert TAILSCALE_IP.search("http://100.101.102.103:8000")
    assert MAIL.search("jemand@firma.de") and not MAIL_OK.search("jemand@firma.de")
    assert MAIL_OK.search("deine.adresse@icloud.com")
    assert HOME.search("/home/maxi/myweb").group(1) == "maxi"
