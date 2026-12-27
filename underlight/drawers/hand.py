from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..cards import shelf
from ..hub import Call, Trouble, near, sheets
from ..models import bundle, catalogue, missing, names_in_comfy, suits
from .families import Family, families
from .files import FOLDERS
from .fit import Fit
from .library import Library, Thing, library


@dataclass(frozen=True)
class Hand:
    """What the person has in hand: the base model that a sheet is drawn with, and the styles it wears. `thing` is None while the model is not on this computer."""

    card: str = ""
    choice: str = ""
    name: str = ""
    thing: Thing | None = None
    family: Family | None = None
    styles: tuple[dict[str, Any], ...] = ()
    base: str = ""
    sheet: str = ""

    @property
    def kind(self) -> str:
        """The base model by the name that styles are told apart with."""
        return self.family.name if self.family else self.name

    def fit(self, lib: Library, style: Thing) -> Fit:
        return lib.fit(style, self.thing if self.thing and self.thing.sizes else self.family)


def of_sheet(call: Call, sheet: str = "", model: str = "", on: str = "") -> Hand:
    """The hand of a sheet, or of a model named by the kind of picture it draws or by its file. `on` is the card it is about to be drawn with."""
    try:
        paper = sheets.read(call, sheet)
        version = paper.version() if paper.now else None
    except Trouble:
        if sheet:
            raise
        paper = version = None
    card = shelf.cards().get(on or (version.card if version else "")) or shelf.card("text_to_picture")
    settings = version.settings if version else {}
    if model and model not in {choice.id for choice in card.choices}:
        return _of_file(call, model)
    if model or version is None or version.card != card.id:
        choice = card.choice(model) if model else suits(call, card.choices)
    else:
        choice = card.choice(version.choice)
    same = version is not None and version.choice == choice.id
    base = str(settings.get("base", "")) if same else ""
    hand = of_choice(call, card, choice, base)
    return Hand(card.id, choice.id, hand.name, hand.thing, hand.family, tuple(settings.get("styles", ())), base, paper.id if paper else "")


def of_choice(call: Call, card: shelf.Card, choice: shelf.Choice, base: str = "") -> Hand:
    lib = library(call)
    name = base or painter(choice) or card.painter(choice)
    if name and not base and choice.model:
        name = names_in_comfy(call, choice.model).get(name, name)
    thing = lib.find(call, "base", name) if name else None
    family = (lib.family(thing) if thing else None) or kind_of(choice)
    return Hand(card.id, choice.id, call.say(f"card.{card.id}.model.{choice.id}"), thing, family)


def painter(choice: shelf.Choice) -> str:
    """The file that paints, by the name the model list has for it."""
    bundle = catalogue()["bundles"].get(choice.model, {})
    return next((catalogue()["files"][file]["name"] for file in bundle.get("files", ()) if catalogue()["files"][file]["folder"] in FOLDERS["base"]), "")


def kind_of(choice: shelf.Choice) -> Family | None:
    files = set(catalogue()["bundles"].get(choice.model, {}).get("files", ()))
    return next((family for family in families().values() if files & set(family.files)), None)


def choices_of(family: Family | None) -> list[tuple[shelf.Card, shelf.Choice]]:
    """The ways this desk has to draw with a kind of base model."""
    if family is None:
        return []
    return [(card, choice) for card in shelf.cards().values() for choice in card.choices if kind_of(choice) is family]


def choice_for(call: Call, thing: Thing, family: Family | None) -> shelf.Choice | None:
    """The way to draw with a file. A person's own base model is drawn the way the plain one of its kind is, unless its name says that it was made for few steps. For a style it is the first one whose model is here."""
    choices = [choice for _, choice in choices_of(family)]
    if thing.file.kind != "base":
        return next((choice for choice in choices if not missing(call, choice.model)), choices[0] if choices else None)
    if own := next((choice for choice in choices if painter(choice) == thing.file.path.name), None):
        return own
    fast = "turbo" in thing.file.path.name.lower()
    return next((choice for choice in choices if fast or not bundle(choice.model).get("instead")), choices[0] if choices else None)


def _of_file(call: Call, model: str) -> Hand:
    lib = library(call)
    thing = lib.find(call, "base", model)
    if thing is None:
        things, _ = lib.look(call, "base")
        known = [choice.id for choice in shelf.card("text_to_picture").choices]
        raise Trouble("unknown_model", given=model, nearest=", ".join(near(model, [*known, *(other.title for other in things)])))
    return Hand(name=thing.title, thing=thing, family=lib.family(thing), base=thing.file.name)
