"""Every page of the desk and every view that opens from it."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class View:
    """`at` is an address below `/underlight/`. The `presses` before the last one are the way to it; without any, the address itself is the view."""

    name: str
    at: str = ""
    presses: tuple[str, ...] = ()
    language: str = "zh-CN"


def views(sheets: dict[str, str], cards: dict[str, str]) -> list[View]:
    """`cards`: each with its envelope."""
    one, four, wall = (f"#{sheets[name]}" for name in ("one", "four", "wall"))
    drawer = "[aria-controls=spread]"
    return [
        View("desk"), View("desk in English", language="en-US"),
        View("a sheet", one), View("a sheet of four pictures", four), View("a wall of drafts", wall), View("a card on a sheet", f"?card=circle_it{one}"), View("a card on an empty table", "?card=picture_to_lines"),
        View("training", "training/"), View("the slip on a sheet of its own", f"page/slip/try.html?sheet={sheets['one']}"),
        *(View(name, "", (f"#bar {css}",)) for name, css in (("gallery", ".mine"), ("base models", ".opens-models"), ("LoRA", ".opens-styles"), ("look", ".opens-look"), ("connect", "[aria-expanded]:not(.only, .mine)"))),
        *(View(f"menu: {name}", "", (f"[data-menu={name}]",)) for name in ("base", "style", "settings")),
        View("large view", "", (".feed .shot",)), View("large view of one alone", "", (".press + .press .shot",)),
        *(View(f"envelope: {name}", "", (f".bag.{name} {drawer}",)) for name in ("draw", "line", "colour", "change", "move", "solid", "use")),
        *(View(f"card: {card}", one, (f".bag.{envelope} {drawer}", f"[data-card={card}]")) for card, envelope in cards.items()),
    ]
