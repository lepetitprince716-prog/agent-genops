"""The last picture ComfyUI drew or failed to draw, whoever asked for it."""
from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image

from ..hub import Next, Trouble, jobs, sheets
from .around import Around
from .checks import Wrong, check
from .graphs import MEGAPIXEL, Graph, about_a_megapixel, drawings
from .mending import Done, mends
from .silent import Found, faults


@dataclass(frozen=True)
class Run:
    graph: Graph
    failure: jobs.Failure | None = None
    picture: str = ""


@check("last_picture")
def last_picture(around: Around) -> Iterator[Wrong]:
    run = last_run(around)
    if run is None:
        return
    if run.failure:
        yield _wrong(jobs.explained(around.call, run.failure))
    for found in faults(run.graph, around.file_named):
        yield Wrong(found.trouble, "spoils", found.about)


@check("last_refusal", "running")
def last_refusal(around: Around) -> Iterator[Wrong]:
    """A graph that ComfyUI refused never reaches its history; the sheet keeps what was said."""
    for paper in sheets.recent(around.call, 1):
        if paper.versions and (told := paper.version().trouble) and _asks_for_us(told) and around.start and _seconds(paper.version().made_at) > around.start.began:
            yield _wrong(Trouble.again(told))


@mends("words_rewritten", "lora_half_loaded", "wrong_partner_file", "size_too_large", "size_too_small")
def draw_again(around: Around, wrong: Wrong) -> Done:
    """Draws the picture once more from the corrected graph, as a new version on its sheet."""
    call, run = around.call, last_run(around)
    call.running()
    found: Found = next(f for f in faults(run.graph, around.file_named) if f.trouble.code == wrong.trouble.code and f.about == wrong.about)
    still = [f for f in faults(found.right, around.file_named) if (f.trouble.code, f.about) == (found.trouble.code, found.about)]
    if still:
        raise Trouble("repair_did_not_hold", what=wrong.trouble.told(call.language)["say"])
    return _draw(around, run, found.right)


@mends("card_full_loading", "card_full_drawing", "card_full_decoding", "memory_full", "model_half_loaded")
def draw_with_less(around: Around, wrong: Wrong) -> Done:
    """Empties the card and the memory, makes the step that failed smaller where that is possible, and draws again."""
    run = last_run(around)
    if run is None:
        raise wrong.trouble
    around.call.running().post("/free", {"unload_models": True, "free_memory": True})
    return _draw(around, run, _lighter(run.graph, wrong.trouble.code))


def _lighter(graph: Graph, code: str) -> Graph:
    lighter = copy.deepcopy(graph)
    if code == "card_full_decoding":
        for node in lighter.values():
            if node["class_type"] == "VAEDecode":
                node["class_type"] = "VAEDecodeTiled"
                node["inputs"].update(tile_size=512, overlap=64, temporal_size=64, temporal_overlap=8)
    elif code == "card_full_drawing":
        for drawing in drawings(lighter):
            size = lighter[drawing.size]["inputs"] if drawing.size else {}
            if isinstance(size.get("width"), int) and isinstance(size.get("height"), int) and size["width"] * size["height"] > MEGAPIXEL * 1.1:
                size["width"], size["height"] = about_a_megapixel(size["width"], size["height"])
    return lighter


def _draw(around: Around, run: Run, graph: Graph) -> Done:
    call = around.call
    paper, source = _sheet_of(around, run)
    if source is None:
        paper = sheets.new(call, call.say("doctor.sheet"))
        version = sheets.add(call, paper.id, card="", choice="")
    else:
        kept = {name: getattr(source, name) for name in ("card", "choice", "idea", "prompt", "written_by", "added", "settings", "touched")}
        version = sheets.add(call, paper.id, source=source.id, **kept)
    jobs.start(call, graph, paper.id, version.id)
    return Done("drawn_again", next=Next("wait", {"id": paper.id}, call.say("doctor.next.wait")), later="drawing", result={"sheet": paper.id, "version": version.id})


def last_run(around: Around) -> Run | None:
    return around.once("last_run", lambda: _from_history(around) or _from_sheet(around))


def _from_history(around: Around) -> Run | None:
    if not around.running:
        return None
    kept = around.call.running().get("/history?max_items=1", timeout=5)
    for entry in kept.values():
        graph = entry["prompt"][2]
        pictures = [item for output in entry.get("outputs", {}).values() for item in output.get("images", []) if item.get("type") == "output"]
        picture = "/".join(filter(None, (pictures[0]["subfolder"].replace("\\", "/"), pictures[0]["filename"]))) if pictures else ""
        return Run(graph, _failure(entry, graph), picture)
    return None


def _failure(entry: dict, graph: Graph) -> jobs.Failure | None:
    for kind, data in (entry.get("status") or {}).get("messages", []):
        if kind == "execution_error":
            return jobs.Failure(data.get("exception_type", ""), str(data.get("exception_message", "")).strip(), data.get("node_type", ""), "".join(data.get("traceback") or []), graph)
    return None


def _from_sheet(around: Around) -> Run | None:
    for paper in sheets.recent(around.call, 1):
        for version in reversed(paper.versions):
            if version.picture:
                graph = graph_in(around.call.places.output / version.picture)
                return Run(graph, picture=version.picture) if graph else None
    return None


def graph_in(picture: Path) -> Graph | None:
    """The graph ComfyUI wrote into a picture."""
    try:
        with Image.open(picture) as opened:
            return json.loads(opened.info["prompt"])
    except (OSError, KeyError, ValueError):
        return None


def _sheet_of(around: Around, run: Run) -> tuple[sheets.Sheet | None, sheets.Version | None]:
    for paper in sheets.recent(around.call, 20):
        for version in reversed(paper.versions):
            if run.picture and version.picture == run.picture or run.failure and version.state == "failed":
                return paper, version
    return None, None


def _wrong(trouble: Trouble) -> Wrong:
    """A failure and the check that finds its cause use the same id, so that it is told once."""
    given = next((r.given.get("id", "") for r in trouble.repairs if r.do == "repair"), "")
    return Wrong(trouble, "stops", given.partition(":")[2])


def _asks_for_us(told: dict) -> bool:
    return told["code"] not in ("comfy_not_running", "our_fault")


def _seconds(stamp: str) -> float:
    return datetime.fromisoformat(stamp).timestamp() if stamp else 0
