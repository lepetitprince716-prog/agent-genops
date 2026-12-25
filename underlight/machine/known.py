from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class Known(Generic[T]):
    """For what takes long to look at. Whoever asks hears what was seen last, and once that is older than `seconds` there is a new look on the side. Only the first look is waited for."""

    def __init__(self, look: Callable[[], T], seconds: float) -> None:
        self._look, self._seconds = look, seconds
        self._seen: tuple[float, T] | None = None
        self._looking = threading.Lock()

    def __call__(self) -> T:
        seen = self._seen
        if seen is None:
            with self._looking:
                seen = self._seen = self._seen or self._anew()
        elif time.monotonic() - seen[0] >= self._seconds and self._looking.acquire(blocking=False):
            threading.Thread(target=self._on_the_side, name="underlight looks anew", daemon=True).start()
        return seen[1]

    def forget(self) -> None:
        self._seen = None

    def _anew(self) -> tuple[float, T]:
        return time.monotonic(), self._look()

    def _on_the_side(self) -> None:
        try:
            self._seen = self._anew()
        finally:
            self._looking.release()
