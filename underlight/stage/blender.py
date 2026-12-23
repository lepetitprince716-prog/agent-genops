"""The stage in Blender, where somebody can push it on with everything Blender has. A file goes there and comes back; nothing listens on
any port, and nothing written in the file is run."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from ..hub import Trouble
from . import aiming, figure, scene, setting, shapes
from .scene import Stage, Thing

SCRIPT = Path(__file__).with_name("in_blender.py")
_PATIENCE = 90
_LONGEST = 24 * 3600
_open: dict[str, subprocess.Popen] = {}


def find() -> Path | None:
    """The newest Blender on this computer."""
    if named := os.environ.get("UNDERLIGHT_BLENDER"):
        return Path(named) if Path(named).is_file() else None
    found: list[Path] = []
    for folder in filter(None, (os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA") and f"{os.environ['LOCALAPPDATA']}/Programs")):
        found += sorted(Path(folder).glob("Blender Foundation/Blender */blender.exe"), key=_version, reverse=True)
        found += Path(folder).parent.glob("Program Files (x86)/Steam/steamapps/common/Blender/blender.exe")
    found += Path("/Applications").glob("Blender*.app/Contents/MacOS/Blender")
    on_path = shutil.which("blender")
    return next((path for path in [*found, *([Path(on_path)] if on_path else [])] if path.is_file()), None)


def _version(path: Path) -> list[int]:
    return [int(part) for part in path.parent.name.split()[-1].split(".") if part.isdigit()]


def write(stage: Stage, target: Path) -> None:
    given = target.with_suffix(".json")
    given.write_text(json.dumps(_told(stage)), encoding="utf-8")
    _run(["--factory-startup", "--python", str(SCRIPT), "--", "make", str(given), str(target)])
    given.unlink(missing_ok=True)


def read(source: Path) -> Stage:
    told = source.with_suffix(".told.json")
    _run(["--disable-autoexec", str(source), "--python", str(SCRIPT), "--", "read", str(told)])
    found = json.loads(told.read_text(encoding="utf-8"))
    told.unlink(missing_ok=True)
    return _stage(found)


def show(source: Path, changed: Callable[[Stage], None]) -> None:
    """Opens Blender on the person's screen. Whenever they save there, the stage is read and handed on."""
    apart = {"creationflags": subprocess.DETACHED_PROCESS} if sys.platform == "win32" else {"start_new_session": True}
    _open[str(source)] = running = subprocess.Popen([str(_blender()), "--disable-autoexec", str(source)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **apart)
    threading.Thread(target=watch, args=(source, changed, lambda: running.poll() is None), name="underlight blender", daemon=True).start()


def is_open(source: Path) -> bool:
    known = _open.get(str(source))
    return known is not None and known.poll() is None


def watch(source: Path, changed: Callable[[Stage], None], going_on: Callable[[], bool], every: float = 0.7) -> None:
    seen, until = _stamp(source), time.monotonic() + _LONGEST
    while time.monotonic() < until:
        still = going_on()
        now = _stamp(source)
        if now and now != seen:
            time.sleep(every / 2)
            if _stamp(source) != now:
                continue
            seen = now
            try:
                changed(read(source))
            except (Trouble, OSError, ValueError):
                pass
        if not still:
            return
        time.sleep(every)


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        told = path.stat()
        return told.st_mtime_ns, told.st_size
    except OSError:
        return None


def _blender() -> Path:
    found = find()
    if found is None:
        raise Trouble("no_blender", page="https://www.blender.org/download/")
    return found


def _run(words: list[str]) -> None:
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        done = subprocess.run([str(_blender()), "--background", "--python-exit-code", "7", *words], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_PATIENCE, **quiet)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Trouble("blender_failed", detail=str(error)[:200]) from None
    if done.returncode:
        raise Trouble("blender_failed", detail=next((line for line in reversed((done.stderr + done.stdout).splitlines()) if "Error" in line), f"exit code {done.returncode}")[:200])


def _told(stage: Stage) -> dict[str, Any]:
    eye, view = aiming.view(stage.camera)
    from .pictures import lamp_way

    return {"stage": json.dumps(stage.told(), ensure_ascii=False), "size": list(stage.size), "eye": eye.tolist(), "view": view.tolist(), "lens": stage.camera.lens, "lamp": lamp_way(stage).tolist(), "strength": stage.lamp.strength,
            "things": [_thing(one) for one in setting.placed(stage).values()]}


def _thing(one: setting.Placed) -> dict[str, Any]:
    told: dict[str, Any] = {"name": one.thing.name, "foot": one.foot.tolist(), "frame": one.frame.ravel().tolist()}
    if one.figure is None:
        points, faces, _ = shapes.skin(one.thing.shape, one.thing.size, one.thing.window)
        return {**told, "points": points.tolist(), "faces": faces.tolist(), "round": one.thing.shape == "ball"}
    straight = figure.Figure(one.thing.build, one.thing.height, {})
    bones = [{"name": name, "before": figure.before(name), "from": straight.places[name].tolist(), "to": _tail(straight, name).tolist(), "place": one.figure.places[name].tolist(), "frame": one.figure.frames[name].ravel().tolist()} for name in figure.JOINTS]
    return {**told, "bones": bones, "points": straight.points.tolist(), "faces": straight.faces.tolist(), "weights": straight.weights()}


def _tail(straight: figure.Figure, name: str) -> np.ndarray:
    after = next((straight.places[other] for other in figure.JOINTS if figure.before(other) == name and other.rpartition("_")[2] not in ("arm", "leg")), None)
    place = straight.places[name]
    if after is not None and np.linalg.norm(after - place) > 0.01:
        return after
    end = name.rpartition("_")[2]
    return place + np.array({"foot": (0, -0.03, 0.1), "hand": (0, -0.1, 0), "body": (0, 0, -0.12)}.get(end, (0, 0.11, 0))) * straight.height


def _stage(found: dict[str, Any]) -> Stage:
    """What stands in the Blender file, in the words of the stage it was made from. What nobody touched keeps its very numbers."""
    before = scene.read(found["stage"]) if found["stage"] else Stage()
    known = {thing.name: thing for thing in before.things}
    there = setting.placed(before)
    kept = [_back(one, known.get(one["name"]), there.get(one["name"])) for one in found["things"]]
    stage = replace(before, things=tuple(kept), size=scene.read({"size": found["size"]}).size)
    stage = replace(stage, things=tuple(_standing(stage, thing, one["foot"][1], there.get(thing.name)) for thing, one in zip(kept, found["things"])))
    if camera := found["camera"]:
        eye, ahead = np.array(camera["eye"]), np.array(camera["ahead"])
        was_eye, was = aiming.view(before.camera)
        if np.abs(eye - was_eye).max() > 1e-3 or np.abs(ahead - was[2]).max() > 1e-3 or abs(camera["lens"] - before.camera.lens) > 0.01:
            to = eye + ahead * float(np.linalg.norm(np.array(before.camera.looks_at) - was_eye))
            stage = replace(stage, camera=scene.Camera((_round(eye[0]), _round(eye[2])), max(_round(eye[1]), 0.02), round(min(max(camera["lens"], scene.LENS[0]), scene.LENS[1]), 1), tuple(_round(value) for value in to)))
    if (lamp := found["lamp"]) and np.linalg.norm(lamp["way"]) > 1e-6:
        way = np.array(lamp["way"]) / np.linalg.norm(lamp["way"])
        turn, height = float(np.degrees(np.arctan2(way[0], way[2]))), float(np.degrees(np.arcsin(np.clip(way[1], -1, 1))))
        stage = replace(stage, lamp=scene.Lamp(_near(turn, before.lamp.comes_from, 0.1), min(max(_near(height, before.lamp.height, 0.1), 2), 89), before.lamp.strength if lamp["strength"] is None else round(min(max(lamp["strength"], 0), 1), 2)))
    changed = [name for name in {*(thing.name for thing in stage.things), "size", *(f"camera.{word}" for word in ("at", "height", "lens", "looks_at")), "lamp.comes_from", "lamp.height", "lamp.strength"} if scene.of(stage, name) != scene.of(before, name)]
    return scene.read({**stage.told(), "held": [*before.held, *sorted(changed)]})


def _back(one: dict[str, Any], thing: Thing | None, there: setting.Placed | None) -> Thing:
    frame = np.array(one["frame"]).reshape(3, 3)
    turn = float(np.degrees(np.arctan2(frame[0, 2], frame[2, 2])))
    at = (_round(one["foot"][0]), _round(one["foot"][2]))
    if thing is None:
        return Thing(name=one["name"], shape=one.get("shape", "box"), at=at, turn=round(turn, 1), size=tuple(max(_round(value), 0.02) for value in one.get("size", (0.5, 0.5, 0.5))))
    thing = replace(thing, at=thing.at if np.abs(np.subtract(at, thing.at)).max() < 2e-3 else at, turn=_near(turn, thing.turn, 0.1))
    scale = np.array(one["scale"])
    if there is None or there.figure is None:
        return replace(thing, size=thing.size if np.abs(scale - 1).max() < 1e-3 else tuple(_round(value) for value in np.array(thing.size) * scale))
    frames = {name: np.array(value).reshape(3, 3) for name, value in one["frames"].items() if name in figure.JOINTS}
    joints = {}
    for name in figure.JOINTS:
        now, was = (_own_turn(those, name) for those in (frames, there.figure.frames))
        if now is None or np.abs(now - was).max() < 2e-3:
            continue
        side, _, limb = name.rpartition("_")
        joints[name] = figure.turn_of(now, limb, side)[: figure.SIZES[name]]
    height = thing.height if abs(scale[1] - 1) < 1e-3 else round(min(max(thing.height * float(scale[1]), 0.6), 2.4), 2)
    return replace(thing, height=height, joints={**thing.joints, **joints})


def _own_turn(frames: dict[str, np.ndarray], name: str) -> np.ndarray | None:
    """How a joint is turned from the one before it."""
    before = figure.before(name)
    if name not in frames or before and before not in frames:
        return None
    return frames[before].T @ frames[name] if before else frames[name]


def _standing(stage: Stage, thing: Thing, height: float, there: setting.Placed | None) -> Thing:
    """Lifted in Blender it hangs in the air here too; what was only moved stands where it did."""
    if there is not None and abs(height - there.foot[1]) < 5e-3:
        return thing
    low = replace(thing, up=0.0)
    ground = setting.placed(replace(stage, things=tuple(low if one.name == thing.name else one for one in stage.things)))[thing.name].foot[1]
    return replace(thing, up=max(_round(height - ground), 0) if height - ground > 0.01 else 0.0)


def _near(value: float, before: float, off: float) -> float:
    return before if abs((value - before + 180) % 360 - 180) < off else round(value, 1)


def _round(value: float) -> float:
    return round(float(value), 3)
