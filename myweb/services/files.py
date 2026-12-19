"""Datei-Ablage: Fotos, PDFs & Co. vom iPhone auf den Pi legen und überall wieder abholen.

Die Dateien liegen im Ordner "ablage" (wird bei Updates nie angetastet), die Liste in der Datenbank.
"""
import mimetypes
import re
import shutil
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from database import get_db
from services.i18n import lang
from services.i18n import t as _tr

KEEP_FREE_BYTES = 1_000_000_000   # SD-Karte nie ganz vollmachen

# Typen, die der Browser direkt anzeigen darf – alles andere wird nur heruntergeladen
INLINE = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/heic", "image/heif",
          "application/pdf", "video/mp4", "video/quicktime", "audio/mpeg", "audio/mp4", "audio/x-m4a", "text/plain"}
MAGIC = [(b"\xff\xd8\xff", "image/jpeg", ".jpg"), (b"\x89PNG", "image/png", ".png"), (b"%PDF", "application/pdf", ".pdf"),
         (b"GIF8", "image/gif", ".gif"), (b"PK\x03\x04", "application/zip", ".zip")]
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/heic": ".heic", "image/heif": ".heif", "image/gif": ".gif",
       "image/webp": ".webp", "application/pdf": ".pdf", "video/mp4": ".mp4", "video/quicktime": ".mov",
       "audio/mpeg": ".mp3", "audio/x-m4a": ".m4a", "audio/mp4": ".m4a", "text/plain": ".txt", "application/zip": ".zip"}


class FileError(ValueError):
    pass


def folder() -> Path:
    path = Path(config.FILES_DIR)
    (path / ".tmp").mkdir(parents=True, exist_ok=True)
    return path


def clean_name(name: str) -> str:
    """Nur der Dateiname, ohne Pfad und Steuerzeichen; höchstens 120 Zeichen."""
    name = unicodedata.normalize("NFC", name or "").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f\"<>|:*?]", "", name).strip(" .")
    if len(name) > 120:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:110] + dot + ext[:9]) if dot else name[:120]
    return name


def sniff(head: bytes, mime: str) -> str:
    for magic, kind, _ in MAGIC:
        if head.startswith(magic):
            return kind
    if head[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftyphevc"):
        return "image/heic"
    if head[4:8] == b"ftyp":
        return "video/quicktime" if head[8:10] == b"qt" else (mime if mime.startswith(("video/", "audio/")) else "video/mp4")
    return mime or "application/octet-stream"


def free_bytes() -> int:
    return shutil.disk_usage(folder()).free


def max_bytes() -> int:
    return config.FILES_MAX_MB * 1_000_000


def new_temp() -> Path:
    return folder() / ".tmp" / uuid.uuid4().hex


def store(temp: Path, name: str, mime: str, device: str = "") -> Dict[str, Any]:
    """Fertig hochgeladene Datei übernehmen und eintragen."""
    size = temp.stat().st_size
    if size == 0:
        temp.unlink(missing_ok=True)
        raise FileError(_tr("Die Datei ist leer."))
    with open(temp, "rb") as f:
        head = f.read(16)
    mime = sniff(head, (mime or "").split(";")[0].strip().lower())
    name = clean_name(name)
    if not name:
        kind = "Foto" if mime.startswith("image/") else "Video" if mime.startswith("video/") else \
            "Dokument" if mime == "application/pdf" else "Datei"
        name = f"{kind} {datetime.now():%Y-%m-%d %H-%M-%S}{EXT.get(mime, '')}"
    elif "." not in name and mime in EXT:
        name += EXT[mime]
    stored = f"{uuid.uuid4().hex}{Path(name).suffix.lower()[:10]}"
    temp.replace(folder() / stored)
    with get_db() as conn:
        cur = conn.execute("INSERT INTO files (name, stored, size, mime, device, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                           (name, stored, size, mime, device[:60],
                            datetime.now().astimezone().isoformat(timespec="seconds")))
    return {"status": "ok", "id": cur.lastrowid, "name": name, "size": size, "mime": mime,
            "message": _tr("„{name}“ ({v1}) liegt jetzt in der Ablage.", name=name, v1=human_size(size))}


def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            text = f"{size:.0f} {unit}" if unit in ("B", "KB") or size >= 100 else f"{size:.1f} {unit}"
            return text if lang() == "en" else text.replace(".", ",")
        size /= 1000
    return ""


def _row(r) -> Dict[str, Any]:
    d = dict(r)
    d["human"] = human_size(d["size"])
    d["image"] = d["mime"].startswith("image/") and d["mime"] not in ("image/heic", "image/heif")
    d["icon"] = "🖼️" if d["mime"].startswith("image/") else "🎬" if d["mime"].startswith("video/") else \
        "🎵" if d["mime"].startswith("audio/") else "📄" if d["mime"] == "application/pdf" else \
        "🗜️" if d["mime"] == "application/zip" else "📝" if d["mime"].startswith("text/") else "📦"
    return d


def list_files(limit: int = 500) -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute("SELECT id, name, stored, size, mime, device, created_at FROM files "
                            "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_row(r) for r in rows]


def get(file_id: int) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute("SELECT id, name, stored, size, mime, device, created_at FROM files WHERE id = ?",
                           (file_id,)).fetchone()
    return _row(row) if row else None


def latest() -> Optional[Dict[str, Any]]:
    rows = list_files(1)
    return rows[0] if rows else None


def path_of(entry: Dict[str, Any]) -> Path:
    return folder() / entry["stored"]


def delete(file_id: int) -> bool:
    entry = get(file_id)
    if not entry:
        return False
    path_of(entry).unlink(missing_ok=True)
    with get_db() as conn:
        conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
    return True


def usage() -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS s FROM files").fetchone()
    return {"count": row["n"], "bytes": row["s"], "human": human_size(row["s"]),
            "free_human": human_size(free_bytes()), "max_mb": config.FILES_MAX_MB}


def files_text() -> str:
    rows = list_files(10)
    if not rows:
        return _tr("Die Ablage ist leer.")
    u = usage()
    lines = [_tr("{v0} Dateien ({v1}). Die neuesten:", v0=u['count'], v1=u['human'])]
    lines += [f"{r['icon']} {r['name']} ({r['human']})" for r in rows]
    return "\n".join(lines)


def guess_mime(name: str) -> str:
    return mimetypes.guess_type(name)[0] or ""
