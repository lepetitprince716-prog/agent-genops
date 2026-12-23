from __future__ import annotations

import errno
import logging
import secrets
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from . import events
from .call import Call
from .sheets import stamp
from .troubles import Trouble

log = logging.getLogger("underlight")
_changed = threading.Condition()
_tasks: dict[str, Task] = {}
_stopping: set[str] = set()


@dataclass(frozen=True)
class Task:
    """Long work of our own beside the drawing: a download, a repair, a training run."""

    id: str
    kind: str
    facts: dict[str, Any] = field(default_factory=dict)
    state: Literal["running", "done", "failed", "stopped"] = "running"
    done: float = 0
    total: float = 0
    unit: Literal["bytes", "steps"] = "bytes"
    result: dict[str, Any] = field(default_factory=dict)
    trouble: dict[str, Any] | None = None
    made_at: str = ""

    def told(self) -> dict[str, Any]:
        return asdict(self)


class Stopped(Exception):
    pass


class Progress:
    """Handed to the work. Every report also asks whether the person pressed stop."""

    def __init__(self, task: str) -> None:
        self._task = task

    def ask(self) -> None:
        if self._task in _stopping:
            raise Stopped

    def at(self, done: float, total: float | None = None, **facts: Any) -> None:
        self.ask()
        known = _tasks[self._task]
        _set(replace(known, done=done, total=known.total if total is None else total, facts={**known.facts, **facts}))


def start(call: Call, kind: str, work: Callable[[Progress], dict[str, Any] | None], total: float = 0, unit: Literal["bytes", "steps"] = "bytes", **facts: Any) -> Task:
    task = Task(id=f"t-{secrets.token_hex(3)}", kind=kind, facts=facts, total=total, unit=unit, made_at=stamp())
    _set(task)
    threading.Thread(target=_run, args=(call, task.id, work), name=f"underlight {kind}", daemon=True).start()
    return task


def read(task: str) -> Task:
    if task not in _tasks:
        raise Trouble("unknown_task", given=task)
    return _tasks[task]


def recent(kind: str = "") -> list[Task]:
    return [task for task in reversed(list(_tasks.values())) if kind in ("", task.kind)]


def stop(task: str) -> None:
    if read(task).state == "running":
        _stopping.add(task)


def wait(task: str, seconds: float) -> Task:
    with _changed:
        _changed.wait_for(lambda: read(task).state != "running", seconds)
    return read(task)


def _run(call: Call, task: str, work: Callable[[Progress], dict[str, Any] | None]) -> None:
    try:
        result = work(Progress(task)) or {}
        if following := result.get("next"):
            result = {**result, "next": {"do": following.do, "with": following.given, "say": following.say}}
        _set(replace(_tasks[task], state="done", result=result, done=_tasks[task].total))
    except Stopped:
        _set(replace(_tasks[task], state="stopped"))
    except Trouble as trouble:
        _set(replace(_tasks[task], state="failed", trouble=trouble.told(call.language)))
    except Exception as error:
        log.exception("%s failed", _tasks[task].kind)
        trouble = _of_the_disk(error) or Trouble("our_fault", operation=_tasks[task].kind, detail=f"{type(error).__name__}: {error}")
        _set(replace(_tasks[task], state="failed", trouble=trouble.told(call.language)))
    finally:
        _stopping.discard(task)


def _of_the_disk(error: Exception) -> Trouble | None:
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return Trouble("drive_full")
    if isinstance(error, PermissionError) and error.filename:
        path = Path(error.filename)
        return Trouble("file_held", file=path.name, folder=str(path.parent))
    return None


def _set(task: Task) -> None:
    with _changed:
        _tasks[task.id] = task
        _changed.notify_all()
    events.tell("task", task=task.told())
