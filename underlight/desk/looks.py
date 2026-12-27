"""Changing the look of the desk: what a hand on the page chooses, and what an AI may."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..hub import Call, Trouble, settings
from . import themes, wallpaper
from .colour import written
from .palette import PICKED

NONE = "none"
_ARGUMENTS = ("skin", "theme", "when", "colours", "wallpaper", "dim", "blur")


def changed(call: Call, given: dict[str, Any]) -> themes.Look:
    """`given` holds the arguments of `choose` that were given at all."""
    now = themes.look(call)
    if "theme" in given:
        now = themes.begun_from(now) if given["theme"] == themes.OWN and not now.own.room and not now.own.name else replace(now, theme=given["theme"])
    now = replace(now, **{name: given[name] for name in ("skin", "when") if name in given})
    if "colours" in given:
        now = replace(now := themes.begun_from(now), own=replace(now.own, **_picked(given["colours"])))
    if "theme_name" in given:
        now = replace(now := themes.begun_from(now), own=replace(now.own, name=" ".join(given["theme_name"].split())[:40]))
    now = replace(now, **{name: min(max(given[name], 0), 100) for name in ("dim", "blur") if name in given})
    if "wallpaper" in given:
        if given["wallpaper"].strip().lower() == NONE:
            now = replace(now, wallpaper="")
        else:
            now = replace(now, wallpaper=wallpaper.lay(call, wallpaper.find(call, given["wallpaper"].strip())))
    touched = {name for name in _ARGUMENTS if name in given}
    return replace(now, by_hand=tuple(sorted({*now.by_hand, *touched} if call.door == "page" else {*now.by_hand} - touched)))


def choose(call: Call, given: dict[str, Any]) -> dict[str, Any]:
    now = changed(call, given)
    themes.keep(call, now)
    if not now.wallpaper:
        wallpaper.clear(call)
    return themes.told(call)


def lay(call: Call, body: bytes, called: str) -> dict[str, Any]:
    """A file the person dropped on the page or chose there."""
    now = replace(themes.look(call), wallpaper=wallpaper.lay(call, body, called))
    themes.keep(call, replace(now, by_hand=tuple(sorted({*now.by_hand, "wallpaper"}))))
    return themes.told(call)


def held(call: Call, **given: Any) -> dict[str, Any] | None:
    """What an AI wants to change although the person chose it with their own hand: the facts of the question, or nothing when it may go on."""
    now, chosen = themes.look(call), settings.read(call).get("desk", {})
    news = [name for name in ("language", "depth") if given.get(name) and chosen.get(name) not in (None, given[name])]
    for name in _ARGUMENTS:
        if name in given and given[name] not in ("", None) and name in now.by_hand and getattr(now, name, None) != given[name]:
            news.append(name)
    if not news:
        return None
    return {"what": {"text": f"themes.ask.{news[0] if len(news) == 1 else 'several'}"}}


def _picked(colours: dict[str, Any]) -> dict[str, str]:
    """Only colours, under the names there are. An empty one goes back to where the theme began."""
    picked = {}
    for name, colour in colours.items():
        if name not in PICKED:
            raise Trouble("not_a_choice", argument="colours", given=name, choices=", ".join(PICKED))
        picked[name] = written(str(colour))
        if colour and not picked[name]:
            raise Trouble("wrong_argument", argument=f"colours.{name}", wanted='colour such as "#2B3C42"', given=str(colour)[:40])
    return picked
