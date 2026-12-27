"""The last picture ComfyUI drew or failed to draw, whoever asked for it."""
from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..hub import Next, Refused, Trouble, jobs, sheets
from . import diary
from .around import Around
from .checks import Wrong, check
from .graphs import Graph, about_a_megapixel, drawings, is_larger
from .mending import Done, mends
from .silent import faults


_FOUND_ELSEWHERE = {
    "model_missing", "model_cut_short", "model_is_no_model", "other_cut_short", "other_is_no_model", "model_unreadable", "file_not_here", "disk_full",
    "driver_too_old", "torch_without_card", "card_not_supported", "comfy_not_running", "drawing_lost", "our_fault",
}


@dataclass(frozen=True)
class Run:
    """`sheet` and `version` are empty when it was drawn outside the desk. `trouble` is what the sheet says about it."""

    graph: Graph
    at: float = 0
    failure: jobs.Failure | None = None
    sheet: str = ""
    version: str = ""
    trouble: Trouble | None = None


@check("last_picture")
def last_picture(around: Around) -> Iterator[Wrong]:
    run = last_run(around)
    if run is None:
        return
    told = jobs.explained(around.call, run.failure) if run.failure else run.trouble
    if told and not (run.trouble and told is run.trouble and _is_over(around, told)):
        # The check that finds the cause and the failure itself use the same id, so that it is told once.
        given = next((r.given.get("id", "") for r in told.repairs if r.do == "repair"), "")
        yield Wrong(told, "stops", given.partition(":")[2])
    for found in faults(run.graph, around.file_named):
        yield Wrong(found.trouble, "spoils", found.about)


@mends("words_rewritten", "lora_half_loaded", "lora_not_connected", "wrong_partner_file", "size_too_large", "size_too_small")
def draw_again(around: Around, wrong: Wrong) -> Done:
    """Draws the picture once more from the corrected graph, as a new version on its sheet."""
    run = last_run(around)
    around.call.running()
    found = next(f for f in faults(run.graph, around.file_named) if f.trouble.code == wrong.trouble.code and f.about == wrong.about)
    still = [f for f in faults(found.right, around.file_named) if (f.trouble.code, f.about) == (found.trouble.code, found.about)]
    if still:
        raise Trouble("repair_did_not_hold", what=wrong.trouble.told(around.call.language)["say"])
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
            if is_larger(lighter, drawing.size):
                size = lighter[drawing.size]["inputs"]
                size["width"], size["height"] = about_a_megapixel(size["width"], size["height"])
    return lighter


def _draw(around: Around, run: Run, graph: Graph) -> Done:
    call = around.call
    if run.sheet:
        source = sheets.read(call, run.sheet).version(run.version)
        kept = {name: getattr(source, name) for name in ("card", "choice", "idea", "prompt", "written_by", "added", "settings", "touched")}
        size = next((graph[drawing.size]["inputs"] for drawing in drawings(graph) if is_larger(run.graph, drawing.size)), {})
        kept["settings"] = {name: size[name] if name in ("width", "height") and name in size else value for name, value in source.settings.items()}
        sheet, version = run.sheet, sheets.add(call, run.sheet, source=source.id, **kept)
    else:
        sheet = sheets.new(call, call.say("doctor.sheet")).id
        version = sheets.add(call, sheet, card="", choice="")
    jobs.start(call, graph, sheet, version.id)
    return Done("drawn_again", next=Next("wait", {"id": sheet}, call.say("doctor.next.wait")), later="drawing", result={"sheet": sheet, "version": version.id})


def _is_over(around: Around, told: Trouble) -> bool:
    """A sheet keeps its trouble for good. What another check looks at itself, or what has been put right since, is not told again."""
    if told.code in ("pack_in_the_way", "answer_ended_comfy", "comfy_ended_in_pack"):
        return told.facts["pack"] not in around.packs or diary.doubts().get(told.facts.get("node", "")) == "sound"
    if told.code == "input_picture_gone":
        return (around.call.places.input / told.facts["file"]).exists()
    return told.code in _FOUND_ELSEWHERE


def last_run(around: Around) -> Run | None:
    """The newer one of what ComfyUI remembers and what lies on top of the desk."""
    return around.once("last_run", lambda: max(filter(None, (_from_history(around), _from_sheet(around))), key=lambda run: run.at, default=None))


def _from_history(around: Around) -> Run | None:
    if not around.running:
        return None
    try:
        entries = around.call.running().get("/history?max_items=1", timeout=5)
    except Refused:
        # A node left something there that ComfyUI cannot write down, and it refuses the whole list until it is started again.
        return None
    for entry in entries.values():
        graph = entry["prompt"][2]
        said = dict((entry.get("status") or {}).get("messages") or [])
        at = max((told.get("timestamp", 0) for told in said.values()), default=0) / 1000
        wrong = said.get("execution_error")
        failure = wrong and jobs.Failure(wrong.get("exception_type", ""), str(wrong.get("exception_message", "")).strip(), wrong.get("node_type", ""), "".join(wrong.get("traceback") or []), graph)
        return Run(graph, at, failure, *_place_of(around, graph))
    return None


def _from_sheet(around: Around) -> Run | None:
    call = around.call
    for paper in sheets.recent(call, 1):
        for version in reversed(paper.versions):
            graph = graph_of(around, paper.id, version)
            if graph:
                told = Trouble.again(version.trouble) if version.trouble else None
                changed = datetime.fromisoformat(version.made_at).timestamp() if version.made_at else 0
                return Run(graph, changed, sheet=paper.id, version=version.id, trouble=told)
    return None


def _place_of(around: Around, graph: Graph) -> tuple[str, str]:
    for paper in sheets.recent(around.call, 10):
        for version in reversed(paper.versions):
            if graph_of(around, paper.id, version) == graph:
                return paper.id, version.id
    return "", ""


def graph_of(around: Around, sheet: str, version: sheets.Version) -> Graph | None:
    try:
        return json.loads((around.call.places.data / "graphs" / sheet / f"{version.id}.json").read_text(encoding="utf-8"))["graph"]
    except (OSError, ValueError, KeyError):
        return graph_in(around.call.places.output / version.picture) if version.picture else None


def graph_in(picture: Path) -> Graph | None:
    """The graph ComfyUI wrote into a picture."""
    from PIL import Image

    try:
        with Image.open(picture) as opened:
            return json.loads(opened.info["prompt"])
    except (OSError, KeyError, ValueError):
        return None
