from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from ..hub import Answer, Call, Repair, Trouble, near, table, texts
from .. import words as wording
from ..models import as_comfy_names, ran
from ..hub import Sheet, Version
from . import dials, timing, wearing
from .dials import SIZE, Dial

HERE = Path(__file__).resolve().parent
_NOT_OFFERED = HERE.parent / "dev"
_LARGEST_SEED = 2**53 - 1
"""A browser reads a larger number as another one."""
ENVELOPES = ("draw", "line", "colour", "change", "move", "solid", "use")
"""Where the cards lie on the page, in this order. Their names are `desk.envelope.<id>`."""
_HARMLESS = "a paper boat on a quiet lake"
PICTURES = ("from", "to", "good", "moves", "samples")
ControlKind = Literal["choice", "number", "switch", "seed", "words", "style"]


@dataclass(frozen=True)
class Control:
    """One setting a person may change. Its name and options have texts under `card.<card>.<control>`.

    A choice whose options name dials is a preset: a word for values, never a setting of its own. `only_for` names the models it is for;
    two presets of one name are the same word for two models. `above` names a dial and the value above which this setting does anything.
    """

    id: str
    kind: ControlKind
    default: Any = None
    options: dict[str, dict[str, Any]] = field(default_factory=dict)
    low: float = 0
    high: float = 1
    step: float = 0.05
    only_for: tuple[str, ...] = ()
    above: tuple[str, float] | tuple[()] = ()

    def is_for(self, choice: Choice) -> bool:
        return choice.id in (self.only_for or [choice.id])

    def acts(self, settings: Mapping[str, Any]) -> bool:
        """Whether it does anything with these settings."""
        return not self.above or settings.get(self.above[0], 0) > self.above[1]


@dataclass(frozen=True)
class Choice:
    """One way to do the card's work: a graph, the bundle of `models.json` it loads, and the writing card for its words.

    `seconds` are measured, by the name of the graphics card. `smallest_card` is the memory in GB of the
    smallest one it was run on, 0 while it was run on none: then nothing is said of a size. `took_gb` is what it needed there, and
    `measured_with` the settings behind the seconds where they were not the tested ones, such as the number of places.
    `when_here` puts it before the others once its files lie on this computer; nobody is asked to load it for that.
    `reads` lists the languages the model understands, all of them when empty. `lead` goes before a bare idea that no AI
    turned into words for the model, and `gone` says to take away what is marked. `example` is a whole prompt with everybody's clothes or nobody in it, for whatever goes to others before anybody wrote. `dials` are what may be turned, first what changes the picture most; `pixels` is the fewest and the
    most this model draws well. `strength` is how far a style is worth turning on it. `once` are words that stood for values on sheets of
    earlier days, by setting. `without` are files of the model that only the graphs of other cards load, by their id in `models.json`.
    """

    id: str
    graph: str
    model: str
    writing: str
    seconds: dict[str, float] = field(default_factory=dict)
    smallest_card: int = 0
    took_gb: float = 0
    measured_with: dict[str, Any] = field(default_factory=dict)
    when_here: bool = False
    reads: tuple[str, ...] = ()
    lead: str = ""
    gone: str = ""
    example: str = ""
    dials: tuple[Dial, ...] = ()
    pixels: tuple[int, ...] = ()
    strength: Dial = Dial("strength", 0, 1.2, 0.05, five=(0, 0.3, 0.6, 0.9, 1.2))
    once:dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    without: tuple[str, ...] = ()

    def dial(self, name: str) -> Dial | None:
        return next((dial for dial in self.dials if dial.id == name), None)

    def loads(self, absent: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        """Those of these files that this graph cannot do without."""
        return [file for file in absent if file.get("id") not in self.without]

    @property
    def clothes(self) -> bool:
        """Whether it leaves clothes out of a picture when its words name none. Where it only colours given lines, they are drawn already."""
        return self.lead == "safe, " or self.writing == "anima_lines"

    @property
    def advice(self) -> str:
        folder = next((folder for folder in (HERE, _NOT_OFFERED) if (folder / "writing" / f"{self.writing}.md").is_file()), HERE)
        return (folder / "writing" / f"{self.writing}.md").read_text(encoding="utf-8") if self.writing else ""


@dataclass(frozen=True)
class Card:
    """`place` is its order in the envelope. `wishes` are everyday words for what it does, by language."""

    id: str
    envelope: str
    takes: dict[str, str]
    gives: str
    controls: tuple[Control, ...]
    choices: tuple[Choice, ...]
    folder: Path
    part: str = ""
    """The part of the pack it belongs to, for whoever takes that part alone."""
    place: int = 99
    wishes: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def pictures(self) -> list[str]:
        """What its folder shows of it: `to` is what it made, `from` what that was made of, `good` several things it does well, `moves` the result as it moves, and `samples` the options of its first choice side by side, where there is such a thing."""
        return [which for which in PICTURES if (self.folder / f"{which}.webp").is_file()]

    page = ""
    """The address of a module with a sheet of its own for the page. Only add-ons have one."""

    is_own = False
    """Whether the person made it. Such a card does a few things in its own way."""

    def anything(self, choice: Choice) -> str:
        """Words for somebody who has no idea yet, or nothing when this card needs one."""
        return ""

    def ready(self, call: Call, choice: Choice) -> None:
        """Raise a Trouble when something it needs beside the bundle of its model is not here."""

    def in_comfy(self, call: Call, choice: Choice, graph: dict[str, Any]) -> dict[str, Any]:
        """The graph with every model file under the name ComfyUI has for it now."""
        return as_comfy_names(call, choice.model, graph)

    def described(self, graph: dict[str, Any], definitions: dict[str, Any]) -> dict[str, Any]:
        """What ComfyUI says about the nodes, for the one who lays the sheet."""
        return definitions

    def knobs(self, call: Call) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
        """Rulers for something it takes that is a list, such as its lamps: each knob says `of` which list and `at` which place. Then the names of the places, by list."""
        return [], {}

    def painter(self, choice: Choice) -> str:
        """The file that paints, when no bundle of the model list says it."""
        return ""

    def timed(self, call: Call, *each: dict[str, Any]) -> float | None:
        """The seconds of a card that is more than one drawing, 0 while they are not known."""

    def needs_sheet(self, call: Call, given: dict[str, Any]) -> bool:
        """Whether it goes on with the last sheet when none is named."""
        from . import takes

        return takes.needs_sheet(self.takes)

    def draw(self, call: Call, given: dict[str, Any], held: Iterable[str] | None) -> Answer | None:
        """The answer of `make` for a card that is more than one drawing, or None."""

    def how(self, paper: Sheet | None = None) -> str:
        """How to write for this card whatever the model, where that is more than its own sentence. With a sheet: for what comes next on it."""
        return ""

    def asked(self, call: Call, paper: Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
        """What was asked for, in the words and settings the graph takes."""
        return given

    def titled(self, call: Call, idea: str, settings: Mapping[str, Any]) -> str:
        """What stands on the yellow slip for these settings. Most cards leave it as the person said it."""
        return idea

    keeps_all = False
    """Whether its values stay when it goes on with another place of the same picture."""

    def joined(self, given: dict[str, Any], lies: Mapping[str, Any]) -> dict[str, Any]:
        """Settings with what was given of a part of one, such as how warm a lamp is, joined to what lies there."""
        return given

    def each(self, words: str) -> list[str]:
        """The words of every picture that has words of its own."""
        return [words]

    def plain(self, prompt: str) -> str:
        """The words of a prompt that are for the model."""
        return prompt

    def plainly(self, choice: Choice, idea: str, says: str, settings: Mapping[str, Any], paper: Sheet | None = None) -> str:
        """The words for the model when nobody wrote a prompt: what the person said, and what has to agree with what lies there."""
        return choice.lead + self.dressed(choice, ", ".join(filter(None, (idea.removeprefix(choice.lead), says))))

    def dressed(self, choice: Choice, said: str) -> str:
        """Plain words with everybody's clothes for a model that would leave them out. What has to be put into English first gets them there."""
        if not choice.clothes or wording.is_foreign(said) or wording.perhaps_foreign(said):
            return said
        its = wording.dressed(said)
        return its.removesuffix(", no humans") if self.takes.keys() & {"mark", "paper"} else its  # somebody may stand beside it

    def own_words(self, choice: Choice) -> str:
        """What the graph of a card says to its model when the card asks nobody for words."""
        recipe = self.recipe(choice) if choice.graph and "words" not in self.takes.values() else {}
        for place in recipe.get("bind", {}).get("prompt", ()):
            node, _, port = place.rpartition(".")
            return self._file(choice)[node]["inputs"][port]
        return ""

    def example(self, choice: Choice, settings: Mapping[str, Any]) -> str:
        """The words of a graph that goes to somebody else before anybody wrote any: the whole prompt of ours for a model that leaves clothes out, else our example in English."""
        if self.own_words(choice) or "prompt" not in self.recipe(choice)["bind"]:
            return ""
        if choice.example:
            return "\n".join(self.each(choice.example))
        if self.is_own and choice.clothes:
            return next(one.example for one in ours()["text_to_picture"].choices if one.lead == choice.lead)
        if choice.gone and "mark" not in self.takes.values():
            return choice.gone
        idea = _HARMLESS if self.is_own else texts.load("en").get(f"card.{self.id}.example", _HARMLESS)
        return "\n".join(self.spread(self.plainly(choice, idea, "", settings), settings))

    def spread(self, words: str, settings: Mapping[str, Any]) -> list[str]:
        """The words of every picture when nobody wrote a prompt and there is only what the person said."""
        return self.each(words)

    def several(self, words: str, settings: Mapping[str, Any], written: str = "", paper: Sheet | None = None) -> list[dict[str, Any]]:
        """For a card that makes many pictures in one go, what sets each of them apart. Its graph then has a part `drafts` that saves them in this order. `written` is the prompt as it was sent."""
        return []

    def take_in(self, call: Call, paper: Any, version: Any, picture: Any) -> Any:
        """The version that holds a picture made elsewhere for this one. Most cards wait for none."""
        raise Trouble("waits_for_no_picture")

    def lay_out(self, call: Call, paper: Any, choice: Choice, wanted: dict[str, Any]) -> Answer | None:
        """The answer of `make` for a card that is not drawn here: `wanted` is everything the next version holds. None for all others."""

    def choice(self, wanted: str) -> Choice:
        for choice in self.choices:
            if choice.id == wanted:
                return choice
        raise Trouble("unknown_model", given=wanted, nearest=", ".join(near(wanted, [c.id for c in self.choices])))

    def like(self, version: Version) -> Choice | None:
        """The model that drew this version, if the card draws with it too, so that a change looks as if it had always been there."""
        return next((choice for choice in self.choices if choice.id == version.choice), None)

    def graph(self, choice: Choice, values: dict[str, Any]) -> dict[str, Any]:
        """The flat graph ComfyUI runs, with the values written where the recipe says."""
        graph = self._file(choice)
        places = graph.pop("_sheet")["bind"]
        for name, value in self._bound(self.spelled_out(values, choice)).items():
            for place in places.get(name, []):
                node, port = place.rsplit(".", 1)
                graph[node]["inputs"][port] = value
        return wearing.put_on(graph, values)

    def recipe(self, choice: Choice) -> dict[str, Any]:
        return self._file(choice)["_sheet"]

    def _file(self, choice: Choice) -> dict[str, Any]:
        return json.loads((self.folder / "graphs" / choice.graph).read_text(encoding="utf-8"))

    def tested(self, choice: Choice) -> dict[str, Any]:
        """The value of every dial as it stands in the graph."""
        graph = self._file(choice)
        places = {dial.id: graph["_sheet"]["bind"][dial.id][0].rpartition(".") for dial in choice.dials}
        return {name: dials.whole(value) if isinstance(value := graph[node]["inputs"][port], float) else value for name, (node, _, port) in places.items()}

    def presets(self, choice: Choice) -> list[Control]:
        return [control for control in self.controls if self._is_preset(control) and control.is_for(choice)]

    def _is_preset(self, control: Control) -> bool:
        """The cards of a desk may still hold choices that are settings of their own."""
        turned = {dial.id for choice in self.choices for dial in choice.dials}
        return control.kind == "choice" and any(control.options.values()) and all(turned >= {*values} for values in control.options.values())

    def own_controls(self, choice: Choice | None = None) -> list[Control]:
        """What is a setting in its own right, of one model or of any: everything but the presets."""
        return [control for control in self.controls if not self._is_preset(control) and (choice is None or control.is_for(choice))]

    def own_dial(self, name: str) -> Dial | None:
        """A number of the card itself, the same for every model, turned like any other."""
        return next((Dial(control.id, control.low, control.high, control.step) for control in self.own_controls() if control.id == name and control.kind == "number"), None)

    def spelled_out(self, given: Mapping[str, Any], choice: Choice) -> dict[str, Any]:
        """Settings with their values instead of the words for them. A number given beside a word is what counts."""
        said, words = dict(given), {}
        if choice.dial("width") and (pair := re.fullmatch(r"\s*(\d+)\s*[x×*]\s*(\d+)\s*", str(said.get("size", "")))):
            del said["size"]
            words = dict(zip(SIZE, map(int, pair.groups())))
        meant = {control.id: control for control in self.presets(choice)} | {name: Control(name, "choice", options=options) for name, options in choice.once.items()}
        for name in [name for name in self._words() if name in said]:
            value = said.pop(name)
            words |= meant[name].options[_fitting(meant[name], value)] if name in meant else {}
        return {**words, **said}

    def _words(self) -> list[str]:
        """The settings that are only names for values, today or once."""
        return [*dict.fromkeys([*(control.id for control in self.controls if self._is_preset(control)), *(name for choice in self.choices for name in choice.once)])]

    def real_names(self, name: str, choice: Choice) -> list[str]:
        """The settings behind a word for them. Width and height are one thing to a person."""
        if name in ("size", *SIZE) and choice.dial("width"):
            return [*SIZE]
        if name == "strength" and not self.own_dial(name):
            return ["styles"]
        if name not in self._words():
            return [name]
        options = next((control.options for control in self.presets(choice) if control.id == name), choice.once.get(name, {}))
        return [*dict.fromkeys(value for values in options.values() for value in values)]

    def standing(self, settings: Mapping[str, Any], choice: Choice) -> dict[str, str]:
        """The presets whose values are the ones that are set. A number of somebody's own is no preset."""
        stand = ((control.id, option) for control in self.presets(choice) for option, values in control.options.items() if values and all(settings.get(name) == value for name, value in values.items()))
        return dict(stand)

    def settings(self, given: Mapping[str, Any], choice: Choice, known: Mapping[str, Iterable[str]] = {}, drawn: Iterable[Mapping[str, Any]] = ()) -> dict[str, Any]:
        """Every setting of this model with the value it draws with: what was given, brought to what the model can do, and what was tested for the rest.

        `known` is what ComfyUI takes for each dial. A number that stands in `drawn` stays as it is if ComfyUI takes it: somebody typed
        it into ComfyUI's own field and has its picture.
        """
        given = self.spelled_out(given, choice)
        controls = {control.id: control for control in self.own_controls(choice)}
        for name in given:
            if not (name in controls or choice.dial(name) or name in self.takes or name in wearing.NAMES):
                self._not_here(name, choice)
        values = {**self.tested(choice), **{name: value for name, value in given.items() if value is not None}}
        before = [*drawn]

        def stands(*names: str) -> dict[str, Any]:
            return next(({name: was[name] for name in names} for was in before if all(name in was and dials.same_number(values.get(name), was[name]) and dials.within(was[name], known.get(name, ())) for name in names)), {})

        turned = {dial.id: dial.fitted(values[dial.id], known.get(dial.id, ())) for dial in choice.dials if dial.id not in SIZE}
        turned |= {dial.id: value for dial in choice.dials if dial.is_number and dial.id not in SIZE for value in stands(dial.id).values()}
        size = stands(*SIZE) or dials.fitted_size(*(values[name] for name in SIZE), {name: choice.dial(name) for name in SIZE}, choice.pixels) if choice.dial("width") else {}
        own = {name: _fitting(control, control.default if given.get(name) is None else given[name]) for name, control in controls.items()}
        return self.said({**size, **turned, **own, **wearing.worn(given)})

    def said(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Without what is only asked for now and then and was left empty."""
        empty = {control.id for control in self.controls if control.above and not settings.get(control.id)}
        return {name: value for name, value in settings.items() if name not in empty}

    def has(self, name: str, choice: Choice) -> bool:
        """Whether this is a setting of the card today. A sheet may remember one that was taken away since."""
        return bool(choice.dial(name)) or name in self.takes or name in ("seed", *wearing.NAMES) or name in {control.id for control in self.controls if control.is_for(choice)}

    def _not_here(self, name: str, choice: Choice) -> None:
        other = next((other for other in self.choices if other.dial(name) or any(control.id == name for control in self.own_controls(other))), None)
        if other:
            raise Trouble("dial_not_here", model=choice.id, setting=name, other=other.id)
        known = [control.id for control in self.controls] + [dial.id for dial in choice.dials]
        raise Trouble("unknown_setting", card=self.id, given=name, nearest=", ".join(near(name, known)))

    def _bound(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Settings as the graph takes them: a choice of the card stands for the values listed beside it."""
        chosen = {control.id: control.options for control in self.own_controls() if control.kind == "choice"}
        values: dict[str, Any] = {}
        for name, value in settings.items():
            values |= chosen[name][value] if name in chosen else {name: value}
        return values

    def known(self, call: Call, choice: Choice) -> dict[str, list[Any]]:
        """What ComfyUI takes for each dial: the values of a choice in its own words, the ends of a number. A node says it, so an add-on may have made a list longer."""
        graph = self._file(choice)
        places = {dial: graph["_sheet"]["bind"][dial.id][0].rpartition(".") for dial in choice.dials}
        kinds = {graph[node]["class_type"] for node, _, _ in places.values()}
        told = call.running()
        nodes = {kind: _described(told, kind, self.is_own) for kind in sorted(kinds)}
        return {dial.id: (_ends if dial.is_number else _listed)(nodes[graph[node]["class_type"]], port) for dial, (node, _, port) in places.items()}


def _described(comfy: Any, kind: str, anew: bool) -> dict[str, Any]:
    """The dials of our own cards are turned on nodes whose lists stand from the start of ComfyUI to its end. On a card of the person's own any list may turn, also one of files."""
    if anew:
        return comfy.get(f"/object_info/{quote(kind)}").get(kind, {})
    try:
        return _node(comfy, kind)
    except KeyError:
        return {}


@lru_cache(maxsize=256)
def _node(comfy: Any, kind: str) -> dict[str, Any]:
    return comfy.get(f"/object_info/{quote(kind)}")[kind]


def _said(node: dict[str, Any], port: str) -> list[Any]:
    return next((group[port] for group in node.get("input", {}).values() if port in group), [[]])


def _listed(node: dict[str, Any], port: str) -> list[str]:
    said = _said(node, port)
    return [*said[0]] if isinstance(said[0], list) else [*(said[1].get("options") or [])]


def _ends(node: dict[str, Any], port: str) -> list[float]:
    facts = next(iter(_said(node, port)[1:]), {})
    return [facts["min"], facts["max"]] if {"min", "max"} <= facts.keys() else []


_kinds: dict[tuple[str, str], type[Card]] = {}


def kind(gives: str = "", *, takes: str = "") -> Callable[[type[Card]], type[Card]]:
    """Name the class for every card that gives this, or for every card that takes this."""

    def register(card: type[Card]) -> type[Card]:
        _kinds[("takes", takes) if takes else ("gives", gives)] = card
        return card

    return register


_names: list[Callable[[Call, str], str]] = []


def named(means: Callable[[Call, str], str]) -> Callable[[Call, str], str]:
    """Offer a function that knows a card by a name in the words, when nobody named the card."""
    _names.append(means)
    return means


def meant_by(call: Call, words: str) -> str:
    return next((card for means in _names if words and (card := means(call, words)) in cards()), "")


_more: list[Callable[[], dict[str, Card]]] = []


def bring(more: Callable[[], dict[str, Card]]) -> None:
    """Put further cards on the shelf. They may come and go while ComfyUI runs, so they are asked for each time."""
    _more.append(more)


def cards() -> dict[str, Card]:
    known = ours()
    return {**known, **{id: card for more in _more for id, card in more().items() if id not in known}}


@lru_cache(maxsize=None)
def ours() -> dict[str, Card]:
    """The cards that come with the pack."""
    folders = [HERE, *([_NOT_OFFERED] if os.environ.get("UNDERLIGHT_DEV") else [])]
    found = [_read(path) for folder in folders for path in folder.glob("*/card.json")]
    return {card.id: card for card in sorted(found, key=lambda card: (ENVELOPES.index(card.envelope), card.place, card.id))}


cards.cache_clear = ours.cache_clear


@ran
def _ran_on(model: str) -> list[int]:
    return [choice.smallest_card for card in ours().values() for choice in card.choices if choice.model == model and choice.smallest_card]


@dataclass(frozen=True)
class Entry:
    """A card that opens what another card or an operation does already, at a beginning of its own. Nothing is drawn under its name.

    `opens` is that card or operation, `begins` what the page lays there first and `first` the step an AI begins with.
    `takes` is only for an operation; a card says itself what it takes.
    """

    id: str
    envelope: str
    place: int
    opens: str
    begins: str
    first: dict[str, Any]
    folder: Path
    takes: dict[str, str] = field(default_factory=dict)
    wishes: dict[str, tuple[str, ...]] = field(default_factory=dict)

    controls = ()
    pictures = Card.pictures


@lru_cache(maxsize=None)
def entries() -> dict[str, Entry]:
    found = (Entry(**json.loads(path.read_text(encoding="utf-8")), folder=path.parent, wishes=_wishes(path.parent)) for path in HERE.glob("*/entry.json"))
    return {entry.id: entry for entry in found}


def lying() -> list[Card | Entry]:
    """Everything in the envelopes, in order. What an add-on or the person brought comes after ours."""
    known = [*ours().values(), *entries().values()]
    return [*sorted(known, key=lambda one: (ENVELOPES.index(one.envelope), one.place, one.id)), *(card for id, card in cards().items() if id not in ours())]


def there(wanted: str) -> bool:
    return wanted in cards() or wanted in entries()


def card(wanted: str) -> Card:
    entry = entries().get(wanted)
    known = cards().get(entry.opens if entry else wanted)
    if known is None and entry:
        raise Trouble("card_draws_nothing", Repair("list_cards", {"card": wanted}), given=wanted, does=entry.opens)
    if known is None:
        raise Trouble("unknown_card", given=wanted, nearest=", ".join(near(wanted, [*cards(), *entries()])))
    return known


def for_another(card: Card, choice: Choice, given: dict[str, Any]) -> dict[str, Any]:
    """The same wish for another model, without the dials it does not have."""
    def of(one: Choice) -> set[str]:
        return {dial.id for dial in one.dials} | {control.id for control in card.own_controls(one)}

    foreign = set().union(*(of(other) for other in card.choices)) - of(choice)
    return {
        **given, "model": choice.id, "settings": {name: value for name, value in given.get("settings", {}).items() if name not in foreign},
        **({"asked_for": [name for name in given["asked_for"] if name not in foreign]} if "asked_for" in given else {}),
    }


@table.tells
def _named_by_nobody(call: Call, version: Version) -> dict[str, Any]:
    """On a card without words, such as one that grades, what stands on the slip was put together from its values."""
    card = cards().get(version.card)
    if card is None or card.is_own:
        return {}
    drew = next((choice for choice in card.choices if choice.id == version.choice), None)
    return {} if (drew.writing if drew else any(choice.writing for choice in card.choices)) else {"words_by": "its settings"}


def is_wall(version: Version) -> bool:
    """Many pictures of which nobody has picked one yet."""
    card = cards().get(version.card)
    return card is not None and card.gives == "drafts" and len(version.pieces) > 1


def told(call: Call, card: Card | Entry) -> dict[str, Any]:
    """Everything about a card in the reader's language, with the dials and the writing card of each model."""
    if isinstance(card, Entry):
        its = {"envelope": card.envelope, "opens": card.opens, **{key: call.say(f"card.{card.id}.{key}") for key in ("name", "line", "example")}}
        inside = told(call, cards()[card.opens]) if card.opens in cards() else {"takes": card.takes, "gives": "file", "settings": [], "models": []}
        return {**inside, "id": card.id, **its, "how": "\n".join(filter(None, (_as_called(call, call.say(f"card.{card.id}.how")), inside.get("how"))))}

    def say(key: str) -> str:
        return call.say(f"card.{card.id}.{key}")

    def written(key: str) -> bool:
        return texts.has(f"card.{card.id}.{key}")

    def setting(control: Control) -> dict[str, Any]:
        options = {"options": {option: say(f"{control.id}.{option}") for option in control.options}} if control.options else {}
        stands_for = {"stands_for": control.options} if card._is_preset(control) else {"default": control.default}
        only = {**({"only_for": list(control.only_for)} if control.only_for else {}), **({"above": dict([control.above])} if control.above else {})}
        reach = {"low": control.low, "high": control.high, "step": control.step} if control.kind == "number" else {}
        return {"id": control.id, "name": say(control.id), "kind": control.kind, **stands_for, **reach, **options, **only}

    def model(choice: Choice) -> dict[str, Any]:
        return {"id": choice.id, "name": say(f"model.{choice.id}"), **({"good_for": say(f"good.{choice.id}")} if written(f"good.{choice.id}") else {}), **timing.told(call, card, choice, *[{}] * in_one_go(card, choice)), **_turned(call, card, choice), "writing": choice.advice}

    models = [model(choice) for choice in card.choices]
    if call.door != "page":
        told_at: dict[str, str] = {}
        for one in models:
            one["writing"] = f"the same as {first}" if (first := told_at.setdefault(one["writing"], one["id"])) != one["id"] and one["writing"] else one["writing"]
    return {
        "id": card.id, **({"own": True} if card.is_own else {}), "envelope": card.envelope, "name": say("name"), "line": say("line" if written("line") else "promise"), "takes": card.takes, "gives": card.gives,
        **({"example": say("example")} if written("example") else {}),
        **({"how": _as_called(call, how)} if (how := card.how() or (say("how") if written("how") else "")) else {}),
        "settings": [setting(control) for control in card.controls],
        "models": models,
    }


def _as_called(call: Call, how: str) -> str:
    """A chat reaches most steps through `do_more` and `read_more`; a terminal has each of them under its own name."""
    return how if call.door == "chat" else re.sub(r'(?:do|read)_more\(what="(\w+)"(?:, with=(\{[^()]*\}))?\)', lambda found: f"{found[1]} {found[2] or ''}".strip(), how)


def in_one_go(card: Card, choice: Choice, settings: Mapping[str, Any] = {}) -> int:
    """How many pictures one press makes."""
    if card.gives != "drafts":
        return 1
    own = {name: value for name, value in settings.items() if name in {control.id for control in card.own_controls(choice)}}
    return max(1, len(card.several("", card.settings({**own, "seed": 0}, choice))))


def _turned(call: Call, card: Card, choice: Choice) -> dict[str, Any]:
    """The dials of a model: a line each for an AI, everything a page needs to draw them for the page."""
    if not choice.dials:
        return {}
    tested = card.tested(choice)
    if call.door == "page":
        known = card.known(call, choice)
        return {**({"once": choice.once} if choice.once else {}), "dials": [
            {"id": dial.id, "name": dial_name(call, card, dial.id), "tested": tested[dial.id], **({"inside": True} if dial.inside else {}), **ends(call, card, choice, dial.id), **({"low": dial.low, "high": dial.high, "step": dial.step} if dial.is_number else {"tried": dial.tried, "all": known[dial.id]})}
            for dial in choice.dials
        ]}
    return {"dials": {dial.id: f"{dial.low:g} to {dial.high:g}, tested {tested[dial.id]}" if dial.is_number else f"tested {tested[dial.id]}, also {', '.join(value for value in dial.tried if value != tested[dial.id])}" for dial in choice.dials}}


def dial_name(call: Call, card: Card, dial: str) -> str:
    """A dial is called the same on every card of ours. One of the person's own may have two of a kind, or one nobody else has."""
    own = f"card.{card.id}.knob.{dial}"
    return call.say(own if texts.has(own) else f"cards.dial.{dial}")


def ends(call: Call, card: Card, choice: Choice, dial: str) -> dict[str, list[str]]:
    """What turning does, at both ends of the ruler. A model may have words of its own for it."""
    for of in (f"{choice.id}.{dial}", dial):
        keys = [f"card.{card.id}.ends.{of}.{end}" for end in ("low", "high")]
        if all(map(texts.has, keys)):
            return {"ends": [call.say(key) for key in keys]}
    return {}


def _fitting(control: Control, value: Any) -> Any:
    if control.kind == "choice" and value not in control.options:
        raise Trouble("not_a_choice", argument=control.id, given=value, choices=", ".join(control.options))
    if control.kind == "number":
        return dials.whole(min(max(dials.as_number(control.id, value), control.low), control.high))
    if control.kind == "seed" and value is not None:
        return min(max(int(dials.as_number(control.id, value)), 0), _LARGEST_SEED)
    return value


def _dial(data: dict[str, Any]) -> Dial:
    return Dial(**{**data, "tried": tuple(data.get("tried", ())), "five": tuple(data.get("five", ()))})


def _read(path: Path) -> Card:
    return from_json(json.loads(path.read_text(encoding="utf-8")), path.parent)


def from_json(data: dict[str, Any], folder: Path) -> Card:
    data = dict(data)
    controls = tuple(Control(**{**c, "only_for": tuple(c.get("only_for", ())), "above": tuple(c.get("above", ()))}) for c in data.pop("controls"))
    choices = tuple(Choice(**{
        **c, "reads": tuple(c.get("reads", ())), "pixels": tuple(c.get("pixels", ())), "without": tuple(c.get("without", ())), "dials": tuple(map(_dial, c.get("dials", ()))),
        **({"strength": _dial({"id": "strength", **c["strength"]})} if "strength" in c else {}),
    }) for c in data.pop("choices"))
    data["envelope"] = {"edit": "change"}.get(data["envelope"], data["envelope"])  # what cards said before there were seven
    sides = [("gives", data["gives"]), *(("takes", what) for what in data["takes"].values())]
    made = next((_kinds[side] for side in sides if side in _kinds), Card)
    return made(**data, controls=controls, choices=choices, folder=folder, wishes=_wishes(folder))


def _wishes(folder: Path) -> dict[str, tuple[str, ...]]:
    words = folder / "wishes.json"
    return {language: tuple(said) for language, said in json.loads(words.read_text(encoding="utf-8")).items()} if words.is_file() else {}
