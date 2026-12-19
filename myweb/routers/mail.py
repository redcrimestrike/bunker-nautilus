"""E-Mails im Browser lesen (/mail)."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

import config
from auth import require_auth
from templating import templates
from services import email_inbox
from services.email_inbox import MailError
from services.i18n import t as _tr

router = APIRouter(prefix="/mail", tags=["mail"], dependencies=[Depends(require_auth)])


def _accounts():
    return [{"index": i, "name": a["name"]} for i, a in enumerate(config.MAIL_ACCOUNTS)]


@router.get("", response_class=HTMLResponse)
def mail_list(request: Request, account: int = 0, filter: str = "alle"):
    only_unread = filter == "ungelesen"
    messages, error = [], None
    if not config.MAIL_ACCOUNTS:
        error = _tr("Kein Postfach eingerichtet.")
    else:
        try:
            messages = email_inbox.list_messages(account, only_unread)
        except MailError as exc:
            error = str(exc)
        except Exception as exc:
            error = _tr("Postfach nicht erreichbar ({v0}).", v0=type(exc).__name__)
    return templates.TemplateResponse(request, "mail_list.html", {
        "accounts": _accounts(), "account": account, "filter": "ungelesen" if only_unread else "alle",
        "messages": messages, "error": error,
    })


@router.get("/{account}/{uid}", response_class=HTMLResponse)
def mail_message(request: Request, account: int, uid: str):
    message, error = None, None
    try:
        message = email_inbox.get_message(account, uid)
    except MailError as exc:
        error = str(exc)
    except Exception as exc:
        error = _tr("Postfach nicht erreichbar ({v0}).", v0=type(exc).__name__)
    return templates.TemplateResponse(request, "mail_message.html", {
        "account": account, "message": message, "error": error,
    })
