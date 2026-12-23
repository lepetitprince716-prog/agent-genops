from __future__ import annotations

import re
import secrets
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, sheets
from ..models import RUNS, called, fit, fit_told, missing, suits, told_size
from . import laying, shelf, takes, timing, wearing

_NOT_LATIN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]")


@operation()
def list_cards(call: Call, card: Annotated[str, "Give one card's id to read everything about it, including how each of its models wants to be written to."] = "") -> Answer:
    """Start here for pictures with Underlight or ComfyUI, on the person's own computer: list what can be done, or read one card. Pick the card that fits what the person wants; read it before you write for it."""
    if card:
        return Answer(shelf.told(call, shelf.card(card)), Next("make", {"card": card}, call.say("cards.next.make")))
    found = [{key: told[key] for key in ("id", "envelope", "name", "promise")} for told in (shelf.told(call, c) for c in shelf.cards().values())]
    return Answer({"cards": found}, Next("list_cards", {"card": found[0]["id"]}, call.say("cards.next.read")) if len(found) == 1 else None)


@operation(writes=True)
def make(
    call: Call,
    idea: Annotated[str, "What the person said, in their own words. It stands on the desk in yellow."],
    prompt: Annotated[str, "The finished words for the model. You write them, the way the model's writing card says. Without them you get that writing card back, and nothing is drawn."] = "",
    added: Annotated[str, "One line for the person, in their language: what you added to their idea."] = "",
    card: Annotated[str, "Which card, from list_cards."] = "text_to_picture",
    model: Annotated[str, "Which of the card's models, by what the person wants to see. Empty takes the one that suits this computer."] = "",
    settings: Annotated[dict[str, Any], "The card's settings by name, and what else it takes, such as a mark. Leave out what the person did not ask for."] = {},
    sheet: Annotated[str, "Put a new version on this sheet instead of starting a new one. A card that changes a picture always does; empty means the sheet last worked on."] = "",
    written_by: Annotated[str, "Your name."] = "",
) -> Answer:
    """Draw a picture with the person's own ComfyUI. Returns at once with a sheet number; the picture arrives with wait."""
    chosen = shelf.card(card)
    paper = sheets.read(call, sheet) if sheet or takes.needs_sheet(chosen.takes) else None
    thing = takes.take(call, chosen.takes, paper, settings)
    same = chosen.like(paper.version(thing.source)) if paper and thing.kept else None
    choice = chosen.choice(model) if model else same or _suiting(call, chosen, prompt or idea)
    if not prompt and call.door == "chat" and choice.writing:
        given = {"idea": idea, "card": chosen.id, "model": choice.id, "prompt": "...", **({"sheet": sheet} if sheet else {}), **({"settings": settings} if settings else {})}
        return Answer({"drawn": False, "writing": choice.advice}, Next("make", given, call.say("cards.next.write")))
    set_to = chosen.settings(settings, choice)
    _readable(call, prompt or idea, chosen, choice, {"idea": idea, "card": chosen.id, "settings": settings, "sheet": sheet})
    if choice.model and (absent := missing(call, choice.model)):
        _runs(call, prompt or idea, chosen, choice, {"idea": idea, "prompt": prompt, "added": added, "card": chosen.id, "settings": settings, "sheet": sheet, "written_by": written_by})
        raise not_here(choice, absent)
    set_to |= wearing.fitted(call, choice, set_to, {"idea": idea, "prompt": prompt, "added": added, "card": chosen.id, "model": choice.id, "settings": settings, "sheet": sheet, "written_by": written_by})
    if "seed" in set_to and set_to["seed"] is None:
        set_to["seed"] = secrets.randbelow(2**48)
    pace = set_to.get("pace", "")
    words = wearing.said(call, prompt or choice.lead + idea, set_to, sheet)
    laid = laying.lay(call, chosen, choice, words, set_to, thing)
    paper = paper or sheets.new(call, idea)
    version = sheets.add(
        call, paper.id, card=chosen.id, choice=choice.id, idea=idea, prompt=words, written_by=written_by if prompt else "", added=added,
        settings={**thing.kept, **set_to}, touched=tuple(settings) if call.door == "page" else (), source=thing.source,
    )
    jobs.start(call, laid.graph, paper.id, version.id, timing.expected(call, chosen.id, choice.at(pace), pace), laid.of(paper.id, version.id))
    return Answer({"sheet": paper.id, "version": version.id}, Next("wait", {"id": paper.id}, call.say("cards.next.wait")))


def not_here(choice: shelf.Choice, absent: list[dict[str, Any]]) -> Trouble:
    return Trouble("model_missing", Repair("get_ready", {"model": choice.model}), model=choice.id, files=", ".join(file["name"] for file in absent), size=told_size(sum(file["bytes"] for file in absent)))


def _suiting(call: Call, card: shelf.Card, words: str) -> shelf.Choice:
    """The model that suits this computer, or one that is here and reads these words when that one does not."""
    best = suits(call, card.choices)
    if _reads(best, words):
        return best
    return next((c for c in card.choices if _reads(c, words) and bool(c.model) == bool(best.model) and not (c.model and missing(call, c.model))), best)


def _reads(choice: shelf.Choice, words: str) -> bool:
    """Words in quotation marks are lettering to be drawn, not words to be understood."""
    return not choice.reads or not _NOT_LATIN.search(re.sub(r"[\"“「『].*?[\"”」』]", "", words))


def _readable(call: Call, words: str, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any]) -> None:
    """A model that does not know the script draws something else entirely, so nothing is drawn."""
    if _reads(choice, words):
        return
    model = called(choice.model)
    if call.door == "chat":
        raise Trouble("words_not_read", model=model)
    letter = (Repair("write_letter", {"idea": given["idea"], "card": card.id, "model": choice.id}),) if call.door == "page" else ()
    other = next((c for c in card.choices if c.model and not c.reads), None)
    raise Trouble("words_not_read" if other else "words_need_ai", *letter, *((Repair("make", {**given, "model": other.id}),) if other else ()), model=model)


def _runs(call: Call, words: str, card: shelf.Card, choice: shelf.Choice, given: dict[str, Any]) -> None:
    """Nobody is asked to download a model that this computer cannot run."""
    if fit(call, choice.model) in RUNS:
        return
    other = next((c for c in card.choices if c.model and _reads(c, words) and fit(call, c.model) in RUNS), None)
    # words written for one model do not suit another
    again = (Repair("make", {name: value for name, value in {**given, "model": other.id}.items() if name not in ("prompt", "added", "written_by")}),) if other else ()
    raise Trouble("model_too_large", *again, model=called(choice.model), why=fit_told(call, choice.model))
