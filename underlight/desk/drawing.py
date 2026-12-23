from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any

from ..cards import drawing, holding, shelf, trying, wearing
from ..hub import Answer, Call, operation, sheets


@operation(doors=("page",), writes=True)
def draw(
    call: Call,
    idea: Annotated[str, "The person's words."],
    card: Annotated[str, "Which card."] = "text_to_picture",
    model: Annotated[str, "Only when the person chose one."] = "",
    settings: Annotated[dict[str, Any], "Only what the person set by hand."] = {},
    sheet: Annotated[str, "Put it on this sheet. Empty starts a new one."] = "",
    exactly: Annotated[bool, "The very same picture again."] = False,
    once_more: Annotated[bool, "The picture on top once more, with everything it was drawn with and a new seed. What was turned since does not count."] = False,
) -> Answer:
    """Draw what the page shows: the settings of the version on top with the person's own over them. Words an AI wrote stay in use until the person changes the idea."""
    chosen = shelf.card(card)
    before = holding.before(sheets.read(call, sheet), chosen) if sheet else None
    given: dict[str, Any] = {"idea": idea, "card": card, "model": model, "settings": settings, "sheet": sheet}
    if before:
        its = before.version
        choice = chosen.choice(model or before.choice.id)
        if before.idea == idea and before.prompt and (before.written["written_by"] or "prompt" in before.turned):
            given |= {"prompt": before.prompt, "added": "" if "idea" in before.turned else its.added, **before.written}
        if once_more:
            asit = holding.before(sheets.read(call, sheet), chosen, as_drawn=True)
            given |= {"model": its.choice, "prompt": its.prompt if its.written_by else "", "added": its.added, "written_by": its.written_by, "as_drawn": True, "settings": {name: value for name, value in before.drew.items() if name != "seed"}}
            return drawing.draw(call, given, asit.held)
        if exactly:
            given |= {"model": choice.id, "settings": {**before.drew, **settings}}
        given = drawing.for_another(chosen, choice, {**given, "model": given["model"] or choice.id})
    return drawing.draw(call, given, (*settings, *(["model"] if model else [])))


@operation(doors=("page",), writes=True)
def try_five(
    call: Call,
    setting: Annotated[str, "Which dial, or seed."],
    sheet: Annotated[str, "Which sheet."],
    settings: Annotated[dict[str, Any], "Everything the person holds, also what they turned since the picture was drawn."] = {},
    model: Annotated[str, "Only when the person chose one."] = "",
) -> Answer:
    """`try_values` from what the page shows now, before a picture was drawn that way."""
    ground = trying.ground(call, sheet)
    card, before = ground.card, ground.before
    choice = before.choice
    turned = {name: value for name, value in settings.items() if name not in card.takes}
    set_to = card.settings({**before.settings, **card.spelled_out(turned, choice)}, choice, card.known(call, choice), [before.settings])
    set_to |= wearing.fitted(call, choice, set_to, {"idea": before.version.idea, "card": card.id, "model": choice.id, "settings": settings, "sheet": sheet})
    held = holding.names(card, choice, [*settings, *(["model"] if model else [])])
    return trying.several(call, replace(ground, before=replace(before, settings=set_to, held=held)), setting)

