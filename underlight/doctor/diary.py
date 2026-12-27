"""A note of how far ComfyUI's start got. Runs before the pack is a package, so it imports nothing of ours."""
from __future__ import annotations

import atexit
import json
import os
import re
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal, TypeVar

_SAID = (
    re.compile(r"Cannot import (?P<path>.+?) module for custom nodes: (?P<said>.*)"),
    re.compile(r"Failed to execute startup-script: (?P<path>.+?) / (?P<said>.*)"),
    re.compile(r"Error while calling comfy_entrypoint in (?P<path>.+?): (?P<said>.*)"),
)
T = TypeVar("T")
_writing, _looking = threading.Lock(), threading.Lock()
NOTE = Path(__file__).resolve().parents[1] / ".state" / "start.json"
AT_WORK = NOTE.with_name("at_work.json")
DOUBTS = NOTE.with_name("doubts.json")


@dataclass
class Start:
    """`loading` is the pack ComfyUI is busy with. `good` lists the packs of the last start that ended well.
    `failed` holds what ComfyUI said about each pack it could not load. `broke` is the error that ended ComfyUI once it was up, and the
    node behind it where that is certain. `before` is the run before this one, in the form of `run`."""

    pid: int = 0
    began: float = 0
    state: Literal["starting", "up", "ended"] = "starting"
    loading: str = ""
    since: float = 0
    folders: list[str] = field(default_factory=list)
    good: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    broke: dict[str, str] = field(default_factory=dict)
    before: dict[str, Any] = field(default_factory=dict)


def run(start: Start) -> dict[str, Any]:
    """What is known of a ComfyUI that was up: when it began, the error that ended it, and the nodes that were at work at the last moment."""
    try:
        seen = json.loads(AT_WORK.read_bytes().split(b"\n")[0])
    except (OSError, ValueError):
        seen = {}
    return {"began": start.began, "broke": start.broke, "at_work": seen["nodes"] if seen.get("pid") == start.pid else []}


def doubts() -> dict[str, str]:
    """The nodes that were at work when ComfyUI ended, and what became of each: `any` run or only one that a `page` follows proves it sound, `sound` when that has happened."""
    try:
        return dict(json.loads(DOUBTS.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return {}


def read() -> Start | None:
    try:
        return Start(**json.loads(_patiently(lambda: NOTE.read_text(encoding="utf-8"))))
    except (OSError, ValueError, TypeError):
        return None


def packs(folders: list[str]) -> dict[str, Path]:
    """What ComfyUI would load from these folders, by the name it has there."""
    found = {}
    for folder in map(Path, folders):
        if folder.is_dir():
            for path in sorted(folder.iterdir()):
                hidden = path.name.startswith((".", "__")) or path.name.endswith(".disabled")
                if not hidden and (path.is_dir() or path.suffix == ".py"):
                    found[path.name] = path
    return found


def begin() -> None:
    import folder_paths

    before = read()
    start = Start(pid=os.getpid(), began=time.time(), since=time.time(), folders=folder_paths.get_folder_paths("custom_nodes"), good=before.good if before else [])
    if before:
        start.before = run(before) if before.state == "up" else before.before
    write(start)
    _hear_who_comes(start)
    follower = threading.Thread(target=_follow, args=(start,), name="underlight start diary", daemon=True)
    follower.start()
    atexit.register(_ended, start, follower)


def _hear_who_comes(start: Start) -> None:
    """A pack that ends the process at once leaves no time to look, so it is written down before its first line runs."""
    roots = tuple(folder.rstrip("\\/") + os.sep for folder in start.folders)

    def hear(event: str, facts: tuple[Any, ...]) -> None:
        if start.state != "starting" or event != "exec" or not str(file := getattr(facts[0], "co_filename", "")).startswith(roots):
            return
        root = next(root for root in roots if file.startswith(root))
        with _looking:  # whoever writes the name down has to be through with it
            known = start.loading
        if file[len(root):].split(os.sep)[0].removesuffix(".py") != known:
            _look(start)

    sys.addaudithook(hear)


def _follow(start: Start) -> None:
    while start.state == "starting":
        _look(start)
        _is_up(start)
        time.sleep(0.02)


def _is_up(start: Start) -> bool:
    server = getattr(getattr(sys.modules.get("server"), "PromptServer", None), "instance", None)
    if not hasattr(server, "port"):
        return False
    _hear(start)
    start.state, start.loading, start.good = "up", "", list(packs(start.folders))
    write(start)
    return True


def _ended(start: Start, follower: threading.Thread) -> None:
    # A ComfyUI that is closed right after it came up did start, even if the thread had no time to say so.
    if start.state != "starting":
        follower.join(2)
    elif not _is_up(start):
        _look(start)
        start.state = "ended"
        write(start)


def _look(start: Start) -> None:
    with _looking:
        loading = _entered(start)
        _hear(start)
        if loading in start.failed or loading in _through():
            loading = ""
        if loading != start.loading:
            start.loading, start.since = loading, time.time()
            write(start)


def _entered(start: Start) -> str:
    # ComfyUI enters a pack in sys.modules under its path before running it, with "." written as "_x_".
    roots = {folder.replace(".", "_x_").rstrip("\\/") + os.sep: folder for folder in start.folders}
    for name in reversed(list(sys.modules)):
        root = next((r for r in roots if name.startswith(r)), None)
        if root:
            return name[len(root):].split(os.sep)[0].split(".")[0].replace("_x_", ".")
    return ""


def _through() -> set[str]:
    return {Path(name).name for name in list(getattr(sys.modules.get("nodes"), "LOADED_MODULE_DIRS", {}))}


def _hear(start: Start) -> None:
    # ComfyUI keeps its last 300 pieces of log only, so they are read while it starts.
    logger = sys.modules.get("app.logger")
    pieces = [piece["m"] for piece in list(getattr(logger, "logs", None) or ())]
    for line in "".join(pieces).splitlines():
        for pattern in _SAID:
            if found := pattern.search(line):
                for folder in start.folders:
                    if found["path"].startswith(folder):
                        start.failed[found["path"][len(folder):].strip("\\/").replace("\\", "/").split("/")[0]] = re.sub(r"\x1b\[\d*m", "", found["said"])[:300]


def write(start: Start) -> None:
    # The thread that follows the start and the end of the process may both write.
    with _writing:
        try:
            NOTE.parent.mkdir(exist_ok=True)
            draft = NOTE.with_name(f"start.{os.getpid()}.new")
            draft.write_text(json.dumps(asdict(start), ensure_ascii=False, indent=1), encoding="utf-8")
            _patiently(lambda: os.replace(draft, NOTE))
        except OSError:
            pass


def _patiently(act: Callable[[], T]) -> T:
    """Windows refuses a file for a moment while another program has it open."""
    for _ in range(50):
        try:
            return act()
        except PermissionError:
            time.sleep(0.02)
    return act()
