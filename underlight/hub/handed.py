from __future__ import annotations

from typing import Any

from .troubles import Trouble


class Handed:
    """What a part further up hands down when it loads, so that nobody below has to import it. False while that part is not here."""

    def __init__(self, part: str) -> None:
        self._part, self._giver = part, None

    def bring(self, giver: Any) -> None:
        self._giver = giver

    def __bool__(self) -> bool:
        return self._giver is not None

    def __getattr__(self, name: str) -> Any:
        if self._giver is None:
            raise Trouble("part_missing", part=self._part)
        return getattr(self._giver, name)
