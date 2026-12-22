from __future__ import annotations

from typing import Annotated, Any

from ..cards import drawing as cards
from ..cards import shelf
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
    given: dict[str, Any] = {"idea": idea, "card": card, "model": model, "settings": settings, "sheet": sheet}
    before = _before(call, sheet)
    if before and before.card == card:
        seeds = {control.id for control in shelf.card(card).controls if control.kind == "seed"}
        kept = {name: value for name, value in before.settings.items() if exactly or name not in seeds}
        given |= {"model": model or before.choice, "settings": {**kept, **settings}}
        if before.idea == idea and before.prompt != idea:
            given |= {"prompt": before.prompt, "added": before.added, "written_by": before.written_by}
    return make(call, touched=(*settings, *(["model"] if model else [])), **given)


def make(call: Call, touched: tuple[str, ...], **given: Any) -> Answer:
    answer = cards.make(call, **given)
    if set(sheets.read(call, answer.result["sheet"]).version(answer.result["version"]).touched) != set(touched):
        sheets.change(call, answer.result["sheet"], answer.result["version"], touched=touched)
    return answer


def _before(call: Call, sheet: str) -> sheets.Version | None:
    paper = sheets.read(call, sheet) if sheet else None
    return paper.version() if paper and paper.now else None
