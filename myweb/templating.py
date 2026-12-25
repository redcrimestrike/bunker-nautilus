"""Gemeinsame Jinja-Umgebung für alle Seiten."""
from fastapi.templating import Jinja2Templates

import config
from utils import num, readable_time, short_time, thousands

templates = Jinja2Templates(directory=str(config.BASE_DIR / "templates"))


def asset(path: str) -> str:
    """Link auf eine Datei in static/ mit Versionsnummer – nach einem Update lädt der
    Browser die neue Fassung, statt eine alte aus seinem Zwischenspeicher zu zeigen."""
    try:
        version = int((config.BASE_DIR / "static" / path).stat().st_mtime)
    except OSError:
        version = 0
    return f"/static/{path}?v={version}"


templates.env.globals["asset"] = asset


def _t(text, **values):
    """Übersetzen; Nicht-Texte (Zahlen, None, …) kommen unverändert zurück, ebenso Texte ohne Übersetzung."""
    from services import i18n   # hier importiert: vermeidet Zirkelbezug
    if not isinstance(text, str):
        return text
    out = i18n.t(text, **values)
    if out is text or out == text:
        return text                  # gleiches Objekt zurück (z. B. Markup bleibt Markup)
    return out


def _lang():
    from services import i18n
    return i18n.lang()


def _i18n_js():
    from services import i18n
    code = i18n.lang()
    return f"/i18n.js?l={code}&v={i18n.version(code)}"


templates.env.globals["_"] = _t
templates.env.globals["lang"] = _lang
templates.env.globals["i18n_js"] = _i18n_js


def _on(key: str) -> bool:
    from services import modules   # hier importiert: vermeidet Zirkelbezug
    return modules.is_on(key)


templates.env.globals["on"] = _on
templates.env.filters["readable_time"] = readable_time
templates.env.filters["short_time"] = short_time
templates.env.filters["num"] = num
templates.env.filters["thousands"] = thousands


def _myway_intro_off() -> bool:
    try:
        from services import myway
        return myway.intro_off()
    except Exception:
        return False


templates.env.globals["myway_intro_off"] = _myway_intro_off


def hours_text(hours) -> str:
    """12.5 → "12,5 Std", 60 → "2,5 Tage" (für Akku-Anzeigen)."""
    if hours is None:
        return "–"
    from utils import _en
    if _en():
        if hours < 1:
            return f"{max(5, round(hours * 60 / 5) * 5)} min"
        if hours < 48:
            return f"{hours:.0f} h" if hours >= 10 else f"{hours:.1f} h".replace(".0 ", " ")
        return f"{hours / 24:.1f} days".replace(".0 ", " ")
    if hours < 1:
        return f"{max(5, round(hours * 60 / 5) * 5)} Min"
    if hours < 48:
        return f"{hours:.0f} Std" if hours >= 10 else f"{hours:.1f} Std".replace(".", ",").replace(",0 ", " ")
    return f"{hours / 24:.1f} Tage".replace(".", ",").replace(",0 ", " ")


templates.env.filters["hours_text"] = hours_text


def _charge_summary(model):
    from services import charging
    return charging.summary(model)


def _charge_clock(h):
    from services import charging
    return charging.clock(h)


templates.env.globals["charge_summary"] = _charge_summary
templates.env.globals["charge_clock"] = _charge_clock


def _charge_routine(model):
    from services import charging
    return charging.routine(model)


def _battery_age_status(device):
    from services import battery_age
    return battery_age.status(device)


def _device_label(device):
    from services import geraete
    return geraete.name(device)


templates.env.filters["geraet"] = _device_label
templates.env.globals["charge_routine"] = _charge_routine
templates.env.globals["battery_age_status"] = _battery_age_status
