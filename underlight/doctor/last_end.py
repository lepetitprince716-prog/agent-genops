"""ComfyUI ended itself while it was up, or broke down and its process stays."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..hub import Call, Comfy, Next, Repair, Trouble, jobs, places, settings, sheets
from ..setup import process_began, starting as window
from . import diary
from .around import Around
from .checks import Wrong, check
from .explaining import card_step, full_card, speaks_of_a_full_card
from .last_run import graph_of, last_run
from .mending import Done, mends
from .packs import out_of_use

# What taskkill, the task manager, Ctrl+C, a closed window and our own buttons leave behind.
_BY_HAND = {0, 1, 15, 130, 137, 143, 0xC000013A, 0xFFFFFFFF, -1, -2, -9, -15}
_telling: list[threading.Thread] = []
_CRY = re.compile(r"(?:Fatal Python error|Windows fatal exception): .*")


@dataclass(frozen=True)
class End:
    """`node`: the one at work then, which proves nothing against it. `pack`: the one whose code ended ComfyUI, empty where that is not certain.
    `sure`: it did so with what this node handed over."""

    said: Any = ""
    node: str = ""
    pack: str = ""
    sure: bool = False
    card: bool = False
    cry: str = ""

    def trouble(self, around: Around) -> Trouble:
        if self.card:
            return Trouble("card_full_ended", *(() if around.running else (Repair("open_desk"),)))
        if not self.pack:
            ways = (*(() if around.running else (Repair("open_desk"),)), Repair("check_computer", {"report": True}))
            return Trouble("comfy_ended_at", *ways, node=self.node, said=self.said) if self.node else Trouble("comfy_ended", *ways, said=self.said)
        code = "answer_ended_comfy" if self.sure else "comfy_ended_in_pack"
        return Trouble(code, out_of_use(around, code, self.pack), pack=self.pack, node=self.node, said=self.said)


@check("last_end")
def last_end(around: Around) -> Iterator[Wrong]:
    if around.last is None or around.start is None:
        return
    if not around.running:
        if window.broken_down(around.last):
            yield Wrong(Trouble("comfy_broke_and_stays", Repair("repair", {"id": "comfy_broke_and_stays"})), "shut")
            return
        elif around.start.state == "up" and (began := process_began(around.start.pid)) and abs(began - around.start.began) < 300:
            yield Wrong(Trouble("comfy_is_silent", Repair("open_desk")), "watch")
    end = ended(around)
    if end is None or _is_over(around, end):
        return
    yield Wrong(end.trouble(around), "watch" if around.running and not (end.pack or end.card) else "stops", end.pack)


@mends("comfy_broke_and_stays")
def end_and_start(around: Around, wrong: Wrong) -> Done:
    window.end_broken(around.last)
    window.begin(around.call)
    return Done("comfy_started_afresh", next=Next("open_desk", {}, around.call.say("doctor.next.open")), later="start")


def ended(around: Around) -> End | None:
    """How ComfyUI ended itself: this one while it is closed, the one before while it runs. None when it was closed, or when nothing says that it was not."""
    return around.once("ended", lambda: _ended(around))


def _ended(around: Around) -> End | None:
    start = around.start
    closed = start.state == "up" and not around.running
    run = diary.run(start) if closed else start.before
    if not run:
        return None
    if broke := run["broke"]:
        pack = broke.get("pack", "")
        return None if _put_aside(around, pack) else End(broke["said"], broke.get("node", ""), _here(around, pack), sure=bool(pack))
    seen = _window_of(around, run["began"], time.time() if closed else start.began)
    if seen is None:
        return None
    by_itself = seen.left is not None and seen.left not in _BY_HAND
    cry = window.last_cry(seen.text)
    if by_itself and not cry and (found := [*_CRY.finditer(seen.text)]):
        cry = seen.text[found[-1].start():]
    if not cry and not by_itself:
        return None
    if cry and speaks_of_a_full_card("".join(seen.text.split("Prompt executed in")[-2:])):
        return End(cry.splitlines()[0][:200], _only(run["at_work"]).get("node", ""), card=True, cry=cry)
    at = _only(run["at_work"])
    if at and _put_aside(around, at["pack"]):
        return None
    pack = _whose_code(around, cry) if at else ""
    return End(cry.splitlines()[0][:200] if cry else {"text": "doctor.left_with", "code": str(seen.left)}, at.get("node", ""), pack, cry=cry)


def _whose_code(around: Around, cry: str) -> str:
    """The pack whose code ComfyUI was running when it broke down. Only ComfyUI's own cry proves that: neither the node at work nor an exit code does.

    A pack that merely called ComfyUI, or was called on the way, is not named.
    """
    if not window.is_its_own(cry, around.last):
        return ""
    for file, _ in window.frames(cry):
        if found := re.search(r"[\\/]custom_nodes[\\/]([^\\/]+)", file):
            return _here(around, found[1])
        # Python's own modules stand there without their folder.
        path = Path(around.last.folder, file)
        if path.is_file() and path.is_relative_to(around.last.places.comfy) and "site-packages" not in path.parts:
            return ""
    return ""


def _window_of(around: Around, began: float, until: float) -> window.Window | None:
    """Our window's words about this run. Somebody may have started ComfyUI without our window since, or before."""
    log = window.log_file(around.last.places)
    for path in (log, Path(f"{log}.before")):
        if (seen := window.window(path)) and began <= seen.at <= until + 1:
            return seen
    return None


def _only(nodes: list[dict[str, str]]) -> dict[str, str]:
    return nodes[0] if len(nodes) == 1 else {}


def _here(around: Around, pack: str) -> str:
    return next((name for name in around.packs if name in (pack, f"{pack}.py")), "") if pack else ""


def _put_aside(around: Around, pack: str) -> bool:
    """Our own pack is not among `around.packs`, but it is here."""
    return bool(pack) and not {pack, f"{pack}.py"} & diary.packs(around.pack_folders).keys()


def _is_over(around: Around, end: End) -> bool:
    if around.running and diary.doubts().get(end.node) == "sound":
        return True
    run = last_run(around)
    if end.card and run and run.trouble and run.trouble.code.startswith("card_full_"):
        return True
    return not end.pack and around.running and run is not None and run.at > around.start.began and not (run.failure or run.trouble)


def tell_the_sheets() -> None:
    """The start of ComfyUI marks what was being drawn as lost, and drawing it again would end the same way. Where the reason is known, the sheet gets it."""
    here = places.inside()
    lost = _being_drawn(here)
    if lost:
        _telling.append(threading.Thread(target=_tell, args=(here, lost), name="underlight after a broken run", daemon=True))
        _telling[0].start()


def settled(seconds: float) -> None:
    """Wait until the sheets have their reason. ComfyUI answers a moment before that."""
    for thread in _telling:
        thread.join(min(seconds, 5))


def why_lost(call: Call, sheet: str = "") -> Trouble | None:
    """The same while ComfyUI is closed, for a full card. Without a sheet: whatever was being drawn."""
    if not any(sheet in ("", lost) for lost, _ in _being_drawn(call.places)):
        return None
    around = Around(call)
    end = ended(around)
    return end.trouble(around) if end and end.card else None


def _being_drawn(here: places.Places) -> list[tuple[str, str]]:
    try:
        noted = json.loads((here.data / "drawing.json").read_text(encoding="utf-8"))
        call = Call("en", "page", here, None)
        return [(sheet, version) for sheet, version in noted if sheets.read(call, sheet).version(version).state == "drawing"]
    except (OSError, ValueError, Trouble):
        return []


def _tell(here: places.Places, lost: list[tuple[str, str]], patience: float = 120) -> None:
    until = time.monotonic() + patience
    while (note := diary.read()) is None or note.pid != os.getpid() or note.state != "up":
        if time.monotonic() > until:
            return
        time.sleep(0.5)
    call = Call("en", "page", here, Comfy(places.last_start().url))
    around = Around(call)
    end = ended(around)
    if end is None or not (end.card or end.pack):
        return
    while lost and time.monotonic() < until:
        for sheet, version in [*lost]:
            told = sheets.read(call, sheet).version(version).trouble
            if told and told["code"] == "drawing_lost":
                trouble = _with_less(around, end, sheet, version) if end.card else end.trouble(around)
                sheets.change(call, sheet, version, trouble=trouble.told(settings.language(call)))
                lost.remove((sheet, version))
        time.sleep(0.5)


def _with_less(around: Around, end: End, sheet: str, version: str) -> Trouble:
    """The card is empty after the start, so freeing it and loading the same model again would lead to the same end."""
    step = card_step(end.node)
    if step == "loading" and jobs.less and (lighter := jobs.less.lighter(around.call, sheet, version, step)):
        return lighter
    return full_card(around, step, graph_of(around, sheet, sheets.read(around.call, sheet).version(version)), sheet, version)
