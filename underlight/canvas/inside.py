"""Where things stand on a level, and which wires are drawn there. A wire that would run across a sheet is written as a name at both of its ends."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .cwc.canvas.textwidth import text_width
from .recipe import RecipeError

COLUMN_GAP = 110
ROW_GAP = 60
NAME_LETTERS = 12
TITLE = 30
HEAD = 52  # what our look shows above the place ComfyUI calls the top of a node
TOGETHER, ARROW = 24, 56
ROOM = (1590, 760)
STEEP = 3
NARROWEST = 225
SEEN = {"IMAGE", "MASK", "LATENT", "CONDITIONING", "STRING", "VIDEO", "AUDIO", "MESH", "VOXEL"}
WORDS = {"CONDITIONING", "STRING"}
Node = dict[str, Any]
Link = dict[str, Any]
Source = tuple[int, int]
Called = Callable[[Link], tuple[str, Source]]  # what to write at the ends of a wire, and where its value truly comes from
Box = tuple[float, float, float, float]
Edges = tuple[tuple[float, float], tuple[float, float]]  # where wires come in and where they go out
IN, OUT = -10, -20


def arrange(nodes: list[Node], links: list[Link], tall: Callable[[Node], float], called: Called) -> Edges:
    """Parts in columns, left to right, each as close as it can to the one that needs it."""
    by_id = {node["id"]: node for node in nodes}
    inner = [link for link in links if link["origin_id"] in by_id and link["target_id"] in by_id]
    column = _columns(by_id, inner)
    last = max(column.values())
    _name(links, lambda link: column.get(link["target_id"], last + 1) - column.get(link["origin_id"], -1) > 1, called)
    rows = _rows(by_id, [link for link in inner if "hidden" not in link], column, last)
    heights = {number: tall(node) for number, node in by_id.items()}
    x = 0.0
    for level, row in enumerate(rows):
        width = max(by_id[number]["size"][0] for number in row)
        y = 0.0
        for number in row:
            by_id[number]["pos"] = [x, y]
            by_id[number]["size"][0] = width
            y += heights[number] + TITLE + ROW_GAP
        x += width + _gap(links, column, level, last)
    return (-_gap(links, column, -1, last), 0), (x, 0)


def fit(nodes: list[Node], links: list[Link], tall: Callable[[Node], float], called: Called) -> Edges:
    """The same for the deepest level, which has to be read at full size: a column too high stands in two, a row too wide in two bands."""
    by_id = {node["id"]: node for node in nodes}
    inner = [link for link in links if link["origin_id"] in by_id and link["target_id"] in by_id]
    column = _columns(by_id, inner)
    rows = _rows(by_id, [link for link in inner if column[link["target_id"]] - column[link["origin_id"]] == 1], column, max(column.values()))
    heights = {number: tall(node) for number, node in by_id.items()}
    busy = {number: len({link["target_id"] for link in inner if link["origin_id"] == number}) > 1 for number in by_id}
    stacks = [stack for row in rows for stack in _not_too_high(sorted(row, key=busy.get), heights)]
    natural = {number: node["size"][0] for number, node in by_id.items()}
    narrow = {number: max(NARROWEST, text_width(node.get("title", ""), 14) + 60) for number, node in by_id.items()}
    tries = [_Bands(bands, heights, widths, links, called) for widths in (natural, narrow) for bands in ([stacks], *([stacks[:at], stacks[at:]] for at in range(1, len(stacks))))]
    best = min(tries, key=lambda each: (max(1.0, each.wide / ROOM[0], each.high / ROOM[1]), each.widths is narrow, len(each.bands), each.wide))
    return best.settle(by_id, links, called)


class _Bands:
    """One way to stand: bands from top to bottom, in each the columns from left to right."""

    def __init__(self, bands: list[list[list[int]]], heights: dict[int, float], widths: dict[int, float], links: list[Link], called: Called) -> None:
        self.bands, self.heights, self.widths = bands, heights, widths
        self.at = {number: (band, column) for band, columns in enumerate(bands) for column, stack in enumerate(columns) for number in stack}
        hidden = [link for link in links if link.get("hidden") or self.far(link)]
        self.gaps = [[_gap_of(hidden, called, before, after) for before, after in zip([[IN], *columns], [*columns, [OUT]])] for columns in bands]
        self.wide = max(sum(gaps) + sum(max(widths[number] for number in stack) for stack in columns) for gaps, columns in zip(self.gaps, bands))
        self.high = sum(self._height(columns) for columns in bands) + ARROW * (len(bands) - 1)

    def _height(self, columns: list[list[int]]) -> float:
        return max(sum(self.heights[number] + HEAD for number in stack) + TOGETHER * (len(stack) - 1) for stack in columns)

    def far(self, link: Link) -> bool:
        """Only a wire to the next column of the same band is drawn, and one from the left edge or to the right edge."""
        one, other = self.at.get(link["origin_id"]), self.at.get(link["target_id"])
        if one and other:
            return one[0] != other[0] or other[1] - one[1] != 1
        return other[1] != 0 if other else one != (one[0], len(self.bands[one[0]]) - 1)

    def settle(self, nodes: dict[int, Node], links: list[Link], called: Called) -> Edges:
        edges = self._stand(nodes)
        _name(links, self.far, called)
        _name(links, _in_the_way(list(nodes.values()), links, *edges), called)
        return _Bands(self.bands, self.heights, self.widths, links, called)._stand(nodes)  # the names want room of their own

    def _stand(self, nodes: dict[int, Node]) -> Edges:
        start, end, top = -max(gaps[0] for gaps in self.gaps), 0.0, 0.0
        for columns, gaps in zip(self.bands, self.gaps):
            x = 0.0
            for stack, gap in zip(columns, gaps[1:]):
                y, width = top, max(self.widths[number] for number in stack)
                for number in stack:
                    nodes[number]["pos"], nodes[number]["size"][0] = [x, y], width
                    y += self.heights[number] + HEAD + TOGETHER
                x += width + gap
            end, last = max(end, x), top
            top += self._height(columns) + ARROW
        return (start, 0), (end, last)


def spread(nodes: list[Node], links: list[Link], places: list[tuple[Any, Any]], called: Called) -> Edges:
    """Cards inside a card: where the recipe says, else in columns. Only what one can look at is drawn between them."""
    for node, (_, size) in zip(nodes, places):
        if size:
            node["size"] = list(size)
    known = {node["id"] for node in nodes}
    in_columns(nodes, [at for at, _ in places], [(link["origin_id"], link["target_id"]) for link in links if link["origin_id"] in known and link["target_id"] in known])
    left, right = min(node["pos"][0] for node in nodes), max(node["pos"][0] + node["size"][0] for node in nodes)
    start, end = (left - COLUMN_GAP, 0), (right + ARROW, 0)
    _name(links, lambda link: link["type"] not in SEEN, called)
    _name(links, _in_the_way(nodes, links, start, end), called)
    return start, end


def arrows(nodes: list[Node], links: list[Link]) -> list[list[Any]]:
    """Which neighbours, side by side or one above the other, something goes between, and what: `picture`, `words` or `numbers`.
    ComfyUI's own lines cannot tell all of them without crossing sheets, so whoever draws arrows reads them here."""
    boxes, found = {node["id"]: _box(node) for node in nodes}, []
    kinds: dict[Source, set[str]] = {}
    for link in links:
        if link["origin_id"] in boxes and link["target_id"] in boxes:
            kinds.setdefault((link["origin_id"], link["target_id"]), set()).add("words" if link["type"] in WORDS else "picture" if link["type"] in SEEN else "numbers")
    for pair, carried in kinds.items():
        one, other = (boxes[number] for number in pair)
        between = [max(one[0], other[0]), max(one[1], other[1]), min(one[2], other[2]), min(one[3], other[3])]
        apart = [side for side in (0, 1) if between[side] >= between[side + 2]]
        if len(apart) != 1:
            continue
        between[apart[0]], between[apart[0] + 2] = between[apart[0] + 2], between[apart[0]]
        if not any(box[0] < between[2] and between[0] < box[2] and box[1] < between[3] and between[1] < box[3] for box in boxes.values()):
            found.append([*pair, next(kind for kind in ("picture", "words", "numbers") if kind in carried)])
    return found


def in_columns(items: list[Node], places: list[Any], edges: list[tuple[int, int]]) -> None:
    column = {item["id"]: 0 for item in items}
    for _ in column:
        for origin, target in edges:
            column[target] = max(column[target], column[origin] + 1)
    if any(column[target] <= column[origin] for origin, target in edges):
        raise RecipeError("the cards feed each other in a circle")
    x = 0.0
    for level in range(max(column.values()) + 1):
        y, wide = 0.0, 0.0
        for item, at in zip(items, places):
            if column[item["id"]] == level:
                item["pos"] = list(at) if at else [x, y]
                y += item["size"][1] + 90
                wide = max(wide, item["size"][0])
        x += wide + 110
    for order, item in enumerate(sorted(items, key=lambda item: (column[item["id"]], item["id"]))):
        item["order"] = order


def _in_the_way(nodes: list[Node], links: list[Link], start: tuple[float, float], end: tuple[float, float]) -> Callable[[Link], bool]:
    """Whether a wire runs back, over a sheet, or across one that is drawn already."""
    by_id, drawn = {node["id"]: node for node in nodes}, []

    def far(link: Link) -> bool:
        if link.get("hidden"):
            return False
        one, other = by_id.get(link["origin_id"]), by_id.get(link["target_id"])
        a = (one["pos"][0] + one["size"][0], one["pos"][1] + 12 + 20 * link["origin_slot"]) if one else (start[0], start[1] + 50 + 20 * link["origin_slot"])
        b = (other["pos"][0], _height_of(other, link["target_slot"])) if other else (end[0], end[1] + 50 + 20 * link["target_slot"])
        low, high = sorted((a[1], b[1]))
        over = any(box[0] < b[0] and a[0] < box[2] and box[1] < high and low < box[3] for box in map(_box, nodes))
        crosses = any(a[0] < d[0] and c[0] < b[0] and (a[1] - c[1]) * (b[1] - d[1]) < 0 for c, d in drawn)
        steep = high - low > STEEP * (b[0] - a[0])
        tangled = steep and any(a[0] < d[0] and c[0] < b[0] and abs(c[1] - d[1]) > STEEP * (d[0] - c[0]) for c, d in drawn)  # two that climb beside each other swing out differently
        if a[0] >= b[0] or over or crosses or tangled:
            return True
        drawn.append((a, b))
        return False

    return far


def _height_of(node: Node, slot: int) -> float:
    """About where a slot is: the wires first, then the fields."""
    plain = [index for index, each in enumerate(node["inputs"]) if "widget" not in each]
    fields = [index for index, each in enumerate(node["inputs"]) if "widget" in each]
    if slot in plain:
        return node["pos"][1] + 12 + 20 * plain.index(slot)
    return node["pos"][1] + 24 + 20 * max(len(plain), len(node["outputs"])) + 28 * fields.index(slot)


def _box(node: Node) -> Box:
    (x, y), (wide, high) = node["pos"], node["size"]
    return x, y - HEAD, x + wide, y + high


def _name(links: list[Link], far: Callable[[Link], bool], called: Called) -> None:
    names = {link["label"]: called(link)[1] for link in links if link.get("hidden")}
    for link in links:
        if link.get("hidden") or not far(link):
            continue
        (plain, source), count = called(link), 1
        name = plain
        while names.setdefault(name, source) != source:
            count += 1
            name = f"{plain} {count}"
        link.update(hidden=True, label=name)


def _gap(links: list[Link], column: dict[int, int], level: int, last: int) -> float:
    """Room between a column and the next for the names that stand there instead of wires."""
    leaving, arriving = (
        max((text_width(link["label"], NAME_LETTERS) + 30 for link in links if "hidden" in link and at == column.get(link[side], away)), default=0)
        for side, at, away in (("origin_id", level, -1), ("target_id", level + 1, last + 1))
    )
    return max(COLUMN_GAP, leaving + arriving + 20)


def _gap_of(hidden: list[Link], called: Called, before: list[int], after: list[int]) -> float:
    leaving, arriving = (
        max((text_width(called(link)[0], NAME_LETTERS) + 30 for link in hidden if link[side] in stack), default=0)
        for side, stack in (("origin_id", before), ("target_id", after))
    )
    return max(ARROW, leaving + arriving + 10)


def _not_too_high(row: list[int], heights: dict[int, float]) -> list[list[int]]:
    """A column that is too high in several, filled from left to right, so that what belongs to one part stays side by side."""
    for count in range(1, len(row) + 1):
        stacks = [row[index::count] for index in range(count)]
        if all(sum(heights[number] + HEAD + TOGETHER for number in stack) <= ROOM[1] + TOGETHER for stack in stacks):
            return stacks
    return [[number] for number in row]


def _columns(nodes: dict[int, Node], links: list[Link]) -> dict[int, int]:
    behind: dict[int, int] = {}

    def distance(number: int) -> int:
        if number not in behind:
            behind[number] = max((distance(link["target_id"]) + 1 for link in links if link["origin_id"] == number), default=0)
        return behind[number]

    most = max(distance(number) for number in nodes)
    return {number: most - behind[number] for number in nodes}


def _rows(nodes: dict[int, Node], links: list[Link], column: dict[int, int], last: int) -> list[list[int]]:
    """The order in each column that crosses the fewest wires, found by letting every part drift towards its neighbours."""
    rows = [[number for number in nodes if column[number] == level] for level in range(last + 1)]
    best, fewest = [list(row) for row in rows], _crossings(rows, links, column)
    for turn in range(8):
        there, here, theirs, mine = ("origin_id", "target_id", "origin_slot", "target_slot") if turn % 2 else ("target_id", "origin_id", "target_slot", "origin_slot")
        for level in range(1, last + 1) if turn % 2 else range(last - 1, -1, -1):
            place = {number: index for row in rows for index, number in enumerate(row)}

            def pull(number: int) -> float:
                ends = [place[link[there]] + link[theirs] / 100 - link[mine] / 1000 for link in links if link[here] == number]
                return sum(ends) / len(ends) if ends else place[number]

            rows[level].sort(key=pull)
        if (count := _crossings(rows, links, column)) < fewest:
            best, fewest = [list(row) for row in rows], count
    return best


def _crossings(rows: list[list[int]], links: list[Link], column: dict[int, int]) -> int:
    place = {number: index for row in rows for index, number in enumerate(row)}
    ends = [
        (column[link["origin_id"]], (place[link["origin_id"]], link["origin_slot"]), (place[link["target_id"]], link["target_slot"]))
        for link in links
    ]
    return sum(
        one[0] == other[0] and (one[1] < other[1]) != (one[2] < other[2]) and one[1] != other[1] and one[2] != other[2]
        for index, one in enumerate(ends) for other in ends[:index]
    )
