from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

from ..cards import Taken, kind, loadable, on_top, shelf, timing
from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, pictures, sheets
from . import film, measures

MOVE, BETWEEN, WORDS = "make_it_move", "between_two", "words_to_clip"
_SMALLER = {"size": "480p", "seconds": 2}


@kind("start")
def _start(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The picture that begins to move. Another try starts from the same picture, never from what the last clip made of it."""
    version = paper.version(str(given)) if given else on_top(paper)
    while version.card == MOVE and version.source:
        version = paper.version(version.source)
    return Taken({name: version.id}, {"picture": loadable(call, paper.id, version.id)}, version.id, (version.width, version.height))


def _from_the_graph(found: dict[str, Any]) -> list[dict[str, Any]] | None:
    try:
        return [{"file": pose.picture, "seconds": pose.seconds} for pose in measures.poses(found["row"])]
    except (KeyError, measures.NotPoses):
        return None


@kind("poses", back=_from_the_graph)
def _poses(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    if not given:
        raise Trouble("poses_missing", Repair("list_cards", {"card": BETWEEN}))
    asked = [{"version": one} if isinstance(one, str) else one if isinstance(one, dict) else {} for one in (given if isinstance(given, list) else [given])]
    found = [_picture(call, paper, one) for one in asked]
    try:
        row = measures.poses([{"picture": file, "seconds": one.get("seconds")} for one, (file, _, _) in zip(asked, found)])
    except measures.NotPoses:
        raise Trouble("wrong_poses", Repair("list_cards", {"card": BETWEEN}), given=len(asked), most=measures.MOST_POSES) from None
    kept = [{**known, "seconds": pose.seconds} for pose, (_, _, known) in zip(row, found)]
    return Taken({name: kept}, {"row": json.dumps([asdict(pose) for pose in row], ensure_ascii=False)}, paper.now, found[0][1])


def _picture(call: Call, paper: sheets.Sheet, given: dict[str, Any]) -> tuple[str, tuple[int, int], dict[str, Any]]:
    """The name ComfyUI loads it by, its size, and how the sheet remembers it: a version of this sheet or another, or a file."""
    if file := str(given.get("file") or ""):
        folder = call.places.output if file.endswith(" [output]") else call.places.input
        path = (folder / file.removesuffix(" [output]").removesuffix(" [input]")).resolve()
        if not path.is_relative_to(folder.resolve()) or not path.is_file():
            raise Trouble("no_such_picture", Repair("bring_picture"), given=file)
        return file, _size(path), {"file": file}
    its = sheets.read(call, str(given["sheet"])) if given.get("sheet") else paper
    version = its.version(str(given.get("version") or ""))
    return loadable(call, its.id, version.id), (version.width, version.height), {**({"sheet": its.id} if its.id != paper.id else {}), "version": version.id}


def _size(path: Path) -> tuple[int, int]:
    from PIL import Image

    with Image.open(path) as image:
        return image.size


@timing.weighs(MOVE, BETWEEN, WORDS)
def _weighs(settings: dict[str, Any]) -> float:
    """How much film there is: time grows a little faster than its pixels, and every part of a row is a clip of its own."""
    seconds = sum(float(pose.get("seconds") or 2) for pose in settings["poses"][:-1]) if settings.get("poses") else float(settings.get("seconds") or 3)
    return (measures.SIZES[settings.get("size") or "576p"] / measures.SIZES["576p"]) ** 1.2 * (seconds * 4 + 1) / 13


@operation(doors=("page",))
def time_to_move(call: Call, card: Annotated[str, "Which card."], model: Annotated[str, "Which of its models."], settings: Annotated[dict[str, Any], "What it would be made with."] = {}) -> Answer:
    """The seconds a clip takes on this computer, 0 while nobody knows."""
    its = shelf.card(card)
    choice = its.choice(model)
    return Answer({"seconds": timing.expected(call, its, choice, settings) or _by_the_draft(call, its, choice, settings)})


_LOADING = 0.75
"""The share of a draft that is not its steps: both models come from the disk, words are read, pictures are developed."""


def _by_the_draft(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any]) -> float:
    """A way that was never taken here, by how often its models look at the film beside a draft that was. The small model is another one."""
    move = shelf.card(MOVE)
    draft = move.choice("draft")
    if choice.model != draft.model or not (known := timing.expected(call, move, draft, {})):
        return 0
    steps, longer = float({**card.tested(choice), **settings}.get("steps") or 4), _weighs({**card.tested(choice), **settings})
    looks = {"draft": steps, "lively": 0.4 * steps * 2 + 3, "careful": steps * 2}[choice.id]  # with a CFG above 1 a model looks twice
    return round(known * (_LOADING + (1 - _LOADING) * looks / 4 * longer), 1)


@operation(writes=True, offline=True, draws=True)
def keep_frame(
    call: Call,
    at: Annotated[str, 'The second, for example 1.5, or "last", to let the story go on from there.'] = "last",
    sheet: Annotated[str, "Empty: the last one."] = "",
    version: Annotated[str, "Empty: the one on top."] = "",
    frame: Annotated[int, "Counted from 0, instead of a second."] = -1,
) -> Answer:
    """Take one picture out of a clip and lay it on top of its sheet, to change it, draw on it, or let it move on."""
    paper = sheets.read(call, sheet)
    wanted = paper.version(version)
    clip = pictures.clip_of(call, wanted)
    if clip is None:
        raise Trouble("no_clip_here", Repair("make", {"card": MOVE, "sheet": paper.id}), sheet=paper.title)
    its = film.facts(clip)
    number = frame if frame >= 0 else its.frames - 1 if at.strip().lower() == "last" else _frame(at, its)
    name = f"underlight/kept-{paper.id}-{wanted.id}-{min(number, its.frames - 1)}-{time.time_ns() // 1_000_000}.png"
    image = film.picture(clip, number)
    (call.places.output / name).parent.mkdir(parents=True, exist_ok=True)
    image.save(call.places.output / name)
    kept = sheets.add(call, paper.id, card="", choice="", state="done", picture=name, pieces=(sheets.Piece(name),), width=image.width, height=image.height, source=wanted.id)
    return Answer({"sheet": paper.id, "version": kept.id, "second": round(min(number, its.frames - 1) / its.rate, 2)}, Next("make", {"card": MOVE, "sheet": paper.id}, call.say("moving.next.go_on")))


def _frame(at: str, its: film.Facts) -> int:
    try:
        return max(0, round(float(at.replace(",", ".")) * its.rate))
    except ValueError:
        raise Trouble("wrong_argument", argument="at", wanted="number", given=at[:80]) from None


@jobs.explains
def _explain(call: Call, failure: jobs.Failure) -> Trouble | None:
    ours = {node.get("class_type") for node in failure.graph.values()} & {"UnderlightMovingStart", "UnderlightKeyPoses"}
    if not ours:
        return None
    if "only knows where a clip begins" in failure.message:
        return Trouble("clip_only_begins", Repair("make", {**_again(failure), "model": "draft"}))
    if "MemoryRanOut" in failure.kind or "not enough memory" in failure.message:
        return Trouble("clip_memory_full", *_smaller(failure))
    if "OutOfMemory" in failure.kind or "out of memory" in failure.message.lower() or "Allocation on device" in failure.message:
        return Trouble("clip_card_full", *_smaller(failure))
    return None


def _again(failure: jobs.Failure) -> dict[str, Any]:
    sheet = jobs.sheet_of(failure)
    return {"sheet": sheet} if sheet else {"card": MOVE}


def _smaller(failure: jobs.Failure) -> list[Repair]:
    """Two seconds at 480p, if it was not that already."""
    begin = next((node["inputs"] for node in failure.graph.values() if node.get("class_type") == "UnderlightMovingStart"), {})
    if not begin or begin.get("size") == _SMALLER["size"] and begin.get("seconds", 9) <= _SMALLER["seconds"]:
        return []
    return [Repair("make", {**_again(failure), "settings": _SMALLER})]


pictures.films(film.strip)
