from __future__ import annotations

import secrets
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, sheets
from ..models import missing, suits
from . import shelf


@operation()
def list_cards(call: Call, card: Annotated[str, "Give one card's id to read everything about it, including how its model wants to be written to."] = "") -> Answer:
    """List what this desk can do. Read one card before you write for it."""
    if card:
        return Answer(shelf.told(call, shelf.card(card)), Next("make", {"card": card}, call.say("cards.next.make")))
    found = [shelf.told(call, c) for c in shelf.cards().values()]
    return Answer({"cards": [{k: c[k] for k in ("id", "envelope", "name", "promise")} for c in found]}, Next("list_cards", {"card": found[0]["id"]}, call.say("cards.next.read")))


@operation(writes=True)
def make(
    call: Call,
    idea: Annotated[str, "What the person said, in their own words. It stands on the desk in yellow."],
    prompt: Annotated[str, "The finished words for the model. You write them, after reading the card. Empty means the idea is used as it is."] = "",
    added: Annotated[str, "One line for the person, in their language: what you added to their idea."] = "",
    card: Annotated[str, "Which card, from list_cards."] = "text_to_picture",
    model: Annotated[str, "Which of the card's models. Empty takes the one that suits this computer."] = "",
    settings: Annotated[dict[str, Any], "The card's settings by name. Leave out what the person did not ask for."] = {},
    sheet: Annotated[str, "Put a new version on this sheet instead of starting a new one."] = "",
    written_by: Annotated[str, "Your name."] = "",
) -> Answer:
    """Draw a picture. Returns at once with a sheet number; the picture arrives with wait."""
    chosen = shelf.card(card)
    choice = chosen.choice(model) if model else suits(call, chosen.choices)
    if choice.model and (absent := missing(call, choice.model)):
        raise Trouble("model_missing", Repair("get_ready", {"model": choice.model}), model=choice.id, files=", ".join(file["name"] for file in absent))
    set_to = chosen.settings(settings, choice)
    if "seed" in set_to and set_to["seed"] is None:
        set_to["seed"] = secrets.randbelow(2**48)
    graph = chosen.graph(choice.at(set_to.get("pace", "")), {"prompt": prompt or idea, **chosen.bound(set_to)})
    paper = sheets.read(call, sheet) if sheet else sheets.new(call, idea)
    version = sheets.add(
        call, paper.id, card=chosen.id, choice=choice.id, idea=idea, prompt=prompt or idea, written_by=written_by if prompt else "", added=added,
        settings=set_to, touched=tuple(settings) if call.door == "page" else (), source=paper.now,
    )
    jobs.start(call, graph, paper.id, version.id)
    return Answer({"sheet": paper.id, "version": version.id}, Next("wait", {"id": paper.id}, call.say("cards.next.wait")))
