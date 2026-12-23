"""A card made of what somebody just did: the same steps with the same settings, one version for each, on another idea or another picture."""
from __future__ import annotations

import re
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

_NAMED = re.compile(r"^(?:title|line|when|where|by)\s*[:：]", re.I | re.M)
_WORDS = ("idea", "prompt", "written_by", "added")
_OF_ONE_PICTURE = {"picture", "unlit", "unlettered", "drawing", "areas", "colours"}
"""A version of the sheet, or numbers of its areas. A card finds the picture on top by itself."""


def way_to(paper: Sheet, version: str = "") -> tuple[list[Version], Version | None]:
    """The versions that led to this one, each made by a card, and the picture somebody brought if it all began with one."""
    now, found = paper.version(version) if version else on_top(paper), []
    while now.card:
        found.insert(0, now)
        if not takes.needs_sheet(shelf.card(now.card).takes) or not now.source:
            return found, None
        now = _behind(paper, now)
    return found, now


def taken_from(way: list[Version]) -> list[dict[str, Any]]:
    """What was said anew at a step belongs to it. Words that only came along from the step before come along next time too."""
    found = [_step(shelf.card(version.card), version) for version in way]
    for before, now, step in zip(way, way[1:], found[1:]):
        if now.idea == before.idea:
            for name in _WORDS:
                step.pop(name, None)
    return found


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
    words = {name: value for name in _WORDS if "words" in card.takes.values() and (value := getattr(version, name))}
    return {"card": card.id, "model": choice.id, **words, "settings": kept, **({"hand": hand} if hand else {})}


def _for_another(what: str | None, value: Any) -> Any:
    """Letters were set around the faces of one picture. The next one keeps their words and their manner, and finds its own room for them."""
    if what == "poster" and value.get("shown"):
        return {"words": value["words"], "look": value["shown"][0]["look"], "voice": value["shown"][0]["voice"]}
    return value


@dataclass(frozen=True)
class OwnSteps(OwnCard):
    """Outside it is the card of its first step, with the settings that step had. The others follow by themselves."""

    first: shelf.Card | None = None

    def _file(self, choice: shelf.Choice) -> dict[str, Any]:
        return self.first._file(self.first.choice(self.steps[0]["model"]))

    def tested(self, choice: shelf.Choice) -> dict[str, Any]:
        first = super().tested(choice)
        return {**first, **{name: value for name, value in self.steps[0]["settings"].items() if name in first}}

    def ready(self, call: Call, choice: shelf.Choice) -> None:
        ready(self, call)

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
        later = {name: f"{_dial(setting, language)} ({_name(self.steps[int(number) - 1]['card'], language)})" for name in self.own.get("out", ()) for setting, _, number in [name.rpartition("_")]}
        promise = plain(self.own.get("promise") or " · ".join(_name(step["card"], language) for step in self.steps))
        mine = {**later, "name": plain(self.own["name"]), "promise": promise, "line": promise if promise != self.own["name"] else self._ways(texts.load(language)), **({"example": plain(said[:40])} if (said := self.steps[0].get("idea", "")) else {}), "model.own": model, "title": title}
        return {**{f"card.{self.id}.{key.removeprefix(first)}": text for key, text in known.items()}, **{f"card.{self.id}.{key}": text for key, text in mine.items()}}


_NOT_FIRST = ("title",)


def _dial(setting: str, language: str) -> str:
    return texts.load(language).get(f"cards.dial.{setting}", setting)


def _name(card: str, language: str) -> str:
    known = shelf.cards().get(card)
    return known.own["name"] if isinstance(known, OwnCard) else texts.load(language).get(f"card.{card}.name", card)


def _each(card: OwnCard) -> list[tuple[shelf.Card, shelf.Choice, dict[str, Any]]]:
    return [(its, its.choice(step["model"]), step) for step in card.steps for its in [shelf.card(step["card"])]]


def timed(card: OwnCard, call: Call, settings: Mapping[str, Any]) -> float:
    """All steps together. Nothing is said when one of them never ran here."""
    with running.alone():
        seconds = [timing.expected(call, its, choice, {**step["settings"], **(settings if step is card.steps[0] else {})}) for its, choice, step in _each(card)]
    return round(sum(seconds), 1) if all(seconds) else 0


def ready(card: OwnCard, call: Call) -> None:
    """Nobody waits for the third step to hear that its model is missing."""
    for its, choice, _ in _each(card):
        its.ready(call, choice)
        if choice.model and (absent := missing(call, choice.model)):
            raise drawing.not_here(call, choice, absent)


def draw(card: OwnCard, call: Call, given: dict[str, Any], held: Iterable[str] | None) -> Answer:
    with running.alone():
        ready(card, call)
        first, mine = card.steps[0], _split(card, given["settings"])
        paper = sheets.read(call, given["sheet"]) if given["sheet"] or takes.needs_sheet(card.takes) else None
        words = {} if given["idea"] or given["prompt"] or not paper else {name: first[name] for name in _WORDS if name in first}
        said = [*given["asked_for"], *(given["settings"] if call.door == "page" else ())]
        asked = {**given, **words, "card": first["card"], "model": first["model"], "sheet": paper.id if paper else "", "asked_for": [], "settings": {**first["settings"], **mine.get(0, {})}}
        answer = drawing.draw(call, asked, [name for name in dict.fromkeys([*(held or ()), *said]) if name in mine.get(0, {}) or name in first["settings"]])
        if "sheet" not in answer.result:  # an AI has not written yet, so it gets the card to write by
            again = {name: value for name, value in answer.next.given.items() if name not in ("model", "settings")}
            return replace(answer, next=replace(answer.next, given={**again, "card": card.id, **({"settings": given["settings"]} if given["settings"] else {})}))
        running.begin(call, answer.result["sheet"], card.id, answer.result["version"], {str(number): settings for number, settings in mine.items() if number})
    by_hand = [step.get("idea", "") for step in card.steps if step.get("hand")]
    return Answer({**answer.result, "card": card.id, "steps": len(card.steps), **({"then_asks_for_a_place": by_hand} if by_hand else {})}, answer.next)


def title_of(words: str) -> str:
    """The letters tool writes what stands on a poster as `title: ...`, `when: ...`."""
    if not _NAMED.search(words):
        return words
    found = re.search(r"^title\s*[:：][ \t]*(.*(?:\n(?!\w+\s*[:：]).*)*)", words, re.I | re.M)
    return found[1].strip() if found else ""


def _with_title(words: str, title: str) -> str:
    """Another title over the same small lines, unless whoever sets it wrote all of them."""
    if not _NAMED.search(words) or _NAMED.search(title):
        return title
    before = title_of(words)
    return words.replace(before, title, 1) if before else f"title: {title}\n{words}"


def _split(card: OwnCard, settings: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Settings by the step they belong to. `title` is what the step says that sets letters, and `denoise_2` belongs to the second step."""
    later = {name: (number, setting) for name in card.own.get("out", ()) for setting, _, number in [name.rpartition("_")]}
    parts: dict[int, dict[str, Any]] = {0: {name: value for name, value in settings.items() if name not in _NOT_FIRST and name not in later}}
    for name, (number, setting) in later.items():
        if name in settings:
            parts.setdefault(int(number) - 1, {})[setting] = settings[name]
    for number, step in enumerate(card.steps):
        if "title" in settings and "poster" in step["settings"]:
            parts.setdefault(number, {})["poster"] = {**step["settings"]["poster"], "words": _with_title(step["settings"]["poster"]["words"], str(settings["title"]))}
    return parts


def of_file(data: dict[str, Any], folder: Path, known: Mapping[str, shelf.Card]) -> OwnSteps:
    """The file names the steps. Everything one can turn comes from the card that does the first of them, as it is today."""
    own = data["own"]
    steps = tuple(own["steps"])
    first = known[steps[0]["card"]]
    choice, kept, hidden = first.choice(steps[0]["model"]), steps[0]["settings"], {*own.get("hidden", ())}
    title = next((title_of(step["settings"]["poster"]["words"]) for step in steps if "poster" in step["settings"]), None)
    controls = [replace(control, default=kept.get(control.id, control.default), only_for=("own",) if choice.id in control.only_for else control.only_for) for control in first.controls if control.id not in hidden and not {*first.real_names(control.id, choice)} & hidden]
    controls += [shelf.Control("title", "words", title)] if title is not None and "title" not in hidden else []
    controls += [_later(steps, name, known) for name in own.get("out", ())]
    mine = OwnChoice(**{**{name: getattr(choice, name) for name in shelf.Choice.__dataclass_fields__}, "id": "own", "how": choice.advice, "seconds": {}, "dials": tuple(dial for dial in choice.dials if dial.id not in hidden)})
    return OwnSteps(
        folder.name, data["envelope"], {name: what for name, what in first.takes.items() if what not in ("areas", "colours")}, known[steps[-1]["card"]].gives, tuple(controls), (mine,), folder,
        own=own, steps=steps, first=first,
    )


def _later(steps: tuple[dict[str, Any], ...], name: str, known: Mapping[str, shelf.Card]) -> shelf.Control:
    """A number of a later step on the outside. It is a control of the card, because the first step's model does not have it."""
    setting, _, number = name.rpartition("_")
    step = steps[int(number) - 1]
    card = known[step["card"]]
    choice = card.choice(step["model"])
    dial = choice.dial(setting) or card.own_dial(setting)
    value = step["settings"].get(setting, card.tested(choice).get(setting))
    if dial is None:
        return shelf.Control(name, "switch", bool(value))
    return shelf.Control(name, "number", value, low=dial.low, high=dial.high, step=dial.step) if dial.is_number else shelf.Control(name, "choice", value, options={option: {name: option} for option in dial.tried})
