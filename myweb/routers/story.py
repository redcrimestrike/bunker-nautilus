"""Storymode „Nautilus Deeper than ever: A story“: Spielseite /bord, Welt als JSON, Spielstand speichern."""
from typing import Any, Dict

import config
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from auth import require_auth
from services import story
from templating import templates

router = APIRouter(tags=["story"], dependencies=[Depends(require_auth)])


def _world() -> Dict[str, Any]:
    try:
        bundle = story.load_bundle()                     # versiegelt – geöffnet wird im Browser
        # Kapitänsname (Platzhalter {name}) kommt aus den Einstellungen des Bunkers
        name = (getattr(config, "STORY_CAPTAIN", "") or getattr(config, "OWNER_NAME", "") or "Nemo").strip()
        return {**{k: v for k, v in bundle.items() if k != "funde"}, "kapitaen": name, "kapitaen_bild": name.lower() or "kapitaen"}
    except story.StoryError as exc:
        raise HTTPException(status_code=500, detail=f"Story-Skript fehlerhaft: {exc}")


@router.get("/bord", response_class=HTMLResponse)
def bord(request: Request):
    return templates.TemplateResponse(request, "bord.html", {"title": story.TITLE})


@router.get("/story/world")
def story_world() -> Dict[str, Any]:
    return _world()


@router.get("/story/save")
def story_get_save() -> Dict[str, Any]:
    return {"save": story.get_save()}


@router.put("/story/save")
async def story_put_save(request: Request) -> Dict[str, Any]:
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Spielstand muss JSON sein.")
    try:
        return story.put_save(data)
    except story.StoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.delete("/story/save")
def story_reset() -> Dict[str, Any]:
    return story.reset_save()


@router.get("/story/summary")
def story_summary() -> Dict[str, Any]:
    return story.summary()
