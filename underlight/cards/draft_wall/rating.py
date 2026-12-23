"""What the person thinks of the drafts of a wall: one form for the page, for an AI and for the next wall."""
from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from ...hub import Trouble, sheets
from .lines import PARTS, Line, bracketed

MOST_LIKED = 3
_LONGEST, _MOST_SAID, _SHORT = 300, 99, 60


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
        return _read(wall.rating, wall, range(1, len(wall.pieces) + 1))
    except Trouble:
        return Rating()


def changed(wall: sheets.Version, given: Mapping[str, Any], away: Mapping[str, Any], strict: bool = False) -> dict[str, Any]:
    """The rating of a wall with what is given added and what is `away` taken out. What neither names stays. Whoever is best or wanted again is kept. Whoever is kept no longer is neither.
    `strict` is for somebody who only heard it from the person: what they take out has to be there, and a draft that is kept no longer was judged."""
    before = of(wall)
    new = _read(given, wall, [number for number, piece in enumerate(wall.pieces, 1) if piece.kind == "picture" and piece.file])
    gone = _read(away, wall, range(1, len(wall.pieces) + 1), whole=False)
    if strict:
        _all_there(before, gone)
    best = new.best if "best" in given else 0 if before.best in (gone.best, *gone.kept) else before.best
    want = _once((*(one for one in before.want if one not in gone.want and one.number not in gone.kept), *new.want))
    staying = [number for number in before.kept if number not in gone.kept]
    newly = [number for number in (*(one.number for one in want), best) if number and number not in (*staying, *new.kept)]
    kept = (*(number for number in staying if number not in new.kept), *new.kept, *_once(newly))
    again = {*kept} - {*before.kept}
    passed = [tuple(number for number in group if number not in again) for group in _less(before.passed, gone.passed)]
    said = {(one.number, one.words): one for one in before.said if not any(one.number == other.number and other.words in ("", one.words) for other in gone.said)}
    for one in new.said:
        there = said.get((one.number, one.words))
        said[one.number, one.words] = replace(one, at=one.at or there.at) if there else one
    if len(said) > _MOST_SAID:
        raise Trouble("wrong_argument", argument="said", wanted=f"list of at most {_MOST_SAID}", given=len(said))
    return Rating(best, kept, (*(group for group in passed if group), *new.passed, *((number,) for number in gone.kept if strict)), want, tuple(said.values())).told()


def _less(groups: Iterable[tuple[int, ...]], away: Iterable[tuple[int, ...]]) -> list[tuple[int, ...]]:
    left = [*groups]
    for group in away:
        if group in left:
            left.remove(group)
    return left


def _all_there(before: Rating, gone: Rating) -> None:
    words = [(one.number, one.words) for one in before.said]
    for name, there, missing in (
        ("kept", [*before.kept], [number for number in gone.kept if number not in before.kept]),
        ("want", [{"number": one.number, "part": one.part} for one in before.want], [{"number": one.number, "part": one.part} for one in gone.want if one not in before.want]),
        ("said", [{"number": number, "words": its} for number, its in words], [{"number": one.number, "words": one.words} for one in gone.said if not any(one.number == number and one.words in ("", its) for number, its in words)]),
    ):
        if missing:
            raise Trouble("wrong_argument", argument=f"take_back {name}", wanted=f"part of {json.dumps(there, ensure_ascii=False)}", given=json.dumps(missing, ensure_ascii=False))


def _read(given: Mapping[str, Any], wall: sheets.Version, known: Collection[int], whole: bool = True) -> Rating:
    """What is given, as a rating of its own. What is taken back need not be `whole`: a number is enough for all that was said about it."""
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
        words, at = one.get("words") or "", one.get("at")
        words = " ".join(filter(None, map(str.strip, words.splitlines()))) if isinstance(words, str) else ""
        if whole and not words or len(words) > _LONGEST or at is not None and not _is_place(at):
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
    return Rating(**found)


_FORMS = {
    "best": "a number", "kept": "[2, 7]", "passed": "[[1, 3, 4], [5, 6, 8]]",
    "want": f'[{{"number": 7, "part": "light"}}] with a part of {", ".join(PARTS)}', "said": f'[{{"number": 7, "at": [0.75, 0.2], "words": "..."}}] with at most {_LONGEST} letters',
}


def _once(values: Iterable[Any]) -> tuple[Any, ...]:
    return tuple(dict.fromkeys(values))


def _is_place(at: Any) -> bool:
    return isinstance(at, (list, tuple)) and len(at) == 2 and all(isinstance(one, (int, float)) and not isinstance(one, bool) and 0 <= one <= 1 for one in at)


def sentences(rating: Rating, wall: sheets.Version) -> list[str]:
    """The rating for somebody who reads. Each ends with its line, because the words of a person may hold quotation marks of their own."""
    said, rest = _choice(rating, wall), [number for number in sorted(rating.kept) if number != rating.best]
    if rest:
        said.append(f"They {'also ' if rating.best else ''}keep {_listed(rest)}.")
    if rating.want:
        said.append(f"In the next wall they want {_listed(f'{_part(one, wall)} of {one.number}' for one in rating.want)} again.")
    said += [f"About {one.number}{_place(one.at)} they said: “{one.words}”" for one in rating.said]
    if rating.gone:
        said.append(f"They passed over {_listed(rating.gone)}.")
    return said + _unseen(rating, wall)


def by_draft(rating: Rating, wall: sheets.Version, liked: Iterable[int] = ()) -> str:
    """The same for the one that writes the next wall and may see no picture: what each draft shows, and below it what the person thinks of it. The `liked` come first."""
    told = []
    for number in dict.fromkeys((*liked, *sorted(rating.kept), *(one.number for one in rating.said))):
        wanted = [_part(one, wall) for one in rating.want if one.number == number]
        its = [
            "They like it best." if number == rating.best else "They keep it." if number in rating.kept else "They do not keep it." if number in rating.gone else "",
            f"They want {_listed(wanted)} of it again." if wanted else "", *(f"They said{_place(one.at) or ':'} “{one.words}”" for one in rating.said if one.number == number),
        ]
        told.append("\n".join([f"- {number}: {_shows(wall, number)}", *(f"  {one}" for one in its if one)]))
    others = [number for number in rating.gone if number not in {one.number for one in rating.said}]
    if others:
        told.append("They passed over:\n" + "\n".join(f"- {number}: {_shows(wall, number, short=True)}" for number in others))
    return "\n".join(told + (_choice(replace(rating, best=0), wall)) + _unseen(rating, wall))


def _choice(rating: Rating, wall: sheets.Version) -> list[str]:
    if rating.best:
        return [f"They like {rating.best} best of {len(wall.pieces)}."]
    return ["They want none of those they looked at."] if rating.passed and not rating.kept else []


def _unseen(rating: Rating, wall: sheets.Version) -> list[str]:
    unseen = [number for number, piece in enumerate(wall.pieces, 1) if piece.file and number not in {*rating.gone, *rating.kept}]
    return [f"They have not judged {_listed(unseen)} yet."] if rating.gone and unseen else []


def _shows(wall: sheets.Version, number: int, short: bool = False) -> str:
    facts = wall.pieces[number - 1].facts
    parts, words = tuple(facts.get("parts") or ()), facts.get("prompt", "")
    if not short:
        return bracketed(Line(words, parts))
    return ", ".join(filter(None, parts)) or (words if len(words) <= _SHORT else f"{words[:_SHORT].rsplit(' ', 1)[0]} …")


def _part(want: Want, wall: sheets.Version) -> str:
    """The word the person touched. The AI wrote it and knows what it means, whichever order it gave the five in."""
    parts = wall.pieces[want.number - 1].facts.get("parts") or []
    its = parts[PARTS.index(want.part)] if len(parts) == len(PARTS) else ""
    return f"“{its}”" if its else f"the {want.part}"


def _place(at: tuple[float, float] | None) -> str:
    if at is None:
        return ""
    across, down = (["left", "", "right"][min(int(at[0] * 3), 2)], ["upper", "", "lower"][min(int(at[1] * 3), 2)])
    named = f"{down} {across}" if across and down else {"upper": "at the top", "lower": "at the bottom", "left": "at the left", "right": "at the right", "": "in the middle"}[across or down]
    return f", {named} ({at[0]:g}, {at[1]:g}),"


def _listed(words: Iterable[Any]) -> str:
    *first, last = map(str, words)
    return f"{', '.join(first)} and {last}" if first else last
