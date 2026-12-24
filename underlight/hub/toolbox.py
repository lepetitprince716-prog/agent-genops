"""The few tools a chat program sees, and how the rest of what the chat may do is reached through two of them.

Every client pays for the list in every conversation, so it stays below twelve tools and 2000 tokens. An operation that is offered
to the chat and is not named in `_ALONE` is a step of `do_more`, or of `read_more` when it changes nothing. Nothing else has to be written down.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from . import operations
from .call import Door
from .operations import Operation
from .parsing import parsed
from .places import PACK
from .plain_words import WORDS

_ALONE = ("list_cards", "make", "wait", "look", "read_sheet", "mark_place", "find_things", "save_as", "open_desk", "check_computer")
JOBS = {"training": ("training", ("list_trainings", "train_status")), "node_packs": ("packs", ("list_packs",)), "stage": ("stage", ("see_stage",)), "solid": ("solid", ()), "own_cards": ("workshop", ("list_own_cards",)), "people": ("cast", ("list_cast",))}
JOBS = {name: job for name, job in JOBS.items() if (PACK / job[0]).is_dir()}
"""Work in several steps: the part whose operations are its steps, and what is read first to say how it stands."""
_ASKED_FIRST = {
    "training": "about training a style or character of the person's own (a LoRA), also how a running one is doing",
    "node_packs": "when ComfyUI should do something it cannot do yet (node_packs)",
    "own_cards": "when a workflow they found, or what they just did, should become a card (own_cards)",
}
_ORDER = ("train_pictures", "train_check", "train_words", "train_run", "train_compare", "train_keep")
_ASKS = {
    "how_to_remove": r"\b(?:remov|uninstall|delet|get(?:ting)? rid|clean)|\btak\w* .*\b(?:out|away|off)\b|卸[载載]|[删刪]除?|移除|不要了|アンインストール|削除|삭제|제거",
    "may_sell": r"licen[cs]e|\bterms\b|copyright|commercial|\bs(?:ell|old|elling)\b|\bprint|版[权權]|商用|[授許]权|授權|許可|[条條]款|卖|賣|販売|판매|라이선스|상업",
}
"""What people ask about in words that name no step, and the reading step that answers it."""
_WRONG_WORDS = ("argument_missing", "unknown_argument", "wrong_argument", "not_a_choice")

Answer = dict[str, Any]
Do = Callable[[str, dict[str, Any]], Answer]


def tools() -> list[Operation]:
    known = _known()
    return [*(known[name] for name in _ALONE if name in known), _read_more(), _do_more()]


def meant(tool: str, given: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The operation behind a call. What belongs into `with` may also stand beside it: some models leave the wrapping out."""
    if tool not in ("read_more", "do_more"):
        return tool, given
    if operations.is_card(what := str(given.get("what") or "")):
        return "list_cards", {"card": what}
    inside = given.get("with") or {}
    if isinstance(inside, str):
        try:
            inside = parsed(inside)
        except ValueError:
            pass
    beside = {name: value for name, value in given.items() if name not in ("what", "with")}
    return str(given.get("what") or ""), {**beside, **(inside if isinstance(inside, dict) else {"with": inside})}


def spelled(door: Door, do: str, given: dict[str, Any]) -> str:
    """How this door calls an operation. Nothing when it cannot, so that nobody looks for a tool that is not there."""
    op = next((op for op in operations.offered(door) if op.name == do), None)
    if op is None:
        return ""
    if door == "shell":
        return operations.typed(do, given)
    if door != "chat" or do in _ALONE:
        return f"{do}({', '.join(f'{name}={_json(value)}' for name, value in given.items())})"
    return f"{'do_more' if op.writes else 'read_more'}(what={_json(do)}{f', with={_json(given)}' if given else ''})"


def read(what: str, given: dict[str, Any], do: Do) -> tuple[Answer, str]:
    """What `read_more` answers: how a job stands and its steps, how one step is called, or what a reading step finds."""
    known = _known()
    what = _named(what)

    if what.lower() in WORDS:
        return do("explain", {"word": what.lower()}), ""
    if what in JOBS:
        part, first = JOBS[what]
        return _standing([known[name] for name in first if name in known], given, do), _steps(part)
    if what in known and known[what].writes:
        return {"ok": True, "result": {}, "next": None}, how(what)
    if what not in known:  # asked here, because an order that nobody knows counts as refused
        return {"ok": False, "trouble": operations.unknown(what, "chat").told("en")}, ""
    return do(what, given), ""


def _named(what: str) -> str:
    """The step that answers a question put in words, when nothing is called so."""
    if what in _known() or what in JOBS or what.lower() in WORDS:
        return what
    asked = what[:200].replace("_", " ")
    return next((step for step, words in _ASKS.items() if step in _known() and re.search(words, asked, re.I)), what)


def after(tool: str, did: str, answer: Answer) -> str:
    """What an AI has to know about the step that comes next, because the list of tools does not tell it."""
    if not answer["ok"]:
        if tool in ("read_more", "do_more") and answer["trouble"]["code"] in _WRONG_WORDS:
            return how(did)
        return next((how(way["do"]) for way in answer["trouble"]["repairs"] if way["do"] in _known() and not {*_known()[way["do"]].schema["required"]} <= {*way["with"]}), "")
    following = (answer["next"] or {}).get("do", "")
    return how(following) if following != did else ""


def how(name: str) -> str:
    op = _known().get(name)
    if op is None or name in _ALONE:
        return ""
    return "\n".join([f"HOW {name}: {op.about}", *(f"- {field} ({_kind(op, field)}): {told.get('description', '')}" for field, told in op.schema["properties"].items())])


def _standing(first: list[Operation], given: dict[str, Any], do: Do) -> Answer:
    known, result, answer = _known(), {}, {"ok": True, "result": {}, "next": None}
    for op in first:
        answer = do(op.name, {name: value for name, value in given.items() if name in op.schema["properties"]})
        if not answer["ok"]:
            return answer
        result |= {name: "none yet" if value == [] and name == "trainings" else value for name, value in answer["result"].items()}
        following = (answer["next"] or {}).get("do")
        if following in known and known[following].writes:
            break
    return {**answer, "result": result}


def _steps(part: str) -> str:
    steps = [op for op in _known().values() if op.writes and _part(op) == part]
    steps.sort(key=lambda op: _ORDER.index(op.name) if op.name in _ORDER else len(_ORDER))
    return "\n".join(["STEPS of do_more; read_more with the name of one says how it is called:", *(f"- {op.name}({', '.join(op.schema['properties'])}): {op.about.split('. ')[0].rstrip('.')}." for op in steps)])


def _kind(op: Operation, field: str) -> str:
    told = op.schema["properties"][field]
    kind = f"one of {', '.join(told['enum'])}" if "enum" in told else f"list of {told['items']['type']}s" if told["type"] == "array" else told["type"]
    return kind + (", needed" if field in op.schema["required"] else f", else {_json(told['default'])}" if told.get("default") not in (None, [], {}) else "")


def _known() -> dict[str, Operation]:
    return {op.name: op for op in operations.offered("chat")}


def _part(op: Operation) -> str:
    return op.function.__module__.split(".")[1]


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def steps_alone() -> list[str]:
    """The steps that belong to no job. Those of a job are told by `read_more`, so that the list does not grow with every job."""
    return [op.name for op in _known().values() if op.writes and op.name not in _ALONE and _part(op) not in {part for part, _ in JOBS.values()}]


def _read_more() -> Operation:
    first = [when for job, when in _ASKED_FIRST.items() if job in JOBS]
    about = "How a longer job stands and what its steps are." + (f" Ask here first {', '.join(first[:-1])}{', and ' if first[1:] else ''}{first[-1]}." if first else "")
    jobs = [job for job in ("training", "node_packs", "own_cards", "people") if job in JOBS]
    return _tool("read_more", about, {
        "what": {"type": "string", "description": f"{', '.join([*jobs, 'or a step'])}, to see how to call it; {'licences: what may be sold; ' if 'may_sell' in _known() else ''}CFG, sampler, LoRA."},
        "with": {"type": "object", "description": "What it takes, by name." + (' For node_packs: {"find": "what the person wants to do, in English"}.' if "node_packs" in JOBS else "")},
    }, writes=False)


def _do_more() -> Operation:
    about = (
        "Do what no other tool here does. turn_values(settings, rulers) lays out rulers for a person to turn by hand, try_values(setting, values) draws up to five side by side, pick_one(number) goes on with one, "
        f"give_back(settings) frees what the person held, draw_again draws what was lost{', bring_picture(file) takes one from a file' if 'bring_picture' in _known() else ''}. NEXT and REPAIR say when and how."
    )
    return _tool("do_more", about, {
        "what": {"type": "string", "description": f"One of {', '.join(steps_alone())}" + (f"; or a step read_more names for {', '.join(JOBS)}." if JOBS else ".")},
        "with": {"type": "object", "description": 'What the step takes, by name: {"setting": "cfg", "values": [2, 3, 4]} for try_values.'},
    }, writes=True)


def _tool(name: str, about: str, fields: dict[str, Any], writes: bool) -> Operation:
    schema = {"type": "object", "properties": fields, "required": ["what"], "additionalProperties": True}
    return Operation(name, about, _not_run, schema, frozenset(("chat",)), writes, True, None)


def _not_run(*_: Any) -> Any:
    raise AssertionError("the chat door does the operation that is meant")
