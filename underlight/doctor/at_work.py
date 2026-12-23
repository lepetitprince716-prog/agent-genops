"""Which node ComfyUI is working on, and what it was busy with when it ended itself. Runs only inside ComfyUI.

A process that breaks down writes nothing any more. So the node at work is written down before it begins, into a file that stays
open: what was handed to the system survives the process.
"""
from __future__ import annotations

import atexit
import faulthandler
import json
import os
import sys
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from . import diary

_prompts: OrderedDict[str, Any] = OrderedDict()
_now: dict[tuple[str, str], dict[str, str]] = {}


def begin() -> None:
    _quietly(_doubt)
    _watch_nodes()
    if hasattr(os, "register_at_fork"):
        # A copy of ComfyUI has ComfyUI's own frames. With all threads its cry gets another heading, and nobody takes it for ComfyUI's.
        os.register_at_fork(after_in_child=lambda: _quietly(lambda: faulthandler.enable(2, all_threads=True)))
    before = sys.excepthook

    def ended(kind: type[BaseException], error: BaseException, trace: Any) -> None:
        _quietly(lambda: _ends(error))
        before(kind, error, trace)

    sys.excepthook = ended
    # Some packs put a printer of their own in its place.
    atexit.register(lambda: _quietly(lambda: _ends(getattr(sys, "last_value", None))))


def home_of(node: str) -> str:
    """The folder of the pack a node comes from, empty for ComfyUI's own."""
    known = getattr(sys.modules.get("nodes"), "NODE_CLASS_MAPPINGS", {}).get(node)
    module = getattr(known, "RELATIVE_PYTHON_MODULE", "") or ""
    return module.partition(".")[2] if module.startswith("custom_nodes.") else ""


def sent_by(error: BaseException) -> tuple[str, str]:
    """The prompt and the place in it of the node whose message ComfyUI could not write down. Both empty when it was no node's."""
    trace = error.__traceback__
    while trace:
        given = trace.tb_frame.f_locals.get("data") if os.path.basename(trace.tb_frame.f_code.co_filename) == "server.py" else None
        if isinstance(given, dict) and (prompt := given.get("prompt_id")):
            several = given.get("nodes")
            nodes = [name for name, state in several.items() if not _can_be_written(state)] if isinstance(several, dict) else [given.get("node")]
            return (prompt, nodes[0]) if len(nodes) == 1 and nodes[0] else ("", "")
        trace = trace.tb_next
    return "", ""


class _Follower:
    """ComfyUI tells it about every node of one prompt. A mistake of ours in here would stop somebody's drawing."""

    name, enabled = "underlight", True

    def __init__(self, registry: Any) -> None:
        self.registry = registry

    def set_registry(self, registry: Any) -> None:
        self.registry = registry

    def start_handler(self, node_id: str, state: Any, prompt_id: str) -> None:
        _quietly(lambda: _change(lambda: _now.update({(prompt_id, node_id): _named(prompt_id, node_id)})))

    def finish_handler(self, node_id: str, state: Any, prompt_id: str) -> None:
        _quietly(lambda: _went_well(_now[prompt_id, node_id]["node"], self.registry) if (prompt_id, node_id) in _now else None)
        self.pending_handler(node_id, state, prompt_id)

    def pending_handler(self, node_id: str, state: Any, prompt_id: str) -> None:
        _quietly(lambda: _change(lambda: _now.pop((prompt_id, node_id), None)))

    def update_handler(self, *_: Any) -> None:
        pass

    def reset(self) -> None:
        _quietly(lambda: _change(lambda: [_now.pop(key) for key in list(_now) if key[0] == self.registry.prompt_id]))


def _watch_nodes() -> None:
    progress = sys.modules.get("comfy_execution.progress")
    if progress is None:
        return
    plain = progress.ProgressRegistry.__init__

    def made(self: Any, prompt_id: str, dynprompt: Any, *given: Any, **named: Any) -> None:
        plain(self, prompt_id, dynprompt, *given, **named)
        _prompts[prompt_id] = dynprompt
        while len(_prompts) > 8:
            _prompts.popitem(last=False)
        self.register_handler(_Follower(self))

    progress.ProgressRegistry.__init__ = made


def _named(prompt: str, node: str) -> dict[str, str]:
    kind = _prompts[prompt].get_node(node)["class_type"]
    return {"node": kind, "pack": home_of(kind)}


_file: Any = None


def _change(act: Callable[[], Any]) -> None:
    global _file
    act()
    if _file is None:
        diary.AT_WORK.parent.mkdir(exist_ok=True)
        _file = open(diary.AT_WORK, "wb", buffering=0)
    _file.seek(0)
    # One line, and only the first one counts: an older, longer one may show behind it.
    _file.write(json.dumps({"pid": os.getpid(), "nodes": list(_now.values())}).encode() + b"\n")


def _doubt() -> None:
    """Whatever was at work when the ComfyUI before this one ended has to prove itself again."""
    before = (diary.read() or diary.Start()).before
    if not before:
        return
    broke = before["broke"].get("node", "")
    _keep({**diary.doubts(), **{one["node"]: "any" for one in before["at_work"]}, **({broke: "page"} if broke else {})})


def _went_well(node: str, registry: Any) -> None:
    doubt = diary.doubts().get(node)
    if doubt == "any" or doubt == "page" and _followed(registry):
        _keep({**diary.doubts(), node: "sound"})


def _followed(registry: Any) -> bool:
    """Whether a page gets the messages of this run. Without one ComfyUI writes none down, and a node whose answer ends it passes."""
    server = getattr(getattr(sys.modules.get("server"), "PromptServer", None), "instance", None)
    return (getattr(registry, "client_id", None) or getattr(server, "client_id", None)) in getattr(server, "sockets", {})


def _keep(doubts: dict[str, str]) -> None:
    draft = diary.DOUBTS.with_suffix(".new")
    draft.write_text(json.dumps(doubts), encoding="utf-8")
    os.replace(draft, diary.DOUBTS)


def _ends(error: BaseException | None) -> None:
    """Only what leaves ComfyUI's main program ends it. Python also calls the hook for mistakes that a library merely prints."""
    trace = error.__traceback__ if error else None
    if trace is None or isinstance(error, (KeyboardInterrupt, SystemExit)) or threading.current_thread() is not threading.main_thread():
        return
    if trace.tb_frame.f_globals.get("__name__") != "__main__" or trace.tb_frame.f_code.co_name != "<module>":
        return
    if (note := diary.read()) is None or note.pid != os.getpid() or note.broke:
        return
    prompt, node = sent_by(error)
    note.broke = {"said": f"{type(error).__name__}: {error}"[:300], **(_named(prompt, node) if prompt in _prompts else {})}
    diary.write(note)


def _can_be_written(value: Any) -> bool:
    try:
        json.dumps(value)
        return True
    except (TypeError, ValueError):
        return False


def _quietly(act: Callable[[], Any]) -> None:
    try:
        act()
    except Exception:
        pass
