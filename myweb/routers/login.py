"""Anmelde-Link für Kurzbefehl und Home-Bildschirm."""
import time
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import api_tokens, login_link, watch
from services.i18n import t as _tr

router = APIRouter(tags=["login"])


@router.get("/open/{key}", include_in_schema=False)
def open_with_link(key: str, request: Request):
    """Kein Passwort nötig – der Link selbst ist der Schlüssel."""
    if not login_link.key_matches(key):
        watch.login_failed(request.client.host if request.client else None, _tr("ungültiger Anmelde-Link"))
        time.sleep(1)   # Raten bremsen
        raise HTTPException(status_code=404, detail=_tr("Dieser Anmelde-Link ist ungültig oder wurde ersetzt."))
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(login_link.COOKIE, login_link.cookie_value(), max_age=login_link.COOKIE_DAYS * 86400,
                        httponly=True, samesite="strict", path="/")
    return response


def _from_myweb(request: Request) -> None:
    if request.headers.get("x-myweb") != "1":
        raise HTTPException(status_code=403, detail=_tr("Nur aus Bunker: Nautilus heraus erlaubt"))


@router.post("/system/remember", dependencies=[Depends(require_auth), Depends(_from_myweb)])
def remember_device(request: Request) -> Any:
    """„Auf diesem Gerät angemeldet bleiben“ – setzt den Merkzettel direkt dort, wo Du gerade bist (z. B. in der App am
    Home-Bildschirm, die getrennt von Safari speichert). Gibt es noch keinen Anmelde-Schlüssel, wird einer angelegt;
    ein vorhandener bleibt (sonst wären andere Geräte abgemeldet)."""
    from fastapi.responses import JSONResponse
    if not login_link.get_key():
        login_link.new_key()
    response = JSONResponse({"status": "ok", "message": _tr("🔐 Dieses Gerät bleibt ein Jahr angemeldet.")})
    response.set_cookie(login_link.COOKIE, login_link.cookie_value(), max_age=login_link.COOKIE_DAYS * 86400,
                        httponly=True, samesite="strict", path="/", secure=request.url.scheme == "https")
    return response


@router.get("/system/login-link", dependencies=[Depends(require_auth)])
def show_link() -> Dict[str, Any]:
    key = login_link.get_key()
    return {"url": login_link.url(key) if key else None}


@router.post("/system/login-link", dependencies=[Depends(require_auth), Depends(_from_myweb)])
def create_link() -> Dict[str, Any]:
    """Neuen Link erzeugen – alte Links und damit angemeldete Geräte gelten nicht mehr."""
    return {"url": login_link.url(login_link.new_key())}


@router.delete("/system/login-link", dependencies=[Depends(require_auth), Depends(_from_myweb)])
def delete_link() -> Dict[str, str]:
    login_link.disable()
    return {"status": "ok"}


# ---------- Kurzbefehl-Schlüssel ----------

class TokenIn(BaseModel):
    name: str = Field(default="Kurzbefehl", max_length=40)


@router.get("/system/tokens", dependencies=[Depends(require_auth)])
def tokens() -> Dict[str, Any]:
    return {"tokens": api_tokens.list_tokens()}


@router.post("/system/tokens", dependencies=[Depends(require_auth), Depends(_from_myweb)])
def create_token(body: TokenIn) -> Dict[str, Any]:
    """Neuen Schlüssel erzeugen – wird nur dieses eine Mal angezeigt."""
    return api_tokens.create(body.name)


@router.delete("/system/tokens/{token_id}", dependencies=[Depends(require_auth), Depends(_from_myweb)])
def revoke_token(token_id: int) -> Dict[str, str]:
    if not api_tokens.revoke(token_id):
        raise HTTPException(status_code=404, detail=_tr("Schlüssel nicht gefunden"))
    return {"status": "ok"}
