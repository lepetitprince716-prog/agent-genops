from __future__ import annotations

import re
import time
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any, Literal

from ..cards import Taken, kind, timing
from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, saving, settings, sheets
from .keeping import in_pose, kept, on, path_of, pose_of

CARD = "make_it_solid"
_LONGEST = (0.5, 2000.0)


@timing.weighs(CARD)
def _weighs(settings: dict[str, Any]) -> float:
    """The blocks fill a space: 76 s at 1536 and 23 s at 1024 on the same card."""
    return (settings.get("detail", 1536) / 1536) ** 3


@kind("solid")
def _solid(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The 3D model of the sheet, before it had bones, so that other bones do not pile up."""
    _, version, piece = on(call, paper.id, str(given or ""))
    while version.settings.get(name):
        _, version, piece = on(call, paper.id, version.settings[name])
    return Taken({name: version.id}, {name: piece.file}, version.id, (version.width, version.height))


@jobs.explains
def _why_nothing_came(call: Call, failure: jobs.Failure) -> Trouble | None:
    kinds = {node["class_type"]: node for node in failure.graph.values()}
    if "Trellis2UpsampleStage" not in kinds:
        return None
    again = {"card": CARD, "sheet": jobs.sheet_of(failure)}
    if re.search(r"nothing_solid|can't be empty|no (occupied|active) |empty (mesh|voxel|structure)", failure.message, re.I):
        return Trouble("nothing_solid", Repair("make", again))
    if "OutOfMemory" in failure.kind and kinds["Trellis2UpsampleStage"]["inputs"]["target_resolution"] > 1024:
        return Trouble("solid_too_large", Repair("make", {**again, "settings": {"detail": 1024}}))
    return None


@operation(doors=("page",))
def open_turntable(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."] = "") -> Answer:
    """What the page needs to turn a solid thing under the hand."""
    from ..stage import blending
    from .bones import poses

    paper, wanted, piece = on(call, sheet, version)
    solid = kept(piece.file)
    file = _blend(call, paper.id)
    return Answer({
        "sheet": paper.id, "version": wanted.id, "file": piece.file, "facts": piece.facts, "longest": list(_LONGEST), "poses": poses(solid),
        "blender": blending.find() is not None, "in_blender": "open" if blending.is_open(file) else "changed" if blending.changed_there(file) else "",
    })


@operation(writes=True)
def size_solid(
    call: Call,
    centimetres: Annotated[float, "How long its longest side is."],
    sheet: Annotated[str, "Which sheet. Empty: the last one."] = "",
    version: Annotated[str, "Which version. Empty: its newest 3D model."] = "",
) -> Answer:
    """Give a 3D model another real size, for a printer or a game. Its form stays, nothing is drawn."""
    from .form import facts, sized
    from .glb import write

    if not _LONGEST[0] <= centimetres <= _LONGEST[1]:
        raise Trouble("solid_size", low=_LONGEST[0], high=_LONGEST[1], given=centimetres)
    paper, wanted, piece = on(call, sheet, version)
    solid = sized(kept(piece.file), centimetres)
    target = _free(call, paper.id)
    write(solid, target, _name(paper))
    fresh = sheets.Piece(_below(call, target), "model", {**facts(solid)})
    sheets.change(call, paper.id, wanted.id, pieces=tuple(fresh if one == piece else one for one in wanted.pieces), settings={**wanted.settings, **({"longest_side": centimetres} if "longest_side" in wanted.settings else {})})
    return Answer({"sheet": paper.id, "version": wanted.id, **_measured(fresh.facts)})


@operation()
def see_solid(
    call: Call,
    sheet: Annotated[str, "Which sheet. Empty: the last one."] = "",
    version: Annotated[str, "Which version. Empty: its newest 3D model."] = "",
    turn: Annotated[str, "From where: degrees around it, 0 is its front, 90 its right side. Empty shows front, right, behind and left together."] = "",
    pose: Annotated[str, "For one with bones: straight, or a pose that this names."] = "",
) -> Answer:
    """Look at a 3D model yourself, from every side: the picture on the sheet hides the back, and the back is what goes wrong. Read here too how large it is, whether it is closed for a printer, and which poses it can take."""
    from PIL import Image

    from .bones import poses
    from .drawing import around, shown, stand

    paper, wanted, piece = on(call, sheet, version)
    can = [*poses(kept(piece.file))]
    file = in_pose(piece.file, pose, _name(paper), paper.id)
    try:
        picture = shown(file, stand(file, float(turn))) if turn else around(file)
    except ValueError:
        raise Trouble("wrong_argument", argument="turn", wanted="number", given=turn[:80]) from None
    folder = call.places.output / "underlight" / "seen"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"solid-{paper.id}.jpg"
    Image.fromarray(picture).save(path, quality=86)
    seen = "front and its right side above, behind and its left side below" if not turn else f"from {turn} degrees"
    return Answer({
        "sheet": paper.id, "version": wanted.id, "you_see": seen, **_measured(_in_it(piece, file)), **({"poses": can} if can else {}),
        "pictures": [{"path": f"/api/view?filename={path.name}&subfolder=underlight/seen&type=output&at={time.time_ns():x}"}],
    }, Next("open_desk", {"sheet": paper.id}, call.say("solid.next.show")))


@operation(writes=True, offline=True)
def save_solid(
    call: Call,
    sheet: Annotated[str, "Which sheet. Empty: the last one."] = "",
    version: Annotated[str, "Which version. Empty: its newest 3D model."] = "",
    kind: Annotated[Literal["glb", "stl"], "glb keeps colours and bones, for Blender, games and drawing programs. stl is for a 3D printer."] = "glb",
    folder: Annotated[str, "Only when the person names one: its full path. Otherwise their Pictures folder."] = "",
    pose: Annotated[str, "For one with bones: the pose it is saved in, as see_solid names them. Empty: as it was made."] = "",
) -> Answer:
    """Save a 3D model as one file where the person finds it."""
    from .form import stl

    paper, wanted, piece = on(call, sheet, version)
    chosen = folder or settings.read(call).get("saving", {}).get("folder", "")
    target = Path(chosen).expanduser() if chosen else saving.pictures_folder()
    if not target.is_absolute():
        raise Trouble("folder_unclear", given=folder)
    file = in_pose(piece.file, pose, _name(paper), paper.id)
    pose = pose_of(file)[1]
    name = saving.name_from(f"{paper.title} {call.say(f'stage.pose.{pose}')}") if pose else _name(paper)
    body = _for_programs(piece.file, _name(paper), pose) if kind == "glb" else stl(kept(file))
    try:
        target.mkdir(parents=not chosen, exist_ok=True)
        saved = saving.write_new(target, name, f".{kind}", body)
    except OSError as error:
        elsewhere = {"sheet": paper.id, "version": wanted.id, "kind": kind, "pose": pose, "folder": str(call.places.output / "saved")}
        raise Trouble("cannot_save", Repair("save_solid", elsewhere), folder=str(target), detail=error.strerror or type(error).__name__) from None
    from ..export import desk as export

    export.can_be_shown(saved)
    return Answer({"file": str(saved), "megabytes": round(len(body) / 1e6, 1), **_measured(_in_it(piece, file))})


@operation(doors=("page",))
def draw_from_here(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "Which version."],
    camera: Annotated[dict[str, Any], "Where one looks from, as a stage says it."],
    lamp: Annotated[dict[str, Any], "The lamp, as a stage says it."] = {},  # noqa: B006
    size: Annotated[list[int], "Width and height of the new picture."] = [1216, 832],  # noqa: B006
    pose: Annotated[str, "The pose it was turned in."] = "",
) -> Answer:
    """A stage with the thing exactly as it is seen now, so that a new picture can be drawn from this view. It is written down once something on it is moved or drawn, on a sheet of its own: the 3D model stays where it is."""
    from ..stage import opened, read_stage

    paper, wanted, piece = on(call, sheet, version)
    file = in_pose(piece.file, pose, _name(paper), paper.id)
    stage = read_stage({"size": size, "things": [{"name": _name(paper), "shape": "solid", "of": file, "at": [0, 0]}], "camera": camera, "lamp": lamp})
    return Answer({**opened(call, stage), "title": paper.title})


@operation(writes=True)
def open_solid_in_blender(
    call: Call,
    sheet: Annotated[str, "Which sheet. Empty: the last one."] = "",
    version: Annotated[str, "Which version. Empty: its newest 3D model."] = "",
    pose: Annotated[str, "For one with bones: the pose it stands in there, as see_solid names them. The bones go on bending."] = "",
) -> Answer:
    """Open a 3D model in the person's own Blender. Whenever they save there, it comes back to its sheet by itself. Only when they want Blender."""
    from ..stage import blending

    paper, wanted, piece = on(call, sheet, version)
    file = _blend(call, paper.id)
    if not blending.is_open(file):
        blending.bring_first(call, paper.id, file, lambda saved: _brought(call, paper.id, wanted.id, saved))
        file.parent.mkdir(parents=True, exist_ok=True)
        blending.make_way(file)
        given = file.with_suffix(".glb")
        given.write_bytes(_for_programs(piece.file, _name(paper), pose_of(in_pose(piece.file, pose, _name(paper), paper.id))[1]))
        into_blender(given, file)
        given.unlink(missing_ok=True)
        blending.made_here(file)
        blending.show(file, lambda saved: _brought(call, paper.id, wanted.id, saved), lambda trouble: blending.did_not_come(call, paper.id, trouble))
    return Answer({"sheet": paper.id, "version": wanted.id, "file": str(file)})


@operation(writes=True, draws=True)
def bring_solid_from_blender(call: Call, sheet: Annotated[str, "Which sheet. Empty: the last one."] = "") -> Answer:
    """Read a 3D model back from the Blender file of its sheet, when ComfyUI was closed while the person worked on it. Otherwise it comes by itself."""
    paper, wanted, _ = on(call, sheet)
    file = _blend(call, paper.id)
    if not file.is_file():
        raise Trouble("no_blender_file", Repair("open_solid_in_blender", {"sheet": paper.id}), sheet=paper.title)
    version = _brought(call, paper.id, wanted.id, file)
    return Answer({"sheet": paper.id, "version": version.id}, Next("see_solid", {"sheet": paper.id}, call.say("solid.next.see")))


def into_blender(source: Path, target: Path) -> None:
    from ..stage import blending

    blending.run(["--factory-startup", "--python", str(_SCRIPT), "--", "take", str(source), str(target)])


def out_of_blender(source: Path, target: Path) -> None:
    from ..stage import blending

    blending.run(["--disable-autoexec", str(source), "--python", str(_SCRIPT), "--", "give", str(target)])


_SCRIPT = Path(__file__).with_name("in_blender.py")


def _for_programs(of: str, name: str, pose: str) -> bytes:
    """With its bones, standing in the pose, and still to be bent."""
    from .bones import poses, turns
    from .form import bending
    from .glb import named, told

    if not pose:
        return named(path_of(of).read_bytes(), name)
    return told(bending(kept(of), turns(poses(kept(of))[pose])), name)


def _in_it(piece: sheets.Piece, file: str) -> dict[str, Any]:
    """Its facts, with the size it has in the pose of this file."""
    from .form import centimetres, facts

    return {**(piece.facts or facts(kept(piece.file))), **({} if file == piece.file else {"centimetres": centimetres(kept(file))})}


def _brought(call: Call, sheet: str, source: str, saved: Path) -> sheets.Version:
    from ..stage import blending

    return blending.brought(call, sheet, "bring_solid_from_blender", lambda: _came_back(call, sheet, source, saved))


def _came_back(call: Call, sheet: str, source: str, saved: Path) -> sheets.Version:
    from PIL import Image

    from ..stage import blending
    from .drawing import shown
    from .form import facts, with_looks
    from .glb import read, write

    target = _free(call, sheet)
    given = target.with_suffix(".told.glb")
    stood = saved.stat().st_mtime_ns
    out_of_blender(saved, given)
    paper = sheets.read(call, sheet)
    before = kept(on(call, sheet, source)[2].file)
    write(replace(with_looks(read(given)), shown=before.shown), target, _name(paper))
    given.unlink(missing_ok=True)
    blending.seen_there(saved, stood)
    blending.has_come(call, sheet)
    file = _below(call, target)
    solid, cover = kept(file), target.with_suffix(".png")
    picture = Image.fromarray(shown(file))
    picture.save(cover)
    idea = paper.version(source).idea
    pieces = (sheets.Piece(_below(call, cover)), sheets.Piece(file, "model", facts(solid)))
    return sheets.add(call, sheet, card="", choice="", idea=idea, settings={}, touched=("blender",), source=source, state="done", picture=pieces[0].file, pieces=pieces, width=picture.width, height=picture.height)


def _measured(facts: dict[str, Any]) -> dict[str, Any]:
    """In words an AI can pass on."""
    if not facts:
        return {}
    wide, high, deep = facts["centimetres"]
    return {
        "size": f"{wide} wide, {high} high, {deep} deep, in centimetres", "faces": facts["faces"],
        "for_a_printer": "closed, one piece" if facts["closed"] and facts["parts"] == 1 else f"closed, {facts['parts']} separate parts" if facts["closed"] else "has openings; a slicer may have to mend it",
        **({"bones": facts["bones"]} if "bones" in facts else {}),
    }


def _blend(call: Call, sheet: str) -> Path:
    return call.places.data / "blender" / f"solid-{sheet}.blend"


def _free(call: Call, sheet: str) -> Path:
    folder = call.places.output / "underlight"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"solid-{sheet}-{time.time_ns():x}.glb"


def _below(call: Call, path: Path) -> str:
    return path.relative_to(call.places.output).as_posix()


def _name(paper: sheets.Sheet) -> str:
    return saving.name_from(paper.title)


__all__ = ["CARD"]
