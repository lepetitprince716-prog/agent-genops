"""Where a picture goes, and what it has to be there."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import cache
from typing import Literal, get_args

from .targets import MM_PER_INCH, Target, load_targets

SHOWN = ("mine", "web", "phone", "square", "story", "banner", "a4", "a3", "b2", "layers")
_SHORT = {"phone": "phone_wallpaper"}
DRAWN = {"clear": ".clear.png", "strokes": ".svg"}
"""What only a drawing has: its marks with nothing behind them, and as strokes for a vector program."""
PAPERS = ("a5", "a4", "a3", "b2")
Way = Literal["press", "photo", "sheet"]
"""Who prints it. A press wants inks, bleed and cutting marks. A photo printer wants the picture cut to size.
On a sheet from a copier the whole picture lies inside an edge that no copier prints on."""
THINGS: dict[str, tuple[tuple[Way, ...], tuple[str, ...]]] = {
    "poster": (("press", "photo"), ("a3", "a2", "b2", "30x40cm", "50x70cm", "18x24in", "24x36in")),
    "postcard": (("press", "photo"), ("postcard", "a6", "4x6in", "5x7in")),
    "page": (("press",), ("a5", "b5_jis", "a4", "6x9in")),
    "sticker": (("press",), ("round 5cm", "round 8cm", "5x5cm", "7x10cm")),
    "sheet": (("sheet",), ("a4", "a3", "8.5x11in", "11x17in")),
}
"""What one wants to hold, who can print it, and the sizes it comes in, the usual one first."""
SHEET_EDGE = 5
"""Millimetres that a copier leaves white on each side."""
_RATIO = re.compile(r"(\d{1,4}(?:\.\d{1,3})?) ?[:：] ?(\d{1,4}(?:\.\d{1,3})?)")
LONGEST = 5
"""A shape by its sides, such as 16:9, is at most so many times as long as it is wide."""
_WRITTEN = re.compile(r"(?:(?P<round>round) (?P<across>\d+(?:\.\d+)?)|(?P<wide>\d+(?:\.\d+)?) ?x ?(?P<high>\d+(?:\.\d+)?)) ?(?P<unit>cm|mm|in)")
_MM = {"mm": 1.0, "cm": 10.0, "in": MM_PER_INCH}
SMALLEST, LARGEST = 20, 1500


@dataclass(frozen=True)
class Place:
    id: str
    kind: Literal["mine", "web", "screen", "shape", "paper", "layers", "clear", "strokes"]
    target: Target | None = None
    way: Way = "press"

    @property
    def clean(self) -> bool:
        return self.kind in ("web", "screen", "shape", "paper")


@cache
def places() -> dict[str, Place]:
    targets = load_targets()
    known = {name: Place(name, name) for name in ("mine", "web", "layers", *DRAWN)}
    for name in (*SHOWN, *targets):
        target = targets.get(_SHORT.get(name, name))
        if target and target.shape == "rect" and name not in _SHORT.values():
            known[name] = Place(name, "paper" if target.unit == "mm" else "screen", target)
    return {**{name: known[name] for name in SHOWN}, **known}


@cache
def place_of(said: str) -> Place | None:
    """A place by its name, a shape such as 16:9 in the picture's own pixels, or a size of paper as one writes it: a3, 30x40cm, 4x6in, round 5cm, each with photo or sheet behind it."""
    if said in places():
        return places()[said]
    if ratio := _RATIO.fullmatch(said.strip()):
        wide, high = (round(float(side) * 1000) for side in ratio.groups())
        name = "x".join(ratio.groups())
        return Place(said, "shape", Target(said, name, name, "px", wide, high, 0, 0, "", "", True)) if wide and high and max(wide / high, high / wide) <= LONGEST else None
    size, _, way = said.strip().lower().replace("×", "x").rpartition(" ")
    if way not in get_args(Way):
        size, way = said.strip().lower().replace("×", "x"), "press"
    known = load_targets().get(size)
    target = known if known and known.unit == "mm" else _of_size(size)
    if target is None or target.shape == "circle" and way == "sheet":
        return None
    return Place(said, "paper", replace(target, bleed_mm=target.bleed_mm if way == "press" else 0), way)


def _of_size(said: str) -> Target | None:
    found = _WRITTEN.fullmatch(said)
    if not found:
        return None
    wide, high = (float(found[side] or found["across"]) * _MM[found["unit"]] for side in ("wide", "high"))
    if not SMALLEST <= min(wide, high) <= max(wide, high) <= LARGEST:
        return None
    name = f"round {found['across']}" if found["round"] else f"{found['wide']} x {found['high']}"
    return Target(said, said, f"{name} {found['unit']}", "mm", round(wide, 1), round(high, 1), 2 if max(wide, high) <= 100 else 3, 3, "", "", True, "circle" if found["round"] else "rect")


def things() -> list[dict[str, object]]:
    """For the page: everything one can hold, with the measures of its sizes in millimetres."""
    def size(name: str) -> dict[str, object]:
        target = place_of(name).target
        return {"place": name, "wide": target.width, "high": target.height, "round": target.shape == "circle"}

    return [{"id": id, "ways": list(ways), "sizes": [size(name) for name in names]} for id, (ways, names) in THINGS.items()]


def wanted_dpi(target: Target) -> int:
    """What still looks sharp from where people stand: a sheet in the hand, a poster across a room."""
    return 220 if max(target.width, target.height) <= 300 else 180 if max(target.width, target.height) <= 450 else 150
