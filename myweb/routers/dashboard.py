"""HTML-Dashboard unter /."""
import html
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

import config
from auth import require_auth
from templating import templates
from routers.battery import latest_per_device
from routers.clipboard import recent_clips
from routers.notes import list_notes
from routers.tasks import list_tasks
from routers.terminal import QUICK_COMMANDS
from services import (advent, api_tokens, auszeit, places, birthday, dive, battery_probe, battery_stats, budget, cache, files, habits, highscores, layout, modules, login_link, mail_watch, notify, pihole, power, rain, story, updater, watch,
                      weather_alerts)
from services.email_inbox import get_inbox
from services.system import get_status
from services.weather import get_weather
from templating import hours_text
from utils import duration, german_date, num, time_ago

log = logging.getLogger("myweb")
router = APIRouter(dependencies=[Depends(require_auth)])


def _funde_state():
    from services import funde
    return funde.state()


def _app_dir() -> str:
    from services.sicherung import app_dir
    return app_dir()


def _greeting(hour: int) -> str:
    from services.i18n import t
    if 5 <= hour < 11:
        return t("Guten Morgen")
    if 11 <= hour < 18:
        return t("Guten Tag")
    if 18 <= hour < 23:
        return t("Guten Abend")
    return t("Gute Nacht")


def _device_kind(name: str) -> str:
    """Symbol passend zum Gerätenamen."""
    n = name.lower()
    for words, kind in ((("watch",), "⌚"), (("airpods", "kopfhörer", "buds"), "🎧"), (("ipad", "tablet"), "📱"),
                        (("mac", "laptop", "notebook", "pc", "computer"), "💻"), (("iphone", "handy", "phone"), "📱")):
        if any(w in n for w in words):
            return kind
    return "🔋"


def _level(percent):
    if percent is None:
        return "unknown"
    if percent <= myway.get("BATTERY_ALERT_THRESHOLD"):
        return "low"
    return "mid" if percent <= 50 else "high"


def _nav():
    """Menüpunkte, die es gerade gibt – in der Reihenfolge, wie oft Du sie öffnest."""
    have = [k for k in layout.NAV_KEYS if k not in ("werbeblocker", "advent", "terminal")]
    if _safe(lambda: pihole.status().get("configured"), False):
        have.append("werbeblocker")
    if _safe(advent.active, False):
        have.append("advent")
    if modules.terminal_on():
        have.append("terminal")
    return layout.nav(modules.nav_keys(have), None)


def _safe(fn, fallback):
    try:
        return fn()
    except Exception:
        return fallback


import base64 as _b64
from services.i18n import t
from services import myway
# Startbild-Logo als PNG (kein SVG!): Safari zählt für „Seite hat Inhalt → jetzt zeichnen“ nur Pixelbilder und Text
LOGO_DATA = "data:image/png;base64," + _b64.b64encode((config.BASE_DIR / "static" / "splash-logo.png").read_bytes()).decode()


def _prelude() -> str:
    """Seitenkopf + Startbild – ohne Datenbank, in Millisekunden fertig."""
    return templates.get_template("_dashboard_prelude.html").render(logo=LOGO_DATA)


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    """Den dunklen Seitenanfang sofort schicken, dann erst rechnen – so blitzt beim App-Start nichts hell auf."""
    from services import setup                 # neue Installation: erst der Einrichtungs-Assistent
    if setup.pending() and "skip" not in request.query_params:
        return RedirectResponse("/einrichtung", status_code=303)
    if "r" in request.query_params:
        # Neu laden aus der App: am Stück – sonst würde die alte Seite kurz durch eine leere ersetzt
        with cache.prefer_stale():
            body = _page(request)
        return HTMLResponse(_prelude().encode() + body, headers={"Cache-Control": "no-store"})

    def stream():
        yield _prelude()
        try:
            # Letzten Stand sofort zeigen, Mail/Wetter/Regen im Hintergrund auffrischen.
            # Erst fertig rechnen, dann senden: das „yield“ darf nicht im with-Block stehen (jeder Schritt läuft in
            # einem anderen Hilfs-Thread, sonst geht das Zurücksetzen von prefer_stale schief – Fehler unten auf der Seite).
            with cache.prefer_stale():
                body = _page(request)
        except Exception as exc:
            log.exception("Dashboard konnte nicht angezeigt werden")
            yield (f"<title>Bunker: Nautilus</title></head><body style='font-family:system-ui;padding:20px'>"
                   f"<h1>⚠️ {t('Fehler beim Anzeigen')}</h1><p>{html.escape(str(exc))}</p><p><a href='/'>{t('Neu laden')}</a></p></body></html>")
            return
        yield body
    return StreamingResponse(stream(), media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-store"})


def _page(request: Request) -> bytes:
    """Fertige Seite – ohne die Karten ausgeschalteter Module."""
    return modules.strip_cards(_render(request).body.decode()).encode()


def _render(request: Request):
    now = datetime.now(timezone.utc)
    local = datetime.now()
    health = {h["device"]: h for h in battery_stats.health()}

    probes = {p["device"]: {**p, "history": battery_probe.recent(p["device"], 6)} for p in battery_probe.settings()}
    devices = []
    for entry in latest_per_device():
        state = battery_stats.live(entry)
        age = state["age_hours"] * 3600
        devices.append({
            **entry,
            "percent": state["now"],
            "live": state,
            "kind": _device_kind(entry["device"]),
            "level": _level(state["now"]),
            "ago": time_ago(entry["timestamp"], now),
            "stale": age > 6 * 3600,
            "old": age > 24 * 3600,          # letzte Meldung über einen Tag her → im Intro nicht als Energie zeigen
            "silent": myway.get("SILENT_HOURS") > 0 and age > myway.get("SILENT_HOURS") * 3600,
            "health": health.get(entry["device"]),
            "probe": probes.get(entry["device"]),
            "why": _why(state, probes.get(entry["device"])),
        })

    tasks = list_tasks()
    inbox = get_inbox()
    inbox["watch"] = mail_watch.status()
    weather = get_weather()
    system = get_status()
    unread = sum(a["unread"] or 0 for a in inbox["accounts"])
    hb = habits.state(award=False)
    # Tagesaufgaben des Tauchgangs zuerst vergeben – danach die Tiefe rechnen, damit überall dieselbe Zahl steht
    dv = _safe(lambda: dive.state(award=True, st=hb), None)
    if dv and dv.get("news"):
        hb = habits.state(award=False)
    habit_list = hb["habits"]

    return templates.TemplateResponse(request, "dashboard.html", {
        "greeting": _safe(birthday.greeting, None) or _greeting(local.hour),
        "today": german_date(local),
        "today_iso": local.date().isoformat(),
        "updated": local.strftime("%H:%M"),
        "devices": devices,
        "health": list(health.values()),
        "tasks": tasks,
        "open_tasks": sum(1 for t in tasks if not t["done"]),
        "notes": [{**n, "ago": time_ago(n["created_at"], now)} for n in list_notes()],
        "clips": [{**c, "ago": time_ago(c["created_at"], now)} for c in recent_clips(10)],
        "weather": weather,
        "warnings": weather_alerts.detect(weather),
        "habits": habit_list,
        "hb": hb,
        "dive": dv,
        "story": _safe(story.summary, None) if modules.is_on("storymodus") else None,
        "story2": _safe(lambda: story.summary(2), None) if modules.is_on("storymodus") and story.has_part(2) else None,
        "funde": _safe(_funde_state, None) if modules.is_on("storymodus") else None,
        "owner": config.OWNER_NAME,
        "mottos": config.MOTTOS,
        "base_dir": str(config.BASE_DIR),
        "advent": _safe(advent.state, None),
        "bday": _safe(birthday.state, {"birthday": None, "today": False, "opened": False, "age": None}),
        "rain": _safe(rain.status, []),
        "watch": watch.summary(),
        "pihole": _safe(pihole.status, {"configured": False}),
        "file_list": files.list_files(12),
        "file_usage": files.usage(),
        "habits_done": hb["done"],
        "habits_planned": hb["planned"],
        "budget": budget.summary(),
        "hs": _safe(highscores.state, {"games": [], "played": [], "boards": []}),
        "euro": budget.euro,
        "inbox": inbox,
        "unread": unread,
        "system": system,
        "auszeit": _safe(auszeit.state, {"active": False}),
        "power": power.status(),
        "layout": layout.state(),
        "nav": _nav(),
        "loc": _safe(places.state, {"configured": False, "places": []}),
        "https_url": config.DASHBOARD_URL if config.DASHBOARD_URL.startswith("https://") else "",
        "app_dir": _safe(_app_dir, "~/bunker-nautilus/myweb"),
        "alt_url": config.OLD_ADDRESS,
        "probe_extra": config.PROBE_EXTRA,
        "threshold": myway.get("BATTERY_ALERT_THRESHOLD"),
        "terminal_enabled": modules.terminal_on(),
        "commands": QUICK_COMMANDS,
        "push_enabled": notify.push_configured(),
        "login_link": login_link.get_key() is not None,
        "remembered": login_link.cookie_ok(request.cookies.get(login_link.COOKIE)),
        "api_tokens": api_tokens.list_tokens(),
        "battery_shortcut": config.BATTERY_SHORTCUT,
        "version": updater.current_version(),
        "bunkeros": updater.bunkeros(),
        "update_auto": updater.auto_enabled(),
        "update_channel": config.UPDATE_CHANNEL,
        "duration": duration,
        "num": num,
    })


# ---------- Anordnung der Karten (für alle Geräte) ----------

class LayoutIn(BaseModel):
    mode: str = "smart"
    order: List[str] = []
    reset: bool = False


class VisitIn(BaseModel):
    card: str


@router.get("/dashboard/layout")
def get_layout() -> Dict[str, Any]:
    return layout.state()


@router.post("/dashboard/layout")
def set_layout(body: LayoutIn) -> Dict[str, Any]:
    if body.reset:
        layout.reset_visits()
    return layout.save(body.mode, body.order[:60])


@router.post("/dashboard/visit")
def add_visit(body: VisitIn) -> Dict[str, Any]:
    layout.visit(body.card[:40])
    return {"status": "ok"}


@router.get("/statistik", response_class=HTMLResponse)
def statistik(request: Request):
    from services import stats
    return templates.TemplateResponse(request, "statistik.html", {**stats.overview(), "pihole_on": pihole.configured()})


MODEL_TEXT = {"nutzung": "aus der gemessenen Nutzung seit der Meldung (Internet-Anfragen über den Werbeblocker)",
              "pausen": "aus ähnlichen Meldepausen der letzten Wochen (gleiche Tageszeit, gleicher Wochentag-Typ, gleiche Lage)",
              "tageszeit": "aus dem üblichen Verbrauch zu dieser Tageszeit"}
SOURCE_TEXT = {"messung": "gerade gemessen (letzte Meldungen)", "durchschnitt": "gelernter Durchschnitt"}


def _why(st: Dict[str, Any], probe: Any) -> Dict[str, Any]:
    """„Wie rechnet der Pi?“ – die Schätzung in Worten, plus ehrliche Spanne."""
    lines = []
    if st.get("reported") is None:
        return {"lines": [], "range": None}
    kind = st.get("report_label")
    lines.append(t("Letzte Meldung: {v0} %", v0=st['reported']) + (f" ({kind})" if kind else "")
                 + t(", vor {v0}", v0=hours_text(st['age_hours']).replace('Tage', 'Tagen')))
    if st.get("state") == "old":
        lines.append(t("Die letzte Meldung ist über einen Tag alt – dafür schätzt der Pi nichts mehr"))
        return {"lines": lines, "range": None}
    if st.get("charging"):
        ch = st.get("charge") or {}
        gained = (st["now"] or 0) - st["reported"]
        line = (t("Seitdem geschätzt +{gained} % geladen", gained=gained) if st.get("estimated") and gained > 0 else t("Lädt")) \
            + t(" – nach der gelernten Ladekurve")
        if ch.get("factor") and abs(ch["factor"] - 1) >= 0.08:
            line += t(", heute {v0} als üblich (×{v1})", v0=t('schneller') if ch['factor'] > 1 else t('langsamer'), v1=num(ch['factor']))
        lines.append(line)
        if ch.get("holding"):
            lines.append(t("Optimiertes Laden: hält bei 80 % und lädt erst kurz vor dem Aufstehen fertig"))
        if ch.get("cap"):
            lines.append(t("Ladegrenze {v0} % – darüber lädt das Gerät nicht", v0=ch['cap']))
    elif st.get("estimated"):
        used = st["reported"] - st["now"]
        how = t(MODEL_TEXT.get(st.get("model")) or SOURCE_TEXT.get(st.get("source")) or "") or t("aus dem bisherigen Verbrauch")
        lines.append(t("Seitdem geschätzt −{used} % – {how}", used=used, how=how))
    else:
        lines.append(t("Gerade erst gemeldet – der Stand gilt so, wie er gemeldet wurde"))
    use = st.get("usage")
    if use and not st.get("charging"):
        if use["kind"] == "aktiv":
            lines.append(t("Gemessene Nutzung seither: ≈ {v0} Min aktiv (über den Werbeblocker)", v0=round(use['value'] * 60)))
        else:
            lines.append(t("Gemessene Nutzung seither: ≈ {v0} Internet-Anfragen (über den Werbeblocker)", v0=round(use['value'])))
    if st.get("saving"):
        lines.append(t("Stromsparmodus ist an – das Gerät verbraucht weniger"))
    if not st.get("charging") and st.get("factor") and abs(st["factor"] - 1) >= 0.02:
        pct = round((st["factor"] - 1) * 100)
        lines.append(t("Korrektur aus den Schätzproben: {v0}{pct} % Verbrauch zu dieser Tageszeit", v0='+' if pct > 0 else '', pct=pct))
    if st.get("floor") is not None:
        lines.append(t("Untergrenze {v0} %: Darunter hätte sich die Schwellen-Automation gemeldet", v0=st['floor']))
    if st.get("activity") == "ruhend" and st.get("idle_rate"):
        lines.append(t("Liegt wohl herum – Standby-Verbrauch ≈ {v0} %/Std", v0=num(st['idle_rate'])))
    elif st.get("activity") in ("eben", "hand"):
        lines.append(t("Wurde gerade benutzt – danach sinkt der Verbrauch meist deutlich"))
    rng = None
    if st.get("estimated") and st.get("now") is not None:
        ch = st.get("charge") if st.get("charging") else None
        err = ch.get("accuracy") if ch else (probe or {}).get("mean_error")
        base = err if err is not None else 3.0
        spread = max(1, round(base * min(1.6, 0.6 + st["age_hours"] / 5)))
        lo, hi = max(0, st["now"] - spread), min(100, st["now"] + spread)
        if st.get("floor") is not None:
            lo = max(lo, st["floor"])
        if ch and ch.get("cap"):
            hi = min(hi, ch["cap"])
        rng = (lo, hi)
        lines.append(t("Wahrscheinlich zwischen {lo} und {hi} %", lo=lo, hi=hi)
                     + ((t(" (Lade-Schätzung lag bei früheren Ladevorgängen ±{v0} % daneben)", v0=num(err)) if ch else
                         t(" (Schätzproben lagen zuletzt ±{v0} % daneben)", v0=num(err))) if err is not None else ""))
    return {"lines": lines, "range": rng}


@router.get("/exitcheck/heim")
def exitcheck_home() -> Dict[str, Any]:
    """Öffentliche Adresse des Zuhauses (so, wie der Pi ins Internet geht) – für den Exit-Node-Check.
    Wird nur auf Anfrage geholt und nirgends gespeichert."""
    import json as _json
    import urllib.request as _ur
    try:
        req = _ur.Request("https://api.ipify.org?format=json", headers={"User-Agent": "Nautilus"})
        with _ur.urlopen(req, timeout=8) as response:
            return {"ip": _json.loads(response.read().decode()).get("ip", "")}
    except Exception as exc:
        return {"ip": "", "detail": t("Heim-Adresse nicht abrufbar ({v0})", v0=type(exc).__name__)}
