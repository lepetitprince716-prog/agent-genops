"""How the desk looks: what it is made of, five themes for its colours and one of the person's own, by day, by night or as the system has it, and a picture behind it all.

`Underlight` by night and made by hand stands in the style sheets of the page. Everything else is one small style sheet that every page of the pack waits for
before it shows anything, so no page is ever seen in another look first. Without a choice it is empty.

A skin is one file in `page/skins`, and its name in `page/themes/texts`: it changes shapes and materials, and takes every colour from the theme.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from ..hub import Call, settings
from . import wallpaper
from .colour import written
from .palette import Hour, PICKED, Tokens, by_the_pictures, follow

When = Literal["night", "day", "system"]
FIRST, OWN = "underlight", "own"
WHENS: tuple[When, ...] = ("night", "day", "system")
PAGE = Path(__file__).with_name("page")
HANDMADE = "handmade"
SKINS = (HANDMADE, *sorted(path.stem for path in (PAGE / "skins").glob("*.css")))
FOLLOWS = "--follows: pictures"
"""A skin that says this has a room in the hue of the pictures in sight, as long as nobody chose another theme than the first. `page/skins/seen.js` looks at them."""
_NAME = 40
RESTS = {"dim": 10, "blur": 0}
"""Where a picture behind the desk begins: as it is, and only a little paler."""

_TRAINING = {
    "room": "ground", "deep": "rim", "slate": "sheet", "slate-up": "over", "soft": "school-soft", "pencil": "focus", "done-ink": "text", "side-shadow": "shadow", "warn": "wrong",
    "lit": "print", "ink": "print-ink", "lit-soft": "soft", "rule": "print-ink", "page": "card", "key": "key-off", "key-ink": "key-off-ink",
}
_DRAWERS = {
    "room": "drawer-room", "slate": "sheet", "slate-up": "raised", "glass": "lit", "ink": "ink", "text": "text", "soft": "soft", "lit": "focus", "main": "key-off", "main-over": "key-off", "main-ink": "key-off-ink", "here": "text",
}
"""The training page and the drawers have names of their own for the same things."""


@dataclass(frozen=True)
class Own:
    """What the person picked for their own theme, and which one it began from: that one lends its paper and its light."""

    room: str = ""
    paper: str = ""
    light: str = ""
    touch: str = ""
    began: str = FIRST
    name: str = ""

    def picked(self) -> dict[str, str]:
        return {name: getattr(self, name) or theme(self.began)["colours"][name] for name in PICKED}


@dataclass(frozen=True)
class Look:
    skin: str = HANDMADE
    theme: str = FIRST
    when: When = "night"
    own: Own = field(default_factory=Own)
    wallpaper: str = ""
    dim: int = RESTS["dim"]
    blur: int = RESTS["blur"]
    by_hand: tuple[str, ...] = ()
    """What the person chose with their own hand. An AI asks before it changes this."""
    chosen: bool = False


@lru_cache(maxsize=None)
def presets() -> dict[str, dict[str, Any]]:
    return json.loads(Path(__file__).with_name("themes.json").read_text(encoding="utf-8"))


def theme(name: str) -> dict[str, Any]:
    return presets().get(name) or presets()[FIRST]


def look(call: Call) -> Look:
    return parsed(settings.read(call).get("desk", {}).get("look"))


def parsed(kept: Any) -> Look:
    """What was kept, whatever a hand in the file or an older pack has made of it."""
    if not isinstance(kept, dict):
        return Look()
    mine = kept.get("own") if isinstance(kept.get("own"), dict) else {}
    began = mine.get("began")
    own = Own(**{name: written(str(mine.get(name) or "")) for name in PICKED}, began=began if began in presets() else FIRST, name=str(mine.get("name") or "")[:_NAME])
    return Look(
        skin=kept["skin"] if kept.get("skin") in SKINS else HANDMADE,
        theme=kept["theme"] if kept.get("theme") in (*presets(), OWN) else FIRST,
        when=kept["when"] if kept.get("when") in WHENS else "night",
        own=own, wallpaper=wallpaper.sound(kept.get("wallpaper")), dim=_share(kept.get("dim"), RESTS["dim"]), blur=_share(kept.get("blur"), RESTS["blur"]),
        by_hand=tuple(name for name in kept.get("by_hand") or () if isinstance(name, str)), chosen=True,
    )


def _share(given: Any, else_: int) -> int:
    return min(max(round(given), 0), 100) if isinstance(given, (int, float)) and not isinstance(given, bool) and given == given else else_


def keep(call: Call, now: Look) -> None:
    kept = asdict(now)
    del kept["chosen"]
    settings.change(call, "desk", look=kept)


def told(call: Call) -> dict[str, Any]:
    """For the page: what is chosen, and what there is to choose from."""
    now = look(call)
    return {**asdict(now), "own": {**asdict(now.own), **now.own.picked()}, "skins": [*SKINS], "themes": [*presets()], "rests": RESTS}


def begun_from(now: Look) -> Look:
    """The person's own theme starts out as the one that lies there."""
    if now.theme == OWN:
        return now
    return replace(now, theme=OWN, own=Own(began=now.theme, name=now.own.name))


def tokens(now: Look, hour: Hour) -> Tokens:
    """Every colour of this look, also those that Underlight writes into `room.css`."""
    if now.theme == OWN:
        # its light keeps the colour that was picked, its envelopes and its shadows come from the rule
        return follow(now.own.picked(), hour)
    its = theme(now.theme)
    at = its.get(hour, {})
    own = {**(_by_night() if now.theme == FIRST else {}), **at.get("set", {})}
    return follow({**its["colours"], **at.get("colours", {})}, hour, own)


@lru_cache(maxsize=None)
def _by_night() -> Tokens:
    """What `room.css` says. Its values are colours and shadows; the measures of the page stand in lines of their own."""
    said = re.search(r"^:root \{\n(.*?)\n\}", (PAGE / "room.css").read_text(encoding="utf-8"), re.S | re.M)[1]
    known = {name: value.strip() for name, value in re.findall(r"--([\w-]+):\s*([^;]+);", said)}
    for name, value in known.items():
        known[name] = re.sub(r"var\(--([\w-]+)\)", lambda found: known[found[1]], value)
    return {name: value for name, value in known.items() if name not in ("gap", "side-gap", "bags", "high", "head", "drawn-name")}


def sheet(now: Look, pieces: bool = False) -> str:
    """The style sheet of a look. `pieces`: every theme at once, each for its own small piece of the desk where one chooses."""
    skin = _made_of(now.skin)
    if pieces:
        every = [_by_the_hour(replace(now, theme=name), f'[data-theme="{name}"]', alone=False) for name in (*presets(), OWN)]
        if FOLLOWS in skin:
            every.append(_by_the_pictures(replace(now, theme=FIRST), f'[data-theme="{FIRST}"]'))
        return "\n".join((*every, _by_the_hour(now, f'[data-skin="{HANDMADE}"]', alone=False)))
    said = [_by_the_hour(now, ":root", alone=True)] if now.chosen else [_ruled(now, "day", ":root.lit", alone=True)]
    if now.wallpaper:
        said.append((PAGE / "themes" / "wallpaper.css").read_text(encoding="utf-8"))
    if FOLLOWS in skin and now.theme == FIRST:
        said.append(_by_the_pictures(now, ":root"))
    return "\n".join(filter(None, (*said, skin)))


def _made_of(skin: str) -> str:
    return "" if skin == HANDMADE else (PAGE / "skins" / f"{skin}.css").read_text(encoding="utf-8")


def _by_the_pictures(now: Look, where: str) -> str:
    """The room in the hue of the pictures in sight, for a browser that can make one colour out of another."""
    def ruled(hour: Hour) -> str:
        room = by_the_pictures(tokens(now, hour))
        return f"{where} {{ {_lines(room)} }}\n{where} .drawers {{ {_lines({name: room[theirs] for name, theirs in _DRAWERS.items() if theirs in room} | {'raised': room['raised'], 'over': room['over'], 'bare': room['bare']})} }}"
    said = ruled(now.when) if now.when != "system" else "\n".join((ruled("night"), "@media (prefers-color-scheme: light) {", ruled("day"), "}"))
    return f"@supports (color: oklab(from red l a b)) {{\n{said}\n}}"


def _by_the_hour(now: Look, where: str, alone: bool) -> str:
    if now.when != "system":
        return _ruled(now, now.when, where, alone)
    return "\n".join((_ruled(now, "night", where, alone), "@media (prefers-color-scheme: light) {", _ruled(now, "day", where, alone), "}"))


def _ruled(now: Look, hour: Hour, where: str, alone: bool) -> str:
    """`alone`: only what differs from the page as it is written, which is nothing at all for Underlight by night."""
    its = theme(now.own.began if now.theme == OWN else now.theme)
    at = its.get(hour, {})
    known = tokens(now, hour)
    behind = [f"{where} {{ {wallpaper.style(now.wallpaper, known, now.dim, now.blur)} }}"] if now.wallpaper and alone else []
    if alone and now.theme == FIRST and hour == "night":
        return "\n".join(behind)
    scheme = f"color-scheme: {'dark' if hour == 'night' else 'light'}"
    if alone and now.theme == FIRST:
        said = [f"{where} {{ {scheme}; {_lines(at['set'])} }}", f"{where}[data-page=training] {{ {_lines(at['training'])} }}", f"{where} .drawers {{ {_lines(at['drawers'])} }}"]
        return "\n".join(said + behind)
    grain = f"--grain-of: {its['grain']}"
    paper = "/underlight/page/paper.svg" if its["grain"] == "paper" else f"/underlight/page/themes/{its['grain']}.svg"
    if not alone:
        return f"{where} {{ {_lines(known)}; --its-paper: url({paper}); --air: {_small(_air(now, at.get('air', 'none')))} }}"
    drawers = {name: known[theirs] for name, theirs in _DRAWERS.items()} | {name: known[name] for name in ("raised", "over", "bare")}
    training = {name: known[theirs] for name, theirs in _TRAINING.items()}
    said = [f"{where} {{ {scheme}; {_lines(known)}; {grain} }}", f"{where}[data-page=training] {{ {_lines(training)} }}", f"{where} .drawers {{ {_lines(drawers)} }}"]
    if air := _air(now, at.get("air", "")):
        said.append(f"{where} body {{ background: {air} fixed, radial-gradient(ellipse 1050px 820px at var(--lamp-x, 60%) var(--lamp-y, 45%), var(--glow) 0, var(--ground) 62%, var(--rim) 150%) fixed }}")
    if now.theme != FIRST:
        said.append(f"{where} .lamp {{ box-shadow: var(--halo), 0 0 60px 34px var(--mat) }}")
    return "\n".join(said + behind)


def _air(now: Look, air: str) -> str:
    """The light of the room itself. In a theme of one's own it has the colour that was picked for the light."""
    if now.theme != OWN:
        return air
    light = tuple(int(now.own.picked()["light"][at:at + 2], 16) for at in (1, 3, 5))
    return re.sub(r"rgb\(\d+ \d+ \d+ /", f"rgb({' '.join(map(str, light))} /", air)


def _small(air: str) -> str:
    """The same light over a piece of the desk that is an eighth as wide."""
    return re.sub(r"(\d+)px", lambda found: f"{int(found[1]) // 8}px", air)


def _lines(known: Tokens) -> str:
    return "; ".join(f"--{name}: {value}" for name, value in known.items())


__all__ = ["Look", "Own", "begun_from", "keep", "look", "parsed", "presets", "sheet", "told", "tokens"]
