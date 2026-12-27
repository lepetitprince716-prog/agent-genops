"""What was read from the page, turned into values with a goal. Lengths are in the sheet's own units, text in pixels on the screen."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Any

from PIL import Image, ImageStat

Range = tuple[float, float]
Box = tuple[float, float, float, float]
FREE: Range = (float("-inf"), float("inf"))
NONE: Range = (0, 0)

# name: (what it says in the table, goal outside, goal inside). FREE is only told.
GOALS: dict[str, tuple[str, Range, Range]] = {
    "zoom": ("opened at, %", (90, 110), (90, 110)),
    "sheets": ("sheets on this level", (0, 7), (0, 7)),
    "hidden": ("sheets cut off or under a bar", NONE, NONE),
    "overlaps": ("sheets that overlap", NONE, NONE),
    "gap_smallest": ("smallest distance", FREE, FREE),
    "gap_largest": ("largest distance", FREE, FREE),
    "left_edges": ("different left edges", (0, 4), (0, 4)),
    "top_edges": ("different top edges", FREE, FREE),
    "widths": ("different widths", FREE, FREE),
    "ragged": ("stacks whose edges do not meet", FREE, FREE),
    "lines": ("lines", FREE, FREE),
    "lines_length": ("length of all lines", FREE, FREE),
    "lines_bent": ("lines that bend", FREE, FREE),
    "crossings": ("lines that cross", NONE, FREE),
    "lines_over": ("lines over a sheet", NONE, NONE),
    "text_smallest": ("smallest text, px", (14, float("inf")), (13, float("inf"))),
    "text_small": ("texts below that", FREE, FREE),
    "contrast": ("lowest contrast", (5.5, float("inf")), (5.5, float("inf"))),
    "pictures": ("pictures, % of all sheets", (50, 100), FREE),
    "picture_part": ("picture, % of its own sheet", FREE, FREE),
    "picture_true": ("picture, largest difference from its file", (0, 8), (0, 8)),
    "red": ("red frames", NONE, NONE),
    "notices": ("notices", NONE, NONE),
    "stock": ("ComfyUI's path, panels, enter buttons", NONE, NONE),
}
WHOLE: dict[str, tuple[str, Range]] = {
    "changed": ("marked as changed after opening", NONE),
    "undo": ("undo steps after opening", NONE),
    "changed_inside": ("marked as changed after a look inside", NONE),
    "job": ("differences in the job", NONE),
    "seconds": ("seconds until nothing moved", FREE),
}
SAME = 3
PEGS = 24
BEND = 4
PICTURE_NODES = ("LoadImage", "LoadVideo", "SaveImage", "SaveVideo", "PreviewImage", "SaveAnimatedWEBP", "SaveWEBM")


@dataclass(frozen=True)
class Value:
    name: str
    says: str
    value: float | None
    goal: Range

    @property
    def reached(self) -> bool | None:
        """None when there is no goal, or nothing on this level to hold against it."""
        return None if self.goal == FREE or self.value is None else self.goal[0] <= self.value <= self.goal[1]

    def told(self) -> dict[str, Any]:
        ends = [None if abs(end) == float("inf") else end for end in self.goal]
        return {"value": self.value, "goal": None if self.goal == FREE else ends, "reached": self.reached}


def level(read: dict[str, Any], shots: list[Image.Image], outside: bool) -> tuple[list[Value], dict[str, Any]]:
    """The values of one level, and the places behind them."""
    sheets, lines = read["sheets"], [line["points"] for line in read["lines"]]
    boxes = {f"{sheet['title']} ({sheet['id']})": tuple(sheet["box"]) for sheet in sheets}
    covers = [f"{one} and {other}" for one, other in combinations(boxes, 2) if _shared(boxes[one], boxes[other])]
    gaps = _gaps(list(boxes.values()))
    pictures = {name: _union([_within(tuple(box), boxes[name]) for box in sheet["pictures"]]) for name, sheet in zip(boxes, sheets)}
    owners = [name for name, sheet in zip(boxes, sheets) if pictures[name] or sheet["type"] in PICTURE_NODES]
    texts = [{"text": text["text"], "px": round(text["px"], 1), "contrast": _text_contrast(text, shots)} for text in read["texts"]]
    readable = [text for text in texts if text["contrast"] is not None]
    crossings = [[read["lines"][one]["id"], read["lines"][other]["id"]] for one, other in combinations(range(len(lines)), 2) if cross(lines[one], lines[other])]
    over = [f"{line['id']} over {name}" for line in read["lines"] for name in _under(line["points"], boxes)]
    untrue = {name: far for name, sheet in zip(boxes, sheets) if (far := _untrue(sheet.get("colours", []), shots)) is not None}
    hidden = [f"{name}: {sheet['hidden']}" for name, sheet in zip(boxes, sheets) if sheet["hidden"]]
    smallest_goal = GOALS["text_smallest"][1 if outside else 2][0]
    whole = sum(_area(box) for box in boxes.values())
    found = {
        "zoom": round(read["zoom"] * 100),
        "sheets": len(sheets), "hidden": len(hidden), "overlaps": len(covers),
        "gap_smallest": min(gaps, default=None), "gap_largest": max(gaps, default=None),
        "left_edges": _different(box[0] for box in boxes.values()), "top_edges": _different(box[1] for box in boxes.values()), "widths": _different(box[2] - box[0] for box in boxes.values()),
        "ragged": len(ragged := _ragged(boxes)),
        "lines": len(lines), "lines_length": round(sum(_length(line) for line in lines)), "lines_bent": sum(_bend(line) > BEND for line in lines),
        "crossings": len(crossings), "lines_over": len(over),
        "text_smallest": min((text["px"] for text in texts), default=None), "text_small": sum(text["px"] < smallest_goal for text in texts),
        "contrast": min((text["contrast"] for text in readable), default=None),
        "pictures": round(100 * sum(pictures.values()) / whole) if whole else None,
        "picture_part": round(100 * sum(pictures[name] for name in owners) / sum(_area(boxes[name]) for name in owners)) if owners else None,
        "picture_true": max(untrue.values(), default=None),
        "red": len(read["red"]), "notices": len(read["notices"]), "stock": len(read["stock"]),
    }
    places = {
        "hidden": hidden, "overlaps": covers, "gaps": gaps, "ragged": ragged, "crossings": crossings, "lines_over": over, "red": read["red"], "notices": read["notices"], "stock": read["stock"],
        "picture_true": untrue,
        "picture_part": {name: round(100 * pictures[name] / _area(boxes[name])) for name in owners},
        "text_smallest": sorted(_once(texts), key=lambda text: text["px"])[:5], "contrast": sorted(_once(readable), key=lambda text: text["contrast"])[:5],
        "contrast_not_seen": len(texts) - len(readable),
    }
    return [Value(name, says, found[name], out if outside else inside) for name, (says, out, inside) in GOALS.items()], places


def whole(found: dict[str, float]) -> list[Value]:
    return [Value(name, says, found[name], goal) for name, (says, goal) in WHOLE.items()]


def cross(one: list[Range], other: list[Range]) -> bool:
    """Two lines from the same slot, or into the same one, touch there and do not cross."""
    if any(_near(a, b) for a in (one[0], one[-1]) for b in (other[0], other[-1])):
        return False
    return any(_meet(a, b, c, d) for a, b in zip(one, one[1:]) for c, d in zip(other, other[1:]))


def contrast(one: tuple[float, ...], other: tuple[float, ...]) -> float:
    dark, bright = sorted((_light(one), _light(other)))
    return round((bright + 0.05) / (dark + 0.05), 2)


def _light(colour: tuple[float, ...]) -> float:
    red, green, blue = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in (value / 255 for value in colour[:3])]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _untrue(places: list[dict[str, Any]], shots: list[Image.Image]) -> int | None:
    """How far the screen is from the file where they differ most, 0 to 255. A few places may lie under a dot or a line, so the worst twentieth is left out."""
    if not places:
        return None
    far = sorted(max(abs(seen - wanted) for seen, wanted in zip(ImageStat.Stat(shots[0].crop(tuple(round(side) for side in place["screen"]))).mean, place["colour"])) for place in places)
    return round(far[int((len(far) - 1) * 0.95)])


def _text_contrast(text: dict[str, Any], shots: list[Image.Image]) -> float | None:
    """The ground is what the screen shows most of behind the word, so that light and pictures under it count."""
    if text["shot"] is None:
        return None
    left, top, right, bottom = text["screen"]
    shot = shots[text["shot"]]
    area = (max(0, int(left) - 2), max(0, int(top)), min(shot.width, int(right) + 3), min(shot.height, int(bottom) + 1))
    if area[0] >= area[2] or area[1] >= area[3]:
        return None
    ground = ground_of(shot.crop(area))
    *ink, solid = text["ink"]
    return contrast(tuple(solid * a + (1 - solid) * b for a, b in zip(ink, ground)), ground)


def ground_of(picture: Image.Image) -> tuple[float, ...]:
    seen: dict[tuple[int, ...], list[tuple[int, ...]]] = {}
    for count, colour in picture.convert("RGB").getcolors(picture.width * picture.height):
        seen.setdefault(tuple(part // 12 for part in colour), []).append((count, *colour))
    most = max(seen.values(), key=lambda group: sum(each[0] for each in group))
    return tuple(sum(each[0] * each[part] for each in most) / sum(each[0] for each in most) for part in (1, 2, 3))


def _once(texts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return list({(text["text"], text["px"], text["contrast"]): text for text in texts}.values())


def _different(edges: Any) -> int:
    """Edges closer than SAME look like one."""
    found: list[float] = []
    for edge in sorted(edges):
        if not found or edge - found[-1] > SAME:
            found.append(edge)
    return len(found)


def _gaps(boxes: list[Box]) -> list[int]:
    """From every sheet to the next one on its right and the next one below."""
    found = []
    for box in boxes:
        for near, far, low, high in ((0, 2, 1, 3), (1, 3, 0, 2)):
            beside = [other[near] - box[far] - (PEGS if near else 0) for other in boxes if other is not box and other[near] >= box[far] and other[low] < box[high] and box[low] < other[high]]
            found += [round(min(beside))] if beside else []
    return sorted(found)


def _ragged(boxes: dict[str, Box]) -> list[str]:
    """A sheet and the next one below it that share most of their width and still start or end at another place."""
    found = []
    for name, box in boxes.items():
        below = [(other[1], each) for each, other in boxes.items() if other[1] >= box[3] and min(box[2], other[2]) - max(box[0], other[0]) > min(box[2] - box[0], other[2] - other[0]) / 2]
        if below and any(abs(box[side] - boxes[min(below)[1]][side]) > SAME for side in (0, 2)):
            found.append(f"{name} and {min(below)[1]}")
    return found


def _under(line: list[Range], boxes: dict[str, Box]) -> list[str]:
    """The sheets a line runs over. The first and last bit lies on its own sheets, where the slots are."""
    def on(point: Range, box: Box, inset: float) -> bool:
        return box[0] + inset < point[0] < box[2] - inset and box[1] + inset < point[1] < box[3] - inset

    start, end = 0, len(line)
    for box in boxes.values():
        while start < end and on(line[0], box, -12) and on(line[start], box, -12):
            start += 1
        while end > start and on(line[-1], box, -12) and on(line[end - 1], box, -12):
            end -= 1
    return [name for name, box in boxes.items() if any(on(point, box, 2) for point in line[start:end])]


def _bend(line: list[Range]) -> float:
    (x, y), (right, bottom) = line[0], line[-1]
    long = max(((right - x) ** 2 + (bottom - y) ** 2) ** 0.5, 1e-6)
    return max(abs((right - x) * (y - b) - (x - a) * (bottom - y)) / long for a, b in line)


def _length(line: list[Range]) -> float:
    return sum(((c - a) ** 2 + (d - b) ** 2) ** 0.5 for (a, b), (c, d) in zip(line, line[1:]))


def _near(one: Range, other: Range) -> bool:
    return abs(one[0] - other[0]) < 4 and abs(one[1] - other[1]) < 4


def _meet(a: Range, b: Range, c: Range, d: Range) -> bool:
    def side(p: Range, q: Range, r: Range) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _shared(one: Box, other: Box) -> bool:
    return min(one[2], other[2]) - max(one[0], other[0]) > 1 and min(one[3], other[3]) - max(one[1], other[1]) > 1


def _within(one: Box, other: Box) -> Box:
    return max(one[0], other[0]), max(one[1], other[1]), min(one[2], other[2]), min(one[3], other[3])


def _area(box: Box) -> float:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def _union(boxes: list[Box]) -> float:
    """A picture and the preview under it cover their place once."""
    boxes = [box for box in boxes if _area(box)]
    across = sorted({side for box in boxes for side in (box[0], box[2])})
    down = sorted({side for box in boxes for side in (box[1], box[3])})
    return sum((right - left) * (bottom - top) for left, right in zip(across, across[1:]) for top, bottom in zip(down, down[1:])
               if any(box[0] <= left and right <= box[2] and box[1] <= top and bottom <= box[3] for box in boxes))
