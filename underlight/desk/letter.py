from __future__ import annotations

import secrets
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any, Literal

from ..cards import drawing, shelf, takes, turning
from ..hub import Answer, Call, Trouble, errands, operation, sheets
from ..models import suits
from . import reading

_LANGUAGES = {"en": "English", "zh-Hans": "Simplified Chinese", "zh-Hant": "Traditional Chinese as written in Taiwan", "ja": "Japanese", "ko": "Korean"}
_ASKED = ("PROMPT: the finished words for the model", "NAME: the new value (one line")
_FEW = 8
"""More lines than this are an answer, even when it ends with a question."""
_PICTURE = "\nWhat it begins with comes along as a picture. If you see none in this chat, ask me for it before you write.\n"
_VIEWS = """VIEW {number}: {what}
"""
_READINGS = ("all the words once more, near to the first: the same place, light and moment, only seen from elsewhere or in another pose", "all the words once more, in another light or at another hour", "all the words once more, far from the others: from another place to stand, and above variety 80 the moment before or after (it stands at {variety})")
Kind = Literal["imagine", "tune"]


@operation(doors=("page",))
def write_letter(
    call: Call,
    idea: Annotated[str, "The person's words."] = "",
    card: Annotated[str, "Which card."] = "text_to_picture",
    model: Annotated[str, "Empty takes the one that suits this computer."] = "",
    sheet: Annotated[str, "The sheet it is for."] = "",
    kind: Annotated[Kind, "imagine: words for a picture. tune: values for the picture on the sheet."] = "imagine",
    settings: Annotated[dict[str, Any], "Only what the person set by hand."] = {},
    ask: Annotated[str, "The request it carries. With it whoever can reach this computer answers without pasting."] = "",
) -> Answer:
    """What the person copies into the chat of an AI that cannot reach the desk."""
    if kind == "tune":
        letter = _about_values(call, sheet)
    elif idea.strip():
        letter = _about_words(call, idea, card, model, sheet, settings)
    else:
        raise Trouble("argument_missing", operation="write_letter", argument="idea")
    back = _file("way_back").format(address=call.running().url, ask=ask, chat=f"l-{secrets.token_hex(4)}") if ask and not call.far else ""
    return Answer({"letter": letter.strip() + "\n" + back})


def _about_words(call: Call, idea: str, card: str, model: str, sheet: str, settings: dict[str, Any]) -> str:
    chosen = shelf.card(card)
    choice = chosen.choice(model) if model else suits(call, chosen.choices)
    told = shelf.told(replace(call, language="en"), chosen)
    entry = next(m for m in told["models"] if m["id"] == choice.id)
    paper = sheets.read(call, sheet) if sheet else None
    paper = paper if paper and paper.now else None
    others = reading.other_pictures(call, chosen, settings, paper.version() if paper else None)
    return _file("letter").format(
        idea=idea.strip(), picture=_PICTURE if takes.needs_sheet(chosen.takes) else "", card=told["name"], line=told["line"], model=entry["name"], writing="\n\n".join(filter(None, (chosen.how(paper), reading.parts_of(choice.advice)[0]))),
        views="".join(_VIEWS.format(number=number, what=what.format(variety=others.variety)) for number, what in enumerate(_READINGS, 2)) if others else "",
        language=_LANGUAGES[call.language], settings="\n".join(_setting(control) for control in chosen.controls if control.options and choice.id in (control.only_for or [choice.id])),
    )


def _about_values(call: Call, sheet: str) -> str:
    values, top = reading.values_on(call, sheet), sheets.read(call, sheet).version()
    english = shelf.told(replace(call, language="en"), values.card)
    return _file("tune").format(
        idea=top.idea, card=english["name"], model=next((one["name"] for one in english["models"] if one["id"] == values.model), values.model), prompt=top.prompt or top.idea,
        held=f"\nI set these myself, leave them as they are: {values.held}\n" if values.held else "", values="\n".join(filter(None, (*values.lines(), "\n" + about if (about := reading.parts_of(values.card.choice(values.model).advice)[1]) else ""))), language=_LANGUAGES[call.language],
    )


@operation(doors=("page",), writes=True, far=True)
def take_answer(
    call: Call,
    answer: Annotated[str, "What the person's AI wrote back."],
    idea: Annotated[str, "The person's words."] = "",
    card: Annotated[str, "Which card."] = "text_to_picture",
    model: Annotated[str, "Only when the person chose one."] = "",
    written_for: Annotated[str, "The model whose letter this answers."] = "",
    settings: Annotated[dict[str, Any], "Only what the person set by hand."] = {},
    sheet: Annotated[str, "Put it on this sheet. Empty starts a new one."] = "",
    kind: Annotated[Kind, "Which letter it answers."] = "imagine",
    ask: Annotated[str, "The request it answers, from whoever sends it without the page."] = "",
) -> Answer:
    """Draw from the answer of the person's AI, or set the values in it."""
    if ask:
        errands.still_wanted(call, "", "", ask)
        its = errands.read(ask)
        if its.state not in errands.OPEN:
            raise Trouble("ask_is_answered")
        idea, card, model, settings, sheet, kind = its.idea, its.card or card, its.model, its.settings, its.sheet, "tune" if its.kind == "tune" else "imagine"
    if kind == "tune":
        return _tune(call, answer, sheet)
    if not idea.strip():
        raise Trouble("argument_missing", operation="take_answer", argument="idea")
    read = _read(answer, shelf.card(card))
    read["written_by"] = read["written_by"] or call.say("desk.my_ai")
    given = {"idea": idea, "card": card, "model": model or written_for, "sheet": sheet, **read, "settings": {**read["settings"], **settings}}
    drawn = drawing.draw(call, given, (*settings, *(["model"] if model else [])), as_usual=True)
    errands.came(call, drawn.result.get("sheet", ""), drawn.result.get("version", ""), read["added"], read["written_by"])
    return drawn


def _tune(call: Call, answer: str, sheet: str) -> Answer:
    read = _read_values(call, answer, sheet)
    told = turning.turn_values(call, read["settings"], read["why"], sheet=sheet, written_by=read["written_by"]).result
    top = sheets.read(call, told["sheet"]).version()
    errands.came(call, told["sheet"], top.id, read["why"], read["written_by"])
    return Answer({"sheet": told["sheet"], "version": top.id, "turned": top.turned, "why": read["why"], "written_by": read["written_by"]})


@operation(doors=("page",))
def read_answer(
    call: Call,
    answer: Annotated[str, "What the person's AI wrote back."],
    card: Annotated[str, "Which card."] = "text_to_picture",
    kind: Annotated[Kind, "Which letter it answers."] = "imagine",
    sheet: Annotated[str, "For values: the sheet they are for."] = "",
) -> Answer:
    """The prompt and the settings in the answer of the person's AI. Nothing is drawn."""
    if kind == "tune":
        return Answer(_read_values(call, answer, sheet))
    read = _read(answer, shelf.card(card))
    return Answer({**read, "written_by": read["written_by"] or call.say("desk.my_ai")})


def _read_values(call: Call, answer: str, sheet: str) -> dict[str, Any]:
    if any(line in answer for line in _ASKED):
        raise Trouble("answer_is_the_letter")
    read = reading.tuned(answer, reading.values_on(call, sheet))
    if not read["settings"]:
        raise Trouble("answer_asks" if _asks(answer) else "answer_no_values")
    return {**read, "written_by": read["written_by"] or call.say("desk.my_ai")}


def _read(answer: str, card: shelf.Card) -> dict[str, Any]:
    if any(line in answer for line in _ASKED):
        raise Trouble("answer_is_the_letter")
    read = parsed(answer, card)
    if not read["prompt"]:
        raise Trouble("answer_empty")
    if _asks(answer):
        raise Trouble("answer_asks")
    return read


def _asks(answer: str) -> bool:
    """The letter lets an AI ask back. A question without a label, and little beside it, is no picture."""
    lines = [line.strip("* ") for line in answer.splitlines() if line.strip()]
    return bool(lines) and len(lines) <= _FEW and lines[-1].endswith(("?", "？")) and "prompt" not in reading.said(answer, ["prompt"])


def parsed(answer: str, card: shelf.Card) -> dict[str, Any]:
    options = {control.id: control.options for control in card.controls if control.options}
    said = reading.said(answer, ("prompt", "added", "by", "views", *options))
    words = {name: said.get(name, "").rstrip("* ").lower() for name in options}
    return {
        "prompt": said.get("prompt", "" if len(said) > 1 else said.get("", "")),
        "added": said.get("added", "").split("\n")[0],
        "written_by": said.get("by", "").split("\n")[0][:60],
        "settings": {name: word for name, word in words.items() if word in options[name]},
        **({"views": views} if (views := reading.views(said)) else {}),
    }


def _setting(control: shelf.Control) -> str:
    return f"{control.id.upper()}: only if my idea asks for it, one of {', '.join(control.options)}"


def _file(name: str) -> str:
    return Path(__file__).with_name(f"{name}.md").read_text(encoding="utf-8")
