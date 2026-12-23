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
        if its.idea == idea and its.written_by:
            given |= {"prompt": its.prompt, "added": its.added, "written_by": its.written_by}
        if once_more:
            given |= {"model": choice.id, "settings": {name: value for name, value in before.drew.items() if name != "seed"}}
            return drawing.draw(call, given, before.held)
        if exactly:
            given |= {"model": choice.id, "settings": {**before.drew, **settings}}
        else:
            given["settings"] = _turned(call, sheet, chosen, before, settings)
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
    turned = {name: value for name, value in _turned(call, sheet, card, before, settings).items() if name not in card.takes}
    set_to = card.settings({**before.settings, **card.spelled_out(turned, choice)}, choice, card.known(call, choice), [before.settings])
    set_to |= wearing.fitted(call, choice, set_to, {"idea": before.version.idea, "card": card.id, "model": choice.id, "settings": settings, "sheet": sheet})
    held = holding.names(card, choice, [*settings, *(["model"] if model else [])])
    return trying.several(call, replace(ground, before=replace(before, settings=set_to, held=held)), setting)


def _turned(call: Call, sheet: str, card: shelf.Card, before: holding.Before, settings: dict[str, Any]) -> dict[str, Any]:
    """What the page holds, and for what it no longer holds the value from before the person took it."""
    held = holding.names(card, before.choice, settings)
    let_go = [name for name in before.held if name not in held and name not in ("model", "seed") and name in before.drew and name not in before.version.given_back]
    paper = sheets.read(call, sheet)
    return {**{name: holding.start_of(paper, card, before.version, name) for name in let_go}, **settings}
