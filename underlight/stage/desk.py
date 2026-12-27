from __future__ import annotations

import json
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any

from ..cards import Taken, holding, kind, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, operation, settings, sheets
from ..models import offered, suits
from . import blending, posing, scene, ways
from .scene import Stage
from .solids import solids

CARD = "set_the_stage"
STARTS = {"things": [{"name": "figure 1", "shape": "figure", "pose": "at_ease", "turn": 15}], "camera": {"looks_at": "figure 1", "shows": "whole", "from": 0, "height": 1.2}}
BEGINS = {"person": {"size": [832, 1216], "camera": {"at": [0.9, 3.9], "height": 1.15, "lens": 50, "looks_at": [0, 0.92, 0]}}}
"""What another card puts there first: here one person near by, with room for arms and legs."""


def _from_the_graph(found: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return scene.read(found["stage"]).told()
    except (KeyError, Trouble):
        return None


@shelf.kind(takes="stage")
class StageCard(shelf.Card):
    """Grey shapes name no way of drawing, and without one the room becomes a photograph with dolls in it."""

    def plainly(self, choice: shelf.Choice, idea: str, says: str, settings: Mapping[str, Any], paper: sheets.Sheet | None = None) -> str:
        way = ways.of(idea, [version.prompt or version.idea for version in reversed(paper.versions)] if paper else (), bool(settings.get("styles")))
        return choice.lead + (f"{way}: " if way else "") + self.dressed(choice, ", ".join(filter(None, (idea, says))))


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


@operation(writes=True, offline=True, draws=True, anew=("stage",))
def set_stage(
    call: Call,
    stage: Annotated[dict[str, Any], "The stage, or only what should change; things are known by their names. The words are in list_cards(card=set_the_stage)."],
    sheet: Annotated[str, "Whose stage. Empty puts up a new one on a sheet of its own."] = "",
    asked_for: Annotated[list[str], "Names of what the person moved by hand and now asks you to change."] = [],
    idea: Annotated[str, "What the person said, short and in their language: they read it as the title."] = "",
) -> Answer:
    """Set up a scene in space before it is drawn: grey shapes, people in poses, a camera with a real lens, one lamp. Use it when it matters who stands where, from where one looks or where the light comes from. You see the grey picture at once; correct it until it is what they meant, then draw it with make(card=set_the_stage)."""
    paper = sheets.read(call, sheet) if sheet else None
    before = stage_of(paper) if paper else None
    if before is None and not stage:
        raise Trouble("stage_missing", Repair("set_stage", {**({"sheet": paper.id} if paper else {}), "stage": STARTS}))
    made = scene.read(_named_by_sheet(call, stage), before)
    if before and call.door == "chat":
        _ask_first(before, made, stage, asked_for, paper.id)
    paper = paper or sheets.new(call, idea or settings.to_person(call).say(f"card.{CARD}.card.stage"))
    version = put_down(call, paper, made, idea)
    return _shown(call, paper.id, version.id, made)


@operation(offline=True)
def see_stage(call: Call, sheet: Annotated[str, "Which sheet. Empty: your last one."] = "") -> Answer:
    """See the stage of a sheet as it stands now, also after the person moved something: the grey picture, everything on it with its numbers, and what they hold."""
    paper = sheets.read(call, sheet)
    under = _under(paper)
    if under is None:
        return Answer({"stage": "none yet"}, Next("list_cards", {"card": CARD}, call.say("stage.next.read")))
    grey = next((one for one in reversed(paper.versions) if _bare(one) and one.settings["stage"] == under.settings["stage"]), under)
    return _shown(call, paper.id, grey.id, stage_of(paper, under.id))


@operation(doors=("page",))
def open_stage(call: Call, sheet: Annotated[str, "Which sheet. Empty: a new stage."] = "", version: Annotated[str, "Which version. Empty: the newest stage."] = "", begins: Annotated[str, "How a new one begins: person. Empty: the usual way."] = "") -> Answer:
    """What the page needs to show a stage and let it be moved."""
    paper = sheets.read(call, sheet) if sheet else None
    return Answer(opened(call, stage_of(paper, version) if paper else _new(call, begins), paper))


def opened(call: Call, stage: Stage | None, paper: sheets.Sheet | None = None) -> dict[str, Any]:
    from .figure import body

    card = shelf.card(CARD)
    drew = holding.before(paper, card) if paper else None
    choice = drew.choice if drew else suits(call, card.choices)
    tested = {one.id: card.settings({}, one)["strength"] for one in card.choices}
    near = offered(call, card.choices)
    return {
        "stage": (stage or _new(call)).told(), "newest": newest.id if paper and (newest := _newest(paper)) else "", "starts": _starts(paper, stage) if paper and stage else {}, "body": body(), "poses": scene.poses(), "pairs": scene.pairs(), "blender": blending.find() is not None,
        "shapes": {name: list(size) for name, size in scene.SHAPES.items()}, "card": CARD,
        "strength": {"value": drew.settings.get("strength", tested[choice.id]) if drew else tested[choice.id], "held": bool(drew and "strength" in drew.held)},
        "models": [{"id": one.id, "name": call.say(f"card.{CARD}.model.{one.id}"), "strength": tested[one.id]} for one in card.choices if one in near or one.id == choice.id], "model": choice.id, "model_held": bool(drew and "model" in drew.held),
        "idea": drew.version.idea if drew else paper.version().idea if paper and paper.now else "",
        "prompt": drew.version.prompt if drew and drew.version.written_by else "", "written_by": drew.version.written_by if drew else "",
    }


@operation(doors=("page",), writes=True, far=True)
def keep_stage(
    call: Call,
    stage: Annotated[dict[str, Any], "The whole stage."],
    sheet: Annotated[str, "Which sheet. Empty starts one."] = "",
    title: Annotated[str, "What a new sheet is called."] = "",
    since: Annotated[str, "The newest stage this page knows of. When there is another one by now nothing is written, and `newer` says so."] = "",
) -> Answer:
    """Write down what the person moved. What an AI set stays a version of its own; the person's own is changed where it lies until something is drawn from it."""
    made = scene.read(stage, Stage())
    paper = sheets.read(call, sheet) if sheet else sheets.new(call, title or call.say(f"card.{CARD}.card.stage"))
    top = paper.version() if paper.now else None
    newest = _newest(paper)
    if since and newest and newest.id != since and newest.settings["stage"] != made.told():
        return Answer({"sheet": paper.id, "version": newest.id, "newer": True})
    if top and top.settings.get("stage") == made.told():
        return Answer({"sheet": paper.id, "version": top.id})
    if top and _bare(top) and top.touched == ("stage",) and top.id not in {version.source for version in paper.versions}:
        old = call.places.output / top.picture
        sheets.change(call, paper.id, top.id, settings={"stage": made.told()}, **_picture(call, paper.id, made))
        old.unlink(missing_ok=True)
        return Answer({"sheet": paper.id, "version": top.id})
    return Answer({"sheet": paper.id, "version": put_down(call, paper, made, "", ("stage",)).id})


def _named_by_sheet(call: Call, stage: dict[str, Any]) -> dict[str, Any]:
    """A solid thing is known by its sheet, `k7dq` or `k7dq/v3`. On the stage stands the name of its file."""
    things = stage.get("things")
    if not isinstance(things, list):
        return stage

    def filed(one: dict[str, Any]) -> dict[str, Any]:
        file = solids.file_of(call, of := str(one["of"]))
        return {**one, "of": solids.in_pose(file, one["pose"], str(one.get("name", "")), "" if of == file else of) if one.get("pose") else file}

    return {**stage, "things": [filed(one) if isinstance(one, dict) and one.get("of") else one for one in things]}


def _new(call: Call, begins: str = "") -> Stage:
    """One person at ease, called what the page calls them."""
    name = f"{call.say('stage.shape.figure')} 1"
    alone = scene.read({"things": [{**STARTS["things"][0], "name": name}], "camera": {**STARTS["camera"], "looks_at": name}})
    return scene.read(BEGINS[begins], alone) if begins in BEGINS else alone


def _starts(paper: sheets.Sheet, stage: Stage) -> dict[str, Any]:
    """For everything the person holds, what it is when they let go: as in the last picture that was drawn, else as before they took it."""
    stages = [one for one in paper.versions if one.settings.get("stage")]
    drawn = next((scene.read(one.settings["stage"]) for one in reversed(stages) if one.card == CARD and one.state == "done"), None)
    earlier = [scene.read(one.settings["stage"]) for one in reversed(stages)]
    found = {}
    for name in stage.held:
        free = drawn or next((one for one in earlier if name not in one.held), None)
        if free is not None and scene.of(free, name) is not None:
            found[name] = scene.of(free, name)
    return found


@operation(doors=("page",))
def stage_words(call: Call, stage: Annotated[dict[str, Any], "The whole stage."]) -> Answer:
    """What the prompt has to say so that it agrees with the stage, in English."""
    from .telling import in_prompt

    return Answer({"words": in_prompt(scene.read(stage))})


@operation(writes=True)
def open_in_blender(call: Call, sheet: Annotated[str, "Which sheet. Empty: the last one."] = "") -> Answer:
    """Open the stage of a sheet in the person's own Blender, people with bones, camera and lamp included. Whenever they save there, it comes back as a new version by itself. Only when they want Blender."""
    from . import blender

    paper = sheets.read(call, sheet)
    stage = stage_of(paper)
    if stage is None:
        raise Trouble("stage_missing", Repair("set_stage", {"sheet": paper.id, "stage": STARTS}))
    file = _blend(call, paper.id)
    if not blending.is_open(file):
        blending.bring_first(call, paper.id, file, lambda saved: _brought(call, paper.id, saved))
        stage = stage_of(sheets.read(call, paper.id)) or stage
        file.parent.mkdir(parents=True, exist_ok=True)
        blending.make_way(file)
        blender.write(stage, file)
        blending.made_here(file)
        blending.show(file, lambda saved: _brought(call, paper.id, saved), lambda trouble: blending.did_not_come(call, paper.id, trouble))
    return Answer({"sheet": paper.id, "file": str(file)})


@operation(writes=True, draws=True)
def bring_from_blender(call: Call, sheet: Annotated[str, "Which sheet. Empty: the last one."] = "") -> Answer:
    """Read the stage back from the Blender file of a sheet, when ComfyUI was closed while the person worked on it. Otherwise it comes by itself."""
    paper = sheets.read(call, sheet)
    file = _blend(call, paper.id)
    if not file.is_file():
        raise Trouble("no_blender_file", Repair("open_in_blender", {"sheet": paper.id}), sheet=paper.title)
    version = _brought(call, paper.id, file) or sheets.read(call, paper.id).version()
    return _shown(call, paper.id, version.id, stage_of(sheets.read(call, paper.id)))


@operation(writes=True)
def take_pose(
    call: Call,
    picture: Annotated[str, "A photograph or drawing of somebody: a file on this computer, or a sheet such as k7dq or k7dq/v2."],
    person: Annotated[str, "Who on the stage takes this pose, by name."] = "",
    sheet: Annotated[str, "Whose stage. Empty: the last one."] = "",
) -> Answer:
    """Give somebody on the stage the pose of a person in a picture. What points straight at the viewer is guessed, so look at the result."""
    paper = sheets.read(call, sheet) if call.door != "page" else None
    stage = stage_of(paper) if paper else None
    if paper and stage is None:
        raise Trouble("stage_missing", Repair("set_stage", {"sheet": paper.id, "stage": STARTS}))
    who = stage.thing(person) if stage and person else next((one for one in stage.things if one.person), None) if stage else None
    found = posing.taken(call, picture)
    if found is None:
        again = {"picture": picture, **({"person": person} if person else {}), **({"sheet": paper.id} if paper else {})}
        return Answer({"ready": False}, Next("take_pose", again, call.say("stage.next.again")))
    pose = {"pose": "sit" if found["sits"] else "stand", "joints": found["joints"]}
    if who is None:
        return Answer({"ready": True, **pose, "turn": found["turn"], "seen": found["sure"]})
    from .aiming import looks_from

    changed = {"things": [{"name": who.name, **pose, "turn": round(looks_from(stage.camera) + found["turn"], 1)}]}
    return set_stage(call, changed, paper.id, [who.name] if who.name in stage.held else [])


def _blend(call: Call, sheet: str) -> Path:
    return call.places.data / "blender" / f"{sheet}.blend"


def _brought(call: Call, sheet: str, saved: Path) -> sheets.Version | None:
    return blending.brought(call, sheet, "bring_from_blender", lambda: _came_back(call, sheet, saved))


def _came_back(call: Call, sheet: str, saved: Path) -> sheets.Version | None:
    from . import blender

    stood = saved.stat().st_mtime_ns
    changed = blender.read(saved)
    blending.seen_there(saved, stood)
    blending.has_come(call, sheet)
    paper = sheets.read(call, sheet)
    now = stage_of(paper)
    return None if now and now.told() == changed.told() else put_down(call, paper, changed, "", ("stage", "blender"))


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
    return top if top.settings.get("stage") else _newest(paper)


def _newest(paper: sheets.Sheet) -> sheets.Version | None:
    return next((one for one in reversed(paper.versions) if one.settings.get("stage")), None)


def _bare(version: sheets.Version) -> bool:
    return version.card == "" and "stage" in version.settings


__all__ = ["CARD", "STARTS", "bring_from_blender", "keep_stage", "open_in_blender", "open_stage", "opened", "put_down", "see_stage", "set_stage", "take_pose", "stage_of", "stage_words"]
