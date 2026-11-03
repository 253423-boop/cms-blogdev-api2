import threading
from collections.abc import Callable


class LeaseLostError(RuntimeError):
    """The current worker no longer owns the fenced lease."""


class LeaseHeartbeat:
    """Renews a lease while an external build or HTTP call is in progress."""

    def __init__(self, renew: Callable[[], bool], lease_seconds: int):
        self._renew = renew
        self._interval = max(1, lease_seconds // 3)
        self._stop = threading.Event()
        self._lost = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_args):
        self._stop.set()
        self._thread.join(timeout=self._interval + 1)
        self.ensure_owned()

    def ensure_owned(self) -> None:
        if self._lost.is_set():
            raise LeaseLostError("El lease fue perdido durante una operación externa.")

    def _run(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                if not self._renew():
                    self._lost.set()
                    return
            except Exception:
                self._lost.set()
                return
