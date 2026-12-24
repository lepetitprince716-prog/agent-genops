from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from . import events, places, settings, texts
from .call import Call
from .sheets import stamp
from .troubles import Trouble

_KEPT = 20
COMES_TRUE = {"restarting": "restarted", "closing": "closed"}
"""What a yes that ends ComfyUI answers, and what it is called once ComfyUI has ended."""
_changed = threading.Condition()
_asked: dict[str, Request] = {}


@dataclass(frozen=True)
class Request:
    """Something an AI wants to do that only the person may allow: the page asks, and a yes runs the operation.

    With `choices` it is a question of the AI itself: `[{"words", "sheet", "version"}]`, each with a picture where it names one. Nothing runs then; what the person took is the answer.
    """

    id: str
    do: str
    given: dict[str, Any]
    facts: dict[str, Any] = field(default_factory=dict)
    state: Literal["asked", "doing", "yes", "no"] = "asked"
    answer: dict[str, Any] | None = None
    made_at: str = ""
    choices: list[dict[str, str]] | None = None
    who: str = ""
    chat: str = ""

    def told(self, call: Call) -> dict[str, Any]:
        return {**asdict(self), "question": call.say(f"ask.{self.do}", **self.facts), "for_person": self.for_person(call)}

    def for_person(self, call: Call) -> str:
        """The question in the person's own language, for a window or a terminal that shows it to them directly."""
        return texts.say(settings.language(call), f"ask.{self.do}", **self.facts)


def file(call: Call, do: str, given: dict[str, Any], facts: dict[str, Any], choices: list[dict[str, str]] | None = None) -> Request:
    """Asked again, a question stays the same one and tells what is true now."""
    with _changed:
        known = next((request for request in waiting() if request.do == do and _the_same(request, given, facts)), None)
        if known and (known.given, known.facts) == (given, facts):
            return known
        request = replace(known, given={**known.given, **given}, facts=facts) if known else Request(id=f"r-{secrets.token_hex(3)}", do=do, given=given, facts=facts, made_at=stamp(), choices=choices, who=call.ai, chat=call.who)
        _set(request)
    return request


def _the_same(asked: Request, given: dict[str, Any], facts: dict[str, Any]) -> bool:
    """The person reads the facts. Two calls that read alike and contradict each other nowhere are one question."""
    return asked.given == given or asked.facts == facts and all(asked.given[name] == given[name] for name in asked.given.keys() & given.keys())


def read(request: str) -> Request:
    if request not in _asked:
        raise Trouble("unknown_request", given=request)
    return _asked[request]


def is_known(request: str) -> bool:
    return request in _asked


def waiting() -> list[Request]:
    return [request for request in _asked.values() if request.state == "asked"]


def open_of(call: Call) -> Request | None:
    """The question this chat put to the person last, while nobody has answered it."""
    return next((request for request in reversed(waiting()) if request.choices is not None and (request.who, request.chat) == (call.ai, call.who)), None) if call.door == "chat" else None


def withdraw(call: Call) -> None:
    """The AI goes on without the answer to its own question, so nobody is asked any more."""
    with _changed:
        while asked := open_of(call):
            _set(replace(asked, state="no"))


def answer(request: str, yes: bool, act: Callable[[Request], dict[str, Any]], here: places.Places | None = None) -> Request:
    """Settle a question once, whichever of its windows is answered first. A yes acts, and what came of it is kept.
    `here` keeps it on disk too: a yes may close the ComfyUI that everybody asks."""
    with _changed:
        known = read(request)
        if known.state != "asked":
            raise Trouble("already_answered", given=request)
        _set(replace(known, state="doing"))
    settled = replace(known, state="yes", answer=act(known)) if yes else replace(known, state="no")
    if here:
        with _changed:
            told = [asdict(one) for one in _asked.values() if one.state in ("yes", "no") and one.id != request]
            places.write(_file(here), json.dumps([*told, asdict(settled)][-_KEPT:], ensure_ascii=False))
    _set(settled)
    return settled


def kept(here: places.Places) -> dict[str, Request]:
    """What was settled before ComfyUI closed."""
    try:
        return {told["id"]: Request(**told) for told in places.read(_file(here))}
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def bring_back(here: places.Places) -> None:
    """At the start of ComfyUI."""
    for request in kept(here).values():
        _asked.setdefault(request.id, come_true(request))


def come_true(request: Request) -> Request:
    if not (request.answer and request.answer["ok"]):
        return request
    result = {COMES_TRUE.get(name, name): value for name, value in request.answer["result"].items()}
    return replace(request, answer={"ok": True, "result": result, "next": None if result.get("restarted") else request.answer["next"]})


def wait(request: str, seconds: float) -> Request:
    with _changed:
        _changed.wait_for(lambda: read(request).state in ("yes", "no"), seconds)
    return read(request)


def _file(here: places.Places) -> Path:
    return here.data / "answers.json"


def _set(request: Request) -> None:
    with _changed:
        _asked[request.id] = request
        _changed.notify_all()
    events.tell("request", request=asdict(request))
