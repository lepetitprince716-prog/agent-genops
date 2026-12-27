from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from ..hub import Next
from .around import Around
from .checks import Wrong


@dataclass(frozen=True)
class Done:
    """What a repair did: the text `doctor.did.<did>` with its facts. `later`: it only shows after a restart, or once
    the new picture is drawn or the download is over."""

    did: str
    facts: dict[str, Any] = field(default_factory=dict)
    next: Next | None = None
    later: Literal["", "start", "restart", "drawing", "downloading"] = ""
    result: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Mend:
    work: Callable[[Around, Wrong], Done]
    asks: bool


_mends: dict[str, Mend] = {}


def mends(*codes: str, asks: bool = False) -> Callable:
    """The repair for these troubles. `asks`: the person is asked first, with the text `ask.repair.<code>`."""

    def register(work: Callable[[Around, Wrong], Done]) -> Callable[[Around, Wrong], Done]:
        for code in codes:
            if code in _mends:
                raise ValueError(f"{code} has two repairs")
            _mends[code] = Mend(work, asks)
        return work

    return register


def mend_for(code: str) -> Mend | None:
    return _mends.get(code)
