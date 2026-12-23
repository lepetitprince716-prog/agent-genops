from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from ..hub import Call, Trouble, near, texts
from ..hub.sheets import Version
from . import timing, wearing

HERE = Path(__file__).resolve().parent
_NOT_OFFERED = HERE.parent / "dev"
ControlKind = Literal["choice", "number", "switch", "seed", "words", "style"]


@dataclass(frozen=True)
class Control:
    """One setting a person may change. Its name and options have texts under `card.<card>.<control>`."""

    id: str
    kind: ControlKind
    default: Any = None
    options: dict[str, dict[str, Any]] = field(default_factory=dict)
    low: float = 0
    high: float = 1
    step: float = 0.05


@dataclass(frozen=True)
class Choice:
    """One way to do the card's work: a graph, the bundle of `models.json` it loads, and the writing card for its words.

    `seconds` are measured, by the name of the graphics card. `smallest_card` is the memory in GB it was shown to fit in.
    `reads` lists the languages the model understands, all of them when empty. `lead` goes before a bare idea that no AI
    turned into words for the model. `quick` holds what differs when the person
    wants it sooner: another graph and its seconds. A choice without it has one pace, and the card's `pace` does not apply.
    """

    id: str
    graph: str
    model: str
    writing: str
    seconds: dict[str, float] = field(default_factory=dict)
    smallest_card: int = 8
    reads: tuple[str, ...] = ()
    lead: str = ""
    quick: dict[str, Any] = field(default_factory=dict)

    def at(self, pace: str) -> Choice:
        return replace(self, **self.quick, quick={}) if pace == "quick" and self.quick else self

    @property
    def advice(self) -> str:
        path = HERE / "writing" / f"{self.writing}.md"
        return path.read_text(encoding="utf-8") if self.writing else ""


@dataclass(frozen=True)
class Card:
    id: str
    envelope: str
    takes: dict[str, str]
    gives: str
    controls: tuple[Control, ...]
    choices: tuple[Choice, ...]
    folder: Path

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
        for name, value in values.items():
            for place in places.get(name, []):
                node, port = place.rsplit(".", 1)
                graph[node]["inputs"][port] = value
        return wearing.put_on(graph, values)

    def recipe(self, choice: Choice) -> dict[str, Any]:
        return self._file(choice)["_sheet"]

    def _file(self, choice: Choice) -> dict[str, Any]:
        return json.loads((self.folder / "graphs" / choice.graph).read_text(encoding="utf-8"))

    def settings(self, given: dict[str, Any], choice: Choice) -> dict[str, Any]:
        known = {control.id: control for control in self.controls}
        for name in given:
            if name not in known and name not in self.takes and name not in wearing.NAMES:
                raise Trouble("unknown_setting", card=self.id, given=name, nearest=", ".join(near(name, known)))
        own = {name: _fitting(control, given.get(name, control.default)) for name, control in known.items() if choice.quick or name != "pace"}
        return {**own, **wearing.worn(given)}

    def bound(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Settings as the graph takes them: a choice stands for the values listed beside it."""
        values: dict[str, Any] = wearing.worn(settings)
        for control in self.controls:
            if control.id in settings:
                value = settings[control.id]
                values.update(control.options[value] if control.kind == "choice" else {control.id: value})
        return values

    def only_for(self, control: Control) -> list[str]:
        return [choice.id for choice in self.choices if choice.quick] if control.id == "pace" else []


@lru_cache(maxsize=None)
def cards() -> dict[str, Card]:
    folders = [HERE, *([_NOT_OFFERED] if os.environ.get("UNDERLIGHT_DEV") else [])]
    return {card.id: card for folder in folders for path in sorted(folder.glob("*/card.json")) for card in [_read(path)]}


def card(wanted: str) -> Card:
    if wanted not in cards():
        raise Trouble("unknown_card", given=wanted, nearest=", ".join(near(wanted, cards())))
    return cards()[wanted]


def told(call: Call, card: Card) -> dict[str, Any]:
    """Everything about a card in the reader's language, with the writing card of each model."""

    def say(key: str) -> str:
        return call.say(f"card.{card.id}.{key}")

    def setting(control: Control) -> dict[str, Any]:
        options = {"options": {option: say(f"{control.id}.{option}") for option in control.options}} if control.options else {}
        only = {"only_for": models} if (models := card.only_for(control)) else {}
        return {"id": control.id, "name": say(control.id), "kind": control.kind, "default": control.default, **options, **only}

    def model(choice: Choice) -> dict[str, Any]:
        quick = {"quick": timing.told(call, card.id, choice.at("quick"), "quick")} if choice.quick else {}
        pace = "careful" if choice.quick else ""
        return {"id": choice.id, "name": say(f"model.{choice.id}"), **timing.told(call, card.id, choice, pace), **quick, "writing": choice.advice}

    return {
        "id": card.id, "envelope": card.envelope, "name": say("name"), "promise": say("promise"), "takes": card.takes, "gives": card.gives,
        **({"how": say("how")} if f"card.{card.id}.how" in texts.load("en") else {}),
        "settings": [setting(control) for control in card.controls],
        "models": [model(choice) for choice in card.choices],
    }


def _fitting(control: Control, value: Any) -> Any:
    if control.kind == "choice" and value not in control.options:
        raise Trouble("not_a_choice", argument=control.id, given=value, choices=", ".join(control.options))
    if control.kind == "number":
        number = float(min(max(float(value), control.low), control.high))
        return int(number) if number.is_integer() else number
    return value


def _read(path: Path) -> Card:
    data = json.loads(path.read_text(encoding="utf-8"))
    controls = tuple(Control(**c) for c in data.pop("controls"))
    choices = tuple(Choice(**{**c, "reads": tuple(c.get("reads", ()))}) for c in data.pop("choices"))
    return Card(**data, controls=controls, choices=choices, folder=path.parent)
