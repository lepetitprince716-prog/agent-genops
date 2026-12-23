from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

from . import texts
from .comfy import Comfy
from .places import Places
from .troubles import Repair, Trouble

Door = Literal["chat", "page", "shell"]


@dataclass(frozen=True)
class Talk:
    """The sheet somebody worked on last, and at what time of this process."""

    sheet: str = ""
    at: float = 0

    def told(self) -> str:
        """How long ago it was, because the clocks of two processes do not start together."""
        return f"{self.sheet} {time.monotonic() - self.at:.3f}"

    @classmethod
    def heard(cls, told: str) -> Talk:
        sheet, _, ago = told.partition(" ")
        try:
            return cls(sheet, time.monotonic() - max(float(ago), 0)) if sheet.isalnum() else cls()
        except ValueError:
            return cls()


@dataclass(frozen=True)
class Call:
    """One call to an operation: who asks, in which language, what they can reach, and how many seconds they will wait. `ai` is the name of the AI program behind a chat, and `who` tells one chat from another.
    `can_ask`: while ComfyUI is closed, this program itself has a window or a keyboard to ask the person with."""

    language: str
    door: Door
    places: Places
    comfy: Comfy | None
    agreed: bool = False
    patience: float = 45
    ai: str = ""
    talk: Talk = Talk()
    who: str = ""
    can_ask: bool = False

    def say(self, key: str, **facts: object) -> str:
        return texts.say(self.language, key, **facts)

    def running(self) -> Comfy:
        if self.comfy is None:
            raise Trouble("comfy_not_running", Repair("open_desk"))
        return self.comfy


@dataclass(frozen=True)
class Next:
    do: str
    given: dict[str, Any] = field(default_factory=dict)
    say: str = ""


@dataclass(frozen=True)
class Answer:
    result: dict[str, Any]
    next: Next | None = None
