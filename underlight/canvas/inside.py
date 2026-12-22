from __future__ import annotations

from typing import Any

COLUMN_GAP = 90
ROW_GAP = 70
TITLE = 30


def arrange(nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> tuple[float, float]:
    """Place the inside of a card in columns, left to right. A part stands as close as it can to the one that needs it."""
    by_id = {node["id"]: node for node in nodes}
    wires = [(link["origin_id"], link["target_id"]) for link in links if link["origin_id"] in by_id and link["target_id"] in by_id]
    column = _columns(by_id, wires)
    last = max(column.values())
    rows: list[list[int]] = [[] for _ in range(last + 1)]
    for number in by_id:
        rows[column[number]].append(number)
    x = bottom = 0.0
    for row in rows:
        y = 0.0
        for number in row:
            node = by_id[number]
            node["pos"] = [x, y]
            y += node["size"][1] + ROW_GAP
        bottom = max(bottom, y - ROW_GAP)
        x += max(by_id[number]["size"][0] for number in row) + COLUMN_GAP
    return x - COLUMN_GAP, bottom


def _columns(nodes: dict[int, Any], wires: list[tuple[int, int]]) -> dict[int, int]:
    behind: dict[int, int] = {}

    def distance(number: int) -> int:
        if number not in behind:
            behind[number] = max((distance(target) + 1 for origin, target in wires if origin == number), default=0)
        return behind[number]

    most = max(distance(number) for number in nodes)
    return {number: most - behind[number] for number in nodes}
