"""The stage for an AI that can only chat: what the person copies into the chat, and what they bring back."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Any

from ..cards import shelf
from ..desk import letter as letters
from ..hub import Answer, Call, Trouble, operation, sheets, texts
from ..models import suits
from . import desk, scene

_STAGE, _PROMPT = (re.compile(rf"{word}[\s*_`]*[:：]", re.IGNORECASE) for word in ("stage", "prompt"))


@operation(doors=("page",))
def write_stage_letter(
    call: Call,
    idea: Annotated[str, "The person's words."],
    stage: Annotated[dict[str, Any], "The stage as it stands. Empty when nobody has set it up yet."] = {},
    model: Annotated[str, "Empty takes the one that suits this computer."] = "",
) -> Answer:
    """What the person copies into the chat of an AI that cannot reach the stage."""
    card = shelf.card(desk.CARD)
    choice = card.choice(model) if model else suits(call, card.choices)
    how = [line for line in texts.say("en", f"card.{card.id}.how").split("\n") if "see_stage" not in line and "set_stage" not in line]
    now = "Nothing stands on it yet." if not stage else f"THE STAGE NOW\nSend only what should change; things are known by their names. What `held` names I set myself: leave it.\n{json.dumps(scene.read(stage).told(), ensure_ascii=False)}"
    letter = Path(__file__).with_name("letter.md").read_text(encoding="utf-8")
    for name, value in {"idea": idea.strip(), "how": "\n".join(how), "now": now, "model": texts.say("en", f"card.{card.id}.model.{choice.id}"), "writing": choice.advice.strip()}.items():
        letter = letter.replace(f"{{{name}}}", value)
    return Answer({"letter": letter})


@operation(doors=("page",), writes=True)
def take_stage_answer(
    call: Call,
    answer: Annotated[str, "What the person's AI wrote back."],
    idea: Annotated[str, "The person's words."] = "",
    stage: Annotated[dict[str, Any], "The stage the letter told of. Empty when nobody had set it up."] = {},
    sheet: Annotated[str, "Which sheet. Empty starts one."] = "",
) -> Answer:
    """Set up the stage of an answer. Nothing is drawn: the person looks at it first."""
    given, rest = _stage_in(answer)
    read = letters.parsed(rest, shelf.card(desk.CARD))
    prompt = read["prompt"] if _PROMPT.search(rest) else ""
    if given is None and not prompt:
        raise Trouble("answer_empty")
    before = scene.read(stage) if stage else None
    made = scene.read(given or {}, before)
    paper = sheets.read(call, sheet) if sheet else sheets.new(call, idea or call.say(f"card.{desk.CARD}.card.stage"))
    version = desk.put_down(call, paper, made, idea)
    return Answer({"sheet": paper.id, "version": version.id, "prompt": prompt, "written_by": read["written_by"] or call.say("desk.my_ai")})


def _stage_in(answer: str) -> tuple[dict[str, Any] | None, str]:
    """The stage in an answer, and the answer without it. Chats wrap it in fences, name it or leave the name out."""
    named = _STAGE.search(answer)
    begins = answer.find("{", named.end() if named else 0)
    if begins < 0:
        return None, answer
    try:
        given, long = json.JSONDecoder().raw_decode(answer[begins:].translate({0x201C: '"', 0x201D: '"', 0xA0: " "}))
    except ValueError:
        raise Trouble("stage_not_read", where="STAGE", given=answer[begins : begins + 80]) from None
    rest = answer[: named.start() if named else begins] + answer[begins + long :]
    return (given.get("stage", given) if isinstance(given, dict) else None), rest
