from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any

from ...hub import Answer, Call, Next, Repair, Trouble, operation, sheets, table
from ...words import named
from .. import beginning, drawing, holding, shelf
from ..dials import SIZE, as_number
from . import rating
from .lines import MOST, drafts, lines, read, seen_otherwise

CARD = "draft_wall"
LIKE, RATED = "like", "rated"
"""`settings.like` holds numbers, or `rated` for those the person kept."""
FEW = 4
"""An AI that sends fewer lines has not been asked yet: it would be one picture again and again."""
BETWEEN = 0.8
"""How far a new wall goes from the drafts the person liked."""
SAME, UNTRIED, OTHERWISE = {"anima": 0.5}, 0.6, 0.8
"""How far a draft goes when it is drawn large: as it is with a model that was compared at several values, with any other, and with other words."""


@shelf.kind("drafts")
class Wall(shelf.Card):
    """Many small pictures of one idea. Its words are one picture on each line."""

    def how(self, paper: sheets.Sheet | None = None) -> str:
        wall = _wall_on(paper)
        return _advice(wall.settings["count"], wall, rating.of(wall).like()) if wall and wall.rating else _advice(MOST)

    def anything(self, choice: shelf.Choice) -> str:
        nobody = lambda line: "no humans, " if choice.clothes and not named(line) else ""
        return "\n".join(choice.lead + nobody(line) + line for line in lines((self.folder / "anything.txt").read_text(encoding="utf-8")))

    def plainly(self, choice: shelf.Choice, idea: str, says: str, settings: Mapping[str, Any], paper: sheets.Sheet | None = None) -> str:
        """Every line is a picture of its own, and so are the clothes in it."""
        return "\n".join(super(Wall, self).plainly(choice, line, says, settings, paper) for line in (idea.splitlines() or [idea] if choice.clothes else [idea]))

    def draw(self, call: Call, given: dict[str, Any], held: Iterable[str] | None) -> Answer | None:
        written = lines(given["prompt"])
        if len(written) >= FEW or call.door == "page":
            return None
        paper = sheets.read(call, given["sheet"]) if given["sheet"] else None
        before = holding.before(paper, self)
        wall, like = _wall_on(paper), given["settings"].get(LIKE)
        rated = bool(wall and wall.rating) and not written
        if before and not written and not given["idea"] and not like and not rated:
            return None  # the same words once more
        if rated and not like:
            like = rating.of(wall).like()
            given = {**given, "settings": {**given["settings"], **({LIKE: like} if like else {})}}
        if not (given["idea"] or written or paper):
            raise Trouble("argument_missing", operation="make", argument="idea")
        choice = drawing.chosen_for(call, self, given, before)
        asked_for = {**(before.settings if before else {}), **given["settings"]}
        count = self.settings({name: asked_for[name] for name in ("count",) if name in asked_for}, choice)["count"]
        liked = _liked(call, paper, given)["begins"]["numbers"] if like else []
        asked = {name: value for name, value in given.items() if value and name not in ("added", "written_by", *(["idea"] if like or rated else []))}
        wish = given["idea"].strip() if like or rated else ""
        return Answer(
            {"drawn": False, **({"why": call.say("card.draft_wall.too_few", count=len(written), wanted=count)} if written else {}), "writing": _advice(count, wall if liked or rated else None, liked, wish if wall and wish != wall.idea.strip() else "") + "\n\n" + choice.advice},
            Next("make", {**asked, "card": self.id, "model": choice.id, "prompt": "...\n...\n..."}, call.say("card.draft_wall.next.write", count=count)),
        )

    def asked(self, call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
        settings = {**given["settings"], **self._room_for(call, paper, given)}
        if liked := settings.pop(LIKE, None):
            its = _liked(call, paper, {**given, "settings": {LIKE: liked}})
            wrote = given["prompt"] and self.plain(given["prompt"]) != its["whole"]
            return {**given, "settings": {**settings, beginning.NAME: its["begins"]}, "idea": its["idea"], **({} if wrote else {name: its[name] for name in ("prompt", "written_by", "added")})}
        before = holding.before(paper, self)
        if before and given["prompt"] and self.plain(given["prompt"]) != before.version.prompt:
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

    def plain(self, prompt: str) -> str:
        return "\n".join(lines(prompt))

    def spread(self, words: str, settings: Mapping[str, Any]) -> list[str]:
        said = self.each(words)
        return said if len(said) > 1 or settings.get(beginning.NAME) else seen_otherwise(said[0], 2 if settings.get("others") is None else settings["others"])

    def several(self, words: str, settings: Mapping[str, Any], written: str = "", paper: sheets.Sheet | None = None) -> list[dict[str, Any]]:
        begins = settings.get(beginning.NAME) or {"files": [], "denoise": 1}
        parts = _parts(lines(words), written, paper)
        each = drafts(words, settings["count"], settings["seed"], len(begins["files"]), begins["denoise"])
        return [{"prompt": draft.words, "seed": draft.seed, **({"parts": [*parts[draft.words]]} if parts.get(draft.words) else {})} for draft in each]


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


def _with_the_card(function: Callable[..., Answer]) -> Callable[..., Answer]:
    """A piece of the pack may have this code without the card, and then there is no wall to rate."""
    return operation(writes=True, offline=True)(function) if Path(__file__).with_name("card.json").is_file() else function


@_with_the_card
def rate_wall(
    call: Call,
    rating: Annotated[dict[str, Any], 'What the person said, and only that: {"best": 7, "kept": [2, 7], "want": [{"number": 7, "part": "light"}], "said": [{"number": 7, "at": [0.75, 0.2], "words": "this sky darker"}]}. It is added to what stands there. The best one is kept too. A part is moment, subject, view, light or manner. `at` is a place as shares of width and height, or missing; the same words again with a place get that place.'] = {},
    take_back: Annotated[dict[str, Any], 'What holds no longer, in the same form: {"kept": [7]} with all that is wanted of it, {"want": [{"number": 7, "part": "light"}]}, {"said": [{"number": 2, "words": "no boat"}]} with the words as they stand, or without words for all about that number.'] = {},
    sheet: Annotated[str, "Empty: the one last worked on."] = "",
    version: Annotated[str, "Empty: its newest wall."] = "",
) -> Answer:
    """Write down what the person thinks of the small drafts of a wall: the best one, those to keep, what the next wall shall have of them, and what they said about one, in their own words. Everything else stays as it is. Never your own opinion."""
    paper = sheets.read(call, sheet)
    wall = _wall_on(paper, version)
    if wall is None:
        raise Trouble("no_wall_yet", Repair("make", {"card": CARD}), sheet=paper.title)
    now = _rated(call, paper, wall, rating, take_back)
    if call.door == "page":
        return Answer({"rating": now.rating})
    return Answer({"sheet": paper.id, "version": wall.id, **_tells_rating(call, now)}, _then(call, paper, now, 0))


def _rated(call: Call, paper: sheets.Sheet, wall: sheets.Version, given: Mapping[str, Any], away: Mapping[str, Any]) -> sheets.Version:
    def written(its: sheets.Sheet) -> sheets.Sheet:
        now = rating.changed(its.version(wall.id), given, away, strict=call.door != "page")
        return replace(its, versions=tuple(replace(version, rating=now) if version.id == wall.id else version for version in its.versions))

    return sheets.update(call, paper.id, written).version(wall.id)


@table.tells
def _tells_rating(call: Call, version: sheets.Version) -> dict[str, Any]:
    return {"rating": "\n".join(rating.sentences(rating.of(version), version))} if version.rating else {}


@table.goes_on
def _then(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int) -> Next | None:
    if not shelf.is_wall(version):
        return None
    its = rating.of(version)
    if its.wishes and not number:
        return Next("make", {"card": CARD, "sheet": paper.id}, call.say("card.draft_wall.next.rated"))
    number = number or its.best
    return Next("pick_one", {"sheet": paper.id, "number": number or "the one they choose"}, call.say("card.draft_wall.next.pick", sheet=paper.id))


def _grown(settings: Mapping[str, Any], tested: Mapping[str, Any]) -> dict[str, float]:
    """In its own proportion, with as many pixels as the model begins with."""
    scale = (tested["width"] * tested["height"] / (settings["width"] * settings["height"])) ** 0.5
    return {side: settings[side] * scale for side in SIZE}


def _liked(call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
    """The drafts somebody pointed at: their files, and their words as the lines of a new wall."""
    wall = _wall_on(paper)
    if wall is None:
        raise Trouble("no_wall_yet", Repair("make", {"card": CARD}), sheet=paper.title if paper else "")
    said = given["settings"][LIKE]
    said = rating.of(wall).like() if said == RATED else said
    try:
        numbers = [*dict.fromkeys(int(number) for number in (said if isinstance(said, list) else [said]))]
    except (TypeError, ValueError):
        raise Trouble("wrong_argument", argument=LIKE, wanted="list of numbers", given=str(said)[:80]) from None
    if len(numbers) > rating.MOST_LIKED:
        raise Trouble("too_many_liked", most=rating.MOST_LIKED)
    if 0 in numbers:
        raise Trouble("unknown_picture", sheet=paper.title, given=0, count=len(_pictures(wall)))
    begins = beginning.of(call, paper, wall, numbers, BETWEEN)
    words = dict.fromkeys(_pictures(wall)[number - 1].facts["prompt"] for number in numbers)
    return {"begins": begins, "prompt": "\n".join(words), "whole": wall.prompt, "idea": wall.idea, "written_by": wall.written_by, "added": wall.added}


def _wall_on(paper: sheets.Sheet | None, version: str = "") -> sheets.Version | None:
    """The wall that was meant, the one on top, or the newest."""
    if not paper or not paper.now:
        return None
    walls = [one for one in paper.versions if one.card == CARD and sheets.tried(one)]
    return next((one for one in walls if one.id == (version or paper.now)), None if version else walls[-1] if walls else None)


def _parts(said: list[str], written: str, paper: sheets.Sheet | None) -> dict[str, tuple[str, ...]]:
    """The five words of each line: from the prompt as it was sent, or from the draft that had the same line before. A style may have put words of its own around a line."""
    known = {piece.facts["prompt"]: tuple(piece.facts["parts"]) for version in (paper.versions if paper else ()) for piece in version.pieces if piece.facts.get("parts")}
    sent = read(written)
    fresh = {words: line.parts for words, line in zip(said, sent) if line.parts} if len(sent) == len(said) else {}
    return {**known, **fresh}


def _pictures(wall: sheets.Version) -> list[sheets.Piece]:
    return [piece for piece in wall.pieces if piece.kind == "picture"]


def _advice(count: int, wall: sheets.Version | None = None, liked: Sequence[int] = (), wish: str = "") -> str:
    text = Path(__file__).with_name("request_between.md" if liked else "request.md").read_text(encoding="utf-8")
    told = rating.by_draft(rating.of(wall), wall, liked) if wall else ""
    turns = ", ".join(f"line {line} over {number}" for line, number in enumerate((*liked, liked[0]), 1)) + " again, and so on" if len(liked) > 1 else f"every line over {liked[0]}" if liked else ""
    said = f"They say now: “{wish}”\nThat comes on top of everything else here and holds for every line. Only when it is another idea altogether, leave this wall alone and make one with that idea and without `sheet`." if wish else ""
    rated = f"What the person thinks of the last wall:\n\n{told}" if told and not liked else ""
    for name, words in (("count", str(count)), ("drafts", told), ("rated", rated), ("turns", turns), ("wish", said)):
        text = text.replace(f"{{{name}}}", words)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
