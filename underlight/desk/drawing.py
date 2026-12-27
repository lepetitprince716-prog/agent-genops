from __future__ import annotations

from typing import Annotated, Any

from ..cards import batch, drawing, holding, sets, shelf
from ..hub import Answer, Call, Trouble, operation, sheets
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
    number: Annotated[int, "Which picture of the version on top is meant, from 1. With settings.vary new ones begin from it."] = 0,
    views: Annotated[list[str], "Whole prompts for pictures 2 to 4, from the person's AI."] = [],
    like: Annotated[str, "sheet/version: the words an AI wrote there are used again, if the idea is the same."] = "",
) -> Answer:
    """Draw what the page shows: the settings of the version on top with the person's own over them. Words an AI wrote stay in use until the person changes the idea."""
    wanted = sets.laid(call, {"idea": idea, "card": card, "model": model, "settings": settings, "sheet": sheet, "number": number})
    card, model, settings, idea = wanted["card"], wanted["model"], wanted["settings"], wanted["idea"]
    chosen = shelf.card(card)
    before = holding.before(sheets.read(call, sheet), chosen) if sheet else None
    given: dict[str, Any] = {"idea": idea, "card": card, "model": model, "settings": settings, "sheet": sheet, **({"views": views} if views else {})}
    if like and not sheet:
        given |= drawing.written_there(call, like, chosen, given)
    if number:
        given = {**given, **drawing.from_one(call, given, number), "anew": once_more}
        given["only_one"] = given.get("only_one", False) or once_more and not {"vary", "count"} & {*settings}
        sheet, before = given["sheet"], holding.before(sheets.read(call, given["sheet"]), chosen)
    if gone:
        able = [choice for choice in chosen.choices if choice.gone]
        if not able:
            raise Trouble("wrong_argument", argument="gone", wanted="a card that takes something away", given=card)
        choice = next((choice for choice in able if choice.id == model), None) or suits(call, able)
        return drawing.draw(call, {**given, "model": choice.id, "prompt": choice.gone}, (*settings, *(["model"] if model else [])))
    if anything:
        choice = drawing.chosen_for(call, chosen, {**given, "prompt": "anything"}, None)
        return drawing.draw(call, {**given, "model": choice.id, "prompt": chosen.anything(choice)}, (*settings, *(["model"] if model else [])))
    if before:
        its = before.version
        choice = chosen.choice(model or before.choice.id)
        only_translated = before.written == {"written_by": BY, "wrote": ""} and not choice.reads  # this model reads the sentence itself
        if not given.get("prompt") and before.idea == idea and before.prompt and (before.written["written_by"] or "prompt" in before.turned) and not only_translated:
            given |= {"prompt": before.prompt, "added": "" if "idea" in before.turned else its.added, **before.written}
        if once_more:
            asit = holding.before(sheets.read(call, sheet), chosen, as_drawn=True)
            given |= {"model": its.choice, "prompt": its.prompt if its.written_by else "", "added": its.added, "written_by": its.written_by, "as_drawn": True, "settings": {**{name: value for name, value in before.drew.items() if name != "seed"}, **{name: value for name, value in settings.items() if name in batch.NAMES}}}
            return drawing.draw(call, given, asit.held, as_usual=True)
        if exactly:
            given |= {"model": choice.id, "settings": {**before.drew, **settings}}
        given = drawing.for_another(chosen, choice, {**given, "model": given["model"] or choice.id})
    return drawing.draw(call, given, (*settings, *(["model"] if model else [])), as_usual=not exactly)
