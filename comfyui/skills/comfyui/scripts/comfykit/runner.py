# SPDX-License-Identifier: Apache-2.0
"""Submit a graph, wait for it, download what it produced."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import explain, graph as graphlib
from .client import Client, ServerError

POLL_START = 0.5
POLL_MAX = 2.0
VANISHED_AFTER = 5  # consecutive polls with the job in neither queue nor history


class Busy(Exception):
    """The server is working on someone else's jobs."""


@dataclass
class JobResult:
    prompt_id: str | None
    seed: int | None
    seconds: float
    files: list[str] = field(default_factory=list)
    status: str = "ok"  # ok | cached | failed | invalid | timeout
    error: list[str] = field(default_factory=list)
    explanation: list[dict] = field(default_factory=list)
    fixes: list[str] = field(default_factory=list)


def queue_load(client: Client) -> tuple[int, int]:
    q = client.queue()
    return len(q.get("queue_running") or []), len(q.get("queue_pending") or [])


def ensure_idle(client: Client, wait_seconds: float = 0.0) -> None:
    deadline = time.monotonic() + wait_seconds
    while True:
        running, pending = queue_load(client)
        if running == 0 and pending == 0:
            return
        if time.monotonic() >= deadline:
            raise Busy(f"{running} running and {pending} pending job(s) on the server")
        time.sleep(3.0)


def _output_files(outputs: dict) -> list[dict]:
    files: list[dict] = []
    for node_out in (outputs or {}).values():
        if not isinstance(node_out, dict):
            continue
        for value in node_out.values():
            if isinstance(value, list):
                files.extend(x for x in value if isinstance(x, dict) and x.get("filename"))
    return files


def _fully_cached(item: dict, graph: dict) -> bool:
    for message in (item.get("status") or {}).get("messages") or []:
        if isinstance(message, list) and len(message) == 2 and message[0] == "execution_cached":
            cached = set(str(x) for x in (message[1] or {}).get("nodes") or [])
            return bool(cached) and set(graph) <= cached
    return False


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-") or "job"


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 10000):
        candidate = path.with_name(f"{path.stem}-{i}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"no free file name for {path}")


def run_once(
    client: Client,
    graph: dict,
    out_dir: Path,
    label: str,
    seed: int | None,
    timeout: float,
    log: Callable[[str], None] = lambda _m: None,
) -> JobResult:
    started = time.perf_counter()
    try:
        answer = client.submit(graph)
    except ServerError as exc:
        if exc.status == 400:
            lines, fixes = explain.validation_lines(exc.body)
            hits = explain.match("\n".join(lines))
            return JobResult(None, seed, 0.0, status="invalid", error=lines,
                             explanation=[h.entry for h in hits], fixes=fixes)
        raise
    prompt_id = answer.get("prompt_id")
    if not prompt_id:
        return JobResult(None, seed, 0.0, status="invalid", error=[f"server answered without a prompt_id: {answer}"])
    log(f"queued {prompt_id}")
    delay = POLL_START
    missing = 0
    while True:
        if time.perf_counter() - started > timeout:
            return JobResult(prompt_id, seed, time.perf_counter() - started, status="timeout",
                             error=[f"no result after {timeout:.0f} s; the job may still be running (comfy cancel stops it)"])
        time.sleep(delay)
        delay = min(POLL_MAX, delay * 1.5)
        history = client.history(prompt_id)
        item = history.get(prompt_id) if isinstance(history, dict) else None
        if item:
            status = item.get("status") or {}
            if status.get("status_str") == "error" or explain.error_text_from_history(item):
                text = explain.error_text_from_history(item) or "the job failed without an error message"
                hits = explain.match(text)
                return JobResult(prompt_id, seed, time.perf_counter() - started, status="failed",
                                 error=text.splitlines(), explanation=[h.entry for h in hits])
            if status.get("completed", True):
                break
        else:
            running = client.queue()
            ids = {str(entry[1]) for key in ("queue_running", "queue_pending")
                   for entry in running.get(key) or [] if isinstance(entry, list) and len(entry) > 1}
            missing = 0 if prompt_id in ids else missing + 1
            if missing >= VANISHED_AFTER:
                return JobResult(prompt_id, seed, time.perf_counter() - started, status="failed",
                                 error=["the job left the queue without a result (was the server restarted or the queue cleared?)"])
    seconds = time.perf_counter() - started
    result = JobResult(prompt_id, seed, seconds)
    if _fully_cached(item, graph):
        result.status = "cached"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = _safe_name(label) + (f"-{seed}" if seed is not None else "")
    for index, ref in enumerate(_output_files(item.get("outputs") or {}), start=1):
        data = client.view(ref["filename"], ref.get("subfolder", ""), ref.get("type", "output"))
        suffix = Path(ref["filename"]).suffix or ".bin"
        target = _unique(out_dir / f"{stem}-{index}{suffix}")
        target.write_bytes(data)
        result.files.append(str(target))
    return result


def _chain(graph: dict) -> list[str]:
    sampler = graphlib.main_sampler(graph)
    return graphlib.parameter_nodes(graph, sampler) if sampler else []


def seed_slots(graph: dict) -> list[tuple[str, str]]:
    """Where the main sampler chain's seed number can be set."""
    return graphlib.seed_inputs(graph, _chain(graph))


def seed_kept_by(graph: dict) -> str | None:
    """The node the sampler's seed comes from when that node also sets other inputs or computes its number."""
    return graphlib.linked_seed_source(graph, _chain(graph))


def seeds_for(graph: dict, seed: int | None, count: int) -> list[int | None]:
    """The seed of each job, counting up from `seed` or the workflow's own; all None when the workflow has no
    seed number that can be set, or when its own seed is negative (seed nodes read -1 as a random seed)."""
    slots = seed_slots(graph)
    if seed is None and slots:
        nid, name = slots[0]
        own = graph[nid]["inputs"][name]
        seed = own if own >= 0 else None
    if not slots or seed is None:
        return [None] * count
    return [seed + i for i in range(count)]


def estimate_minutes(first_seconds: float, remaining: int) -> float:
    return first_seconds * remaining / 60.0


def summarize(results: list[JobResult]) -> dict[str, Any]:
    ok = [r for r in results if r.status in ("ok", "cached")]
    files = [f for r in ok for f in r.files]
    return {
        "jobs": len(results),
        "ok": len(ok),
        "files": files,
        "seconds": [round(r.seconds, 2) for r in results],
    }
