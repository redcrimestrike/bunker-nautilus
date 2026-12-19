"""Datei-Ablage – hochladen per Dashboard oder Kurzbefehl (Teilen-Menü), abholen überall."""
import urllib.parse
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse

import config
from auth import require_auth
from services import files
from templating import templates
from services.i18n import t as _tr

router = APIRouter(prefix="/files", tags=["files"], dependencies=[Depends(require_auth)])


@router.get("")
def list_all() -> Dict[str, Any]:
    return {"files": files.list_files(), "usage": files.usage()}


@router.get("/text", response_class=PlainTextResponse)
def as_text() -> str:
    return files.files_text()


@router.post("")
async def upload(request: Request, name: str = Query("", max_length=300), device: str = Query("", max_length=60)):
    """Rohe Datei im Anfragetext (Kurzbefehl: Anfragetext „Datei“). Header „X-MyWeb: 1“ ist Pflicht –
    so kann keine fremde Webseite etwas hochladen. Name optional (?name=… oder Header X-Filename)."""
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Header „X-MyWeb: 1“ fehlt."))
    limit = files.max_bytes()
    length = request.headers.get("content-length")
    if length and length.isdigit():
        if int(length) > limit:
            raise HTTPException(status_code=413, detail=_tr("Datei zu groß (höchstens {v0} MB).", v0=config.FILES_MAX_MB))
        if files.free_bytes() - int(length) < files.KEEP_FREE_BYTES:
            raise HTTPException(status_code=507, detail=_tr("Zu wenig Platz auf der SD-Karte."))
    name = name or urllib.parse.unquote(request.headers.get("x-filename", ""))
    temp = files.new_temp()
    written = 0
    try:
        with open(temp, "wb") as out:
            async for chunk in request.stream():
                written += len(chunk)
                if written > limit:
                    raise HTTPException(status_code=413, detail=_tr("Datei zu groß (höchstens {v0} MB).", v0=config.FILES_MAX_MB))
                if written % (32 * 1024 * 1024) < len(chunk) and files.free_bytes() < files.KEEP_FREE_BYTES:
                    raise HTTPException(status_code=507, detail=_tr("Zu wenig Platz auf der SD-Karte."))
                out.write(chunk)
        mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if mime in ("", "application/x-www-form-urlencoded", "multipart/form-data", "application/octet-stream"):
            mime = files.guess_mime(name) or "application/octet-stream"
        return files.store(temp, name, mime, device)
    except files.FileError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    finally:
        temp.unlink(missing_ok=True)


def _send(entry: Dict[str, Any], download: bool = False) -> FileResponse:
    path = files.path_of(entry)
    if not path.exists():
        raise HTTPException(status_code=404, detail=_tr("Datei fehlt im Ordner"))
    inline = entry["mime"] in files.INLINE and not download
    media = entry["mime"] if inline else "application/octet-stream"
    if media == "text/plain":
        media = "text/plain; charset=utf-8"
    response = FileResponse(path, media_type=media, filename=entry["name"],
                            content_disposition_type="inline" if inline else "attachment")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'"
    return response


@router.get("/latest")
def latest(download: bool = False):
    """Neueste Datei – z. B. für den Kurzbefehl „Vom Pi holen“."""
    entry = files.latest()
    if not entry:
        raise HTTPException(status_code=404, detail=_tr("Die Ablage ist leer."))
    return _send(entry, download)


TEXT_EXT = {".txt", ".md", ".csv", ".json", ".log", ".py", ".js", ".html", ".css", ".xml", ".yml", ".yaml", ".ini",
            ".conf", ".sh", ".env", ".toml", ".sql", ".tsv"}
TEXT_MAX = 400_000


def _kind(entry: Dict[str, Any]) -> str:
    mime, name = entry["mime"], entry["name"].lower()
    if mime.startswith("image/") and mime not in ("image/heic", "image/heif"):
        return "image"
    if mime in ("image/heic", "image/heif"):
        return "image"          # Safari zeigt HEIC an, andere Browser ggf. nicht
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    if mime == "application/pdf":
        return "pdf"
    if mime.startswith("text/") or mime in ("application/json", "application/xml") or \
            any(name.endswith(e) for e in TEXT_EXT):
        return "text"
    return "other"


@router.get("/{file_id}/view", response_class=HTMLResponse)
def view_file(request: Request, file_id: int):
    """Ansehen direkt im Browser – Bild, Video, Ton, PDF oder Text, ohne Herunterladen."""
    entry = files.get(file_id)
    if not entry:
        raise HTTPException(status_code=404, detail=_tr("Datei nicht gefunden"))
    kind, text, cut = _kind(entry), "", False
    if kind == "text":
        path = files.path_of(entry)
        try:
            with open(path, "rb") as fh:
                raw = fh.read(TEXT_MAX + 1)
        except OSError:
            raise HTTPException(status_code=404, detail=_tr("Datei fehlt im Ordner"))
        cut = len(raw) > TEXT_MAX
        if b"\x00" in raw[:4096]:
            kind = "other"              # doch keine Textdatei
        else:
            text = raw[:TEXT_MAX].decode("utf-8", errors="replace")
    all_files = files.list_files()
    ids = [x["id"] for x in all_files]
    pos = ids.index(file_id) if file_id in ids else -1
    newer = all_files[pos - 1] if pos > 0 else None
    older = all_files[pos + 1] if 0 <= pos < len(all_files) - 1 else None
    return templates.TemplateResponse(request, "file_view.html", {
        "f": next((x for x in all_files if x["id"] == file_id), entry), "kind": kind, "text": text, "cut": cut,
        "newer": newer, "older": older})


@router.get("/{file_id}")
def get_file(file_id: int, download: bool = False):
    entry = files.get(file_id)
    if not entry:
        raise HTTPException(status_code=404, detail=_tr("Datei nicht gefunden"))
    return _send(entry, download)


@router.delete("/{file_id}")
def delete_file(file_id: int) -> Dict[str, str]:
    if not files.delete(file_id):
        raise HTTPException(status_code=404, detail=_tr("Datei nicht gefunden"))
    return {"status": "ok"}
