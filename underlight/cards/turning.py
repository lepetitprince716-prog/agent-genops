from __future__ import annotations

from typing import Annotated, Any

from ..hub import Answer, Call, Next, operation, sheets
from . import drawing, holding, shelf, timing


@operation(writes=True)
def give_back(
    call: Call,
    settings: Annotated[list[str], "Names of settings the person lets go of. Empty: everything they hold."] = [],
    sheet: Annotated[str, "Empty means the sheet last worked on."] = "",
) -> Answer:
    """The person no longer minds about a setting they held: it goes back to what it was before they took it, and may be turned again. Nothing is drawn."""
    paper = sheets.read(call, sheet)
    version = paper.version()
    card = shelf.card(version.card)
    choice = card.choice(version.choice)
    held = holding.names(card, choice, version.touched)
    free = [name for name in held if not settings or name in holding.names(card, choice, settings)]
    back = {name: holding.start_of(paper, card, version, name) for name in free if name not in ("model", "seed")}
    changed = sheets.change(call, paper.id, version.id, touched=tuple(name for name in held if name not in free), given_back={**version.given_back, **back})
    return Answer({"sheet": paper.id, "given_back": free, "next_time": back, "still_held": sheets.held_by(changed)}, Next("make", {"sheet": paper.id}, call.say("cards.next.go_on")))


@operation(doors=("page",))
def how_long(
    call: Call,
    card: Annotated[str, "Which card."],
    model: Annotated[str, "Which of its models."],
    settings: Annotated[dict[str, Any], "The settings that differ from the sheet."] = {},
    sheet: Annotated[str, "The sheet they go on from."] = "",
    pictures: Annotated[int, "How many at once."] = 1,
) -> Answer:
    """How long a picture with these settings takes here, before it is drawn."""
    chosen = shelf.card(card)
    choice = chosen.choice(model)
    before = holding.before(sheets.read(call, sheet), chosen) if sheet else None
    kept = holding.carried(before, chosen, choice, True) if before else {}
    given = drawing.for_another(chosen, choice, {"settings": settings})["settings"]
    return Answer(timing.told(call, chosen, choice, chosen.settings({**kept, **{name: value for name, value in given.items() if name not in chosen.takes}}, choice), pictures))
