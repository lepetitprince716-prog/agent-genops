"""ComfyUI does not start: which pack stops it, and how to get it going again."""
from __future__ import annotations

import os
import socket
import time
from collections.abc import Iterator
from urllib.parse import urlsplit

from ..hub import Next, Repair, Trouble, places
from . import aside, diary
from .around import Around
from .checks import Wrong, check, mendable
from .mending import Done, mends
from .process import process_began
from .try_start import Tried, try_start

PATIENCE = 60
LONGEST_REPAIR = 42


@check("start", "closed")
def start(around: Around) -> Iterator[Wrong]:
    seen, packs = around.start, around.packs
    if around.last is None or seen is None:
        return
    alive = _alive(seen.pid) and seen.state == "starting"
    if seen.state == "up":
        if fresh := [name for name in packs if name not in seen.good]:
            yield mendable("packs_not_tried", "watch", packs=", ".join(fresh))
    elif alive and time.time() - seen.since < PATIENCE:
        return
    elif pack := _named(packs, seen.loading):
        code = "pack_hangs_start" if alive else "pack_stops_start"
        yield mendable(code, "shut", pack, pack=pack)
    else:
        yield mendable("start_broke_off", "shut")


@check("port", "closed")
def port(around: Around) -> Iterator[Wrong]:
    if around.last is None or around.start and _alive(around.start.pid):
        return
    address = urlsplit(around.last.url)
    if _taken(address.hostname, address.port):
        yield mendable("port_taken", "shut", port=str(address.port))


@mends("pack_stops_start", "pack_hangs_start", "start_broke_off", "packs_not_tried")
def let_it_start(around: Around, wrong: Wrong) -> Done:
    """Tries the start, puts aside each pack that stops it, and tries again until it gets through."""
    until = time.monotonic() + LONGEST_REPAIR
    seen, off = around.start, []
    if seen and seen.state == "starting" and _alive(seen.pid):
        _close(seen.pid, seen.began)
    packs = dict(around.packs)
    with aside.changing(around.call, wrong.id) as hand:
        while True:
            tried = try_start(around.last, list(packs), max(until - time.monotonic(), 5))
            if tried.how == "starts":
                break
            if tried.pack not in packs or until - time.monotonic() < 3:
                raise _not_ours(tried)
            hand.off(packs.pop(tried.pack), ".disabled")
            off.append(tried)
    _note_good(list(packs))
    again = Next("open_desk", {}, around.call.say("doctor.next.open"))
    if not off:
        return Done("starts_anyway", next=again)
    return Done("start_without", {"packs": ", ".join(t.pack for t in off), "said": "; ".join(t.said for t in off) or "-"}, again)


@mends("port_taken")
def other_port(around: Around, wrong: Wrong) -> Done:
    last = around.last
    old = urlsplit(last.url)
    new = next(p for p in range(old.port + 1, old.port + 200) if not _taken(old.hostname, p))
    places.move_to(new)
    return Done("other_port", {"port": str(new)}, Next("open_desk", {}, around.call.say("doctor.next.open")))


def _not_ours(tried: Tried) -> Trouble:
    return Trouble("start_needs_help", Repair("check_computer", {"report": True}), said=tried.said or "-")


def _named(packs: dict, loading: str) -> str:
    return next((name for name in packs if name in (loading, loading + ".py")), "")


def _note_good(packs: list[str]) -> None:
    if note := diary.read():
        note.state, note.loading, note.good = "up", "", packs
        diary.write(note)


def _alive(pid: int) -> bool:
    return process_began(pid) is not None


def _close(pid: int, noted: float) -> None:
    # The number of a process that is gone may belong to another program by now; the time it began tells them apart.
    began = process_began(pid)
    if began is None or not began <= noted + 1 or noted - began > 300:
        return
    os.kill(pid, 15)
    for _ in range(50):
        if not _alive(pid):
            return
        time.sleep(0.1)


def _taken(host: str, port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex((host, port)) == 0
