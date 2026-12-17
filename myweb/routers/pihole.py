"""Werbeblocker (Pi-hole) – Status und Pausieren für Dashboard und Kurzbefehle."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from auth import require_auth
from services import pihole

router = APIRouter(prefix="/pihole", tags=["pihole"], dependencies=[Depends(require_auth)])


class BlockingIn(BaseModel):
    enabled: bool
    minutes: Optional[int] = Field(default=None, ge=1, le=24 * 60)   # nur beim Pausieren


@router.get("")
def get_status() -> Dict[str, Any]:
    return pihole.status()


@router.get("/text", response_class=PlainTextResponse)
def get_text() -> str:
    return pihole.status_text()


@router.post("/blocking")
def set_blocking(body: BlockingIn) -> Dict[str, Any]:
    try:
        return pihole.set_blocking(body.enabled, body.minutes)
    except pihole.PiholeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class ListsIn(BaseModel):
    keys: List[str] = Field(default_factory=list, max_length=10)


@router.get("/lists")
def get_lists() -> Dict[str, Any]:
    try:
        return pihole.lists()
    except pihole.PiholeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/lists")
def add_lists(body: ListsIn) -> Dict[str, Any]:
    try:
        return pihole.add_lists(body.keys)
    except pihole.PiholeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.delete("/lists/{key}")
def remove_list(key: str) -> Dict[str, Any]:
    try:
        return pihole.remove_list(key)
    except pihole.PiholeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
