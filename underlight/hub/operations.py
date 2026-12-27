from __future__ import annotations

import difflib
import errno
import inspect
import logging
import sys
import typing
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from . import command_line, guests, orders, paths, places, requests, settings, terminal, texts
from .call import Answer, Call, Door, Next
from .handed import Handed
from .parsing import parsed, sound
from .troubles import Repair, Trouble

log = logging.getLogger("underlight")

_NAMES = {str: "string", int: "integer", float: "number", bool: "boolean", dict: "object"}
_KINDS = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list}


@dataclass(frozen=True)
class Operation:
    name: str
    about: str
    function: Callable[..., Answer]
    schema: dict[str, Any]
    doors: frozenset[Door]
    writes: bool
    offline: bool
    asks: Callable[..., dict[str, Any] | None] | None
    asks_page: bool = False
    draws: bool = False
    anew: tuple[str, ...] = ()
    far: bool = False


_ASK_ON = ("ask_person", "open_desk", "stop")
"""An AI that does anything else has its answer from somewhere, and its open question to the person is over."""
_FIRST = ("list_cards", "make", "wait", "look", "read_sheet", "draw_again", "stop", "save_as", "open_desk")
_known: dict[str, Operation] = {}


def operation(
    *, doors: Iterable[Door] = ("chat", "page", "shell"), writes: bool = False, offline: bool = False, asks: Callable[..., dict[str, Any] | None] | None = None,
    asks_page: bool = False, draws: bool = False, anew: tuple[str, ...] = (), far: bool | None = None,
) -> Callable:
    """Offer a function through the doors. Its docstring and annotations are what the AI reads.

    `offline`: it works while ComfyUI is closed. `asks`: called with the same arguments, returns the facts for the
    question `ask.<name>` when only the person may allow this, or None when nothing needs asking.
    `asks_page`: what is asked does not stand beside the button on the page, so a click there is no yes yet.
    `draws`: a picture comes of it, so `wait` says when it was refused instead.
    `far`: whether another device in the network may do this. Left out, it may when nothing is asked and nothing but a picture is made.
    `anew`: with one of these arguments and no sheet it begins a sheet of its own; without them it goes on with the last one.
    """

    def register(function: Callable[..., Answer]) -> Callable[..., Answer]:
        name = function.__name__
        if name in _known:
            raise ValueError(f"two operations are called {name}")
        _known[name] = Operation(name, inspect.getdoc(function) or "", function, _schema(function), frozenset(doors), writes, offline, asks, asks_page, draws, anew, asks is None and (draws or not writes if far is None else far))
        return function

    return register


_first: list[Callable[[Call, str, dict[str, Any]], Answer | None]] = []
_last: list[Callable[[Call, str, dict[str, Any], dict[str, Any]], dict[str, Any]]] = []


def before_an_ai(function: Callable[[Call, str, dict[str, Any]], Answer | None]) -> Callable[[Call, str, dict[str, Any]], Answer | None]:
    """Offer a function that hears of every call of an AI before it is done. It may raise a Trouble, or answer in its place."""
    _first.append(function)
    return function


def after_an_ai(function: Callable[[Call, str, dict[str, Any], dict[str, Any]], dict[str, Any]]) -> Callable[[Call, str, dict[str, Any], dict[str, Any]], dict[str, Any]]:
    """Offer a function that hears what came of every call of an AI, and returns the answer with what it adds."""
    _last.append(function)
    return function


cards = Handed("cards")
_loaded: list[bool] = []


def all_loaded() -> None:
    _loaded.append(True)


def here(do: str, given: dict[str, Any]) -> bool:
    """Whether this ComfyUI has the operation, and the card it names. A piece of the pack lacks some. A program that loads only a few parts cannot tell."""
    return not _loaded or do in _known and (not cards or not given.get("card") or cards.there(given["card"]))


def is_card(name: str) -> bool:
    return name not in _known and bool(cards) and cards.there(name)


def withdraw(module: str) -> list[str]:
    """Offer the operations of a module no longer, nor those of the modules inside it. Returns their names."""
    names = [name for name, op in _known.items() if f"{op.function.__module__}.".startswith(f"{module}.")]
    for name in names:
        del _known[name]
    return names


def offered(door: Door) -> list[Operation]:
    """What making a picture takes comes first."""
    known = [op for op in _known.values() if door in op.doors]
    return sorted(known, key=lambda op: _FIRST.index(op.name) if op.name in _FIRST else len(_FIRST))


def offers(name: str) -> bool:
    return name in _known


def takes(name: str, argument: str) -> bool:
    return name in _known and argument in _known[name].schema["properties"]


def draws(name: str) -> bool:
    """Whether a picture comes of it. What nobody knows by this name was meant to do something too."""
    return name not in _known or _known[name].draws


def begins_anew(name: str, given: dict[str, Any]) -> bool:
    return any(given.get(argument) for argument in (_known[name].anew if name in _known else ("idea", "prompt", "file")))


def run(name: str, given: dict[str, Any], call: Call) -> dict[str, Any]:
    if call.missed.order:
        orders.refused(call, call.missed.order, call.missed.sheet, call.missed.anew, Trouble("not_reached").told(call.language))
    said = _answered(name, given, call)
    if call.door == "chat" and not said["ok"]:
        guests.stops(name)
        if draws(name) and isinstance(given, dict):
            orders.refused(call, name, str(given.get("sheet") or ""), begins_anew(name, given), said["trouble"])
    for function in _last if call.door != "page" and isinstance(given, dict) else ():
        try:
            said = function(call, name, given, said)
        except Exception:
            log.exception("could not go on after %s", name)
    return said


def said_by(act: Callable[[], Answer], call: Call) -> dict[str, Any]:
    """The answer of something that no operation asked for, in the shape of all others."""
    try:
        return _in_full(act())
    except Trouble as trouble:
        return {"ok": False, "trouble": trouble.told(call.language)}


def _answered(name: str, given: dict[str, Any], call: Call) -> dict[str, Any]:
    try:
        op = _known.get(name)
        if op is None or call.door not in op.doors:
            raise unknown(name, call.door)
        if not op.offline:
            call.running()
        if not isinstance(given, dict):
            raise Trouble("wrong_argument", argument=name, wanted="object", given=str(given)[:80])
        parsed = _parse(op, given)
        if call.far and (not op.far or paths.whole(parsed)):
            raise Trouble("at_the_computer")
        if call.door == "chat" and not call.agreed and (path := paths.elsewhere(parsed)):
            raise Trouble("on_another_computer", given=path)
        if call.door == "chat":
            guests.comes(call, name, parsed)
        if call.door != "page" and (instead := next(filter(None, (function(call, name, parsed) for function in _first)), None)):
            return _in_full(instead)
        if op.draws and takes(name, "sheet"):
            orders.surely_meant(call, parsed.get("sheet", ""), begins_anew(name, parsed))
        if op.asks and (call.door != "page" or op.asks_page) and not call.agreed and (facts := op.asks(call, **parsed)) is not None:
            if call.comfy is None and not call.can_ask:
                raise Trouble("ask_on_the_desk", Repair("open_desk"), what=call.say(f"ask.{name}", **facts), command=typed(name, parsed))
            request = requests.file(call, name, parsed, facts).told(call)
            asked = {"asked": request["id"], "question": request["question"], "for_person": request["for_person"]}
            guests.stops(name)
            answer = Answer(asked, Next("wait", {"id": request["id"]}, person_decides(call, name)))
        else:
            answer = op.function(call, **parsed)
            if op.writes and name not in _ASK_ON:
                requests.withdraw(call)
            if call.door == "chat" and op.writes and isinstance(answer.result, dict) and answer.result.get("version"):
                guests.made(name, answer.result["sheet"])
                orders.went(call, answer)
            elif op.draws and isinstance(answer.result, dict) and answer.result.get("drawn") is False:
                orders.refused(call, name, parsed.get("sheet", ""), False, None)
        return _in_full(answer)
    except Trouble as trouble:
        return {"ok": False, "trouble": trouble.told(call.language)}
    except Exception as error:
        if isinstance(error, OSError) and error.errno in (errno.ENAMETOOLONG, errno.EINVAL) and (long := next((one for one, value in given.items() if isinstance(value, str) and len(value) > 150), "")):
            return {"ok": False, "trouble": Trouble("wrong_argument", argument=long, wanted="short name", given=f"{given[long][:80]}…").told(call.language)}
        log.exception("operation %s failed", name)
        trouble = Trouble.of_the_disk(error) or Trouble("our_fault", operation=name, detail=f"{type(error).__name__}: {error}")
        return {"ok": False, "trouble": trouble.told(call.language)}


def _in_full(answer: Answer) -> dict[str, Any]:
    following = answer.next and here(answer.next.do, answer.next.given) and {"do": answer.next.do, "with": answer.next.given, "say": answer.next.say}
    return {"ok": True, "result": answer.result, "next": following or None}


def typed(name: str, given: dict[str, Any]) -> str:
    """The whole line for a terminal. Empty when a value holds a sign that one of them would act on. Forward slashes, because bash eats the others."""
    said = command_line.words(_known[name].schema["properties"], given) if name in _known else None
    if said is None:
        return ""
    program, ours = (command_line.quoted(path.as_posix()) for path in (Path(sys.executable), places.PACK / "cli.py"))
    return " ".join([f"& {program}" if program.startswith('"') and terminal.is_powershell() else program, "-s", ours, name, *said])


def person_decides(call: Call, name: str) -> str:
    """Says on which page the question waits. A part with a page of its own names it in its texts as `page.<part>`."""
    op = _known.get(name)
    part = op.function.__module__.removeprefix(f"{__package__.rpartition('.')[0]}.").partition(".")[0] if op else ""
    return call.say("hub.next.person_decides", page=call.say(f"page.{part}" if texts.has(f"page.{part}") else "page.desk"), yes=texts.say(settings.language(call), "desk.yes") if texts.has("desk.yes") else "✓")


def unknown(name: str, door: Door) -> Trouble:
    return Trouble("unknown_operation", given=name, nearest=", ".join(near(name, [op.name for op in offered(door)])))


def near(given: str, known: Iterable[str]) -> list[str]:
    known = list(known)
    return difflib.get_close_matches(given, known, n=3, cutoff=0.3) or known[:3]


def _schema(function: Callable) -> dict[str, Any]:
    hints = typing.get_type_hints(function, include_extras=True)
    parameters = list(inspect.signature(function).parameters.values())[1:]
    return {
        "type": "object",
        "properties": {p.name: _field(hints[p.name], p.default) for p in parameters},
        "required": [p.name for p in parameters if p.default is p.empty],
        "additionalProperties": False,
    }


def _field(hint: Any, default: Any) -> dict[str, Any]:
    origin, inside = typing.get_origin(hint), typing.get_args(hint)
    if origin is Annotated:
        return {**_field(inside[0], default), "description": inside[1]}
    if origin is Literal:
        field: dict[str, Any] = {"type": "string", "enum": list(inside)}
    elif origin is list:
        field = {"type": "array", "items": _field(inside[0], inspect.Parameter.empty)}
    elif origin is dict:
        field = {"type": "object", **({"additionalProperties": {"type": "string"}} if inside[1] is str else {})}
    else:
        field = {"type": _NAMES[hint]}
    if default is not inspect.Parameter.empty and default not in ("", None):
        field["default"] = default
    return field


def _parse(op: Operation, given: dict[str, Any]) -> dict[str, Any]:
    fields = op.schema["properties"]
    given = dict(_as_named(fields, name, value) for name, value in given.items())
    if given.get("version") and "version" not in fields and "sheet" in fields:
        given["sheet"] = f"{str(given.get('sheet') or '').partition('/')[0]}/{given.pop('version')}"
    for name in given:
        if name not in fields:
            raise Trouble("unknown_argument", operation=op.name, given=name, nearest=", ".join(near(name, fields)))
    for name in op.schema["required"]:
        if given.get(name) in (None, ""):
            raise Trouble("argument_missing", operation=op.name, argument=name)
    return {name: _value(name, fields[name], value) for name, value in given.items() if value is not None and (value != "" or fields[name]["type"] == "string")}


def _as_named(fields: dict[str, Any], name: str, value: Any) -> tuple[str, Any]:
    """One for a list of them, or a list of one for the one: an AI remembers `setting` and `settings` as the same."""
    if name in fields:
        return name, value
    if fields.get(f"{name}s", {}).get("type") == "array":
        return f"{name}s", value
    one = name.removesuffix("s")
    return (one, value[0] if isinstance(value, list) and len(value) == 1 else value) if one in fields else (name, value)


def _value(name: str, field: dict[str, Any], given: Any, wanted: str = "") -> Any:
    """`wanted` is what the whole argument should be, for a value inside a list. There 2.5 passes for a whole number, because the operation says better that nothing has this number."""
    kind, called, value = field["type"], _called(field), sound(given)
    if kind == "string" and isinstance(value, (int, float)):
        value = str(value)
    elif kind == "string" and isinstance(value, list) and value and all(type(one) in (int, float) for one in value):
        value = ",".join(map(str, value))
    elif kind != "string" and isinstance(value, str):
        try:
            value = parsed(value)
        except ValueError:
            pass
    if value != [] and _levels(value) == called.count("list") - 1:
        value = [value]
    if not isinstance(value, _KINDS["number" if wanted and kind == "integer" else kind]) or (isinstance(value, bool) and kind != "boolean"):
        raise Trouble("wrong_argument", argument=name, wanted=wanted or called, given=str(given)[:80])
    if "enum" in field and value not in field["enum"]:
        raise Trouble("not_a_choice", argument=name, given=value, choices=", ".join(filter(None, field["enum"])))
    if kind == "object" and "additionalProperties" in field:
        return {key: _value(name, field["additionalProperties"], one) for key, one in value.items()}
    return [_value(name, field["items"], one, wanted or called) for one in value] if kind == "array" else value


def _levels(value: Any) -> int:
    """How many lists lie in one another, to know one thing from a list of them."""
    return 1 + (_levels(value[0]) if value else 0) if isinstance(value, list) else 0


def _called(field: dict[str, Any], many: str = "") -> str:
    return f"list{many} of {_called(field['items'], 's')}" if field["type"] == "array" else f"{field['type']}{many}"


__all__ = ["Answer", "Call", "Repair", "Trouble", "near", "offered", "operation", "run", "takes"]
