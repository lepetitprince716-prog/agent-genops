"""Words in a language the chosen model does not read, which the text encoder of the same drawing puts into English first, and letters on a sign that it cannot write."""
from __future__ import annotations

import re
from typing import Any

from .. import words
from ..hub import Call, Repair, Trouble, jobs, sheets
from ..models import RUNS, called, fit, missing, suits
from . import shelf

REFUSED = "\0"
"""Before a sentence that says why this job is refused, in the place of its words. ComfyUI shows it to the person."""


def reads(choice: shelf.Choice, said: str) -> bool:
    return not choice.reads or not words.is_foreign(said)


def surely_reads(choice: shelf.Choice, said: str) -> bool:
    """Latin letters may be Spanish. Whether they are is only known once the text encoder is there, so they go the same way."""
    return reads(choice, said) and not (choice.reads and words.perhaps_foreign(said))


def takes_it(choice: shelf.Choice, said: str) -> bool:
    """Whether it is a good first choice for this sentence. A model that reads the person's language itself goes before one that needs it put into English."""
    return not (choice.reads and words.surely_foreign(said) or choice.clothes and words.to_be_dressed_by_hand(said))


def leaves_undressed(choice: shelf.Choice, said: str, bare: bool) -> bool:
    """Whether this model would decide what a child or somebody bathing wears. A bare sentence with one never goes to it, and a written prompt only with the clothes named and the word for all ages in front."""
    return choice.clothes and words.to_be_dressed_by_hand(said) and (bare or not words.named(said) or bool(choice.lead) and not re.search(r"\bsafe\b", said))


def writes_them(call: Call, card: shelf.Card, prompt: str, idea: str = "") -> shelf.Choice | None:
    """A model of this card that writes the signs in these words and runs here. One whose files are here comes first."""
    able = [one for one in card.choices if one.model and one.writing and not words.unwritten(one.writing, prompt) and reads(one, idea or prompt) and fit(call, one.model) in RUNS]
    here = [one for one in able if not missing(call, one.model)]
    return suits(call, here or able) if able else None


def letters_told(call: Call, card: shelf.Card, choice: shelf.Choice, prompt: str) -> dict[str, Any]:
    """What an AI hears about signs this model is likely to write wrong: a model that writes them, or the card that sets real type over the picture."""
    if not (signs := words.unwritten(choice.writing, prompt)):
        return {}
    other = writes_them(call, card, prompt)
    typed = next((one.id for one in shelf.cards().values() if "poster" in one.takes.values()), "")
    right = {"model": other.id} if other else {"card": typed} if typed else {}
    return {"letters_likely_wrong": {"signs": signs, **({"written_right_by": right} if right else {})}}


def in_english(graph: dict[str, Any], sentence: str, clothes: bool = False) -> dict[str, Any]:
    """The same graph with a node that puts this part of its words into English."""
    said = next(id for id, node in graph.items() if node["class_type"] == words.PLAIN)
    reader = next((id for id, node in graph.items() if node["class_type"] == "CLIPLoader"), None)
    clip = [reader, 0] if reader else next(node["inputs"]["clip"] for node in graph.values() if "clip" in node["inputs"] and [said, 0] in node["inputs"].values())
    return {**graph, said: {**graph[said], "class_type": words.NODE, "inputs": {"clip": clip, "sentence": sentence, "words": graph[said]["inputs"]["words"], **({"clothes": True} if clothes else {})}}}


def is_careful(choice: shelf.Choice, said: list[str]) -> bool:
    """Whether the words must reach the model undisturbed: they are what dresses a child or somebody bathing."""
    return choice.clothes and any(map(words.to_be_dressed_by_hand, said))


@jobs.explains
def _nobody_named_clothes(call: Call, failure: jobs.Failure) -> Trouble | None:
    """A child or somebody bathing came to light only once the sentence was English."""
    if not failure.kind.endswith(words.ClothesNotNamed.__name__):
        return None
    sheet, version = jobs.place_of(failure)
    if not sheet:
        return Trouble("clothes_not_named")
    its = sheets.read(call, sheet).version(version)
    card = shelf.card(its.card)
    return not_read(call, "clothes_not_named", card, card.choice(its.choice), {"idea": its.idea, "card": card.id, "sheet": sheet, "settings": {}})


def here_first(call: Call, choices: list[shelf.Choice]) -> shelf.Choice | None:
    return next((choice for choice in choices if not missing(call, choice.model)), choices[0] if choices else None)


def not_read(call: Call, code: str, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any]) -> Trouble:
    """What is left to do: an AI of the person's writes it, or a model that reads it draws it."""
    model = called(choice.model) if choice.model and call.door != "page" else {"text": f"card.{card.id}.model.{choice.id}"}
    if call.door == "chat":
        return Trouble("words_not_read" if code == "words_need_ai" else code, model=model)
    letter = (Repair("write_letter", {"idea": given["idea"], "card": card.id, "model": choice.id}),) if call.door == "page" else ()
    other = here_first(call, [c for c in card.choices if c.model and not c.reads])
    return Trouble(code, *letter, *((Repair("make", shelf.for_another(card, other, given)),) if other else ()), model=model)
