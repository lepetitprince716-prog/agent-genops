from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote

from ..cards import Taken, kind, loadable, on_top, timing
from ..finish import desk as finishing
from ..hub import Answer, Call, Next, Repair, Trouble, operation, path_of, sheets, upright
from ..poster import before_letters
from . import papers

CARD = "draw_beyond"
MOST_PIXELS = 40_000_000
"""New paper up to this size is drawn within a few minutes and fits the memory of most computers."""
MOST_TIMES = 5
STEP_BACK = {"all": 0.25}
"""What is laid around a picture when nobody says how much."""
_OUTSIDE = ("square", "print", "screen", "phone", "cinema")


@operation()
def lay_paper(
    call: Call,
    paper: Annotated[dict[str, Any], 'How much more: {"top": 0.5} is half the picture above it, {"right": 400} pixels, {"all": 0.3} a step back on every side; or a shape: {"shape": "phone", "at": [0.5, 1]}. Shapes: square, print, classic, post, screen, story, phone, cinema, or "21:9". `at` says where the picture lies in it, 0 left or top, 1 right or bottom. Empty: a small step back.'] = {},
    sheet: Annotated[str, "Empty: your last one."] = "",
    version: Annotated[str, "Empty: the one on top."] = "",
) -> Answer:
    """Lay larger paper under a picture and see it before anything is drawn: how large it gets, and where the picture lies in it."""
    pile = sheets.read(call, sheet)
    found, laid = _under(call, pile, paper or STEP_BACK, version, call.door == "chat")
    size = (found.width, found.height)
    given = {**laid.told(), "of": found.id}
    if call.door == "page":
        return Answer({
            "paper": laid.told(), "most": MOST_PIXELS, "times": MOST_TIMES, "ways": finishing.ways_of(call, CARD, "", size, paper=laid.told()), "clear": _is_clear(call, pile.id, found.id),
            "shapes": [{"id": name, "ratio": wide / high, "either": name in papers.EITHER_WAY, "outside": name in _OUTSIDE} for name, (wide, high) in papers.SHAPES.items()],
        })
    _allowed(call, pile, laid, size)
    wide, high = laid.size(*size)
    told = {
        "sheet": pile.id, "version": found.id, "paper": given, "size": f"{wide} x {high} instead of {size[0]} x {size[1]}", **({"shape": shape} if (shape := papers.shape_of(wide, high)) else {}),
        "you_see": call.say("beyond.you_see"), **({"note": call.say("beyond.clear")} if _is_clear(call, pile.id, found.id) else {}), "pictures": [{"path": _shown(call, pile.id, found.id, laid)}],
    }
    return Answer(told, Next("make", {"card": CARD, "sheet": pile.id, "settings": {"paper": given}}, call.say("beyond.next.make")))


@timing.lengthens("paper")
def _pieces(given: dict[str, Any], size: tuple[int, int]) -> float:
    """Every ring and every piece that is gone over counts as one picture."""
    from ..circle import Box
    from . import rings

    laid = papers.read(given, *size)
    if not laid.is_any:
        return 1
    old = Box(laid.left, laid.top, laid.left + size[0], laid.top + size[1])
    plan = rings.plan(old, Box(0, 0, *laid.size(*size)))
    return len(plan.rings) + len(plan.tiles)


def _in_words(call: Call, given: Any) -> str:
    return call.say(f"card.{CARD}.name")


def _back(found: dict[str, Any]) -> dict[str, int] | None:
    sides = {side: found.get(side) for side in papers.SIDES}
    return sides if all(isinstance(value, int) for value in sides.values()) else None


@kind("paper", back=_back, words=_in_words)
def _paper(call: Call, pile: sheets.Sheet, name: str, given: Any) -> Taken:
    """The new paper, and the version it lies under. The same paper with other words begins with that version again."""
    given = given or STEP_BACK
    of = given.get("of") if isinstance(given, dict) else None
    version, laid = _under(call, pile, given, str(of or ""), True)
    size = (version.width, version.height)
    _allowed(call, pile, laid, size)
    return Taken({name: {**laid.told(), "of": version.id}}, {**laid.told(), "picture": loadable(call, pile.id, version.id)}, version.id, laid.size(*size))


def _under(call: Call, pile: sheets.Sheet, given: Any, version: str, again: bool) -> tuple[sheets.Version, papers.Paper]:
    """The picture that gets the paper, and the paper. A title goes around no corner: the picture under it grows, and the words are set anew in its new shape.
    A shape that the picture on top was given already is another try, and that begins where the last one did."""
    found = before_letters(pile, pile.version(version) if version else on_top(pile))
    laid = _read(call, pile, given, (found.width, found.height))
    while again and not version and not laid.is_any and found.card == CARD and found.source:
        found = before_letters(pile, pile.version(found.source))
        laid = _read(call, pile, given, (found.width, found.height))
    return found, laid


def _read(call: Call, pile: sheets.Sheet, given: Any, size: tuple[int, int]) -> papers.Paper:
    try:
        return papers.read(given, *size)
    except ValueError as wrong:
        raise Trouble("wrong_paper", Repair("lay_paper", {"sheet": pile.id}), given=str(wrong)) from None


def _allowed(call: Call, pile: sheets.Sheet, laid: papers.Paper, size: tuple[int, int]) -> None:
    if not laid.is_any:
        raise Trouble("no_paper", Repair("lay_paper", {"sheet": pile.id}))
    wide, high = laid.size(*size)
    if wide * high > MOST_PIXELS or wide > size[0] * MOST_TIMES or high > size[1] * MOST_TIMES:
        raise Trouble("paper_too_large", Repair("lay_paper", {"sheet": pile.id}), size=f"{wide} x {high}")


def _is_clear(call: Call, sheet: str, version: str) -> bool:
    from PIL import Image

    with Image.open(path_of(call, sheet, version)) as opened:
        if not opened.has_transparency_data:
            return False
        return opened.convert("RGBA").getchannel("A").getextrema()[0] < 255


def _shown(call: Call, sheet: str, version: str, laid: papers.Paper) -> str:
    """The picture on its new paper, for an AI that cannot pull at it."""
    import folder_paths
    from PIL import Image

    with Image.open(path_of(call, sheet, version)) as opened:
        picture = upright(opened).convert("RGB")
    paper = Image.new("RGB", laid.size(*picture.size), (250, 249, 243))
    paper.paste(picture, (laid.left, laid.top))
    paper.thumbnail((1024, 1024))
    folder = Path(folder_paths.get_temp_directory())
    folder.mkdir(parents=True, exist_ok=True)
    name = f"underlight-paper-{hashlib.sha256(paper.tobytes()).hexdigest()[:12]}.jpg"
    paper.save(folder / name, quality=88)
    return f"/api/view?filename={quote(name)}&type=temp"
