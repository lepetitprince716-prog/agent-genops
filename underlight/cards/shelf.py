from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from ..hub import Call, Trouble, near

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
    """One way to do the card's work: a graph and the model files it loads. `seconds` holds measured times by card size."""

    id: str
    graph: str
    files: tuple[str, ...]
    writing: str
    seconds: dict[str, float] = field(default_factory=dict)
    first_seconds: dict[str, float] = field(default_factory=dict)
    smallest_card: int = 8


@dataclass(frozen=True)
class Card:
    id: str
    envelope: str
    takes: dict[str, str]
    gives: str
    controls: tuple[Control, ...]
    choices: tuple[Choice, ...]
    folder: Path

    def choice(self, wanted: str = "") -> Choice:
        if not wanted:
            return self.choices[0]
        for choice in self.choices:
            if choice.id == wanted:
                return choice
        raise Trouble("unknown_model", given=wanted, nearest=", ".join(near(wanted, [c.id for c in self.choices])))

    def graph(self, choice: Choice, values: dict[str, Any]) -> dict[str, Any]:
        """The flat graph ComfyUI runs, with the values written where the recipe says."""
        graph = json.loads((self.folder / "graphs" / choice.graph).read_text(encoding="utf-8"))
        places = graph.pop("_sheet")["bind"]
        for name, value in values.items():
            for place in places.get(name, []):
                node, port = place.rsplit(".", 1)
                graph[node]["inputs"][port] = value
        return graph

    def settings(self, given: dict[str, Any]) -> dict[str, Any]:
        known = {control.id: control for control in self.controls}
        for name in given:
            if name not in known:
                raise Trouble("unknown_setting", card=self.id, given=name, nearest=", ".join(near(name, known)))
        return {name: _fitting(control, given.get(name, control.default)) for name, control in known.items()}

    def bound(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Settings as the graph takes them: a choice stands for the values listed beside it."""
        values: dict[str, Any] = {}
        for control in self.controls:
            value = settings[control.id]
            values.update(control.options[value] if control.kind == "choice" else {control.id: value})
        return values


@lru_cache(maxsize=None)
def cards() -> dict[str, Card]:
    folders = [HERE, *([_NOT_OFFERED] if os.environ.get("UNDERLIGHT_DEV") else [])]
    return {card.id: card for folder in folders for path in sorted(folder.glob("*/card.json")) for card in [_read(path)]}


def card(wanted: str) -> Card:
    if wanted not in cards():
        raise Trouble("unknown_card", given=wanted, nearest=", ".join(near(wanted, cards())))
    return cards()[wanted]


def told(call: Call, card: Card) -> dict[str, Any]:
    say = lambda key: call.say(f"card.{card.id}.{key}")
    return {
        "id": card.id, "envelope": card.envelope, "name": say("name"), "promise": say("promise"), "takes": card.takes, "gives": card.gives,
        "settings": [{"id": c.id, "name": say(c.id), "kind": c.kind, "default": c.default, **({"options": {o: say(f"{c.id}.{o}") for o in c.options}} if c.options else {})} for c in card.controls],
        "models": [{"id": c.id, "name": say(f"model.{c.id}"), "seconds": c.seconds, "writing": c.writing} for c in card.choices],
    }


def _fitting(control: Control, value: Any) -> Any:
    if control.kind == "choice" and value not in control.options:
        raise Trouble("not_a_choice", argument=control.id, given=value, choices=", ".join(control.options))
    if control.kind == "number":
        return min(max(float(value), control.low), control.high)
    return value


def _read(path: Path) -> Card:
    data = json.loads(path.read_text(encoding="utf-8"))
    controls = tuple(Control(**c) for c in data.pop("controls"))
    choices = tuple(Choice(**{**c, "files": tuple(c["files"])}) for c in data.pop("choices"))
    return Card(**data, controls=controls, choices=choices, folder=path.parent)
