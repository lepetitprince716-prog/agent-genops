"""What one sees on a stage, in words: for an AI that cannot be sure of its eyes, and for the prompt, which has to agree with the picture."""
from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from .aiming import around_camera, looks_from, view, zoom
from .pictures import drawn, keypoints, lamp_way
from .scene import Stage
from .setting import Placed, placed
from .wording import things_in_words

_NOSE, _HANDS, _FEET = 0, (4, 7), (10, 13)


def told(stage: Stage) -> dict[str, list[str] | str]:
    """`you_see` one line for everything in the picture, `look_out` what is probably not meant, `say_in_prompt` what the words should agree with."""
    standing = placed(stage)
    found = drawn(stage)
    whose, near = found.seen.whose, found.seen.near
    points = iter(keypoints(stage, found))
    unseen = around_camera(stage)
    lines, wrong = [], [f"the camera stands inside {name}, which is left out of the picture" for name in unseen]
    for number, (name, one) in enumerate(standing.items()):
        mine = whose == number
        share = mine.mean()
        known = next(points) if one.figure else None
        if name in unseen:
            continue
        if share < 0.0004:
            wrong.append(f"{name} is not in the picture: it stands outside or something is in front of it")
            continue
        rows, columns = np.flatnonzero(mine.any(1)), np.flatnonzero(mine.any(0))
        height, width = mine.shape
        side = _third((columns[0] + columns[-1]) / 2 / width, ("on the left", "in the middle", "on the right"))
        away = 1 / float(np.quantile(near[mine], 0.8))
        lines.append(f"{name}: {side}, {round((rows[-1] - rows[0]) / height * 100)}% of the picture's height, {away:.1f} m away" + (_person(stage, one, known, rows, height, wrong) if one.figure else ""))
        wrong += _inside(one, standing)
    wrong += _camera(stage, standing)
    return {"you_see": lines, "look_out": wrong, "say_in_prompt": in_prompt(stage)}


def in_prompt(stage: Stage) -> str:
    """Plain words every model knows, taken from the stage itself."""
    said = []
    people = [thing for thing in stage.things if thing.person]
    if people:
        women, men = sum(one.build == "woman" for one in people), sum(one.build == "man" for one in people)
        said.append(" and ".join(part for part in (_count(women, "girl"), _count(men, "boy")) if part))
    standing = placed(stage)
    if people:
        main = standing[max(people, key=lambda one: _size(stage, standing[one.name]) * (0.05 + _in_frame(stage, standing[one.name]))).name]
        turn = abs((looks_from(stage.camera) - main.thing.turn + 180) % 360 - 180)
        said.append("from behind" if turn > 125 else "from side" if turn > 55 else "from the front")
        said.append(_frame(stage, main))
    eye, frame = view(stage.camera)
    pitch = float(np.degrees(np.arcsin(-frame[2][1])))
    low = pitch < -6 or stage.camera.height < 0.7
    said.append("from above" if pitch > 11 else "from below" if low else "eye level")
    said.append(lamp_in_words(stage))
    said.append("wide angle" if stage.camera.lens < 26 else "telephoto" if stage.camera.lens > 80 else "")
    whose = drawn(stage).seen.whose
    things = things_in_words(stage, {name: float((whose == number).mean()) for number, name in enumerate(standing)})
    return ". ".join(part for part in (", ".join(word for word in said if word), things) if part)


def lamp_in_words(stage: Stage) -> str:
    turn = (stage.lamp.comes_from - looks_from(stage.camera) + 180) % 360 - 180
    where = "from the front" if abs(turn) < 30 else "from behind, backlighting" if abs(turn) > 140 else f"from the {'right' if turn > 0 else 'left'}"
    return f"{'low ' if stage.lamp.height < 28 else 'overhead ' if stage.lamp.height > 65 else ''}light {'through a window ' if _through_a_window(stage) else ''}{where}"


def _through_a_window(stage: Stage) -> bool:
    """Whether the lamp reaches somebody through an opening above the floor."""
    standing = placed(stage).values()
    way = lamp_way(stage)
    for wall in standing:
        if not wall.thing.window or wall.thing.window[2] < 0.1:
            continue
        wide, high, sill = wall.thing.window
        for one in standing:
            for joint in ("chest", "hips", "left_knee", "right_knee") if one.figure else ():
                from_, along = wall.back(one.joint(joint)), way @ wall.frame
                far = -from_[2] / along[2] if abs(along[2]) > 1e-3 else 0
                x, y, _ = from_ + along * far
                if far > 0 and abs(x) < wide / 2 and sill < y < sill + high:
                    return True
    return False


def _person(stage: Stage, one: Placed, known: tuple[np.ndarray, np.ndarray], rows: np.ndarray, height: int, wrong: list[str]) -> str:
    points, there = known
    name = one.thing.name
    said = [", its face to us" if there[_NOSE] else ", its face turned away"]
    parts = {"head": there[[0, 14, 15, 16, 17]].any(), "both hands": there[list(_HANDS)].all(), "feet": there[list(_FEET)].any()}
    said.append("; one sees " + (", ".join(part for part, seen in parts.items() if seen) or "neither head, hands nor feet"))
    head = points[[0, 14, 15, 16, 17]].mean(0)
    if _in_frame(stage, one) < 0.35:
        wrong.append(f"only a small part of {name} is in the picture: place the camera with shows everything, or move {name}")
    elif not 0 <= head[1] < height or rows[0] == 0 and head[1] < height * 0.12:
        wrong.append(f"the head of {name} is cut off by the edge of the picture")
    return "".join(said)


def _inside(one: Placed, standing: dict[str, Placed]) -> Iterator[str]:
    """Somebody or something that stands in another thing."""
    points = one.out(one.figure.points) if one.figure else None
    for other in standing.values():
        if other is one or other.figure or one.figure is None or other.thing.shape in ("stairs", "table") or other.thing.window:
            continue
        inside = other.back(points)
        half = np.array(other.thing.size) / 2 - 0.02
        deep = (np.abs(inside[:, 0]) < half[0]) & (np.abs(inside[:, 2]) < half[2]) & (inside[:, 1] > 0.02) & (inside[:, 1] < other.thing.size[1] - 0.03)
        if deep.mean() > 0.06:
            yield f"{one.thing.name} stands inside {other.thing.name}"


def _camera(stage: Stage, standing: dict[str, Placed]) -> Iterator[str]:
    eye, _ = view(stage.camera)
    for name, one in standing.items():
        if one.figure and np.linalg.norm(one.out(one.figure.points) - eye, axis=1).min() < 0.12:
            yield f"the camera touches {name}"


def _frame(stage: Stage, one: Placed) -> str:
    """How much of somebody the picture takes in, from the head down."""
    eye, frame = view(stage.camera)
    order = [one.joint("head"), one.joint("chest"), one.joint("hips"), (one.joint("left_knee") + one.joint("right_knee")) / 2, (one.joint("left_foot") + one.joint("right_foot")) / 2]
    ahead = (np.array(order) - eye) @ frame.T
    down = np.where(ahead[:, 2] > 0.05, -ahead[:, 1] / np.maximum(ahead[:, 2], 0.05) * zoom(stage) + stage.size[1] / 2, np.inf)
    seen = int((down < stage.size[1]).sum())
    return ("", "close-up", "upper body", "cowboy shot", "cowboy shot", "full body")[seen]


def _in_frame(stage: Stage, one: Placed) -> float:
    """The share of somebody's joints inside the edges of the picture."""
    eye, frame = view(stage.camera)
    ahead = (one.out(np.array(list(one.figure.places.values()))) - eye) @ frame.T
    half = np.array(stage.size) / 2 / zoom(stage)
    return float(((ahead[:, 2] > 0.05) & (np.abs(ahead[:, :2]) < half * np.maximum(ahead[:, 2:], 0.05)).all(1)).mean())


def _size(stage: Stage, one: Placed) -> float:
    eye, frame = view(stage.camera)
    ahead = float((one.middle - eye) @ frame[2])
    return one.thing.height / ahead if ahead > 0.1 else 0


def _count(number: int, word: str) -> str:
    return f"{number} {word}{'s' if number > 1 else ''}" if number else ""


def _third(share: float, words: tuple[str, str, str]) -> str:
    return words[0] if share < 0.38 else words[1] if share < 0.62 else words[2]
