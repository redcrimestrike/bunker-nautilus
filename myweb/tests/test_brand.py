"""Marke: sichtbarer Name immer „Bunker: Nautilus“ (siehe design/MARKE.md), Tiefsee-Tokens vorhanden."""
import re

import config


def test_visible_brand_name_has_colon():
    bad = [p.name for p in (config.BASE_DIR / "templates").glob("*.html") if "Bunker Nautilus" in p.read_text(encoding="utf-8")]
    assert not bad, f"„Bunker Nautilus“ ohne Doppelpunkt in: {bad}"


def test_brand_tokens_present():
    css = (config.BASE_DIR / "static" / "app.css").read_text(encoding="utf-8")
    for token in ("--deep-1:", "--brass:", "--sea:", "--fs-1:", "--accent-fill:"):
        assert token in css
    assert re.search(r"\.kicker\s*\{", css)
