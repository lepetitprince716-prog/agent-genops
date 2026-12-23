from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from . import texts
from .comfy import Comfy
from .places import Places
from .troubles import Repair, Trouble

Door = Literal["chat", "page", "shell"]


@dataclass(frozen=True)
class Call:
    """One call to an operation: who asks, in which language, what they can reach, and how many seconds they will wait. `ai` is the name of the AI program behind a chat."""

    language: str
    door: Door
    places: Places
    comfy: Comfy | None
    agreed: bool = False
    patience: float = 45
    ai: str = ""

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
