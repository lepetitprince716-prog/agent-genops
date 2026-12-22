from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .blocks import Blocks
from .families import Family, layers, nearest, share

State = Literal["fits", "other", "unsure"]


@dataclass(frozen=True)
class Fit:
    """Whether a style can be worn by a base model. `needs` names the kind of base model it was made for, when that is known."""

    state: State
    needs: str = ""


def measure(style: Blocks, base: Blocks) -> Fit:
    """Compare the sizes a style expects with the weights that are there. It says that a style loads, not that it looks right."""
    needs = nearest(style)
    name = needs.name if needs else ""
    if not style or not base:
        return Fit("unsure", name)
    right = sum(base.get(block) == size for block, size in style.items()) / len(style)
    if right >= 0.95:
        # A style for the small version of a model loads into the large one, and then changes only its first layers.
        whole = bool(needs and needs.layers and layers(style) == needs.layers)
        return Fit("unsure" if whole and layers(base) > layers(style) else "fits", name)
    if needs and nearest(base) is needs:
        return Fit("unsure", name)
    wrong_size = any(block in base and base[block] != size for block, size in style.items())
    return Fit("other" if right < 0.2 or wrong_size or needs else "unsure", name)


def measure_kind(style: Blocks, family: Family) -> Fit:
    """The same for a base model that is not on this computer yet, from what is known about its kind."""
    needs = nearest(style)
    if not style:
        return Fit("unsure")
    if needs and needs.id == family.id or share(style, family) >= 0.95 and not needs:
        return Fit("fits", needs.name if needs else "")
    return Fit("other" if needs or share(style, family) < 0.2 else "unsure", needs.name if needs else "")
