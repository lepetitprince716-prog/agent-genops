"""A card made of what somebody just did: the same steps with the same settings, one version for each, on another idea or another picture."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..cards import drawing, on_top, shelf, takes, timing
from ..hub import Answer, Call, Trouble, sheets, texts
from ..hub.sheets import Sheet, Version
from ..models import missing
from . import running
from .own_card import OwnCard, OwnChoice, plain

_OF_ONE_PICTURE = {"picture", "unlit", "unlettered", "drawing", "areas", "colours"}
"""A version of the sheet, or numbers of its areas. A card finds the picture on top by itself."""


def taken_from(paper: Sheet, version: str = "") -> tuple[list[dict[str, Any]], Version | None]:
    """The steps that led to a version, and the picture somebody brought if it all began with one."""
    now, found = paper.version(version) if version else on_top(paper), []
    while now.card:
        card = shelf.card(now.card)
        found.insert(0, _step(card, now))
        if not takes.needs_sheet(card.takes) or not now.source:
            return found, None
        now = _behind(paper, now)
    return found, now


def _behind(paper: Sheet, version: Version) -> Version:
    """What a version was made of. Several tries lie between a picture and the one that was picked from them."""
    behind = paper.version(version.source)
    while sheets.tried(behind) and behind.source:
        behind = paper.version(behind.source)
    return behind


def _step(card: shelf.Card, version: Version) -> dict[str, Any]:
    choice = card.choice(version.choice)
    settings = {name: value for name, value in card.spelled_out(version.settings, choice).items() if card.has(name, choice) and name != "seed" and value not in (None, [], "")}
    hand = [name for name, what in card.takes.items() if what in running.BY_HAND and name in settings]
    kept = {name: _for_another(card.takes.get(name), value) for name, value in settings.items() if card.takes.get(name) not in running.BY_HAND | _OF_ONE_PICTURE}
    words = {name: value for name in ("idea", "prompt", "written_by", "added") if (value := getattr(version, name))}
    return {"card": card.id, "model": choice.id, **words, "settings": kept, **({"hand": hand} if hand else {})}


def _for_another(what: str | None, value: Any) -> Any:
    """Letters were set around the faces of one picture. The next one keeps their words and their manner, and finds its own room for them."""
    if what == "poster" and value.get("shown"):
        return {"words": value["words"], "look": value["shown"][0]["look"], "voice": value["shown"][0]["voice"]}
    return value


@dataclass(frozen=True)
class OwnSteps(OwnCard):
    """Outside it is the card of its first step, with the settings that step had. The others follow by themselves."""

    steps: tuple[dict[str, Any], ...] = ()
    first: shelf.Card | None = None

    def _file(self, choice: shelf.Choice) -> dict[str, Any]:
        return self.first._file(self.first.choice(self.steps[0]["model"]))

    def tested(self, choice: shelf.Choice) -> dict[str, Any]:
        first = super().tested(choice)
        return {**first, **{name: value for name, value in self.steps[0]["settings"].items() if name in first}}

    def ready(self, call: Call, choice: shelf.Choice) -> None:
        """Nobody waits for the third step to hear that its model is missing."""
        for card, its, _ in self._each():
            card.ready(call, its)
            if its.model and (absent := missing(call, its.model)):
                raise drawing.not_here(its, absent)

    def in_comfy(self, call: Call, choice: shelf.Choice, graph: dict[str, Any]) -> dict[str, Any]:
        return self.first.in_comfy(call, self.first.choice(self.steps[0]["model"]), graph)

    def described(self, graph: dict[str, Any], definitions: dict[str, Any]) -> dict[str, Any]:
        return self.first.described(graph, definitions)

    def words(self, language: str) -> dict[str, str]:
        """What its first step calls things, under a name of its own."""
        first = f"card.{self.first.id}."
        known = self.first.words(language) if isinstance(self.first, OwnCard) else {key: text for key, text in texts.load(language).items() if key.startswith(first)}
        model = known.get(f"{first}model.{self.steps[0]['model']}", "")
        title = texts.load(language)["workshop.knob.title"]
        mine = {"name": plain(self.own["name"]), "promise": plain(self.own.get("promise") or self.own["name"]), "line": plain(self.own.get("promise") or self.own["name"]), "model.own": model, "title": title}
        return {**{f"card.{self.id}.{key.removeprefix(first)}": text for key, text in known.items()}, **{f"card.{self.id}.{key}": text for key, text in mine.items()}}

    def _each(self) -> list[tuple[shelf.Card, shelf.Choice, dict[str, Any]]]:
        return [(card, card.choice(step["model"]), step) for step in self.steps for card in [shelf.card(step["card"])]]

    def timed(self, call: Call, *each: dict[str, Any]) -> float:
        """All steps together. Nothing is said when one of them never ran here."""
        settings = each[0] if each else {}
        seconds = [timing.expected(call, card, choice, {**step["settings"], **(settings if step is self.steps[0] else {})}) for card, choice, step in self._each()]
        return round(sum(seconds), 1) if all(seconds) else 0

    def draw(self, call: Call, given: dict[str, Any], held: Iterable[str] | None) -> Answer:
        self.ready(call, self.choices[0])
        first, mine = self.steps[0], self._split(given["settings"])
        paper = sheets.read(call, given["sheet"]) if given["sheet"] or takes.needs_sheet(self.first.takes) else None
        words = {} if given["idea"] or given["prompt"] or not paper else {name: first.get(name, "") for name in ("idea", "prompt", "written_by", "added")}
        said = [*given["asked_for"], *(given["settings"] if call.door == "page" else ())]
        asked = {**given, **words, "card": first["card"], "model": first["model"], "sheet": paper.id if paper else "", "asked_for": [], "settings": {**first["settings"], **mine.get(0, {})}}
        answer = drawing.draw(call, asked, [name for name in dict.fromkeys([*(held or ()), *said]) if name not in _NOT_FIRST])
        if "sheet" not in answer.result:  # an AI has not written yet, so it gets the card to write by
            again = {name: value for name, value in answer.next.given.items() if name not in ("model", "settings")}
            return replace(answer, next=replace(answer.next, given={**again, "card": self.id, **({"settings": given["settings"]} if given["settings"] else {})}))
        running.begin(call, answer.result["sheet"], self.id, answer.result["version"], {str(number): settings for number, settings in mine.items() if number})
        by_hand = [step.get("idea", "") for step in self.steps if step.get("hand")]
        return Answer({**answer.result, "card": self.id, "steps": len(self.steps), **({"then_asks_for_a_place": by_hand} if by_hand else {})}, answer.next)

    def _split(self, settings: dict[str, Any]) -> dict[int, dict[str, Any]]:
        """Settings by the step they belong to. `title` is what the step says that sets letters."""
        parts: dict[int, dict[str, Any]] = {0: {name: value for name, value in settings.items() if name not in _NOT_FIRST}}
        for number, step in enumerate(self.steps):
            if "title" in settings and "poster" in step["settings"]:
                parts.setdefault(number, {})["poster"] = {**step["settings"]["poster"], "words": str(settings["title"])}
        return parts


_NOT_FIRST = ("title",)


def of_file(data: dict[str, Any], folder: Path, known: Mapping[str, shelf.Card]) -> OwnSteps:
    """The file names the steps. Everything one can turn comes from the card that does the first of them, as it is today."""
    own = data["own"]
    steps = tuple(own["steps"])
    first = known[steps[0]["card"]]
    choice, kept = first.choice(steps[0]["model"]), steps[0]["settings"]
    title = next((step["settings"]["poster"]["words"] for step in steps if "poster" in step["settings"]), None)
    controls = (*(replace(control, default=kept.get(control.id, control.default), only_for=("own",) if control.only_for and choice.id in control.only_for else control.only_for) for control in first.controls), *([shelf.Control("title", "words", title)] if title is not None else []))
    mine = OwnChoice(**{**{name: getattr(choice, name) for name in shelf.Choice.__dataclass_fields__}, "id": "own", "how": choice.advice, "seconds": {}})
    return OwnSteps(
        folder.name, data["envelope"], {name: what for name, what in first.takes.items() if what not in ("areas", "colours")}, known[steps[-1]["card"]].gives, controls, (mine,), folder,
        own=own, steps=steps, first=first,
    )
