"""How many pictures one press makes, how far they lie apart, and how much is done for each of them."""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..hub import Call, Repair, Trouble, settings, sheets
from ..words import loosely_dressed
from . import varying
from .dials import SIZE, as_number, whole
from .shelf import Card, Choice

CARD = "text_to_picture"
MOST, SHOWN = 4, (1, 2, 4)
WALL, DRAFTS = "draft_wall", 20
QUALITIES, HOW_FAR = ("draft", "standard", "hd"), ("slight", "strong")
NAMES = ("count", "variety", "quality", "vary")
NO_SETTING = ("style", "prompt", "variety", "unfinished")
"""What a picture says of itself that is no setting of its card."""
USUAL = {"count": MOST, "variety": 40, "quality": "standard"}


@dataclass(frozen=True)
class Batch:
    count: int = 1
    variety: int = 0
    quality: str = "standard"

    @property
    def wants_views(self) -> bool:
        """Whether somebody who can write is asked for the words of the others."""
        return (self.count > 1 or self.quality == "draft") and self.variety > 0

    def told(self) -> dict[str, Any]:
        return asdict(self)


def split(given: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """What was said about the batch, and the rest, which the card understands."""
    said = {name: fitted(name, value) for name, value in given["settings"].items() if name in NAMES and value not in (None, "")}
    rest = {**given, "settings": {name: value for name, value in given["settings"].items() if name not in NAMES}, "asked_for": [name for name in given["asked_for"] if name not in NAMES]}
    return said, rest


def apart(card: Card, given: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The values of the batch among those that are turned, and the values of the card."""
    mine = {name: fitted(name, value) for name, value in given.items() if is_for(card) and name in USUAL}
    return mine, {name: value for name, value in given.items() if name not in mine}


def fitted(name: str, value: Any) -> Any:
    if name in ("quality", "vary"):
        known = QUALITIES if name == "quality" else HOW_FAR
        if value not in known:
            raise Trouble("not_a_choice", argument=name, given=value, choices=", ".join(known))
        return value
    low, high = (1, MOST) if name == "count" else (0, 100)
    return int(min(max(round(as_number(name, value)), low), high))


def resolved(call: Call, said: Mapping[str, Any], before: sheets.Version | None) -> Batch:
    """What was said counts, then what the sheet has, then what the person chose last."""
    last = {name: value for name, value in settings.read(call).get("batch", {}).items() if name in ("count", "variety")}
    known = {**USUAL, **last, **(before.batch if before else {}), **said}
    return Batch(**{name: known[name] for name in USUAL})


def turned_on(before: Any) -> dict[str, dict[str, Any]]:
    """What was turned of the batch since the version was drawn."""
    return {name: its for name, its in before.turned.items() if name in USUAL} if before else {}


def remember(call: Call, said: Mapping[str, Any], asked_for: Iterable[str], since: Mapping[str, Mapping[str, Any]]) -> None:
    """An AI may want one picture today. Only what the person chose is how they like it."""
    theirs = {name: its["to"] for name, its in since.items() if its["held"]} | {name: value for name, value in said.items() if call.door == "page" or name in asked_for}
    chosen = {name: theirs[name] for name in ("count", "variety") if name in theirs}
    last = settings.read(call).get("batch", {})
    if any(last.get(name) != value for name, value in chosen.items()):
        settings.change(call, "batch", **chosen)


def is_turned(said: Mapping[str, Any], before: sheets.Version | None) -> bool:
    """Whether the same pictures are wanted otherwise, so that their seeds stay."""
    return bool(before) and any(name in before.batch and before.batch[name] != value for name, value in said.items())


def is_several(version: sheets.Version) -> bool:
    """Several pictures of one press, of which none was chosen yet."""
    return bool(version.batch and version.picture) and len(sheets.tried(version)) > 1


def views_of(version: sheets.Version | None, prompt: str) -> list[str]:
    """The words of the other pictures, for the same again."""
    return [*version.batch.get("views", ())] if version and version.prompt == prompt else []


def how_many_count(variety: float) -> int:
    """How many of the views are used at this place of the dial: one after the other, from near to far."""
    return sum(variety >= place for place in _recipes()["views_from"])


def pictures(choice: Choice, its: Batch, seed: int, said: str, views: list[str], apart: bool = True) -> list[dict[str, Any]]:
    """What sets each of them apart. The first one is the words and the seed as they are. `apart` is false for those that begin from a picture and are apart by that."""
    noise = recipe(choice).get("variety") if apart else None
    used = views[: how_many_count(its.variety)]
    found = [{"seed": seed}]
    for place in range(1, its.count):
        words = used[place - 1] if place <= len(used) else ""
        much = whole(round(min(its.variety * (noise["beside_views"] if words else 1), _most(noise, words or said)), 1)) if noise else 0
        found.append({"seed": seed + place, **({"variety": much} if much else {}), **({"prompt": words} if words else {})})
    return found


def _most(noise: Mapping[str, Any], words: str) -> int:
    """Disturbed any further, a model that leaves clothes out no longer reads the few words for them that were added to a bare sentence. A written prompt that names them holds."""
    return noise.get("with_people", 100) if loosely_dressed(words) else 100


def spread_of(choice: Choice, facts: Mapping[str, Any]) -> dict[str, Any]:
    """The setting that draws a picture with this variety again."""
    noise = recipe(choice).get("variety")
    if not facts.get("variety") or not noise:
        return {}
    return {varying.NAME: {"strength": round(noise["strength"] * facts["variety"] / 100, 4), "until": noise["until"]}}


def small(card: Card, choice: Choice, settings: Mapping[str, Any]) -> dict[str, int]:
    """Size and steps of a draft in the shape these settings have."""
    its, size = recipe(choice)["draft"], {**card.tested(choice), **settings}
    scale = its["side"] / (size["width"] * size["height"]) ** 0.5
    return {"steps": its["steps"], **{side: round(size[side] * scale) for side in SIZE}}


def described(call: Call) -> list[dict[str, Any]]:
    """The same for an AI that reads the card."""
    def names(of: str, ids: Iterable[str]) -> dict[str, str]:
        return {id: call.say(f"cards.batch.{of}.{id}") for id in ids}

    return [
        {"id": "count", "name": call.say("cards.batch.count"), "kind": "number", "low": 1, "high": MOST, "step": 1, "default": "what the person chose last, else 4"},
        {"id": "variety", "name": call.say("cards.batch.variety"), "kind": "number", "low": 0, "high": 100, "step": 1, "default": "what the person chose last, else 40", "does": f"how much pictures 2 to 4 differ from the first. Their views are used from {', '.join(map(str, _recipes()['views_from']))} on, one after the other"},
        {"id": "quality", "name": call.say("cards.batch.quality"), "kind": "choice", "default": "standard", "options": names("quality", QUALITIES), "does": "draft: twenty small ones to choose from. hd: 4K"},
        {"id": "vary", "name": call.say("cards.batch.vary"), "kind": "choice", "options": names("vary", HOW_FAR), "does": "only with number: new ones that begin from that picture"},
    ]


def on_turning(names: Iterable[str]) -> str:
    """When to turn the values of the batch, for an AI that sets them."""
    *first, last = map(str, _recipes()["views_from"])
    lines = {
        "variety": f"how far pictures 2 to 4 lie from the first. Low when they want to compare small things in one composition, high while they look for the picture. The written views count from {', '.join(first)} and {last}.",
        "quality": "draft for twenty small ones while the idea is open, hd only for a picture they have chosen.",
    }
    return "\n".join(f"- `{name}`: {lines[name]}" for name in names if name in lines)


def recipe(choice: Choice) -> dict[str, Any]:
    return _recipes().get(choice.id, {})


@lru_cache(maxsize=1)
def _recipes() -> dict[str, Any]:
    path = Path(__file__).with_name(CARD) / "recipes.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"views_from": []}


def said_again(trouble: Trouble, said: Mapping[str, Any], views: list[str]) -> Trouble:
    """The repairs of a drawing that did not begin, with what was said about the batch."""
    def whole_again(repair: Repair) -> Repair:
        given = repair.given
        if repair.do != "make" or given.get("card", CARD) != CARD:
            return repair
        return Repair("make", with_batch(given, said, views))

    trouble.repairs = tuple(map(whole_again, trouble.repairs))
    return trouble


def with_batch(given: dict[str, Any], said: Mapping[str, Any], views: list[str]) -> dict[str, Any]:
    """Views were written for one model, like the prompt, and go only with it."""
    settings_too = {**said, **given.get("settings", {})}
    return {**given, **({"settings": settings_too} if settings_too else {}), **({"views": views} if views and given.get("prompt") else {})}


def is_for(card: Card) -> bool:
    return card.id == CARD


def advice(variety: int) -> str:
    return _advice().format(variety=variety)


def without_advice(text: str) -> str:
    return text.partition(_advice().partition("\n")[0])[0]


def _advice() -> str:
    return Path(__file__).with_name(CARD).joinpath("views.md").read_text(encoding="utf-8").strip()
