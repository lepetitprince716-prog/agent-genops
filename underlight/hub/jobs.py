from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from . import events, sheets
from .call import Call
from .comfy import Refused
from .troubles import Repair, Trouble

CLIENT = "underlight"
_changed = threading.Condition()
_running: dict[str, Job] = {}


@dataclass(frozen=True)
class Job:
    """A graph in ComfyUI's queue, and the version on a sheet that waits for its picture."""

    prompt: str
    call: Call
    sheet: str
    version: str
    graph: dict[str, Any] = field(default_factory=dict, repr=False)
    expected: float = 0
    started: float = 0
    steps: dict[str, float] = field(default_factory=dict)

    @property
    def share(self) -> float:
        return max(self.steps.values(), default=0.0)


@dataclass(frozen=True)
class Failure:
    """What ComfyUI said when it refused a graph or stopped drawing one."""

    kind: str
    message: str
    node: str = ""
    trace: str = ""
    graph: dict[str, Any] = field(default_factory=dict)


_explainers: list[Callable[[Call, Failure], Trouble | None]] = []


def explains(function: Callable[[Call, Failure], Trouble | None]) -> Callable[[Call, Failure], Trouble | None]:
    """Offer a function that knows what some failures mean. The first one with an answer is believed."""
    _explainers.append(function)
    return function


def explained(call: Call, failure: Failure) -> Trouble:
    known = next((trouble for function in _explainers if (trouble := function(call, failure))), None)
    if known:
        return known
    if failure.kind == "refused":
        return Trouble("graph_refused", Repair("check_computer"), detail=failure.message)
    return Trouble("drawing_failed", Repair("check_computer"), node=failure.node, detail=failure.message[:400])


def start(call: Call, graph: dict[str, Any], sheet: str, version: str, expected: float = 0, canvas: dict[str, Any] | None = None) -> None:
    extra = {"extra_pnginfo": {"workflow": canvas}} if canvas else {}
    try:
        answer = call.running().post("/prompt", {"prompt": graph, "client_id": CLIENT, "extra_data": extra})
    except Refused as refused:
        trouble = explained(call, Failure("refused", _reason(refused.body), graph=graph))
        sheets.change(call, sheet, version, state="failed", trouble=trouble.told(call.language))
        raise trouble from None
    with _changed:
        _running[answer["prompt_id"]] = Job(answer["prompt_id"], call, sheet, version, graph, expected)


def of(sheet: str) -> Job | None:
    return next((job for job in reversed(list(_running.values())) if job.sheet == sheet), None)


def wait(sheet: str, seconds: float) -> Job | None:
    """The sheet's job if it is still going after this long, or None once it is over."""
    until = time.monotonic() + seconds
    with _changed:
        while (job := of(sheet)) and (left := until - time.monotonic()) > 0:
            _changed.wait(left)
        return job


def hear(message: dict[str, Any]) -> None:
    kind, data = message.get("type"), message.get("data") or {}
    job = _running.get(data.get("prompt_id"))
    if job is None:
        return
    if kind == "execution_start":
        _set(replace(job, started=time.monotonic()))
        sheets.change(job.call, job.sheet, job.version, state="drawing")
    elif kind == "progress_state":
        steps = {name: node["value"] / node["max"] for name, node in data["nodes"].items() if node.get("max", 0) > 1}
        _set(replace(job, steps={**job.steps, **steps}))
        events.tell("progress", sheet=job.sheet, version=job.version, share=round(_running[job.prompt].share, 3))
    elif kind == "execution_success":
        _end(job, state="done", seconds=_since(job), **_picture(job))
    elif kind == "execution_interrupted":
        _end(job, state="stopped", seconds=_since(job))
    elif kind == "execution_error":
        failure = Failure(data.get("exception_type", ""), str(data.get("exception_message", "")).strip(), data.get("node_type", ""), "".join(data.get("traceback") or []), job.graph)
        trouble = explained(job.call, failure)
        _end(job, state="failed", seconds=_since(job), trouble=trouble.told(job.call.language))


def _picture(job: Job) -> dict[str, Any]:
    entry = job.call.running().get(f"/history/{job.prompt}")[job.prompt]
    for output in entry["outputs"].values():
        for item in output.get("images", []):
            if item["type"] == "output":
                return {"picture": "/".join(filter(None, (item["subfolder"].replace("\\", "/"), item["filename"])))}
    return {}


def _set(job: Job) -> None:
    with _changed:
        _running[job.prompt] = job


def _end(job: Job, **known: Any) -> None:
    sheets.change(job.call, job.sheet, job.version, **known)
    with _changed:
        _running.pop(job.prompt, None)
        _changed.notify_all()


def _since(job: Job) -> float:
    return round(time.monotonic() - job.started, 1) if job.started else 0


def _reason(body: Any) -> str:
    if not isinstance(body, dict):
        return str(body)
    details = [f"{node.get('class_type')}: {error.get('message')} {error.get('details', '')}".strip()
               for node in (body.get("node_errors") or {}).values() for error in node.get("errors", [])]
    return "; ".join(details) or str((body.get("error") or {}).get("message", body))
