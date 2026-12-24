from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any

from ..cards import drawing, shelf, takes
from ..hub import Answer, Call, Trouble, operation, sheets
from ..models import suits

_LANGUAGES = {"en": "English", "zh-Hans": "Simplified Chinese", "zh-Hant": "Traditional Chinese as written in Taiwan", "ja": "Japanese", "ko": "Korean"}
_ASKED = "PROMPT: the finished words for the model"
_FEW = 8
"""More lines than this are an answer, even when it ends with a question."""
_PICTURE = "\nWhat it begins with comes along as a picture. If you see none in this chat, ask me for it before you write.\n"
_LABEL = re.compile(r"^[\s>*_#-]*([A-Za-z_]+)[\s*_]*[:：][\s*_]*(.*)$")


@operation(doors=("page",))
def write_letter(
    call: Call,
    idea: Annotated[str, "The person's words."],
    card: Annotated[str, "Which card."] = "text_to_picture",
    model: Annotated[str, "Empty takes the one that suits this computer."] = "",
    sheet: Annotated[str, "The sheet it is for."] = "",
) -> Answer:
    """What the person copies into the chat of an AI that cannot reach the desk."""
    chosen = shelf.card(card)
    choice = chosen.choice(model) if model else suits(call, chosen.choices)
    told = shelf.told(replace(call, language="en"), chosen)
    entry = next(m for m in told["models"] if m["id"] == choice.id)
    letter = Path(__file__).with_name("letter.md").read_text(encoding="utf-8").format(
        idea=idea.strip(), picture=_PICTURE if takes.needs_sheet(chosen.takes) else "", card=told["name"], line=told["line"], model=entry["name"], writing="\n\n".join(filter(None, (chosen.how(sheets.read(call, sheet) if sheet else None), choice.advice.strip()))),
        language=_LANGUAGES[call.language], settings="\n".join(_setting(control) for control in chosen.controls if control.options and choice.id in (control.only_for or [choice.id])),
    )
    return Answer({"letter": letter.strip() + "\n"})


@operation(doors=("page",), writes=True)
def take_answer(
    call: Call,
    answer: Annotated[str, "What the person's AI wrote back."],
    idea: Annotated[str, "The person's words."],
    card: Annotated[str, "Which card."] = "text_to_picture",
    model: Annotated[str, "Only when the person chose one."] = "",
    written_for: Annotated[str, "The model whose letter this answers."] = "",
    settings: Annotated[dict[str, Any], "Only what the person set by hand."] = {},
    sheet: Annotated[str, "Put it on this sheet. Empty starts a new one."] = "",
) -> Answer:
    """Draw from the answer of the person's AI."""
    read = _read(answer, shelf.card(card))
    read["written_by"] = read["written_by"] or call.say("desk.my_ai")
    given = {"idea": idea, "card": card, "model": model or written_for, "sheet": sheet, **read, "settings": {**read["settings"], **settings}}
    return drawing.draw(call, given, (*settings, *(["model"] if model else [])), as_usual=True)


@operation(doors=("page",))
def read_answer(call: Call, answer: Annotated[str, "What the person's AI wrote back."], card: Annotated[str, "Which card."] = "text_to_picture") -> Answer:
    """The prompt and the settings in the answer of the person's AI. Nothing is drawn."""
    read = _read(answer, shelf.card(card))
    return Answer({**read, "written_by": read["written_by"] or call.say("desk.my_ai")})


def _read(answer: str, card: shelf.Card) -> dict[str, Any]:
    if _ASKED in answer:
        raise Trouble("answer_is_the_letter")
    read = parsed(answer, card)
    if not read["prompt"]:
        raise Trouble("answer_empty")
    if _asks(answer):
        raise Trouble("answer_asks")
    return read


def _asks(answer: str) -> bool:
    """The letter lets an AI ask back. A question without a label, and little beside it, is no picture."""
    said = [line.strip("* ") for line in answer.splitlines() if line.strip()]
    return len(said) <= _FEW and said[-1].endswith(("?", "？")) and not any((label := _LABEL.match(line)) and label[1].lower() == "prompt" for line in said)


def parsed(answer: str, card: shelf.Card) -> dict[str, Any]:
    """The labelled lines of an answer. Chats wrap them in fences and bold type, and some leave the labels out."""
    options = {control.id: control.options for control in card.controls if control.options}
    found: dict[str, list[str]] = {}
    label = ""
    for line in answer.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith("```"):
            continue
        match = _LABEL.match(line)
        if match and (name := match[1].lower()) in ("prompt", "added", "by", *options):
            label, line = name, match[2]
        found.setdefault(label, []).append(line)
    said = {name: "\n".join(lines).strip() for name, lines in found.items()}
    words = {name: said.get(name, "").rstrip("* ").lower() for name in options}
    return {
        "prompt": said.get("prompt", "" if len(said) > 1 else said.get("", "")),
        "added": said.get("added", "").split("\n")[0],
        "written_by": said.get("by", "").split("\n")[0][:60],
        "settings": {name: word for name, word in words.items() if word in options[name]},
    }


def _setting(control: shelf.Control) -> str:
    return f"{control.id.upper()}: only if my idea asks for it, one of {', '.join(control.options)}"
