"""ComfyUI does not start: which pack stops it, and how to get it going again."""
from __future__ import annotations

import errno
import os
import socket
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from ..hub import Next, Repair, Trouble, places
from ..setup.process import process_began
from . import aside, diary
from .around import Around
from .checks import Wrong, check, mendable
from .mending import Done, mends
from .try_start import Tried, try_start

PATIENCE = 60
NO_LONGER = 600
LONGEST_REPAIR = 42
SHORTEST_TRY = 5


@check("start", "closed")
def start(around: Around) -> Iterator[Wrong]:
    seen, packs = around.start, around.packs
    if around.last is None or seen is None:
        return
    alive = seen.state == "starting" and _same(seen.pid, seen.began)
    if seen.state == "up":
        if fresh := [name for name in packs if name not in seen.good]:
            yield mendable("packs_not_tried", "stops", packs=", ".join(fresh))
    elif alive and time.time() - seen.since < (PATIENCE if _named(packs, seen.loading) else NO_LONGER):
        yield Wrong(Trouble("start_goes_on", Repair("open_desk")), "watch")
    elif pack := _named(packs, seen.loading):
        code = "pack_hangs_start" if alive else "pack_stops_start"
        yield mendable(code, "shut", pack, pack=pack)
    else:
        yield mendable("start_broke_off", "shut")


@check("port", "closed")
def port(around: Around) -> Iterator[Wrong]:
    if around.last is None or around.start and _same(around.start.pid, around.start.began):
        return
    address = urlsplit(around.last.url)
    if _taken(address.hostname, address.port):
        yield mendable("port_taken", "shut", port=str(address.port))


@mends("pack_stops_start", "pack_hangs_start", "start_broke_off", "packs_not_tried")
def let_it_start(around: Around, wrong: Wrong) -> Done:
    """Tries the start without the packs that stop it, finding them one by one, and puts them aside once it gets through."""
    until = time.monotonic() + LONGEST_REPAIR
    seen, packs, guilty = around.start, dict(around.packs), {}
    waited = time.time() - seen.since if seen else 0
    if seen and seen.state == "starting":
        _close(seen.pid, seen.began)

    def attempt(names: list[str]) -> Tried:
        return try_start(around.last, names, max(until - time.monotonic(), SHORTEST_TRY))

    def without_the_guilty() -> Tried:
        while (tried := attempt([name for name in packs if name not in guilty])).how not in ("starts", "slow"):
            if tried.pack not in packs or tried.pack in guilty or until - time.monotonic() < 3:
                raise Trouble("start_needs_help", Repair("check_computer", {"report": True}), said=tried.said or "-")
            guilty[tried.pack] = tried.said
        return tried

    with ThreadPoolExecutor(1) as beside:
        suspect = wrong.about if wrong.about in packs else ""
        alone = beside.submit(attempt, [suspect]) if suspect else None
        if suspect:
            guilty[suspect] = ""
        tried = without_the_guilty()
        # The start may only have been slow, and somebody closed it: a pack is put aside for what it does, not for being the last one seen.
        if alone:
            seen_alone = alone.result()
            if seen_alone.pack == suspect and seen_alone.how in ("stops", "hangs"):
                guilty[suspect] = seen_alone.said
            elif seen_alone.how == "starts" or waited < NO_LONGER:
                del guilty[suspect]
                tried = without_the_guilty() if seen_alone.how == "starts" else seen_alone
    if tried.how == "slow" and not guilty:
        raise Trouble("start_is_slow", Repair("open_desk"))
    with aside.changing(around.call, wrong.id) as hand:
        for name in guilty:
            hand.off(packs[name], ".disabled")
    again = Next("open_desk", {}, around.call.say("doctor.next.open"))
    if tried.how == "slow":
        return Done("start_unwatched", {"packs": ", ".join(guilty)}, again, later="start")
    _note_good([name for name in packs if name not in guilty])
    if not guilty:
        return Done("starts_anyway", next=again)
    known = "; ".join(filter(None, guilty.values()))
    if not known:
        return Done("start_without_quiet", {"packs": ", ".join(guilty)}, again)
    return Done("start_without", {"packs": ", ".join(guilty), "said": known}, again)


@mends("port_taken")
def other_port(around: Around, wrong: Wrong) -> Done:
    last = around.last
    old = urlsplit(last.url)
    new = next(p for p in range(old.port + 1, old.port + 200) if not _taken(old.hostname, p))
    places.move_to(new)
    return Done("other_port", {"port": str(new)}, Next("open_desk", {}, around.call.say("doctor.next.open")))


def _named(packs: dict, loading: str) -> str:
    return next((name for name in packs if name in (loading, loading + ".py")), "")


def _note_good(packs: list[str]) -> None:
    if note := diary.read():
        note.state, note.loading, note.good = "up", "", packs
        diary.write(note)


def _alive(pid: int) -> bool:
    return process_began(pid) is not None


def _same(pid: int, noted: float) -> bool:
    # The number of a process that is gone may belong to another program by now; the time it began tells them apart.
    began = process_began(pid)
    return began is not None and (began == 0 or began <= noted + 1 and noted - began <= 300)


def _close(pid: int, noted: float) -> None:
    if not process_began(pid) or not _same(pid, noted):
        return
    os.kill(pid, 15)
    for _ in range(50):
        if not _alive(pid):
            return
        time.sleep(0.1)


def _taken(host: str, port: int) -> bool:
    """Asked by taking the port for a moment: a busy program may not answer a call."""
    with socket.socket() as probe:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError as error:
            return error.errno in (errno.EADDRINUSE, errno.EACCES)
        return False
