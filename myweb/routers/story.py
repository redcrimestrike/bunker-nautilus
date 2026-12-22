"""Storymode „Nautilus Deeper than ever: A story“: Spielseite /bord, Welt als JSON, Spielstand speichern."""
from typing import Any, Dict

import config
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from auth import require_auth
from services import story
from services.i18n import t as _tr
from templating import templates

router = APIRouter(tags=["story"], dependencies=[Depends(require_auth)])


def _part(teil: int = 1) -> int:
    if teil not in story.PARTS or not story.has_part(teil):
        raise HTTPException(status_code=404, detail=_tr("Diesen Teil der Geschichte gibt es (noch) nicht."))
    return teil


def _open(teil: int = Depends(_part)) -> int:
    if not story.unlocked(teil):
        raise HTTPException(status_code=403, detail=_tr("Teil 2 öffnet sich, sobald Du in Teil 1 ein Ende gefunden hast."))
    return teil


def _world(teil: int) -> Dict[str, Any]:
    try:
        bundle = story.load_bundle(teil)                 # versiegelt – geöffnet wird im Browser
        # Kapitänsname (Platzhalter {name}) kommt aus den Einstellungen des Bunkers
        name = (getattr(config, "STORY_CAPTAIN", "") or getattr(config, "OWNER_NAME", "") or "Nemo").strip()
        return {**{k: v for k, v in bundle.items() if k != "funde"}, "kapitaen": name, "kapitaen_bild": name.lower() or "kapitaen",
                **({"vorher": story.carry_over()} if teil > 1 else {})}
    except story.StoryError as exc:
        raise HTTPException(status_code=500, detail=f"Story-Skript fehlerhaft: {exc}")


@router.get("/bord", response_class=HTMLResponse)
def bord(request: Request, teil: int = Depends(_part)):
    if not story.unlocked(teil):
        return RedirectResponse("/bord", status_code=303)
    return templates.TemplateResponse(request, "bord.html", {"title": story.TITLES[teil], "teil": teil, "teil2": story.has_part(2),
                                                             "teil2_offen": story.unlocked(2)})


@router.get("/story/world")
def story_world(teil: int = Depends(_open)) -> Dict[str, Any]:
    return _world(teil)


@router.get("/story/save")
def story_get_save(teil: int = Depends(_open)) -> Dict[str, Any]:
    return {"save": story.get_save(teil)}


@router.put("/story/save")
async def story_put_save(request: Request, teil: int = Depends(_open)) -> Dict[str, Any]:
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Spielstand muss JSON sein.")
    try:
        return story.put_save(data, teil)
    except story.StoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.delete("/story/save")
def story_reset(teil: int = Depends(_open)) -> Dict[str, Any]:
    return story.reset_save(teil)


@router.get("/story/summary")
def story_summary(teil: int = Depends(_part)) -> Dict[str, Any]:
    return story.summary(teil)
