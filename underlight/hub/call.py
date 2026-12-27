from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import quote, unquote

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
class Missed:
    """An order that never reached ComfyUI, because it was too busy to take it."""

    order: str = ""
    sheet: str = ""
    anew: bool = False

    def told(self) -> str:
        return quote(json.dumps([self.order, self.sheet, self.anew]))

    @classmethod
    def heard(cls, told: str) -> Missed:
        try:
            order, sheet, anew = json.loads(unquote(told))
            return cls(str(order), str(sheet), bool(anew))
        except (ValueError, TypeError):
            return cls()


@dataclass(frozen=True)
class Call:
    """One call to an operation: who asks, in which language, what they can reach, and how many seconds they will wait. `ai` is the name of the AI program behind a chat, and `who` tells one chat from another. `chat` does so for terminals too, as far as they know it, and `thread` is what the program itself calls the conversation.
    `can_ask`: while ComfyUI is closed, this program itself has a window or a keyboard to ask the person with. `read`: the facts of the question the person said yes to.
    `far`: it comes from another device in the network, which may look and draw."""

    language: str
    door: Door
    places: Places
    comfy: Comfy | None
    agreed: bool = False
    read: dict[str, Any] = field(default_factory=dict)
    patience: float = 45
    ai: str = ""
    talk: Talk = Talk()
    who: str = ""
    can_ask: bool = False
    far: bool = False
    missed: Missed = Missed()
    chat: str = ""
    thread: str = ""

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
