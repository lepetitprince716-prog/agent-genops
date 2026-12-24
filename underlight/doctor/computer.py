"""The graphics card, its driver, the memory, and whether ComfyUI's own files are whole."""
from __future__ import annotations

import csv
import io
from collections import Counter
import re
from collections.abc import Iterator
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from .. import machine
from ..hub import Repair, Trouble, paths
from .around import Around
from .checks import Wrong, check
from .mending import Done, mends

_OLDEST_COMFY = (0, 46)
_CODE = (".dll", ".pyd", ".so", ".exe")
_LONGEST_LIST = 20_000_000


@check("card")
def card(around: Around) -> Iterator[Wrong]:
    seen = around.computer.graphics
    if isinstance(seen, machine.Unknown):
        yield Wrong(Trouble("card_does_not_answer", said=seen.reason), "stops")
        return
    cards = [g for g in seen.gpus if g.vendor == "nvidia"]
    if not cards:
        yield Wrong(Trouble("no_nvidia_card"), "slows")
        return
    if seen.problems:
        yield Wrong(Trouble("card_does_not_answer", said="; ".join(seen.problems)), "stops")
        return
    build = around.engine.torch.partition("+")[2]
    if build == "cpu":
        yield Wrong(Trouble("torch_without_card", card=cards[0].name), "slows")
        return
    if around.last and "--cpu" in around.last.arguments:
        yield Wrong(Trouble("draws_on_processor", card=cards[0].name, how=_with_card(around)), "slows")
        return
    builds = cards[0].torch_builds
    if isinstance(builds, machine.Unknown) or not build.startswith("cu"):
        return
    ours = next((b for b in builds if b.tag == build), None)
    if ours is None:
        if build not in machine.KNOWN_BUILDS:  # PyTorch has more builds than the table
            return
        yield Wrong(Trouble("card_not_supported", card=cards[0].name, build=build), "stops")
    elif ours.driver_ok is False:
        yield Wrong(Trouble("driver_too_old", have=str(cards[0].driver_version), needs=ours.needs_driver), "stops")


def _with_card(around: Around) -> dict[str, Any]:
    """The file that starts ComfyUI with the card, by its name where it lies there."""
    comfy = around.call.places.comfy
    file = next((path.name for folder in (comfy.parent, comfy) for path in sorted(folder.glob("run_nvidia*.bat"))), "")
    return {"text": "doctor.with_card.file", "file": file} if file else {"text": "doctor.with_card.word"}


def _held() -> dict[str, Any]:
    """Who holds the most memory, so that the person knows what to close."""
    held: Counter[str] = Counter()
    if find_spec("psutil"):
        import psutil

        for process in psutil.process_iter(["name", "memory_info"]):
            if process.info["memory_info"]:
                held[(process.info["name"] or "?").removesuffix(".exe")] += process.info["memory_info"].rss
    large = [f"{name} {size / 1024 ** 3:.0f} GB" for name, size in held.most_common(3) if size > 1024 ** 3]
    return {"text": "doctor.memory.held", "by": ", ".join(large)} if large else {"text": "doctor.memory.close"}


@check("memory")
def memory(around: Around) -> Iterator[Wrong]:
    seen = around.computer.memory
    if isinstance(seen, machine.Unknown):
        return
    ram, page = seen.ram_total_mb / 1024, seen.page_file
    if not isinstance(page, machine.Unknown):
        if page.managed_by == "off" and ram < 60:
            yield Wrong(Trouble("no_page_file", memory=f"{ram:.0f} GB"), "spoils")
        elif page.managed_by == "user" and isinstance(page.size_mb, int) and ram + page.size_mb / 1024 < 40:
            yield Wrong(Trouble("small_page_file", size=f"{page.size_mb / 1024:.0f} GB"), "watch")
    if isinstance(seen.commit_free_mb, int) and seen.commit_free_mb < 4096:
        yield Wrong(Trouble("memory_nearly_full", *((Repair("repair", {"id": "memory_nearly_full"}),) if around.running else ()), free=f"{seen.commit_free_mb / 1024:.1f} GB", what=_held()), "spoils")


@mends("memory_nearly_full")
def let_go(around: Around, wrong: Wrong) -> Done:
    around.call.running().post("/free", {"unload_models": True, "free_memory": True})
    around.forget("computer")
    return Done("memory_freed")


@check("engine")
def engine(around: Around) -> Iterator[Wrong]:
    version = tuple(int(part) for part in re.findall(r"\d+", around.engine.comfy)[:2])
    if version and version < _OLDEST_COMFY:
        yield Wrong(Trouble("comfy_too_old", have=around.engine.comfy), "watch")
    site = around.engine.packages
    for record in site.glob("*.dist-info/RECORD") if site else ():
        gone = [name for name in _listed(record) if name.endswith(_CODE) and _is_gone(site / name)]
        if gone:
            package = record.parent.name.removesuffix(".dist-info")
            yield Wrong(Trouble("engine_file_gone", file=gone[0].rsplit("/", 1)[-1], count=str(len(gone)), package=package), "stops", package)


def _listed(record: Path) -> list[str]:
    """The files of an installed package that lie beside it. A list that cannot be read names none."""
    try:
        names = [row[0] for row in csv.reader(io.StringIO(machine.read_text(record, _LONGEST_LIST) or "", newline="")) if row]
    except csv.Error:
        return []
    return [name for name in names if name.isascii() and name.isprintable() and not paths.whole(name)]


def _is_gone(file: Path) -> bool:
    """Only what is certainly not there. A file that cannot be looked at may be whole."""
    try:
        file.stat()
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        pass
    return False
