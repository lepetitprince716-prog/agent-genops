from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...cards import shelf
from ...hub import Answer, Call, Next, Trouble, sheets
from ...hub.sheets import stamp
from .. import outside
from ..outside import OutsideCard, read_card
from . import rules

_TURNED = ("stylize", "chaos", "weird")


@dataclass(frozen=True)
class Midjourney(OutsideCard):
    """The prompt is the one truth: every value on a ruler stands in it as a parameter, and one that was written into it moves the ruler."""

    def finished(self, call: Call, choice: shelf.Choice, wanted: dict[str, Any]) -> dict[str, Any]:
        words, said = rules.apart(wanted["prompt"])
        found = self._said(said, choice)
        held = {*wanted["touched"]}
        settings = {**wanted["settings"], **{name: value for name, value in found.items() if name in choice.tested and name not in held or name == "raw" and name not in held}}
        kind = wanted["choice"] if "model" in held else found.get("model", wanted["choice"])
        rest = [(name, value) for name, value in said if not self._has_a_ruler(name, value)]
        return {**wanted, "choice": kind, "settings": settings, "prompt": rules.together(words, [*spelled(settings, self.choice(kind)), *rest])}

    def asks(self, call: Call, paper: sheets.Sheet, version: sheets.Version) -> Answer:
        answer = super().asks(call, paper, version)
        if call.door == "page":
            return answer
        found = [call.say(f"midjourney.found.{one.code}", **one.facts) for one in rules.check(version.prompt)]
        told = {**answer.result, "prompt_as_it_will_be_sent": version.prompt, **({"look_at": found} if found else {}), "whose_turn": call.say("midjourney.persons_turn")}
        return Answer(told, Next("wait", {"id": paper.id}, call.say("card.midjourney.asks")))

    def take_in(self, call: Call, paper: sheets.Sheet, version: sheets.Version, picture: Any) -> sheets.Version:
        """The picture the person chose there lands on the sheet it was meant for. A second one becomes a version beside it."""
        if version.card != self.id:
            raise Trouble("midjourney_not_its_sheet")
        its = version
        if its.state != "yours":
            kept = {name: value for name, value in its.settings.items() if name != "came_at"}
            its = sheets.add(call, paper.id, state="yours", card=its.card, choice=its.choice, idea=its.idea, prompt=its.prompt, written_by=its.written_by, added=its.added, settings=kept, touched=its.touched, source=its.source)
        return outside.bring_in(call, paper, its, picture, settings={**its.settings, "came_at": stamp()})

    def _said(self, said: list[tuple[str, str]], choice: shelf.Choice) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for name, value in said:
            plain = rules.SHORT.get(name.lower(), name.lower())
            if plain == "raw" or (plain, value) == ("style", "raw"):
                found["raw"] = True
            elif plain in _TURNED and rules._within(value, *rules._REACH[plain]):
                found[plain] = shelf.dials.whole(float(value))
            elif plain == "ar" and value in choice.offers["ar"]:
                found["ar"] = value
            elif model := self._model(plain, value):
                found["model"] = model
        return found

    def _has_a_ruler(self, name: str, value: str) -> bool:
        plain = rules.SHORT.get(name.lower(), name.lower())
        return plain == "raw" or (plain, value) == ("style", "raw") or plain in _TURNED and rules._within(value, *rules._REACH[plain]) or plain == "ar" and value in self.choices[0].offers["ar"] or bool(self._model(plain, value))

    def _model(self, plain: str, value: str) -> str:
        return next((choice.id for choice in self.choices if choice.graph == f"--{plain} {value.removesuffix('.0')}"), "")


def spelled(settings: dict[str, Any], choice: shelf.Choice) -> list[tuple[str, str]]:
    """The values as Midjourney reads them. What it does by itself is left out, except the shape and the model."""
    short = {"stylize": "s", "chaos": "c", "weird": "w"}
    model, number = choice.graph.removeprefix("--").split()
    turned = [(short[name], str(settings[name])) for name in _TURNED if settings.get(name) not in (None, choice.tested[name])]
    return [("ar", str(settings["ar"])), *turned, *([("raw", "")] if settings.get("raw") else []), (model, number)]


@lru_cache(maxsize=1)
def the_card() -> Midjourney:
    return Midjourney(**read_card(Path(__file__).parent)[0])


def cards() -> list[Midjourney]:
    return [the_card()]
