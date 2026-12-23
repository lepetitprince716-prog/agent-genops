from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from ...hub import Answer, Call, Next, Repair, Trouble, sheets
from ...hub.table import goes_on
from .. import beginning, drawing, holding, shelf
from ..dials import SIZE, as_number
from .lines import MOST, drafts, lines

CARD = "draft_wall"
LIKE = "like"
MOST_LIKED = 3
FEW = 4
"""An AI that sends fewer lines has not been asked yet: it would be one picture again and again."""
BETWEEN = 0.8
"""How far a new wall goes from the drafts the person liked."""
SAME, UNTRIED, OTHERWISE = {"anima": 0.5}, 0.6, 0.8
"""How far a draft goes when it is drawn large: as it is with a model that was compared at several values, with any other, and with other words."""


@shelf.kind("drafts")
class Wall(shelf.Card):
    """Many small pictures of one idea. Its words are one picture on each line."""

    def how(self) -> str:
        return _advice(MOST, [])

    def anything(self, choice: shelf.Choice) -> str:
        return "\n".join(choice.lead + line for line in lines((self.folder / "anything.txt").read_text(encoding="utf-8")))

    def draw(self, call: Call, given: dict[str, Any], held: Iterable[str] | None) -> Answer | None:
        written = lines(given["prompt"])
        if len(written) >= FEW or call.door == "page":
            return None
        paper = sheets.read(call, given["sheet"]) if given["sheet"] else None
        before = holding.before(paper, self)
        if before and not written and not given["idea"] and not given["settings"].get(LIKE):
            return None  # the same words once more
        if not (given["idea"] or written or paper):
            raise Trouble("argument_missing", operation="make", argument="idea")
        choice = drawing.chosen_for(call, self, given, before)
        asked_for = {**(before.settings if before else {}), **given["settings"]}
        count = self.settings({name: asked_for[name] for name in ("count",) if name in asked_for}, choice)["count"]
        liked = lines(_liked(call, paper, given)["prompt"]) if given["settings"].get(LIKE) else []
        asked = {name: value for name, value in given.items() if value and name not in ("added", "written_by")}
        return Answer(
            {"drawn": False, **({"why": call.say("card.draft_wall.too_few", count=len(written), wanted=count)} if written else {}), "writing": _advice(count, liked) + "\n\n" + choice.advice},
            Next("make", {**asked, "card": self.id, "model": choice.id, "prompt": "...\n...\n..."}, call.say("card.draft_wall.next.write", count=count)),
        )

    def asked(self, call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
        settings = {**given["settings"], **self._room_for(call, paper, given)}
        if liked := settings.pop(LIKE, None):
            its = _liked(call, paper, {**given, "settings": {LIKE: liked}})
            wrote = given["prompt"] and given["prompt"] != its["whole"]
            return {**given, "settings": {**settings, beginning.NAME: its["begins"]}, **({} if wrote else {name: its[name] for name in ("idea", "prompt", "written_by", "added")})}
        before = holding.before(paper, self)
        if before and given["prompt"] and given["prompt"] != before.version.prompt:
            settings.setdefault(beginning.NAME, None)
        return {**given, "settings": settings}

    def _room_for(self, call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, int]:
        """An AI that writes more lines than asked for gets them all, unless the person said how many."""
        written, before, asked = len(lines(given["prompt"])), holding.before(paper, self), given["settings"].get("count")
        held = "count" in given["asked_for"] or before is not None and "count" in before.held or call.door == "page" and asked is not None
        count = asked or (before.settings["count"] if before else 0)
        return {"count": min(written, MOST)} if count and not held and written > as_number("count", count) else {}

    def each(self, words: str) -> list[str]:
        return lines(words) or [words]

    def several(self, words: str, settings: Mapping[str, Any]) -> list[dict[str, Any]]:
        begins = settings.get(beginning.NAME) or {"files": [], "denoise": 1}
        return [{"prompt": draft.words, "seed": draft.seed} for draft in drafts(words, settings["count"], settings["seed"], len(begins["files"]), begins["denoise"])]


def large(call: Call, paper: sheets.Sheet, wall: sheets.Version, number: int, prompt: str = "", denoise: float = 0, written_by: str = "") -> Answer:
    """One draft as a picture of full size, on the card that draws pictures."""
    its, draft = shelf.card(holding.STARTING_CARD), _pictures(wall)[number - 1]
    small, choice = shelf.card(wall.card), its.choice(wall.choice)
    before = holding.before(paper, its)
    shape = small.standing(wall.settings, small.choice(wall.choice)).get("shape")
    settings = {
        **{name: wall.settings[name] for name in ("styles", "base") if name in wall.settings}, **({"shape": shape} if shape else _grown(wall.settings, its.tested(choice))), "seed": draft.facts["seed"],
        beginning.NAME: beginning.of(call, paper, wall, [number], denoise or (OTHERWISE if prompt else SAME.get(choice.id, UNTRIED))),
    }
    held = [*(before.held if before else ()), *(name for name in wall.touched if name not in ("count", *SIZE))]
    if paper.now != wall.id:
        sheets.update(call, paper.id, lambda its: sheets.on_top(its, wall.id))
    return drawing.draw(call, {
        "idea": wall.idea, "prompt": prompt or draft.facts["prompt"], "card": its.id, "model": choice.id, "settings": settings, "sheet": paper.id, "written_by": written_by or wall.written_by,
    }, held)


@goes_on
def _then(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int) -> Next | None:
    if not shelf.is_wall(version):
        return None
    return Next("pick_one", {"sheet": paper.id, "number": number or "the one they choose"}, call.say("card.draft_wall.next.pick", sheet=paper.id))


def _grown(settings: Mapping[str, Any], tested: Mapping[str, Any]) -> dict[str, float]:
    """In its own proportion, with as many pixels as the model begins with."""
    scale = (tested["width"] * tested["height"] / (settings["width"] * settings["height"])) ** 0.5
    return {side: settings[side] * scale for side in SIZE}


def _liked(call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
    """The drafts somebody pointed at: their files, and their words as the lines of a new wall."""
    wall = next((version for version in reversed(paper.versions) if version.card == CARD and sheets.tried(version)), None) if paper else None
    if wall is None:
        raise Trouble("no_wall_yet", Repair("make", {"card": CARD}), sheet=paper.title if paper else "")
    top = paper.version()
    wall = top if top.card == CARD and sheets.tried(top) else wall
    said = given["settings"][LIKE]
    try:
        numbers = [*dict.fromkeys(int(number) for number in (said if isinstance(said, list) else [said]))]
    except (TypeError, ValueError):
        raise Trouble("wrong_argument", argument=LIKE, wanted="list of numbers", given=str(said)[:80]) from None
    if len(numbers) > MOST_LIKED:
        raise Trouble("too_many_liked", most=MOST_LIKED)
    begins = beginning.of(call, paper, wall, numbers, BETWEEN)
    words = dict.fromkeys(_pictures(wall)[number - 1].facts["prompt"] for number in numbers)
    return {"begins": begins, "prompt": "\n".join(words), "whole": wall.prompt, "idea": wall.idea, "written_by": wall.written_by, "added": wall.added}


def _pictures(wall: sheets.Version) -> list[sheets.Piece]:
    return [piece for piece in wall.pieces if piece.kind == "picture"]


def _advice(count: int, liked: list[str]) -> str:
    text = Path(__file__).with_name("request_between.md" if liked else "request.md").read_text(encoding="utf-8")
    return text.replace("{count}", str(count)).replace("{liked}", "\n".join(f"- {line}" for line in liked)).strip()
