from __future__ import annotations

import logging
import sys
import threading
import time
import uuid
from dataclasses import replace
from typing import Any

from ..hub import Call, Trouble, jobs, sheets, texts
from . import shelf, takes, timing
from .laying import in_order

log = logging.getLogger("underlight")
_EVERY = 0.4
_ARRIVES_WITHIN = 20


def listen(call: Call) -> None:
    """A sheet that is run from ComfyUI's editor gets its picture as a new version, like one drawn from the page."""
    server = sys.modules["server"].PromptServer.instance

    def seen(asked: dict[str, Any]) -> dict[str, Any]:
        workflow = ((asked.get("extra_data") or {}).get("extra_pnginfo") or {}).get("workflow") or {}
        mark = (workflow.get("extra") or {}).get("underlight")
        if not mark or asked.get("client_id") == jobs.CLIENT or mark.get("card") not in shelf.cards():
            return asked
        asked = {**asked, "prompt_id": asked.get("prompt_id") or str(uuid.uuid4()), "prompt": in_order(asked["prompt"])}
        its = replace(call, language=texts.nearest(mark.get("language") or call.language))
        threading.Thread(target=_take_over, args=(its, asked["prompt_id"], asked["prompt"], workflow, _progress), name="underlight editor run", daemon=True).start()
        return asked

    server.add_on_prompt_handler(seen)


def _take_over(call: Call, prompt: str, graph: dict[str, Any], workflow: dict[str, Any], progress: Any) -> None:
    try:
        if _arrived(call, prompt):
            version, paper = keep(call, graph, workflow["extra"]["underlight"])
            jobs.follow(call, prompt, graph, paper, version.id, timing.expected(call, version.card, _choice(version), version.settings.get("pace", "")), workflow)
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
    if before and before.prompt == prompt and (prompt or not said):
        words = {"idea": before.idea, "prompt": prompt, "written_by": before.written_by, "added": before.added}
    else:
        words = {"idea": said, "prompt": prompt}
    was = {**(before.settings if before else mark.get("settings", {})), "model": before.choice if before else mark["choice"]}
    changed = [name for name, value in {**settings, "model": mark["choice"]}.items() if name != "seed" and was.get(name, value) != value]
    touched = tuple(dict.fromkeys([*(before.touched if before else ()), *changed]))
    paper = mark["sheet"] if before else sheets.new(call, said).id
    version = sheets.add(call, paper, card=card.id, choice=mark["choice"], settings=settings, touched=touched, source=_source(card, before), **words)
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
    settings = dict(mark.get("settings", {}))
    for control in card.controls:
        if control.kind == "choice":
            fits = [option for option, values in control.options.items() if values and all(found.get(name) == value for name, value in values.items())]
            settings.update({control.id: fits[0]} if fits else {})
        elif control.id in found:
            settings[control.id] = found[control.id]
    settings |= takes.read_back(card.takes, found)
    return str(found.get("prompt", "")), settings


def _source(card: shelf.Card, before: sheets.Version | None) -> str:
    """A card that changes a picture starts from the same picture again, not from what it made of it."""
    if not before:
        return ""
    return before.source if takes.needs_sheet(card.takes) else before.id


def _before(call: Call, mark: dict[str, Any]) -> sheets.Version | None:
    try:
        return sheets.read(call, mark["sheet"]).version(mark["version"]) if mark.get("sheet") else None
    except Trouble:
        return None


def _choice(version: sheets.Version) -> shelf.Choice:
    return shelf.card(version.card).choice(version.choice).at(version.settings.get("pace", ""))


def _progress(prompt: str) -> dict[str, Any]:
    from comfy_execution.progress import get_progress_state

    state = get_progress_state()
    return {name: dict(node) for name, node in dict(state.nodes).items()} if state.prompt_id == prompt else {}
