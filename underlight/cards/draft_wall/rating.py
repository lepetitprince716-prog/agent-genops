"""What the person thinks of the drafts of a wall: one form for the page, for an AI and for the next wall."""
from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from ...hub import Repair, Trouble, sheets
from .lines import PARTS

MOST_LIKED = 3
_LONGEST = 300


@dataclass(frozen=True)
class Want:
    number: int
    part: str


@dataclass(frozen=True)
class Said:
    number: int
    words: str
    at: tuple[float, float] | None = None
    """Which place of the picture, as shares of its width and height."""


@dataclass(frozen=True)
class Rating:
    """`kept` stands in the order in which each last won, so the ones that have not met yet come first. `passed` are the groups in the order they were seen, without the one that won;
    a number that is kept too lost only against another one that was kept."""

    best: int = 0
    kept: tuple[int, ...] = ()
    passed: tuple[tuple[int, ...], ...] = ()
    want: tuple[Want, ...] = ()
    said: tuple[Said, ...] = ()

    @property
    def gone(self) -> list[int]:
        return sorted({number for group in self.passed for number in group} - {*self.kept})

    @property
    def wishes(self) -> bool:
        return bool(self.want or self.said)

    def like(self) -> list[int]:
        """What the next wall begins from."""
        liked = [self.best, *(want.number for want in self.want), *reversed(self.kept)]
        return [*dict.fromkeys(number for number in liked if number)][:MOST_LIKED]

    def told(self) -> dict[str, Any]:
        said = [{"number": one.number, **({"at": [*one.at]} if one.at else {}), "words": one.words} for one in self.said]
        its = {"best": self.best, "kept": [*self.kept], "passed": [[*group] for group in self.passed], "want": [{"number": one.number, "part": one.part} for one in self.want], "said": said}
        return {name: value for name, value in its.items() if value}


def of(wall: sheets.Version) -> Rating:
    try:
        return _read(Rating(), wall.rating, wall, range(1, len(wall.pieces) + 1))
    except Trouble:
        return Rating()


def changed(wall: sheets.Version, given: Mapping[str, Any], sheet: str, adds: bool = False) -> dict[str, Any]:
    """The rating of a wall with what is given in place of what was there. With `adds` nothing that was said is lost."""
    before = of(wall)
    now = _read(before, given, wall, [number for number, piece in enumerate(wall.pieces, 1) if piece.kind == "picture" and piece.file])
    if adds:
        now = replace(now, said=tuple(dict.fromkeys((*before.said, *now.said))))
    if now.best and now.best not in now.kept:
        raise Trouble("best_not_kept", Repair("rate_wall", {"sheet": sheet, "version": wall.id, "rating": {**given, "kept": [*now.kept, now.best]}}), number=now.best)
    return now.told()


def _read(before: Rating, given: Mapping[str, Any], wall: sheets.Version, known: Collection[int]) -> Rating:
    def number(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value not in known:
            raise Trouble("unknown_picture", sheet=wall.idea, given=value, count=len(known))
        return value

    def wrong(name: str, value: Any) -> Trouble:
        return Trouble("wrong_argument", argument=name, wanted=_FORMS[name], given=str(value)[:80])

    def rows(name: str, form: type) -> list[Any]:
        value = given[name]
        if not isinstance(value, list) or not all(isinstance(one, form) for one in value):
            raise wrong(name, value)
        return value

    def want(one: Mapping[str, Any]) -> Want:
        if one.get("part") not in PARTS:
            raise wrong("want", one)
        return Want(number(one.get("number")), one["part"])

    def said(one: Mapping[str, Any]) -> Said:
        words, at = str(one.get("words") or "").strip(), one.get("at")
        if not words or len(words) > _LONGEST or at is not None and not _is_place(at):
            raise wrong("said", one)
        return Said(number(one.get("number")), words, (round(at[0], 3), round(at[1], 3)) if at else None)

    found: dict[str, Any] = {}
    for name in given:
        if name not in _FORMS:
            raise Trouble("unknown_argument", operation="rate_wall", given=name, nearest=", ".join(_FORMS))
        if name == "best":
            found[name] = number(given[name]) if given[name] else 0
        elif name == "kept":
            found[name] = _once(number(one) for one in rows(name, int))
        elif name == "passed":
            found[name] = tuple(group for group in (_once(number(one) for one in group) for group in rows(name, list)) if group)
        else:
            found[name] = _once((want if name == "want" else said)(one) for one in rows(name, Mapping))
    return replace(before, **found)


_FORMS = {
    "best": "a number", "kept": "[2, 7]", "passed": "[[1, 3, 4], [5, 6, 8]]",
    "want": f'[{{"number": 7, "part": "light"}}] with a part of {", ".join(PARTS)}', "said": f'[{{"number": 7, "at": [0.75, 0.2], "words": "..."}}] with at most {_LONGEST} letters',
}


def _once(values: Iterable[Any]) -> tuple[Any, ...]:
    return tuple(dict.fromkeys(values))


def _is_place(at: Any) -> bool:
    return isinstance(at, (list, tuple)) and len(at) == 2 and all(isinstance(one, (int, float)) and not isinstance(one, bool) and 0 <= one <= 1 for one in at)


def sentences(rating: Rating, wall: sheets.Version) -> list[str]:
    """The rating for somebody who reads: an AI in a chat, or the one that writes the next wall."""
    said, rest = [], [number for number in sorted(rating.kept) if number != rating.best]
    if rating.best:
        said.append(f"They like {rating.best} best of {len(wall.pieces)}.")
    if rest:
        said.append(f"They {'also ' if rating.best else ''}keep {_listed(rest)}.")
    if rating.passed and not rating.kept:
        said.append("They want none of those they looked at.")
    if rating.want:
        said.append(f"In the next wall they want {_listed(_part(one, wall) for one in rating.want)}.")
    said += [f"About {one.number}{_place(one.at)} they said: “{one.words}”" for one in rating.said]
    if rating.gone:
        said.append(f"They passed over {_listed(rating.gone)}.")
        if unseen := [number for number, piece in enumerate(wall.pieces, 1) if piece.file and number not in {*rating.gone, *rating.kept}]:
            said.append(f"They have not judged {_listed(unseen)} yet.")
    return said


def _part(want: Want, wall: sheets.Version) -> str:
    parts = wall.pieces[want.number - 1].facts.get("parts") or []
    its = parts[PARTS.index(want.part)] if len(parts) == len(PARTS) else ""
    return f"the {want.part} of {want.number}{f' ({its})' if its else ''}"


def _place(at: tuple[float, float] | None) -> str:
    if at is None:
        return ""
    across, down = (["left", "", "right"][min(int(at[0] * 3), 2)], ["upper", "", "lower"][min(int(at[1] * 3), 2)])
    named = f"{down} {across}" if across and down else {"upper": "at the top", "lower": "at the bottom", "left": "at the left", "right": "at the right", "": "in the middle"}[across or down]
    return f", {named} ({at[0]:g}, {at[1]:g}),"


def _listed(words: Iterable[Any]) -> str:
    *first, last = map(str, words)
    return f"{', '.join(first)} and {last}" if first else last
