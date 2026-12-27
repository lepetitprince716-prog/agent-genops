from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Any, Literal

from ..hub import Call, Repair, Trouble
from .around import Around

log = logging.getLogger("underlight")
Weight = Literal["shut", "stops", "spoils", "slows", "watch"]
Need = Literal["closed", "running", "free_card"]
_ORDER = ("shut", "stops", "spoils", "slows", "watch")
LONGEST = 6.5


@dataclass(frozen=True)
class Wrong:
    """One thing that is wrong. `about` tells two of the same kind apart: a file, a pack, a sheet."""

    trouble: Trouble
    weight: Weight
    about: str = ""

    @property
    def id(self) -> str:
        return f"{self.trouble.code}:{self.about}" if self.about else self.trouble.code


def mendable(code: str, weight: Weight, about: str = "", **facts: Any) -> Wrong:
    """A `Wrong` that has a function under `@mends(code)`."""
    return Wrong(Trouble(code, Repair("repair", {"id": f"{code}:{about}" if about else code}), **facts), weight, about)


@dataclass(frozen=True)
class Check:
    id: str
    needs: frozenset[Need]
    look: Callable[[Around], Iterable[Wrong]]


@dataclass(frozen=True)
class Looked:
    wrong: tuple[Wrong, ...]
    fine: tuple[str, ...]
    unknown: tuple[str, ...]
    by: dict[str, str]
    """Which check found what, by the id of a `Wrong`."""


_checks: dict[str, Check] = {}


def check(id: str, *needs: Need) -> Callable:
    """Add a check. It gets an `Around` and yields a `Wrong` for everything it finds. Its name is the text `doctor.check.<id>`."""

    def register(look: Callable[[Around], Iterable[Wrong]]) -> Callable[[Around], Iterable[Wrong]]:
        if id in _checks:
            raise ValueError(f"two checks are called {id}")
        _checks[id] = Check(id, frozenset(needs), look)
        return look

    return register


def look_over(call: Call, around: Around | None = None, seconds: float | None = None) -> Looked:
    """Every check that can run now, side by side. One that is late or fails is told as unknown, never as fine."""
    around = around or Around(call)
    until = time.monotonic() + (LONGEST if seconds is None else seconds)
    chosen = [c for c in _checks.values() if _possible(c, around)]
    pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="underlight check")
    running = {pool.submit(lambda c=c: list(c.look(around))): c for c in chosen}
    done, late = wait(running, max(until - time.monotonic(), 0))
    pool.shutdown(wait=False, cancel_futures=True)
    order = {c.id: n for n, c in enumerate(_checks.values())}
    wrong: list[tuple[int, Wrong]] = []
    fine, unknown = [], [running[one].id for one in late]
    for one in done:
        try:
            found = one.result()
        except Exception:
            log.exception("check %s failed", running[one].id)
            unknown.append(running[one].id)
            continue
        wrong += [(order[running[one].id], w) for w in found]
        if not found:
            fine.append(running[one].id)
    worst = sorted(wrong, key=lambda found: (_ORDER.index(found[1].weight), found[0], found[1].id))
    once: dict[str, Wrong] = {}
    for _, one in worst:
        once.setdefault(one.id, one)
    by = {w.id: running[one].id for one in done if one.exception() is None for w in one.result()}
    return Looked(tuple(once.values()), tuple(sorted(fine, key=order.get)), tuple(sorted(unknown, key=order.get)), by)


def _possible(one: Check, around: Around) -> bool:
    if "closed" in one.needs and around.running or "running" in one.needs and not around.running:
        return False
    return "free_card" not in one.needs or around.card_free
