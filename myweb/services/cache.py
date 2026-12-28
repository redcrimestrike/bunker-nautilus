"""Winziger Zwischenspeicher, damit externe Dienste nicht bei jedem Seitenaufruf abgefragt werden."""
import contextvars
import logging
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional

log = logging.getLogger("myweb")

# Wird von services.power gesetzt: im Notfall (Brutales Kühlen) nichts Neues laden,
# sondern die letzten bekannten Werte zeigen.
FREEZE_CHECK: Optional[Callable[[], bool]] = None

FIRST_WAIT = 3.0        # so lange wartet das Dashboard höchstens auf den allerersten Stand eines Dienstes (Sekunden)

# Im Dashboard: lieber sofort den letzten Stand zeigen und im Hintergrund nachladen,
# statt die Seite auf langsame Dienste (Mail, Wetter) warten zu lassen.
_prefer_stale = contextvars.ContextVar("prefer_stale", default=False)


@contextmanager
def prefer_stale() -> Iterator[None]:
    token = _prefer_stale.set(True)
    try:
        yield
    finally:
        _prefer_stale.reset(token)


class TTLCache:
    def __init__(self, ttl_seconds: int, loader: Callable[[], Any], name: str = ""):
        self.name = name or getattr(loader, "__module__", "?")
        self.ttl = ttl_seconds
        self.loader = loader
        self._lock = threading.Lock()
        self._value: Any = None
        self._loaded_at = 0.0
        self._attempted = False
        self._refreshing = False
        self._worker: Optional[threading.Thread] = None
        self.error: Optional[str] = None

    def _fresh(self) -> bool:
        return self._attempted and time.monotonic() - self._loaded_at < self.ttl

    def _refresh_in_background(self) -> None:
        if self._refreshing:
            return
        self._refreshing = True

        def run() -> None:
            try:
                with self._lock:
                    if not self._fresh():
                        self._load()
            finally:
                self._refreshing = False

        self._worker = threading.Thread(target=run, name=f"cache-{self.name}", daemon=True)
        self._worker.start()

    def _load(self) -> None:
        try:
            self._value = self.loader()
            self.error = None
        except Exception as exc:  # Netzwerk, Login, Parsing …
            self.error = f"{type(exc).__name__}: {exc}"
            log.warning("Laden fehlgeschlagen (%s): %s", self.name, self.error)
        # Auch nach einem Fehler erst nach Ablauf der TTL erneut versuchen.
        self._loaded_at = time.monotonic()
        self._attempted = True

    def clear(self) -> None:
        """Verwerfen – der nächste Abruf lädt neu."""
        self._value, self._attempted = None, False

    def get(self) -> Any:
        """Liefert frische Daten; schlägt das Laden fehl, die letzten bekannten (oder None)."""
        if _prefer_stale.get() and not self._fresh() and not (FREEZE_CHECK and FREEZE_CHECK()):
            self._refresh_in_background()
            worker = self._worker
            if self._value is None and worker:      # noch gar nichts da (frisch gestartet): kurz warten, aber die
                worker.join(FIRST_WAIT)             # Seite nicht blockieren, wenn z. B. das Internet weg ist
                if worker.is_alive() and self._value is None and not self.error:
                    from services.i18n import t   # hier importiert: vermeidet Zirkelbezug
                    self.error = t("wird noch geladen – gleich noch einmal öffnen")
            return self._value
        with self._lock:
            if self._fresh():
                return self._value
            if self._attempted and FREEZE_CHECK and FREEZE_CHECK():
                return self._value
            self._load()
            return self._value
