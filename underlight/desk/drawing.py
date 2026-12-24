from __future__ import annotations

from typing import Annotated, Any

from ..cards import drawing, holding, shelf
from ..hub import Answer, Call, operation, sheets
from ..models import suits
from ..words import BY


@operation(doors=("page",), writes=True, far=True)
def draw(
    call: Call,
    idea: Annotated[str, "The person's words. Empty: the card does what it does without any."] = "",
    card: Annotated[str, "Which card."] = "text_to_picture",
    model: Annotated[str, "Only when the person chose one."] = "",
    settings: Annotated[dict[str, Any], "Only what the person set by hand."] = {},
    sheet: Annotated[str, "Put it on this sheet. Empty starts a new one."] = "",
    exactly: Annotated[bool, "The very same picture again."] = False,
    gone: Annotated[bool, "Only take away what is marked, in the words the card has for that."] = False,
    anything: Annotated[bool, "The person has no idea yet: draw what the card has for that."] = False,
    once_more: Annotated[bool, "The picture on top once more, with everything it was drawn with and a new seed. What was turned since does not count."] = False,
) -> Answer:
    """Draw what the page shows: the settings of the version on top with the person's own over them. Words an AI wrote stay in use until the person changes the idea."""
    chosen = shelf.card(card)
    before = holding.before(sheets.read(call, sheet), chosen) if sheet else None
    given: dict[str, Any] = {"idea": idea, "card": card, "model": model, "settings": settings, "sheet": sheet}
    if gone:
        able = [choice for choice in chosen.choices if choice.gone]
        choice = next((choice for choice in able if choice.id == model), None) or suits(call, able)
        return drawing.draw(call, {**given, "model": choice.id, "prompt": choice.gone}, (*settings, *(["model"] if model else [])))
    if anything:
        choice = drawing.chosen_for(call, chosen, {**given, "prompt": "anything"}, None)
        return drawing.draw(call, {**given, "model": choice.id, "prompt": chosen.anything(choice)}, (*settings, *(["model"] if model else [])))
    if before:
        its = before.version
        choice = chosen.choice(model or before.choice.id)
        only_translated = before.written == {"written_by": BY, "wrote": ""} and not choice.reads  # this model reads the sentence itself
        if before.idea == idea and before.prompt and (before.written["written_by"] or "prompt" in before.turned) and not only_translated:
            given |= {"prompt": before.prompt, "added": "" if "idea" in before.turned else its.added, **before.written}
        if once_more:
            asit = holding.before(sheets.read(call, sheet), chosen, as_drawn=True)
            given |= {"model": its.choice, "prompt": its.prompt if its.written_by else "", "added": its.added, "written_by": its.written_by, "as_drawn": True, "settings": {name: value for name, value in before.drew.items() if name != "seed"}}
            return drawing.draw(call, given, asit.held)
        if exactly:
            given |= {"model": choice.id, "settings": {**before.drew, **settings}}
        given = drawing.for_another(chosen, choice, {**given, "model": given["model"] or choice.id})
    return drawing.draw(call, given, (*settings, *(["model"] if model else [])))
