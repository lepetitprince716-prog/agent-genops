"""The parts of a job sorted into the few sheets one sees after opening the card: its author's groups, or the usual steps of a drawing."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from typing import Any

from .wiring import Wiring, is_link

_FEW, _MANY = 4, 14
_MOST_OF_IT = 0.6
_LOADS = {"MODEL", "CLIP", "VAE", "CONTROL_NET", "CLIP_VISION", "UPSCALE_MODEL", "MODEL_PATCH"}
_DEEPEST = 4


@dataclass(frozen=True)
class Home:
    """What a stage is called: `said` by its author, or `usual`, one of our own names. `path` is the folded sheet it was, if it was one."""

    said: str = ""
    usual: str = ""
    path: str = ""


@dataclass(frozen=True)
class Stage:
    parts: tuple[str, ...]
    home: Home
    inside: tuple[Stage, ...] = ()


def sort(wiring: Wiring, parts: list[str], document: dict[str, Any] | None, level: str = "") -> list[Stage]:
    """Stages in the order they work, none of which feeds one before it. Nothing when there are too few parts to sort."""
    if len(parts) <= _FEW or level.count(":") >= _DEEPEST:
        return []
    homes = _in_one_direction(wiring, _small_ones_join(wiring, _homes(wiring, parts, Folds(document), level)))
    stages: dict[Home, list[str]] = {}
    for part in sorted(parts, key=lambda part: wiring.depth[part]):
        stages.setdefault(homes[part], []).append(part)
    if len(stages) < 2:
        return []
    return [Stage(tuple(its), home, tuple(sort(wiring, its, document, home.path)) if home.path and len(its) > _MANY else ()) for home, its in stages.items()]


class Folds:
    """The sheets somebody folded in a workflow, by the path of their numbers, and the frames drawn on each."""

    def __init__(self, document: dict[str, Any] | None) -> None:
        self.names: dict[str, str] = {}
        self.framed: dict[str, str] = {}
        if document:
            self._read("", document, {each["id"]: each for each in (document.get("definitions") or {}).get("subgraphs") or []})

    def _read(self, level: str, sheet: dict[str, Any], inside: dict[str, Any]) -> None:
        frames = [(each.get("bounding") or [0, 0, 0, 0], str(each.get("title") or "").strip()) for each in sheet.get("groups") or []]
        frames.sort(key=lambda frame: frame[0][2] * frame[0][3])
        for node in sheet.get("nodes") or []:
            path = f"{level}{node['id']}"
            if node["type"] in inside and path.count(":") < _DEEPEST:
                self.names[path] = str(node.get("title") or inside[node["type"]].get("name") or "").strip()
                self._read(f"{path}:", inside[node["type"]], inside)
            pos = node.get("pos") or [0, 0]
            x, y = (pos[axis] if isinstance(pos, list) else pos[str(axis)] for axis in (0, 1))
            if title := next((title for (left, top, wide, high), title in frames if title and left <= x <= left + wide and top <= y <= top + high), ""):
                self.framed[path] = title


def _homes(wiring: Wiring, parts: list[str], folds: Folds, level: str) -> dict[str, Home]:
    usual, start = _usual(wiring, parts), f"{level}:" if level else ""
    homes = {}
    for part in parts:
        path = start + part[len(start) :].partition(":")[0]
        if path != part and path in folds.names:
            homes[part] = Home(folds.names[path][:40], "" if folds.names[path] else "draw", path)
        else:
            homes[part] = Home(folds.framed[path][:40]) if path in folds.framed else usual[part]
    # One sheet around nearly everything sorts nothing, so what lies in it is sorted instead.
    largest = Counter(home for home in homes.values() if home.path).most_common(1)
    if largest and largest[0][1] > max(_MOST_OF_IT * len(parts), _FEW) and largest[0][0].path.count(":") < _DEEPEST:
        home = largest[0][0]
        homes.update(_homes(wiring, [part for part in parts if homes[part] == home], folds, home.path))
    return homes


def _usual(wiring: Wiring, parts: list[str]) -> dict[str, Home]:
    before: dict[str, Home] = {}
    several = len(wiring.samplers) > 1
    for number, sampler in enumerate(wiring.samplers, 1):
        for part in wiring.above([sampler]):
            before.setdefault(part, Home(wiring.title(sampler), f"draw {number}" if several else "draw"))
    words = {place[0] for places in wiring.words() for place in places}
    homes = {}
    for part in parts:
        gives = {str(kind) for kind in wiring.definitions.get(wiring.graph[part]["class_type"], {}).get("output") or []}
        above = wiring.above([part])
        if gives and gives <= _LOADS and not above & {*wiring.samplers}:
            homes[part] = Home(usual="models")
        elif part in words or gives == {"CONDITIONING"} and above & words and not above & {*wiring.samplers}:
            homes[part] = Home(usual="words")
        else:
            homes[part] = before.get(part, Home(usual="finish"))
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
            joined.update(dict.fromkeys(members, replace(name, path="")))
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
        largest = max(circle, key=lambda home: (size[home], bool(home.said)))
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
