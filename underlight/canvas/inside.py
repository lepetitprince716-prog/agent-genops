from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .cwc.canvas.textwidth import text_width

COLUMN_GAP = 110
ROW_GAP = 60
NAME_LETTERS = 12
TITLE = 30
Node = dict[str, Any]
Link = dict[str, Any]


def arrange(nodes: list[Node], links: list[Link], tall: Callable[[Node], float], called: Callable[[Link], str]) -> tuple[float, float]:
    """Place the inside of a card in columns, left to right. Returns where the wires come in and where they go out.

    A part stands as close as it can to the one that needs it. A wire that would have to pass a column is drawn as a name
    at both of its ends, because it would run across the parts in between.
    """
    by_id = {node["id"]: node for node in nodes}
    inner = [link for link in links if link["origin_id"] in by_id and link["target_id"] in by_id]
    column = _columns(by_id, inner)
    last = max(column.values())
    _name_the_long_ones(links, column, last, called)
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
    return -_gap(links, column, -1, last), x


def _gap(links: list[Link], column: dict[int, int], level: int, last: int) -> float:
    """Room between a column and the next for the names that stand there instead of wires."""
    leaving, arriving = (
        max((text_width(link["label"], NAME_LETTERS) + 30 for link in links if "hidden" in link and at == column.get(link[side], away)), default=0)
        for side, at, away in (("origin_id", level, -1), ("target_id", level + 1, last + 1))
    )
    return max(COLUMN_GAP, leaving + arriving + 20)


def _columns(nodes: dict[int, Node], links: list[Link]) -> dict[int, int]:
    behind: dict[int, int] = {}

    def distance(number: int) -> int:
        if number not in behind:
            behind[number] = max((distance(link["target_id"]) + 1 for link in links if link["origin_id"] == number), default=0)
        return behind[number]

    most = max(distance(number) for number in nodes)
    return {number: most - behind[number] for number in nodes}


def _name_the_long_ones(links: list[Link], column: dict[int, int], last: int, called: Callable[[Link], str]) -> None:
    names: dict[str, tuple[int, int]] = {}
    for link in links:
        if column.get(link["target_id"], last + 1) - column.get(link["origin_id"], -1) < 2:
            continue
        source, plain, count = (link["origin_id"], link["origin_slot"]), called(link), 1
        name = plain
        while names.setdefault(name, source) != source:
            count += 1
            name = f"{plain} {count}"
        link.update(hidden=True, label=name)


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
