"""The parts of a job sorted into the few sheets one sees after opening the card: its author's groups, or the usual steps of a drawing."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from .wiring import Wiring, is_link

_FEW = 4
_LOADS = {"MODEL", "CLIP", "VAE", "CONTROL_NET", "CLIP_VISION", "UPSCALE_MODEL", "MODEL_PATCH"}


@dataclass(frozen=True)
class Stage:
    """`said` is what its author calls it, `usual` one of our own names for it."""

    parts: tuple[str, ...]
    said: str = ""
    usual: str = ""


def sort(wiring: Wiring, parts: list[str], document: dict[str, Any] | None) -> list[Stage]:
    """Stages in the order they work, none of which feeds one before it. Nothing when there are too few parts to sort."""
    if len(parts) <= _FEW:
        return []
    usual = _usual(wiring, parts)
    homes = {**usual, **{part: home for part, home in _authors(document).items() if part in usual}}
    homes = _in_one_direction(wiring, _small_ones_join(wiring, homes))
    stages: dict[tuple[str, str], list[str]] = {}
    for part in sorted(parts, key=lambda part: wiring.depth[part]):
        stages.setdefault(homes[part], []).append(part)
    return [Stage(tuple(its), said, name) for (said, name), its in stages.items()] if len(stages) > 1 else []


Home = tuple[str, str]


def _usual(wiring: Wiring, parts: list[str]) -> dict[str, Home]:
    before: dict[str, Home] = {}
    several = len(wiring.samplers) > 1
    for number, sampler in enumerate(wiring.samplers, 1):
        for part in wiring.above([sampler]):
            before.setdefault(part, (wiring.title(sampler), f"draw {number}" if several else "draw"))
    words = {place[0] for places in wiring.words() for place in places}
    homes = {}
    for part in parts:
        gives = {str(kind) for kind in wiring.definitions.get(wiring.graph[part]["class_type"], {}).get("output") or []}
        above = wiring.above([part])
        if gives and gives <= _LOADS and not above & {*wiring.samplers}:
            homes[part] = ("", "models")
        elif part in words or gives == {"CONDITIONING"} and above & words and not above & {*wiring.samplers}:
            homes[part] = ("", "words")
        else:
            homes[part] = before.get(part, ("", "finish"))
    return homes


def _authors(document: dict[str, Any] | None) -> dict[str, Home]:
    """The frames somebody drew around nodes, and sheets they folded."""
    if not document:
        return {}
    inside = {each["id"]: each for each in (document.get("definitions") or {}).get("subgraphs") or []}
    frames = sorted(((each.get("bounding") or [0, 0, 0, 0], str(each.get("title") or "")) for each in document.get("groups") or []), key=lambda frame: frame[0][2] * frame[0][3])
    homes: dict[str, Home] = {}
    for node in document["nodes"]:
        x, y = (node["pos"][axis] if isinstance(node["pos"], list) else node["pos"][str(axis)] for axis in (0, 1))
        if node["type"] in inside:
            name = str(node.get("title") or inside[node["type"]].get("name") or "")
            homes.update(_folded(f"{node['id']}", inside[node["type"]], inside, (name, name), 0))
        elif title := next((title for (left, top, wide, high), title in frames if left <= x <= left + wide and top <= y <= top + high and title.strip()), ""):
            homes[str(node["id"])] = (title.strip()[:40], "")
    return homes


def _folded(path: str, sheet: dict[str, Any], inside: dict[str, Any], home: Home, deep: int) -> dict[str, Home]:
    homes: dict[str, Home] = {}
    if len(sheet.get("nodes") or []) > 12:
        return homes  # one frame around everything sorts nothing
    for node in sheet.get("nodes") or []:
        name = f"{path}:{node['id']}"
        if node["type"] in inside and deep < 8:
            homes.update(_folded(name, inside[node["type"]], inside, home, deep + 1))
        else:
            homes[name] = (home[0][:40], "")
    return homes


def _small_ones_join(wiring: Wiring, homes: dict[str, Home]) -> dict[str, Home]:
    """A part alone in its frame goes to the one that uses its work, else to the one it works on, so that nobody opens a sheet for one line."""
    count, joined = Counter(homes.values()), dict(homes)
    loads = {part for part in homes if not wiring.above([part]) - {part} and {*map(str, wiring.definitions.get(wiring.graph[part]["class_type"], {}).get("output") or ["-"])} <= _LOADS}
    for part in sorted((part for part, home in homes.items() if count[home] == 1), key=lambda part: wiring.depth[part]):
        users = [user for user, _ in wiring.used_by.get(part, []) if user in homes]
        works_on = [value[0] for value in wiring.graph[part]["inputs"].values() if is_link(value, wiring.graph) and value[0] in homes and value[0] not in loads]
        near = users[:1] or sorted(works_on, key=lambda other: -wiring.depth[other])[:1]
        if near and joined[near[0]] != joined[part]:
            both = {joined[near[0]], joined[part]}
            members = [each for each, home in joined.items() if home in both]
            name = next((homes[each] for each in members if each in wiring.samplers), max(both, key=lambda home: sum(joined[each] == home for each in members)))
            joined.update(dict.fromkeys(members, name))
    return joined


def _in_one_direction(wiring: Wiring, homes: dict[str, Home]) -> dict[str, Home]:
    """Frames are drawn for the eye and may feed each other in a circle. Sheets may not, so those of one circle become one."""
    size = {home: sum(1 for each in homes.values() if each == home) for home in homes.values()}
    while True:
        feeds: dict[Home, set[Home]] = {home: set() for home in homes.values()}
        for part, home in homes.items():
            for user, _ in wiring.used_by.get(part, []):
                if user in homes and homes[user] != home:
                    feeds[home].add(homes[user])
        circle = next((found for home in feeds if len(found := _reached(feeds, home) & _reached({one: {other for other in feeds if one in feeds[other]} for one in feeds}, home) | {home}) > 1), None)
        if circle is None:
            return homes
        largest = max(circle, key=lambda home: (size[home], bool(home[0])))
        homes = {part: largest if home in circle else home for part, home in homes.items()}


def _reached(feeds: dict[Home, set[Home]], start: Home) -> set[Home]:
    found: set[Home] = set()
    waiting = [*feeds[start]]
    while waiting:
        home = waiting.pop()
        if home not in found:
            found.add(home)
            waiting += feeds[home]
    return found
