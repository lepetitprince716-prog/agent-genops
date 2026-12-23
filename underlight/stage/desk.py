from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Annotated, Any

from ..cards import Taken, holding, kind, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, operation, sheets
from ..models import suits
from . import scene
from .scene import Stage

CARD = "set_the_stage"
STARTS = {"things": [{"name": "figure 1", "shape": "figure", "pose": "at_ease", "turn": 15}], "camera": {"looks_at": "figure 1", "shows": "whole", "from": 0, "height": 1.2}}


def _from_the_graph(found: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return scene.read(found["stage"]).told()
    except (KeyError, Trouble):
        return None


@kind("stage", back=_from_the_graph)
def _stage(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The stage of the sheet, with what was given laid over it."""
    from .telling import in_prompt

    before = stage_of(paper)
    if before is None and not given:
        raise Trouble("stage_missing", Repair("set_stage", {"sheet": paper.id, "stage": STARTS}))
    stage = scene.read(given or {}, before)
    if before and call.door == "chat":
        _ask_first(before, stage, given, [], paper.id)
    under = _under(paper)
    return Taken({name: stage.told()}, {name: json.dumps(stage.told(), ensure_ascii=False)}, under.id if under else "", stage.size, in_prompt(stage))


def stage_of(paper: sheets.Sheet, version: str = "") -> Stage | None:
    under = paper.version(version) if version else _under(paper)
    return scene.read(under.settings["stage"]) if under and under.settings.get("stage") else None


@operation(writes=True, offline=True)
def set_stage(
    call: Call,
    stage: Annotated[dict[str, Any], "The stage, or only what should change; things are known by their names. The words are in list_cards(card=set_the_stage)."],
    sheet: Annotated[str, "Whose stage. Empty puts up a new one on a sheet of its own."] = "",
    asked_for: Annotated[list[str], "Names of what the person moved by hand and now asks you to change."] = [],
    idea: Annotated[str, "What the person said, for a new sheet."] = "",
) -> Answer:
    """Set up a scene in space before it is drawn: grey shapes, people in poses, a camera with a real lens, one lamp. Use it when it matters who stands where, from where one looks or where the light comes from. You see the grey picture at once; correct it until it is what they meant, then draw it with make(card=set_the_stage)."""
    paper = sheets.read(call, sheet) if sheet else None
    before = stage_of(paper) if paper else None
    made = scene.read(stage, before)
    if before and call.door == "chat":
        _ask_first(before, made, stage, asked_for, paper.id)
    paper = paper or sheets.new(call, idea or "Stage")
    version = put_down(call, paper, made, idea)
    return _shown(call, paper.id, version.id, made)


@operation(offline=True)
def see_stage(call: Call, sheet: Annotated[str, "Which sheet. Empty: the last one."] = "") -> Answer:
    """See the stage of a sheet as it stands now, also after the person moved something: the grey picture, everything on it with its numbers, and what they hold."""
    paper = sheets.read(call, sheet)
    under = _under(paper)
    if under is None:
        raise Trouble("stage_missing", Repair("set_stage", {"sheet": paper.id, "stage": STARTS}))
    grey = next((one for one in reversed(paper.versions) if _bare(one) and one.settings["stage"] == under.settings["stage"]), under)
    return _shown(call, paper.id, grey.id, stage_of(paper, under.id))


@operation(doors=("page",))
def open_stage(call: Call, sheet: Annotated[str, "Which sheet. Empty: a new stage."] = "", version: Annotated[str, "Which version. Empty: the newest stage."] = "") -> Answer:
    """What the page needs to show a stage and let it be moved."""
    from .figure import body

    paper = sheets.read(call, sheet) if sheet else None
    stage = stage_of(paper, version) if paper else None
    card = shelf.card(CARD)
    drew = holding.before(paper, card) if paper else None
    choice = drew.choice if drew else suits(call, card.choices)
    tested = card.settings({}, choice)["strength"]
    return Answer({
        "stage": (stage or _new(call)).told(), "starts": _starts(paper, stage) if stage else {}, "body": body(), "poses": scene.poses(), "pairs": scene.pairs(),
        "shapes": {name: list(size) for name, size in scene.SHAPES.items()}, "card": CARD,
        "strength": {"value": drew.settings.get("strength", tested) if drew else tested, "given": tested, "held": bool(drew and "strength" in drew.held)},
        "models": [{"id": one.id, "name": call.say(f"card.{CARD}.model.{one.id}")} for one in card.choices], "model": choice.id, "model_held": bool(drew and "model" in drew.held),
        "idea": drew.version.idea if drew else "",
    })


@operation(doors=("page",), writes=True)
def keep_stage(call: Call, stage: Annotated[dict[str, Any], "The whole stage."], sheet: Annotated[str, "Which sheet. Empty starts one."] = "", title: Annotated[str, "What a new sheet is called."] = "") -> Answer:
    """Write down what the person moved. What an AI set stays a version of its own; the person's own is changed where it lies until something is drawn from it."""
    made = scene.read(stage, Stage())
    paper = sheets.read(call, sheet) if sheet else sheets.new(call, title or call.say(f"card.{CARD}.card.stage"))
    top = paper.version() if paper.now else None
    if top and top.settings.get("stage") == made.told():
        return Answer({"sheet": paper.id, "version": top.id})
    if top and _bare(top) and "stage" in top.touched and top.id not in {version.source for version in paper.versions}:
        old = call.places.output / top.picture
        sheets.change(call, paper.id, top.id, settings={"stage": made.told()}, **_picture(call, paper.id, made))
        old.unlink(missing_ok=True)
        return Answer({"sheet": paper.id, "version": top.id})
    return Answer({"sheet": paper.id, "version": put_down(call, paper, made, "", ("stage",)).id})


def _new(call: Call) -> Stage:
    """One person at ease, called what the page calls them."""
    name = f"{call.say('stage.shape.figure')} 1"
    return scene.read({"things": [{**STARTS["things"][0], "name": name}], "camera": {**STARTS["camera"], "looks_at": name}})


def _starts(paper: sheets.Sheet, stage: Stage) -> dict[str, Any]:
    """For everything the person holds, what it was before they took it."""
    stages = [scene.read(one.settings["stage"]) for one in paper.versions if one.settings.get("stage")]
    found = {}
    for name in stage.held:
        free = next((one for one in reversed(stages) if name not in one.held), None)
        if free is not None and scene.of(free, name) is not None:
            found[name] = scene.of(free, name)
    return found


@operation(doors=("page",))
def stage_words(call: Call, stage: Annotated[dict[str, Any], "The whole stage."]) -> Answer:
    """What the prompt has to say so that it agrees with the stage, in English."""
    from .telling import in_prompt

    return Answer({"words": in_prompt(scene.read(stage))})


def put_down(call: Call, paper: sheets.Sheet, stage: Stage, idea: str, touched: tuple[str, ...] = ()) -> sheets.Version:
    """A stage lies on the sheet like any other version: its picture is the grey one, and what is drawn from it comes after it."""
    top = paper.version() if paper.now else None
    return sheets.add(call, paper.id, card="", choice="", idea=idea or (top.idea if top else ""), settings={"stage": stage.told()}, touched=touched, source=paper.now, state="done", **_picture(call, paper.id, stage))


def _picture(call: Call, sheet: str, stage: Stage) -> dict[str, Any]:
    from PIL import Image

    from .pictures import grey

    path: Path = call.places.output / "underlight" / f"stage-{sheet}-{time.time_ns():x}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(grey(stage)).save(path)
    name = path.relative_to(call.places.output).as_posix()
    return {"picture": name, "pieces": (sheets.Piece(name),), "width": stage.size[0], "height": stage.size[1]}


def _shown(call: Call, sheet: str, version: str, stage: Stage) -> Answer:
    from .telling import told

    seen = told(stage)
    result = {"sheet": sheet, "version": version, **seen, "stage": stage.told(), "person_holds": list(stage.held), "pictures": [{"path": f"/underlight/picture/{sheet}/{version}?for=ai"}]}
    return Answer(result, Next("make", {"card": CARD, "sheet": sheet}, call.say("stage.next.draw")))


def _ask_first(before: Stage, made: Stage, given: Any, asked_for: list[str], sheet: str) -> None:
    free = {name.casefold() for name in asked_for}
    touching = [name for name in before.held if name.casefold() not in free and scene.of(before, name) != scene.of(made, name)]
    if touching:
        raise Trouble("stage_held", Repair("set_stage", {"sheet": sheet, "stage": given, "asked_for": [*asked_for, *touching]}), names=", ".join(touching))


def _under(paper: sheets.Sheet) -> sheets.Version | None:
    """The version the stage is taken from: the one on top, or the last one that has a stage."""
    if not paper.now:
        return None
    top = paper.version()
    return top if top.settings.get("stage") else next((one for one in reversed(paper.versions) if one.settings.get("stage")), None)


def _bare(version: sheets.Version) -> bool:
    return version.card == "" and "stage" in version.settings


__all__ = ["CARD", "STARTS", "keep_stage", "open_stage", "put_down", "see_stage", "set_stage", "stage_of", "stage_words"]
