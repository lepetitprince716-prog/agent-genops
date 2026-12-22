from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Literal

from . import events, settings, texts
from .call import Call
from .sheets import stamp
from .troubles import Trouble

_changed = threading.Condition()
_asked: dict[str, Request] = {}


@dataclass(frozen=True)
class Request:
    """Something an AI wants to do that only the person may allow. The page asks; a yes runs the operation."""

    id: str
    do: str
    given: dict[str, Any]
    facts: dict[str, Any] = field(default_factory=dict)
    state: Literal["asked", "doing", "yes", "no"] = "asked"
    answer: dict[str, Any] | None = None
    made_at: str = ""

    def told(self, call: Call) -> dict[str, Any]:
        return {**asdict(self), "question": call.say(f"ask.{self.do}", **self.facts), "for_person": self.for_person(call)}

    def for_person(self, call: Call) -> str:
        """The question in the person's own language, for a window or a terminal that shows it to them directly."""
        return texts.say(settings.language(call), f"ask.{self.do}", **self.facts)


def file(call: Call, do: str, given: dict[str, Any], facts: dict[str, Any]) -> Request:
    request = Request(id=f"r-{secrets.token_hex(3)}", do=do, given=given, facts=facts, made_at=stamp())
    _set(request)
    return request


def read(request: str) -> Request:
    if request not in _asked:
        raise Trouble("unknown_request", given=request)
    return _asked[request]


def waiting() -> list[Request]:
    return [request for request in _asked.values() if request.state == "asked"]


def answer(request: str, yes: bool, act: Callable[[Request], dict[str, Any]]) -> Request:
    """Settle a question once, whichever of its windows is answered first. A yes acts, and what came of it is kept."""
    with _changed:
        known = read(request)
        if known.state != "asked":
            raise Trouble("already_answered", given=request)
        _set(replace(known, state="doing"))
    settled = replace(known, state="yes", answer=act(known)) if yes else replace(known, state="no")
    _set(settled)
    return settled


def wait(request: str, seconds: float) -> Request:
    with _changed:
        _changed.wait_for(lambda: read(request).state in ("yes", "no"), seconds)
    return read(request)


def _set(request: Request) -> None:
    with _changed:
        _asked[request.id] = request
        _changed.notify_all()
    events.tell("request", request=asdict(request))
