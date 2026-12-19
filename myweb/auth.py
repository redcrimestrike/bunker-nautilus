"""Anmeldung: HTTP Basic Auth (Zugangsdaten aus der .env), ein Kurzbefehl-Schlüssel
("Authorization: Bearer bn_…", siehe services/api_tokens.py) – oder ein Gerät, das sich
über den Anmelde-Link angemeldet hat (Cookie, siehe services/login_link.py)."""
import secrets
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

import config
from services import api_tokens, login_link, watch
from services.i18n import t as _tr

security = HTTPBasic(realm="Bunker Nautilus", auto_error=False)


def require_auth(request: Request, credentials: Optional[HTTPBasicCredentials] = Depends(security)) -> str:
    ip = request.client.host if request.client else None
    if login_link.cookie_ok(request.cookies.get(login_link.COOKIE)):
        watch.login_ok(ip)
        return config.USERNAME
    header = request.headers.get("authorization", "")
    if header[:7].lower() == "bearer ":
        if api_tokens.check(header[7:].strip(), ip) is not None:
            watch.login_ok(ip)
            return config.USERNAME
        watch.login_failed(ip, _tr("ungültiger Kurzbefehl-Schlüssel"))
    elif credentials is not None:
        user_ok = secrets.compare_digest(credentials.username.encode(), config.USERNAME.encode())
        pass_ok = secrets.compare_digest(credentials.password.encode(), config.PASSWORD.encode())
        if user_ok and pass_ok:
            watch.login_ok(ip)
            return credentials.username
        watch.login_failed(ip, f"Benutzer „{credentials.username[:40]}“")
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=_tr("Ungültige Zugangsdaten"),
        headers={"WWW-Authenticate": 'Basic realm="Bunker Nautilus"'},
    )
