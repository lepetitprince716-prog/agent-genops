"""Where a picture goes, and what it has to be there."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from typing import Literal

from .targets import Target, load_targets

SHOWN = ("mine", "web", "phone", "square", "story", "banner", "a4", "a3", "b2", "layers")
_SHORT = {"phone": "phone_wallpaper"}
DRAWN = {"clear": ".clear.png", "strokes": ".svg"}
"""What only a drawing has: its marks with nothing behind them, and as strokes for a vector program."""
PAPERS = ("a5", "a4", "a3", "b2")


@dataclass(frozen=True)
class Place:
    id: str
    kind: Literal["mine", "web", "screen", "paper", "layers", "clear", "strokes"]
    target: Target | None = None

    @property
    def clean(self) -> bool:
        return self.kind in ("web", "screen", "paper")


@cache
def places() -> dict[str, Place]:
    targets = load_targets()
    known = {name: Place(name, name) for name in ("mine", "web", "layers", *DRAWN)}
    for name in (*SHOWN, *targets):
        target = targets.get(_SHORT.get(name, name))
        if target and target.shape == "rect" and name not in _SHORT.values():
            known[name] = Place(name, "paper" if target.unit == "mm" else "screen", target)
    return {**{name: known[name] for name in SHOWN}, **known}


def wanted_dpi(target: Target) -> int:
    """What still looks sharp from where people stand: a sheet in the hand, a poster across a room."""
    return 220 if max(target.width, target.height) <= 300 else 180 if max(target.width, target.height) <= 450 else 150
