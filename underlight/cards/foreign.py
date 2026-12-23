"""Words in a language the chosen model does not read. The text encoder of the same drawing puts them into English first."""
from __future__ import annotations

from typing import Any

from .. import words
from ..hub import Call, Repair, Trouble, jobs, sheets
from ..models import called, missing
from . import shelf


def reads(choice: shelf.Choice, said: str) -> bool:
    return not choice.reads or not words.is_foreign(said)


def in_english(graph: dict[str, Any], sentence: str) -> dict[str, Any]:
    """The same graph with a node that puts this part of its words into English."""
    said = next(id for id, node in graph.items() if node["class_type"] == words.PLAIN)
    reader = next((id for id, node in graph.items() if node["class_type"] == "CLIPLoader"), None)
    clip = [reader, 0] if reader else next(node["inputs"]["clip"] for node in graph.values() if "clip" in node["inputs"] and [said, 0] in node["inputs"].values())
    return {**graph, said: {**graph[said], "class_type": words.NODE, "inputs": {"clip": clip, "sentence": sentence, "words": graph[said]["inputs"]["words"]}}}


def here_first(call: Call, choices: list[shelf.Choice]) -> shelf.Choice | None:
    return next((choice for choice in choices if not missing(call, choice.model)), choices[0] if choices else None)


def not_read(call: Call, code: str, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any]) -> Trouble:
    """What is left to do: an AI of the person's writes it, or a model that reads it draws it."""
    model = called(choice.model) if choice.model and call.door != "page" else {"text": f"card.{card.id}.model.{choice.id}"}
    if call.door == "chat":
        return Trouble("words_not_read", model=model)
    letter = (Repair("write_letter", {"idea": given["idea"], "card": card.id, "model": choice.id}),) if call.door == "page" else ()
    other = here_first(call, [c for c in card.choices if c.model and not c.reads])
    return Trouble(code, *letter, *((Repair("make", shelf.for_another(card, other, given)),) if other else ()), model=model)


@jobs.explains
def not_understood(call: Call, failure: jobs.Failure) -> Trouble | None:
    if not failure.kind.endswith("NotUnderstood") or not (sheet := jobs.sheet_of(failure)):
        return None
    version = sheets.read(call, sheet).version()
    card = shelf.card(version.card)
    given = {"idea": version.idea, "card": card.id, "settings": {name: version.settings[name] for name in version.touched if name in version.settings}, "sheet": sheet}
    return not_read(call, "words_not_understood", card, card.choice(version.choice), given)
