"""What a trainer says while it works, from its own log and the files it leaves."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from ..files import read_json
from ..layers import header
from . import Seen, about

if TYPE_CHECKING:
    from . import Plan

_TAIL = 200_000
_DONE = r"[^\r\n]*?\|\s*(\d+)/(\d+)\s*\[(?:[^\]\r\n]*?,\s*([\d.]+)\s*(s/it|it/s))?"


def log_of(place: Path, part: int) -> Path:
    return place / "run" / f"part{part}" / "log.txt"


def tail(path: Path, most: int = _TAIL) -> str:
    try:
        with open(path, "rb") as file:
            file.seek(0, 2)
            file.seek(max(0, file.tell() - most))
            return file.read().decode("utf-8", "replace")
    except OSError:
        return ""


def begun(place: Path, part: int) -> int:
    """The step this start counts from."""
    return (read_json(place / "run" / f"part{part}" / "start.json") or {}).get("begins", 0)


def hear(plan: Plan, place: Path, part: int) -> Seen:
    told = about.read(plan.about)
    says, here = told.reports, place / "run" / ("all" if told.folder == "one" else f"part{part}")
    begins = begun(place, part) if told.goes_on and told.goes_on.counts_from == "zero" else 0
    said = tail(log_of(place, part))
    step, seconds = _bar(said, says.bar)
    loss, broken = _loss(said, says.loss)
    ended = "finished" if says.ended and says.ended in said else ""
    versions = {}
    for number, path in _numbered(here, says.versions, plan.look):
        if whole(path):
            versions[min(begins + number, plan.total)] = str(path)
    if says.last and (ended or not says.ended) and plan.total not in versions and whole(here / says.last):
        versions[plan.total] = str(here / says.last)
    kept = [(number, path) for number, path in _numbered(here, says.states, plan.look) if not says.states_whole or any(path.glob(says.states_whole))]
    kept_step, kept_path = max(kept, default=(0, ""))
    samples = tuple(sorted((begins + number, str(path)) for number, path in _numbered(here, says.samples, plan.look)))
    step = max([step, *(number for number, _ in kept)] + ([plan.total - begins] if ended or plan.total in versions else []))
    return Seen(
        "training" if step or seconds else "starting", min(begins + step, plan.total), seconds, loss, tuple(sorted(versions.items())), samples,
        str(kept_path), begins + kept_step if kept_path else 0, ended, "not a number" if broken else "",
    )


def _bar(said: str, name: str) -> tuple[int, float]:
    own = r"\{step\}" in (shape := re.escape(name))
    found = [*re.finditer(shape.replace(r"\{step\}", r"\s*(\d+)") if own else shape + _DONE, said)] if name else []
    if not found or own:
        return int(found[-1][1]) if found else 0, 0
    step, _, pace, unit = found[-1].groups()
    return int(step), (float(pace) if unit == "s/it" else 1 / float(pace)) if pace and float(pace) else 0


def _loss(said: str, pattern: str) -> tuple[float, bool]:
    """The last loss, and whether it stopped being a number."""
    if not pattern:
        return 0, False
    lost = max((found.start() for found in re.finditer(pattern.split("(")[0] + r"\s*[+-]?(?:nan|inf)\b", said, re.I)), default=-1)
    found = [*re.finditer(pattern, said)]
    try:
        return (float(found[-1][1]) if found else 0), lost > (found[-1].start() if found else -1)
    except ValueError:
        return 0, lost >= 0


def _numbered(here: Path, pattern: str, look: float) -> list[tuple[int, Path]]:
    """The files of a pattern with the step each one belongs to. `{epoch}` counts looks at all pictures."""
    if not pattern:
        return []
    unit = "epoch" if "{epoch}" in pattern else "step"
    parts = pattern.split("/")
    place = next((number for number, part in enumerate(parts) if f"{{{unit}}}" in part), len(parts) - 1)
    folder, name, inside = "/".join(parts[:place]), parts[place], "/".join(parts[place + 1:])
    before, _, after = name.partition(f"{{{unit}}}")
    shape = re.compile(re.escape(before) + r"[A-Za-z]*0*(\d+)" + re.escape(after).replace(r"\*", ".*"))
    try:
        found = [(int(hit[1]), path / inside) for path in (here / folder).iterdir() if (hit := shape.fullmatch(path.name))]
    except OSError:
        return []
    return sorted((round(number * look) if unit == "epoch" else number, path) for number, path in found)


def whole(path: Path) -> bool:
    """A safetensors file that is still being written, or was cut off, is shorter than its own header says."""
    try:
        there = path.stat()
        return path.suffix != ".safetensors" or _whole(path, there.st_size, there.st_mtime_ns)
    except OSError:
        return False


@lru_cache(maxsize=512)
def _whole(path: Path, size: int, changed: int) -> bool:
    try:
        return bool(header(path))
    except (OSError, ValueError):
        return False


# The kinds of trouble an AI can do something about, each with what trainers and PyTorch write when it happens.
_KINDS = {
    "training_main_memory_full": r"DefaultCPUAllocator: not enough memory|paging file is too small|os error 1455|^MemoryError|Unable to allocate .*(?:MiB|GiB)",
    "training_out_of_memory": r"CUDA out of memory|OOM during training step.*|OutOfMemoryError|CUDA error: out of memory|CUDA_ERROR_OUT_OF_MEMORY",
    "training_not_a_number": r"(?:loss|latents?)\S* (?:is|are|became|came out as) (?:nan|not finite)|NaN (?:loss|detected)|not a number",
    "training_word_unknown": r"unrecognized arguments: .*|invalid choice: .*|Invalid user config.*|unexpected keyword argument .*|extra keys not allowed.*",
    "training_base_unreadable": r"size mismatch for .*|Missing keys? in checkpoint.*|Unexpected keys? in checkpoint.*|Error\(s\) in loading state_dict.*|SafetensorError(?!.* serializing).*|HeaderTooLarge.*|MetadataIncompleteBuffer.*",
    "training_no_pictures_found": r"No data found.*|No training items.*|\b0 train images.*|no images? (?:were )?found.*|Expected images\b.*",
    "training_python_broken": r"ModuleNotFoundError: .*|ImportError: .*|No module named .*|DLL load failed.*|No Python at .*|Torch not compiled with CUDA.*|no kernel image is available.*|init_fs_encoding.*",
    "training_file_missing": r"FileNotFoundError: .*|No such file or directory.*|LocalEntryNotFoundError.*|OfflineModeIsEnabled.*|couldn't connect to 'https://huggingface.*|cannot find the (?:requested|path|file).*|\S+ not found\.$",
}
# Lines that say nothing of the end: progress, a package it goes on without, and what bitsandbytes writes at every start on many newer processors.
_BUSY = re.compile(r"\d+%\||\d+/\d+ \[|kernels-community|, continuing without ")


def wrong(said: str) -> tuple[str, str, str]:
    """The kind, the line that shows it, and the last telling lines. The last one that fits counts: what came earlier was survived."""
    lines = [line.strip() for line in said.replace("\r", "\n").splitlines() if line.strip()]
    lines = [line for line in lines if not _BUSY.search(line)][-80:]
    ends = "\n".join(lines[-6:])[-900:]
    for line in reversed(lines):
        for kind, shape in _KINDS.items():
            if found := re.search(shape, line, re.I):
                return kind, found[0][:300], ends
    return ("training_failed", lines[-1][:300], ends) if lines else ("training_silent", "", "")
