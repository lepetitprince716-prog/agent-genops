"""What the page can do here. Nothing in this add-on talks to Midjourney: the person does."""
from __future__ import annotations

from typing import Annotated, Any

from ...hub import Answer, Call, Trouble, operation, sheets
from ...hub.sheets import stamp
from .. import outside
from . import rules
from .card import the_card


@operation(doors=("page",))
def midjourney_reads(
    call: Call,
    prompt: Annotated[str, "What the person or their AI wrote, with parameters or without."],
    model: Annotated[str, "Which model."] = "",
    settings: Annotated[dict[str, Any], "The values on the rulers."] = {},
    held: Annotated[list[str], "Those that count before what the prompt says."] = [],
) -> Answer:
    """The prompt as it is sent, with the values of the rulers in it, and what our check finds."""
    card = the_card()
    choice = card.choice(model or card.choices[0].id)
    wanted = {"prompt": prompt, "choice": choice.id, "settings": card.settings(settings, choice, card.known(call, choice)), "touched": tuple(held)}
    made = card.finished(call, choice, wanted)
    found = [{"say": call.say(f"midjourney.found.{one.code}", **one.facts), "wrong": one.wrong, "better": one.better if one.better != made["prompt"] else ""} for one in rules.check(made["prompt"])]
    return Answer({"prompt": made["prompt"], "model": made["choice"], "settings": made["settings"], "found": found})


@operation(doors=("page",), writes=True)
def midjourney_copied(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """The person has the prompt in their hand. The sheet remembers when, for whoever comes back tomorrow."""
    its = _waiting(call, sheet, version)
    sheets.change(call, sheet, its.id, settings={**its.settings, "copied_at": stamp()})
    return Answer({"sheet": sheet, "version": its.id})


@operation(doors=("page",), writes=True)
def midjourney_take_in(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "The version the picture was made for."],
    file: Annotated[str, "Its name in ComfyUI's input folder."],
) -> Answer:
    """The picture the person chose there lands on the sheet it was meant for. A second one becomes a version beside it."""
    paper = sheets.read(call, sheet)
    its = paper.version(version)
    if its.card != the_card().id:
        raise Trouble("midjourney_not_its_sheet")
    picture = _opened(call, file)
    if its.state != "yours":
        kept = {name: value for name, value in its.settings.items() if name != "came_at"}
        its = sheets.add(call, paper.id, state="yours", card=its.card, choice=its.choice, idea=its.idea, prompt=its.prompt, written_by=its.written_by, added=its.added, settings=kept, touched=its.touched, source=its.source)
    done = outside.bring_in(call, paper, its, picture, settings={**its.settings, "came_at": stamp()})
    return Answer({"sheet": paper.id, "version": done.id, "size": f"{done.width}x{done.height}"})


def _waiting(call: Call, sheet: str, version: str) -> sheets.Version:
    its = sheets.read(call, sheet).version(version)
    if its.card != the_card().id or its.state != "yours":
        raise Trouble("midjourney_not_its_sheet")
    return its


def _opened(call: Call, file: str) -> Any:
    from ...circle import pixels

    folder = call.places.input.resolve()
    path = (folder / file).resolve()
    try:
        if not path.is_relative_to(folder):
            raise OSError
        return pixels.read(path)
    except (OSError, ValueError, SyntaxError):
        raise Trouble("not_a_picture", given=path.name) from None

