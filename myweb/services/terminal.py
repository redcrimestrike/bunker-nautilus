"""Dauerhafte Shell-Sitzung für das Web-Terminal.

Die Shell läuft in einem Pseudo-Terminal (pty) als derselbe Benutzer wie Bunker Nautilus.
Sie überlebt Seitenwechsel: beim erneuten Verbinden wird der letzte Bildschirminhalt
wieder angezeigt ("bereits verbunden"). Nur Standardbibliothek.
"""
import asyncio
import fcntl
import logging
import os
import pty
import pwd
import secrets
import signal
import struct
import termios
import time
from typing import Dict, Optional, Set

log = logging.getLogger("myweb")

BUFFER_BYTES = 200_000   # so viel Verlauf wird beim Wiederverbinden nachgeladen
TOKEN_SECONDS = 60
IDLE_STOP_SECONDS = 2 * 3600   # ohne offenes Fenster endet die Shell nach 2 Std – ein vergessenes
                               # "top" oder "journalctl -f" heizt den Pi sonst tagelang


class TerminalSession:
    def __init__(self) -> None:
        self.pid: Optional[int] = None
        self.fd: Optional[int] = None
        self.buffer = bytearray()
        self.clients: Set[asyncio.Queue] = set()
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    @property
    def alive(self) -> bool:
        return self.fd is not None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        user = pwd.getpwuid(os.getuid())
        shell = user.pw_shell if user.pw_shell and os.path.exists(user.pw_shell) else "/bin/bash"
        # Zugangsdaten aus der .env gehören nicht in die Umgebung der Shell.
        env = {k: v for k, v in os.environ.items() if not k.startswith("MYWEB_")}
        env.update(TERM="xterm-256color", HOME=user.pw_dir, USER=user.pw_name,
                   LOGNAME=user.pw_name, SHELL=shell)
        env.setdefault("LANG", "C.UTF-8")

        pid, fd = pty.fork()
        if pid == 0:  # Kindprozess: wird zur Shell
            try:
                os.chdir(user.pw_dir)
                os.execvpe(shell, [shell, "-l"], env)
            finally:
                os._exit(1)

        self.pid, self.fd, self.loop = pid, fd, loop
        self.buffer.clear()
        os.set_blocking(fd, False)
        loop.add_reader(fd, self._on_output)
        log.warning("Terminal-Sitzung gestartet (PID %s)", pid)

    def _on_output(self) -> None:
        try:
            data = os.read(self.fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self._closed()
            return
        self.buffer += data
        if len(self.buffer) > BUFFER_BYTES:
            del self.buffer[: len(self.buffer) - BUFFER_BYTES]
        for queue in self.clients:
            queue.put_nowait(data)

    def _closed(self) -> None:
        if self.fd is None:
            return
        self.loop.remove_reader(self.fd)
        try:
            os.close(self.fd)
        except OSError:
            pass
        self._reap(self.pid)
        self.fd = self.pid = None
        for queue in self.clients:
            queue.put_nowait(b"\r\n\x1b[33m[Sitzung beendet - \"Neue Sitzung\" startet eine neue]\x1b[0m\r\n")
            queue.put_nowait(None)
        log.warning("Terminal-Sitzung beendet")

    def _reap(self, pid: int, tries: int = 5) -> None:
        """Beendeten Shell-Prozess aufräumen (keine Zombie-Prozesse)."""
        try:
            done, _ = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            return
        if not done and tries > 0:
            self.loop.call_later(1, self._reap, pid, tries - 1)

    def write(self, data: str) -> None:
        if self.fd is not None:
            os.write(self.fd, data.encode())

    def resize(self, cols: int, rows: int) -> None:
        if self.fd is not None and 0 < cols < 1000 and 0 < rows < 1000:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def stop(self) -> None:
        """Shell beenden. Muss im Event-Loop laufen (wie das Lesen der Ausgabe)."""
        pid = self.pid
        if pid is None:
            return
        try:
            os.killpg(pid, signal.SIGHUP)
        except ProcessLookupError:
            pass
        self._closed()

        def force_kill() -> None:  # falls ein Programm SIGHUP ignoriert
            try:
                os.killpg(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

        self.loop.call_later(1, force_kill)

    def attach(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        if self.buffer:
            queue.put_nowait(bytes(self.buffer))
        self.clients.add(queue)
        return queue

    def detach(self, queue: asyncio.Queue) -> None:
        self.clients.discard(queue)
        if not self.clients and self.loop is not None and self.alive:
            pid = self.pid
            self.detached_at = time.monotonic()
            self.loop.call_later(IDLE_STOP_SECONDS, self._stop_if_idle, pid)

    def _stop_if_idle(self, pid: Optional[int]) -> None:
        if (self.alive and self.pid == pid and not self.clients
                and time.monotonic() - getattr(self, "detached_at", 0) >= IDLE_STOP_SECONDS * 0.99):
            log.warning("Terminal-Sitzung nach 2 Std ohne Fenster beendet")
            self.stop()


session = TerminalSession()

# Einmal-Schlüssel für die WebSocket-Verbindung. Die holt sich nur die (passwortgeschützte)
# Terminal-Seite – fremde Webseiten kommen so nicht an die Shell.
_tokens: Dict[str, float] = {}


def new_token() -> str:
    now = time.monotonic()
    for token, expires in list(_tokens.items()):
        if expires < now:
            del _tokens[token]
    token = secrets.token_urlsafe(24)
    _tokens[token] = now + TOKEN_SECONDS
    return token


def use_token(token: str) -> bool:
    expires = _tokens.pop(token, None)
    return expires is not None and expires >= time.monotonic()


# ---------- Einzelner Befehl ohne Fenster (für den Kurzbefehl „BIG POST“) ----------

import re as _re
import subprocess as _subprocess
from services.i18n import t as _tr

_ANSI = _re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")
RUN_TIMEOUT = 60
RUN_MAX_CHARS = 3500


def run_once(command: str, timeout: int = RUN_TIMEOUT) -> str:
    """Befehl in einer eigenen Shell ausführen und die Ausgabe als Text liefern (höchstens 60 s)."""
    user = pwd.getpwuid(os.getuid())
    env = {k: v for k, v in os.environ.items() if not k.startswith("MYWEB_")}
    env.update(HOME=user.pw_dir, USER=user.pw_name, LOGNAME=user.pw_name, TERM="dumb", LANG=env.get("LANG", "C.UTF-8"))
    started = time.monotonic()
    try:
        proc = _subprocess.run(["/bin/bash", "-lc", command], cwd=user.pw_dir, env=env, stdin=_subprocess.DEVNULL,
                               stdout=_subprocess.PIPE, stderr=_subprocess.STDOUT, timeout=timeout, start_new_session=True)
    except _subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode(errors="replace")
        return _trim(out) + _tr("\n⏱️ Abgebrochen nach {timeout} s – für Langes bitte das Nautilus-Terminal nehmen.", timeout=timeout)
    out = _trim(proc.stdout.decode(errors="replace"))
    took = time.monotonic() - started
    foot = "✅ fertig" if proc.returncode == 0 else f"⚠️ Exit-Code {proc.returncode}"
    if "sudo" in command and "password" in out.lower():
        foot += _tr(" – sudo fragt nach dem Passwort; das geht nur im Nautilus-Terminal.")
    return (out or _tr("(keine Ausgabe)")) + f"\n{foot} ({took:.1f} s)"


def _trim(text: str) -> str:
    text = _ANSI.sub("", text).strip()
    if len(text) > RUN_MAX_CHARS:
        text = _tr("… (gekürzt)\n") + text[-RUN_MAX_CHARS:]
    return text
