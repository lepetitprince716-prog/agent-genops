from __future__ import annotations

from typing import Annotated, Any

from ..cards import drawing, holding, shelf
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
        if exactly:
            given |= {"model": choice.id, "settings": {**before.drew, **settings}}
        else:
            let_go = [name for name in before.held if name not in holding.names(chosen, choice, settings) and name not in ("model", "seed")]
            given["settings"] = {**{name: holding.start_of(sheets.read(call, sheet), chosen, its, name) for name in let_go if name in before.drew and name not in its.given_back}, **settings}
        given = drawing.for_another(chosen, choice, {**given, "model": given["model"] or choice.id})
    return drawing.draw(call, given, (*settings, *(["model"] if model else [])))
