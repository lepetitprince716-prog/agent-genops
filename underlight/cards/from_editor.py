from __future__ import annotations

import logging
import sys
import threading
import time
import uuid
from copy import deepcopy
from dataclasses import replace
from itertools import count
from typing import Any

from ..hub import Call, Trouble, jobs, sheets, texts, turned
from ..words import BY, PLAIN, as_drawn, bare, named
from . import foreign, holding, shelf, takes, timing
from .foreign import REFUSED
from .laying import in_order

log = logging.getLogger("underlight")
_EVERY = 0.4
_ARRIVES_WITHIN = 20
_FILES = {"LoadImage": "image", "LoadVideo": "file"}


def listen(call: Call) -> None:
    """A sheet that is run from ComfyUI's editor gets its picture as a new version, like one drawn from the page."""
    server = sys.modules["server"].PromptServer.instance

    def seen(asked: dict[str, Any]) -> dict[str, Any]:
        workflow = ((asked.get("extra_data") or {}).get("extra_pnginfo") or {}).get("workflow") or {}
        mark = (workflow.get("extra") or {}).get("underlight")
        if not mark or asked.get("client_id") == jobs.CLIENT:
            return asked
        ready = _with_what_lacks(replace(call, language=texts.nearest(mark.get("language") or call.language)), asked["prompt"])
        if ready != asked["prompt"] or mark.get("card") not in shelf.cards():
            return {**asked, "prompt": ready}
        asked = {**asked, "prompt_id": asked.get("prompt_id") or str(uuid.uuid4()), "prompt": in_order(asked["prompt"])}
        its = replace(call, language=texts.nearest(mark.get("language") or call.language))
        if (refused := _undressed(its, asked["prompt"], mark)) != asked["prompt"]:
            return {**asked, "prompt": refused}
        asked["prompt"] = _understood(_dressed(asked["prompt"], workflow, mark), mark)
        threading.Thread(target=_take_over, args=(its, asked["prompt_id"], *deepcopy((asked["prompt"], workflow)), _progress), name="underlight editor run", daemon=True).start()
        return asked

    server.add_on_prompt_handler(seen)


def _with_what_lacks(call: Call, graph: dict[str, Any]) -> dict[str, Any]:
    """Where no picture is chosen or nothing is written, ComfyUI refuses the job before it loads anything, and says what to do. An empty name of a file
    is its whole input folder to it, and it would begin. It repeats a name it does not find, so ours is the sentence."""
    nothing = {"", *(choice.lead.strip(" ,") for card in shelf.ours().values() for choice in card.choices)}

    def lacks(node: dict[str, Any]) -> dict[str, Any]:
        port, inputs = _FILES.get(node["class_type"], ""), node["inputs"]
        if port and isinstance(name := inputs.get(port), str) and not name.strip():
            return {port: call.say(f"cards.choose.{port}")}
        source = inputs.get("words") if node["class_type"] == PLAIN else None
        said = graph.get(source[0], {}).get("inputs", {}).get("value") if isinstance(source, list) else source
        return {"words": REFUSED + call.say("cards.nothing_written")} if isinstance(said, str) and said.strip(" ,\n") in nothing else {}

    return {id: {**node, "inputs": {**node["inputs"], **lacking}} if (lacking := lacks(node)) else node for id, node in graph.items()}


def _understood(graph: dict[str, Any], mark: dict[str, Any]) -> dict[str, Any]:
    """Words the model does not read are put into English on the way, as on every other door. Not on a sheet whose words the person rebuilt."""
    choice = next((choice for choice in shelf.card(mark["card"]).choices if choice.id == mark.get("choice")), None)
    said = next((id for id, name in mark.get("parts", {}).items() if name == "said"), "")
    words = read_back(shelf.card(mark["card"]), graph, mark)[0] if choice else ""
    if not words or graph.get(said, {}).get("class_type") != PLAIN:
        return graph
    by_hand = mark.get("written_by", "") in ("", BY)
    if foreign.surely_reads(choice, words):
        return graph
    return in_order(foreign.in_english(graph, words.removeprefix(choice.lead), choice.clothes and by_hand))


def _undressed(call: Call, graph: dict[str, Any], mark: dict[str, Any]) -> dict[str, Any]:
    """Children for whom nobody named clothes are not drawn by a model that leaves clothes out. ComfyUI refuses the job with our sentence."""
    card = shelf.card(mark["card"])
    choice = next((choice for choice in card.choices if choice.id == mark.get("choice")), None)
    words = read_back(card, graph, mark)[0] if choice else ""
    if not words or not foreign.leaves_undressed(choice, words, not named(words)):
        return graph
    why = {"words": REFUSED + call.say("trouble.clothes_not_named")}
    return {id: {**node, "inputs": {**node["inputs"], **why}} if node["class_type"] == PLAIN else node for id, node in graph.items()}


def _dressed(graph: dict[str, Any], workflow: dict[str, Any], mark: dict[str, Any]) -> dict[str, Any]:
    """The editor frames a sentence with what stood around the last one. What people wear is named anew for this one, in the graph and in the file alike."""
    card = shelf.card(mark["card"])
    choice = next((choice for choice in card.choices if choice.id == mark.get("choice")), None)
    words, idea = read_back(card, graph, mark)[0] if choice else "", str(mark.get("idea") or "").strip()
    if not choice or not choice.clothes or mark.get("written_by") or mark.get("wrote") or not words.startswith(choice.lead) or idea and idea not in words:
        return graph
    now = "\n".join(choice.lead + card.dressed(choice, bare(line.removeprefix(choice.lead))) for line in card.each(words))
    if now != words:
        by = mark.get("written_by", "")
        as_drawn(workflow, {words: now}, "")
        mark |= {"prompt": now, "written_by": by}
        graph = as_drawn(deepcopy(graph), {words: now}, "")
    return graph


def _take_over(call: Call, prompt: str, graph: dict[str, Any], workflow: dict[str, Any], progress: Any) -> None:
    try:
        if _arrived(call, prompt):
            version, paper = keep(call, graph, workflow["extra"]["underlight"])
            card = shelf.card(version.card)
            jobs.follow(call, prompt, graph, paper, version.id, timing.expected(call, card, card.choice(version.choice), version.settings), workflow)
            while any(job.prompt == prompt for job in jobs.on(paper)):
                time.sleep(_EVERY)
                jobs.hear({"type": "progress_state", "data": {"prompt_id": prompt, "nodes": progress(prompt)}})
                jobs.reconcile()
    except Exception:
        log.exception("a run from the editor could not be put on its sheet")


def _arrived(call: Call, prompt: str) -> bool:
    """ComfyUI may still refuse the graph after we saw it, and says so to the person itself."""
    until = time.monotonic() + _ARRIVES_WITHIN
    while time.monotonic() < until:
        queue = call.running().get("/queue")
        if any(entry[1] == prompt for name in ("queue_running", "queue_pending") for entry in queue[name]) or prompt in call.running().get(f"/history/{prompt}"):
            return True
        time.sleep(_EVERY)
    return False


def keep(call: Call, graph: dict[str, Any], mark: dict[str, Any]) -> tuple[sheets.Version, str]:
    """Write down what the editor sent as a version of the sheet it came from, or of a new one if that sheet is not here."""
    card = shelf.card(mark["card"])
    prompt, settings = read_back(card, graph, mark)
    said = prompt or takes.in_words(call, card.takes, settings)
    before = _before(call, mark)
    if mark.get("idea") and prompt and mark.get("prompt") == prompt:  # else somebody wrote into ComfyUI's own field
        by, same = mark.get("written_by", ""), before is not None and before.idea == mark["idea"]
        words = {"idea": mark["idea"], "prompt": prompt, "written_by": by, "wrote": mark.get("wrote", ""), "added": before.added if before and same and by else ""}
    elif before and before.prompt == prompt and (prompt or not said):
        words = {"idea": before.idea, "prompt": prompt, "written_by": before.written_by, "added": before.added}
    else:
        words = {"idea": said, "prompt": prompt}
    choice = card.choice(mark["choice"])
    since = before.turned if before else {}
    if before and before.choice == choice.id:
        was = {**before.settings, **before.given_back}
    else:  # laid for another model than the one that drew: `free` is what it was laid with when the person had turned nothing
        was = mark.get("free") or mark.get("settings", {})
    left_empty = {control.id: control.default for control in card.own_controls(choice) if control.above}
    was = {**left_empty, **card.spelled_out(was, choice), **mark.get("brought", {}), "model": before.choice if before else choice.id, **{name: its["to"] for name, its in since.items()}}
    changed = [name for name, value in {**settings, "model": choice.id}.items() if name != "seed" and was.get(name, value) != value]
    touched = tuple(name for name in holding.names(card, choice, [*(before.touched if before else ()), *turned.held(since), *changed]) if name in settings or name == "model")
    paper = mark["sheet"] if before else sheets.new(call, words["idea"], mark.get("sheet", "")).id
    version = sheets.add(call, paper, card=card.id, choice=choice.id, settings=settings, touched=touched, source=_source(card, before), **words)
    return version, paper


def read_back(card: shelf.Card, graph: dict[str, Any], mark: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The words and settings as they stand in the graph. What the person replaced by a wire keeps its last value."""
    running = {name: id for id, name in mark["parts"].items()}
    found: dict[str, Any] = {}
    for control, places in mark["recipe"].get("bind", {}).items():
        part, _, field = places[0].rpartition(".")
        value = graph.get(running.get(part, ""), {}).get("inputs", {}).get(field)
        if value is not None and not isinstance(value, list):
            found[control] = value
    choice = card.choice(mark["choice"])
    for name, places in card.recipe(choice)["bind"].items():
        # A sheet laid before the card had this dial still holds its value.
        part, _, field = places[0].rpartition(".")
        value = graph.get(running.get(part, ""), {}).get("inputs", {}).get(field)
        if name not in found and choice.dial(name) and value is not None and not isinstance(value, list):
            found[name] = value
    known = {control.id for control in card.controls if control.is_for(choice)} | {dial.id for dial in choice.dials}
    read = {name: value for name, value in found.items() if name in known}
    for control in card.own_controls(choice):
        if control.kind == "choice":
            fits = [option for option, values in control.options.items() if values and all(found.get(name) == value for name, value in values.items())]
            read.update({control.id: fits[0]} if fits else {})
    settings = {**card.spelled_out(mark.get("settings", {}), choice), **card.spelled_out(read, choice)}
    if settings.get("styles"):
        numbers = count(1)
        settings["styles"] = [{**style, "strength": _strength(graph, running.get(f"style_{next(numbers)}", ""), style)} if "strength" in style else style for style in settings["styles"]]
    settings |= takes.read_back(card.takes, found)
    return str(found.get("prompt", "")), card.said(settings)


def _strength(graph: dict[str, Any], node: str, style: dict[str, Any]) -> Any:
    found = graph.get(node, {}).get("inputs", {}).get("strength_model")
    return found if isinstance(found, (int, float)) else style.get("strength")


def _source(card: shelf.Card, before: sheets.Version | None) -> str:
    """A card that changes a picture starts from the same picture again, not from what it made of it."""
    if not before:
        return ""
    return before.source if before.card and takes.needs_sheet(card.takes) else before.id


def _before(call: Call, mark: dict[str, Any]) -> sheets.Version | None:
    try:
        return sheets.read(call, mark["sheet"]).version(mark["version"]) if mark.get("sheet") else None
    except Trouble:
        return None


def _progress(prompt: str) -> dict[str, Any]:
    from comfy_execution.progress import get_progress_state

    state = get_progress_state()
    return {name: dict(node) for name, node in dict(state.nodes).items()} if state.prompt_id == prompt else {}
