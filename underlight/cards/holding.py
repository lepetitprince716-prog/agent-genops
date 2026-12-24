"""What stays from one version of a sheet to the next, and what the person holds in their own hand."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from ..hub import Call, sheets, turned
from ..models import files
from . import batch, beginning, shelf, wearing
from .dials import SIZE
from .shelf import Card, Choice, dial_name

STARTING_CARD = "text_to_picture"


def lead_of(names: Iterable[str]) -> str:
    """What the first card puts before plain words for the model these files belong to, or nothing. It is known by a file that only such a model loads."""
    known: dict[str, set[str]] = {"": set()}
    for choice in shelf.ours()[STARTING_CARD].choices if STARTING_CARD in shelf.ours() else ():
        known.setdefault(choice.lead, set()).update(file["name"] for file in (files(choice.model) if choice.model else ()))
    given = {*names} - known[""]
    return next((lead for lead, its in known.items() if lead and given & its), "")


@dataclass(frozen=True)
class Before:
    """The version a new one goes on from, in the names of today. `settings` are what the next one starts with, `drew` what this one was drawn with.
    What was turned and is not drawn yet belongs to what the next one starts with: values, words and `model`."""

    version: sheets.Version
    choice: Choice
    drew: dict[str, Any] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=dict)
    held: tuple[str, ...] = ()
    on_top: bool = True
    turned: turned.Turned = field(default_factory=dict)

    @property
    def model(self) -> str:
        return self.turned["model"]["to"] if "model" in self.turned else ""

    @property
    def idea(self) -> str:
        return self.turned["idea"]["to"] if "idea" in self.turned else self.version.idea

    @property
    def prompt(self) -> str:
        """Empty when the person said something new and nobody has written it for the model yet."""
        return self.turned["prompt"]["to"] if "prompt" in self.turned else "" if "idea" in self.turned else self.version.prompt

    @property
    def written(self) -> dict[str, str]:
        """Who wrote the prompt, and how it was before the person changed words in it."""
        its = self.turned.get("prompt")
        if its and its["by"] != turned.PERSON:
            return {"written_by": its["by"], "wrote": ""}
        if "idea" in self.turned:
            return {"written_by": "", "wrote": ""}
        return {"written_by": self.version.written_by, "wrote": self.version.wrote or (self.version.prompt if its else "")}

    def words(self, card: Card, choice: Choice) -> str:
        return self.prompt or card.plainly(choice, self.idea, "", self.settings)


def before(paper: sheets.Sheet | None, card: Card, as_drawn: bool = False) -> Before | None:
    """The newest version this card drew, going back from the one on top. `as_drawn` leaves out what was turned since."""
    for version in _back(paper) if paper and paper.now else ():
        choice = card.like(version) if version.card == card.id else None
        if choice:
            # A version from before the card had a setting was drawn with its tested value.
            drew = {**card.tested(choice), **{name: value for name, value in card.spelled_out(version.settings, choice).items() if card.has(name, choice)}}
            since = {} if as_drawn else version.turned
            own = {name: value for name, value in turned.values(since).items() if name in drew or name in wearing.NAMES}
            return Before(version, choice, drew, {**drew, **version.given_back, **own}, names(card, choice, [*version.touched, *turned.held(since)]), version.id == paper.now, since)
    return None


def of_every_card(paper: sheets.Sheet) -> list[tuple[Card, Before]]:
    """The newest version of each card a sheet went through, the one on top first."""
    from .shelf import cards

    drew = dict.fromkeys(version.card for version in _back(paper) if version.card in cards()) if paper.now else {}
    return [(cards()[name], its) for name in drew if (its := before(paper, cards()[name]))]


def said(card: Card, choice: Choice, given: Iterable[Any]) -> tuple[str, ...]:
    """The settings somebody named, or a trouble when this model has none of that name."""
    meant = names(card, choice, (str(name).strip().lower() for name in given))
    card.settings({name: None for name in meant if name != "model"}, choice)
    return meant


def names(card: Card, choice: Choice, said: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(real for name in said for real in card.real_names(name, choice)))


def carried(before: Before, card: Card, choice: Choice, same_place: bool) -> dict[str, Any]:
    """The same model goes on with everything, another one with what means the same to it: the size, what the person holds, and the picture it began from.
    On another place of a picture only the person's own go on. A shape nobody set goes along as that shape: each model has its own size for it."""
    own = {dial.id for dial in choice.dials} | {control.id for control in card.own_controls(choice)}
    if choice.id == before.choice.id:
        kept = own | {*wearing.NAMES} if same_place else own & {*before.held, *before.turned}
    else:
        kept = own & {*SIZE, *before.held, *before.turned} | {beginning.NAME}
    goes_on = {name: value for name, value in {**before.settings, **turned.values(before.turned)}.items() if name in kept and name != "seed"}
    shape = card.standing(goes_on, before.choice).get("shape") if choice.id != before.choice.id and not {*SIZE} & {*before.held, *before.turned} else None
    return {**goes_on, **(card.spelled_out({"shape": shape}, choice) if shape and any(control.id == "shape" for control in card.presets(choice)) else {})}


def card_of(paper: sheets.Sheet | None, new_words: bool, model: str = "") -> str:
    """The card a sheet goes on with when nobody names one: what drew the version on top, or for new words the last one that draws from words alone. A model that only another card of the sheet has means that one."""
    from .shelf import cards

    if not paper or not paper.now:
        return STARTING_CARD
    known = [version.card for version in _back(paper) if version.card in cards()]
    fitting = [name for name in known if not new_words or set(cards()[name].takes.values()) == {"words"}]
    card = next(iter(fitting), STARTING_CARD)
    having = [name for name in (card, *known) if any(choice.id == model for choice in cards()[name].choices)]
    return next(iter(having), card)


def told(call: Call, card: Card, settings: dict[str, Any], held: Iterable[str]) -> str:
    """Settings in the words of the person, for a question to them."""
    said = []
    held = [*held]
    if {*SIZE} & {*held}:
        said.append(f"{call.say('cards.dial.size')} {settings.get('width')} x {settings.get('height')}")
    for name in held:
        if name not in SIZE:
            said.append(f"{name_of(call, card, name)} {_plainly(settings.get(name))}".strip())
    return call.say("words.between").join(said)


def name_of(call: Call, card: Card, name: str) -> str:
    if name == "styles":
        return call.say("cards.dial.strength")
    if name in batch.USUAL and batch.is_for(card):
        return call.say(f"cards.batch.{name}")
    if any(dial.id == name for choice in card.choices for dial in choice.dials) or name in ("size", "seed", *SIZE):
        return call.say("cards.dial.size") if name in ("size", *SIZE) else dial_name(call, card, name)
    return call.say("cards.dial.model" if name == "model" else "cards.dial.base" if name == "base" else f"card.{card.id}.{name}")


def _plainly(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(f"{str(one.get('name', '')).replace(chr(92), '/').rsplit('/', 1)[-1].rsplit('.', 1)[0]} {one.get('strength', '')}" for one in value if isinstance(one, dict))
    return "" if value is None else str(value)


def _back(paper: sheets.Sheet) -> Iterator[sheets.Version]:
    version = paper.version()
    seen: set[str] = set()
    while version.id not in seen:
        yield version
        seen.add(version.id)
        if not version.source or version.source not in {one.id for one in paper.versions}:
            return
        version = paper.version(version.source)
