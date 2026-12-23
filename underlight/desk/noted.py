"""What is said in one line under the words of a picture: what this computer did not understand, and letters the model cannot write."""
from __future__ import annotations

from typing import Annotated, Any

from .. import words
from ..cards import foreign, shelf
from ..hub import Answer, Call, operation, sheets
from ..models import bundle, missing


@operation(doors=("page",))
def about_words(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """What the person should know about the words of one version. Empty when there is nothing."""
    its = sheets.read(call, sheet).version(version)
    if its.card not in shelf.cards():
        return Answer({})
    card = shelf.card(its.card)
    choice = next((choice for choice in card.choices if choice.id == its.choice), None)
    said: dict[str, Any] = {}
    if its.written_by == words.BY and words.unread(its.prompt, its.idea):
        said["unread"] = True
    elif its.written_by == words.BY:
        said |= {"unsure": words.unsure(its.idea, its.prompt), "guessed": words.language(its.idea) == "other"}
    if choice and (letters := words.unwritten(choice.writing, its.prompt)):
        other = foreign.writes_them(call, card, its.prompt, its.idea)
        said |= {"letters": letters, "instead": {"model": other.id, "loads": other.model, "name": bundle(other.model)["name"], "bytes": sum(file["bytes"] for file in missing(call, other.model))} if other else None}
    return Answer({name: value for name, value in said.items() if value})
