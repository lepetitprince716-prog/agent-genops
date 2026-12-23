from __future__ import annotations

from typing import Annotated, Any

from ..hub import Answer, Call, Next, Trouble, operation, sheets
from . import drawing, holding, shelf, timing


@operation(writes=True)
def give_back(
    call: Call,
    settings: Annotated[list[str], "Names of settings the person lets go of. Empty: everything they hold."] = [],
    sheet: Annotated[str, "Empty means the sheet last worked on."] = "",
) -> Answer:
    """The person no longer minds about a setting they held: it goes back to what it was before they took it, and may be turned again. Nothing is drawn."""
    paper = sheets.read(call, sheet)
    drew = holding.of_every_card(paper)
    given_back: list[str] = []
    still_held: list[str] = []
    next_time: dict[str, Any] = {}
    for (card, its), wanted in zip(drew, _wanted(drew, settings)):
        free = [name for name in its.held if not settings or name in wanted]
        back = {name: holding.start_of(paper, card, its.version, name) for name in free if name in its.settings and name not in ("model", "seed")}
        held = tuple(name for name in its.held if name not in free)
        if free:
            sheets.change(call, paper.id, its.version.id, touched=held, given_back={**its.version.given_back, **back})
        given_back += free
        still_held += held
        next_time = {**back, **next_time}
    told = {"sheet": paper.id, "given_back": sheets.plainly_named(given_back), "next_time": next_time, "still_held": sheets.plainly_named(still_held)}
    return Answer(told, Next("make", {"sheet": paper.id}, call.say("cards.next.go_on")))


def _wanted(drew: list[tuple[shelf.Card, holding.Before]], settings: list[str]) -> list[tuple[str, ...]]:
    """What the names mean to each card. A name that none of them knows is a trouble."""
    known: list[tuple[str, ...]] = [() for _ in drew]
    for name in settings:
        refused = []
        for number, (card, its) in enumerate(drew):
            try:
                known[number] += holding.said(card, its.choice, [name])
            except Trouble as trouble:
                refused.append(trouble)
        if refused and len(refused) == len(drew):
            raise refused[0]
    return known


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
    wanted = chosen.settings({**kept, **{name: value for name, value in given.items() if name not in chosen.takes}}, choice, drawn=[kept])
    return Answer(timing.told(call, chosen, choice, *[wanted] * pictures))
