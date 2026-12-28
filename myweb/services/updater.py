"""Selbst-Update: neueste Version von GitHub holen, prüfen, einspielen, neu starten.

Ablauf: Archiv laden → nur den Ordner myweb/ entpacken → Python-Syntax prüfen →
Sicherung der alten Dateien → geänderte Dateien ersetzen → bei Bedarf Pakete
nachinstallieren → Bunker Nautilus beendet sich, systemd (Restart=always) startet es neu.
Nie angefasst werden: .env, Datenbank, venv.
"""
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from services.i18n import t as _tr

log = logging.getLogger("myweb")

BASE = config.BASE_DIR
VERSION_FILE = BASE / ".version"
WORK_DIR = BASE / ".update"
PROTECTED_NAMES = {".env", ".version"}
PROTECTED_DIRS = {"venv", "__pycache__", ".update", "ablage", "backups"}
PROTECTED_SUFFIXES = (".db", ".db-wal", ".db-shm")
CHECK_CACHE_SECONDS = 10 * 60

_lock = threading.Lock()
_job: Dict[str, Any] = {"running": False, "log": [], "error": None, "finished": None}
_latest: Dict[str, Any] = {"checked": 0.0, "data": None, "error": None}


def _request(url: str) -> urllib.request.Request:
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "Nautilus-Updater",
    })
    if config.UPDATE_TOKEN:
        request.add_header("Authorization", f"Bearer {config.UPDATE_TOKEN}")
    return request


def current_version() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(VERSION_FILE.read_text())
    except (OSError, ValueError):
        return None


OS_FILE = BASE / "bunkeros.json"


def bunkeros() -> Dict[str, Any]:
    """Installierte BunkerOS-Version (Vx.y.z) samt Verlauf."""
    try:
        data = json.loads(OS_FILE.read_text())
        return {"name": data.get("name", "BunkerOS"), "version": data.get("version", "V1.1.1"),
                "history": data.get("history") or []}
    except (OSError, ValueError):
        return {"name": _tr("BunkerOS"), "version": "V1.1.1", "history": []}


def version_label() -> str:
    return _tr("BunkerOS {v0}", v0=bunkeros()['version'])


def _remote_os(ref: str) -> Optional[Dict[str, Any]]:
    url = (f"https://api.github.com/repos/{config.UPDATE_REPO}/contents/myweb/bunkeros.json"
           f"?ref={urllib.parse.quote(ref)}")
    req = _request(url)
    req.add_header(_tr("Accept"), "application/vnd.github.raw+json")
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.load(response)
    except Exception:
        return None


class NoRelease(Exception):
    """Auf GitHub gibt es (noch) keine Veröffentlichung."""


def _latest_branch() -> Dict[str, Any]:
    """Neueste Änderung im Ordner myweb/ des Branches (Kanal „branch“)."""
    # Nur Änderungen im Ordner myweb/ zählen als Update – Arbeitshinweise usw. lösen so kein Update aus.
    url = (f"https://api.github.com/repos/{config.UPDATE_REPO}/commits"
           f"?sha={urllib.parse.quote(config.UPDATE_BRANCH)}&path=myweb&per_page=1")
    with urllib.request.urlopen(_request(url), timeout=15) as response:
        found = json.load(response)
    if not found:
        raise ValueError(_tr("keine Änderungen im Ordner myweb/ gefunden"))
    commit = found[0]
    return {"sha": commit["sha"], "message": commit["commit"]["message"].splitlines()[0],
            "date": commit["commit"]["committer"]["date"], "ref": commit["sha"]}


def _latest_release() -> Dict[str, Any]:
    """Neueste Veröffentlichung (GitHub-Release) samt zugehörigem Stand (Kanal „release“)."""
    url = f"https://api.github.com/repos/{config.UPDATE_REPO}/releases/latest"
    try:
        with urllib.request.urlopen(_request(url), timeout=15) as response:
            release = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise NoRelease() from exc
        raise
    tag = release["tag_name"]
    req = _request(f"https://api.github.com/repos/{config.UPDATE_REPO}/commits/{urllib.parse.quote(tag)}")
    req.add_header(_tr("Accept"), "application/vnd.github.sha")
    with urllib.request.urlopen(req, timeout=15) as response:
        sha = response.read().decode().strip()
    name = (release.get("name") or "").strip()
    message = name[len(tag):].lstrip(" –-:") if name.startswith(tag) else name   # „V1.4.1 – Titel“ → „Titel“
    return {"sha": sha, "tag": tag, "message": message or tag,
            "date": release.get("published_at") or "", "ref": tag}


def _between(new: Dict[str, Any], current: str) -> List[Dict[str, Any]]:
    """Alle Einträge, die seit der installierten Version dazukamen (werden gemeinsam eingespielt)."""
    out = []
    for h in new.get("history") or []:
        if h.get("version") == current:
            break
        out.append(h)
    return out


def check(force: bool = False) -> Dict[str, Any]:
    """Neuesten Stand auf GitHub abfragen (10 Minuten zwischengespeichert)."""
    if force or time.monotonic() - _latest["checked"] > CHECK_CACHE_SECONDS:
        _latest["checked"] = time.monotonic()
        try:
            data = _latest_release() if config.UPDATE_CHANNEL == "release" else _latest_branch()
            remote = _remote_os(data["ref"])
            if remote:
                data["os"] = remote.get("version")
                data["os_history"] = (remote.get("history") or [])[:15]
            _latest["data"] = data
            _latest["error"] = None
        except NoRelease:
            _latest["data"] = None
            _latest["error"] = _tr("Auf GitHub gibt es noch keine Veröffentlichung – es ist also nichts zu tun.")
        except urllib.error.HTTPError as exc:
            _latest["error"] = (_tr("GitHub verweigert den Zugriff – für ein privates Repository MYWEB_UPDATE_TOKEN in der .env eintragen.")
                                if exc.code in (401, 403, 404) else _tr("GitHub antwortet mit Fehler {v0}.", v0=exc.code))
        except Exception as exc:
            _latest["error"] = _tr("GitHub nicht erreichbar ({v0}).", v0=type(exc).__name__)
    current = current_version()
    latest = _latest["data"]
    if latest and not current and not _job["running"]:
        _baseline(latest)
        current = current_version()
    mine = bunkeros()
    pending = _between({"history": latest.get("os_history")}, mine["version"]) if latest and latest.get("os") else []
    return {
        "os": mine,
        "os_latest": latest.get("os") if latest else None,
        "os_pending": pending if latest and latest.get("os") != mine["version"] else [],
        "current": current,
        "latest": latest,
        "error": _latest["error"],
        "update_available": bool(latest and (not current or current.get("sha") != latest["sha"])),
        "repo": config.UPDATE_REPO,
        "branch": config.UPDATE_BRANCH,
        "channel": config.UPDATE_CHANNEL,
        "job": status(),
        "auto": auto_enabled(),
    }


def status() -> Dict[str, Any]:
    with _lock:
        return {k: (list(v) if isinstance(v, list) else v) for k, v in _job.items()}


def _say(line: str) -> None:
    log.warning("Update: %s", line)
    with _lock:
        _job["log"].append(line)


def _protected(rel: Path) -> bool:
    return (rel.name in PROTECTED_NAMES or rel.name.endswith(PROTECTED_SUFFIXES)
            or any(part in PROTECTED_DIRS for part in rel.parts))


def _extract(archive: Path, target: Path) -> List[Path]:
    """Nur Dateien unter <Wurzel>/myweb/ entpacken – mit Schutz vor bösartigen Pfaden."""
    files = []
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            parts = Path(member.name).parts
            if len(parts) < 3 or parts[1] != "myweb" or not member.isfile():
                continue
            rel = Path(*parts[2:])
            if rel.is_absolute() or ".." in rel.parts or _protected(rel):
                continue
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
            files.append(rel)
    return files


def _download(sha: str, staging: Path) -> List[Path]:
    """Version `sha` von GitHub laden und den Ordner myweb/ nach `staging` entpacken."""
    staging.mkdir(parents=True, exist_ok=True)
    url = f"https://api.github.com/repos/{config.UPDATE_REPO}/tarball/{sha}"
    archive = staging.parent / f"{staging.name}.tar.gz"
    with urllib.request.urlopen(_request(url), timeout=60) as response, open(archive, "wb") as out:
        shutil.copyfileobj(response, out)
    files = _extract(archive, staging)
    if not any(f.name == "main.py" for f in files):
        raise RuntimeError(_tr("Im Archiv fehlt myweb/main.py – falscher Branch?"))
    return files


def _changed(files: List[Path], staging: Path) -> List[Path]:
    return [rel for rel in files
            if not (BASE / rel).exists() or (BASE / rel).read_bytes() != (staging / rel).read_bytes()]


def _restore(changed: List[Path], backup: Path) -> None:
    """Alten Stand zurückholen: ersetzte Dateien aus der Sicherung, neu dazugekommene wieder weg."""
    for rel in changed:
        if (backup / rel).exists():
            shutil.copy2(backup / rel, BASE / rel)
        else:
            (BASE / rel).unlink(missing_ok=True)


_baseline_tried: set = set()


def _baseline(latest: Dict[str, Any]) -> None:
    """Noch keine .version (z. B. per scp installiert)? Dateien einmal mit GitHub vergleichen –
    sind sie gleich, ist das der installierte Stand, und es wird kein falsches Update angezeigt."""
    if latest["sha"] in _baseline_tried:
        return
    _baseline_tried.add(latest["sha"])
    tmp = Path(tempfile.mkdtemp(prefix="myweb-abgleich-"))
    try:
        files = _download(latest["sha"], tmp / "stand")
        if not _changed(files, tmp / "stand"):
            VERSION_FILE.write_text(json.dumps({**latest, "installed_at": "abgeglichen"}))
            log.warning("Update: installierter Stand erkannt (%s)", latest["sha"][:7])
    except Exception as exc:
        log.warning("Update: Abgleich nicht möglich: %s", exc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _run(latest: Dict[str, Any]) -> None:
    sha = latest["sha"]
    old_os = bunkeros()["version"]
    try:
        shutil.rmtree(WORK_DIR, ignore_errors=True)
        staging = WORK_DIR / "neu"
        backup = WORK_DIR / "sicherung"

        _say(_tr("Lade Version {v0} („{v1}“) …", v0=sha[:7], v1=latest['message']))
        files = _download(sha, staging)
        _say(_tr("{v0} Dateien entpackt, prüfe Python-Code …", v0=len(files)))
        for rel in files:
            if rel.suffix == ".py":
                try:
                    compile((staging / rel).read_bytes(), str(rel), "exec")
                except SyntaxError as exc:
                    raise RuntimeError(_tr("Fehler im neuen Code ({rel}, Zeile {v1}) – nichts geändert.", rel=rel, v1=exc.lineno))

        changed = _changed(files, staging)
        if not changed:
            _say(_tr("Keine Änderungen – Bunker: Nautilus ist schon auf dem neuesten Stand."))
        else:
            _say(_tr("{v0} geänderte Dateien: ", v0=len(changed)) + ", ".join(str(r) for r in changed[:12])
                 + (" …" if len(changed) > 12 else ""))
            # Sicherung, dann ersetzen (jede Datei atomar)
            for rel in changed:
                if (BASE / rel).exists():
                    (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(BASE / rel, backup / rel)
            try:
                for rel in changed:
                    dest = BASE / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    tmp = dest.with_name(dest.name + ".neu")
                    shutil.copy2(staging / rel, tmp)
                    os.replace(tmp, dest)
            except Exception:
                _say(_tr("Fehler beim Ersetzen – stelle die Sicherung wieder her …"))
                _restore(changed, backup)
                raise

        if Path("requirements.txt") in changed:
            _say(_tr("Neue Pakete nötig – installiere (kann am Pi einige Minuten dauern) …"))
            # Scheitert das, muss der alte Stand zurück: Sonst hielte der nächste Versuch requirements.txt für schon
            # erledigt, und nach einem Neustart liefe neuer Code ohne seine Pakete.
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-q", "-r", str(BASE / "requirements.txt")],
                    capture_output=True, text=True, timeout=1800,
                )
                if result.returncode != 0:
                    raise RuntimeError(_tr("Paketinstallation fehlgeschlagen: ") + result.stderr.strip()[-400:])
            except Exception:
                _say(_tr("Pakete ließen sich nicht installieren – stelle die Sicherung wieder her …"))
                _restore(changed, backup)
                raise

        VERSION_FILE.write_text(json.dumps({**latest, "installed_at": datetime.now().isoformat(timespec="seconds")}))
        if Path("myweb.service") in changed:
            _say(_tr("Hinweis: myweb.service hat sich geändert. Bitte einmal im Nautilus-Terminal ausführen: sudo cp myweb.service /etc/systemd/system/ && sudo systemctl daemon-reload"))

        with _lock:
            _job["finished"] = datetime.now().isoformat(timespec="seconds")
        new_os = latest.get("os") or bunkeros()["version"]
        from services.shorttext import history_entry
        news = _between(bunkeros(), old_os)            # alle Versionen seit der bisher installierten
        if news:
            text = (_tr("{v0} Updates auf einmal:\n", v0=len(news)) if len(news) > 1 else "") + "\n".join(history_entry(h) for h in news[:5])
        else:
            text = latest["message"]
        if changed:
            # Die Erfolgsmeldung kommt erst, wenn Nautilus nach dem Neustart wieder läuft (announce_done).
            from database import meta_set
            meta_set("update_done", json.dumps({"new": new_os, "old": old_os, "text": text, "source": _job.get("source"),
                                                "at": time.time(), "files": len(changed)}))
        else:
            _push_result(_tr("✅ BunkerOS {new_os} – nichts zu tun", new_os=new_os), _tr("Es gab keine geänderten Dateien, Nautilus lief durchgehend weiter."))
        if changed:
            _say(_tr("Fertig! Bunker: Nautilus startet in wenigen Sekunden neu …"))
            # systemd startet Bunker Nautilus nach dem Beenden automatisch wieder (Restart=always).
            threading.Timer(2.0, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
        else:
            with _lock:
                _job["running"] = False
    except Exception as exc:
        log.exception("Update fehlgeschlagen")
        with _lock:
            _job["error"] = str(exc)
            _job["running"] = False
        _say(_tr("Update abgebrochen: {exc}", exc=exc))
        _push_result(_tr("⚠️ Nautilus-Update abgebrochen"), str(exc))


def _push_result(title: str, message: str) -> None:
    """Ergebnis jedes Updates aufs Handy – egal ob über Dashboard, BIG Command oder automatisch gestartet."""
    try:
        from services.notify import NORMAL, notify
        notify(title, message, priority=NORMAL, tags=["arrow_up"], kind="updates")
    except Exception as exc:
        log.warning("Update-Mitteilung fehlgeschlagen: %s", exc)


SOURCE_TEXT = {"auto": "automatisch", "big": "über BIG Command", "dashboard": "über das Dashboard"}


def announce_done() -> None:
    """Nach dem Neustart: Ist ein Update gerade fertig geworden? Dann Bescheid geben – Nautilus läuft wieder."""
    from database import meta_get, meta_set
    raw = meta_get("update_done")
    if not raw:
        return
    meta_set("update_done", None)
    try:
        info = json.loads(raw)
    except ValueError:
        return
    if time.time() - float(info.get("at") or 0) > 6 * 3600:
        return                                     # uralt (z. B. Pi war lange aus) – nicht mehr melden
    pause = max(1, round(time.time() - float(info["at"])))
    how = _tr(SOURCE_TEXT.get(info.get("source") or "", ""))
    footer = _tr("\nNautilus läuft wieder – nach {pause} Sek. Neustart", pause=pause) + (_tr(" · {how} gestartet", how=how) if how else "") + "."
    _push_result(_tr("✅ BunkerOS {v0} ist fertig installiert", v0=info.get('new')), (info.get("text") or "") + footer)


# ---------- Automatische Updates ----------
AUTO_EVERY = 10 * 60           # so oft auf GitHub nachsehen
AUTO_RETRY_AFTER = 60 * 60     # ist ein Update fehlgeschlagen: dieselbe Version erst nach 1 Std erneut versuchen
_auto = {"last": 0.0, "failed_sha": None, "failed_at": 0.0}


def auto_enabled() -> bool:
    """Bei Veröffentlichungen standardmäßig aus (Update per Knopf), beim Entwickler-Kanal standardmäßig an."""
    from database import meta_get
    default = "aus" if config.UPDATE_CHANNEL == "release" else "an"
    return (meta_get("auto_update") or default) == "an"


def set_auto(on: bool) -> bool:
    from database import meta_set
    meta_set("auto_update", "an" if on else "aus")
    return on


def auto_tick() -> None:
    """Vom Hintergrund-Zeitplan: neue Version auf GitHub? Dann gleich einspielen (Mitteilung kommt danach)."""
    if not auto_enabled() or (_auto["last"] and time.monotonic() - _auto["last"] < AUTO_EVERY):
        return
    _auto["last"] = time.monotonic()
    if _job["running"]:
        return
    if _job.get("error") and _job.get("sha"):          # letzter Versuch ist gescheitert → merken
        if _auto["failed_sha"] != _job["sha"]:
            _auto.update(failed_sha=_job["sha"], failed_at=time.monotonic())
    info = check(force=True)
    latest = info.get("latest")
    if not info.get("update_available") or not latest:
        return
    if latest["sha"] == _auto["failed_sha"] and time.monotonic() - _auto["failed_at"] < AUTO_RETRY_AFTER:
        return
    try:
        start(push=True, auto=True, source="auto")
        log.warning("Automatisches Update auf %s gestartet", latest.get("os") or latest["sha"][:7])
    except RuntimeError as exc:
        log.warning("Automatisches Update nicht gestartet: %s", exc)


def start(push: bool = False, auto: bool = False, source: str = "") -> Dict[str, Any]:
    info = check(force=True)
    if not info["latest"]:
        raise RuntimeError(info["error"] or _tr("Neueste Version unbekannt."))
    with _lock:
        if _job["running"]:
            raise RuntimeError(_tr("Ein Update läuft bereits."))
        _job.update(running=True, log=[], error=None, finished=None, push=push, auto=auto, sha=info["latest"]["sha"],
                    source=source or ("big" if push else "dashboard"))
    threading.Thread(target=_run, args=(info["latest"],), name="myweb-update", daemon=True).start()
    return status()
