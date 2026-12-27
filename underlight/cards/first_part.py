"""Runs the first nodes of a card's own graph, for a page that needs what they find before anything is drawn."""
from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from ..hub import Call, Refused, Trouble, jobs
from ..models import as_comfy_names, missing
from . import shelf
from .drawing import not_here

_asked: dict[Path, str] = {}
_one_at_a_time = threading.Lock()


def ready(call: Call, card_id: str, nodes: Sequence[str], values: dict[str, Any], kept: Path, seconds: float, gone: Callable[[], Trouble]) -> bool:
    """Whether the last of these nodes has written the file `kept`, which it is asked for when it is not there. False when that takes longer than `seconds`."""
    until = time.monotonic() + seconds
    while not kept.is_file():
        with _one_at_a_time:
            prompt = _asked.get(kept) or _asked.setdefault(kept, _ask(call, card_id, nodes, values))
        failed = _failed(call, prompt, gone)
        if failed and not kept.is_file():
            _asked.pop(kept, None)
            raise failed
        if time.monotonic() > until:
            if _taken_out(call, prompt):
                _asked.pop(kept, None)
            return False
        time.sleep(0.15)
    _asked.pop(kept, None)
    return True


def _ask(call: Call, card_id: str, nodes: Sequence[str], values: dict[str, Any]) -> str:
    card = shelf.card(card_id)
    choice = card.choices[0]
    if absent := missing(call, choice.model):
        raise not_here(call, choice, absent)
    graph = as_comfy_names(call, choice.model, card.graph(choice, values))
    prompt = str(uuid.uuid4())
    graph[nodes[-1]]["inputs"]["asked"] = prompt  # ComfyUI would answer a graph it knows from memory, and a file that was cleared away would stay away
    first = {name: graph[name] for name in nodes}
    try:
        call.running().post("/prompt", {"prompt": first, "prompt_id": prompt, "client_id": jobs.CLIENT}, timeout=40)
    except Refused as refused:
        raise jobs.explained(call, jobs.refusal(first, refused.body)) from None
    return prompt


def _taken_out(call: Call, prompt: str) -> bool:
    """Whether ComfyUI will not come to it any more: somebody cleared its queue. The next call asks for it again."""
    queue = call.running().get("/queue")
    return not any(entry[1] == prompt for name in ("queue_running", "queue_pending") for entry in queue[name])


def _failed(call: Call, prompt: str, gone: Callable[[], Trouble]) -> Trouble | None:
    """Why the file is not there although the work is over. While it goes on, nothing."""
    entry = call.running().get(f"/history/{prompt}").get(prompt)
    if entry is None:
        return None
    said = dict((entry.get("status") or {}).get("messages") or [])
    if error := said.get("execution_error"):
        return jobs.explained(call, jobs.Failure(error.get("exception_type", ""), str(error.get("exception_message", "")).strip(), error.get("node_type", ""), "".join(error.get("traceback") or [])))
    return gone()
