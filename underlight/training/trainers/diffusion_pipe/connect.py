"""What data cannot say of diffusion-pipe: it puts everything into a folder named after the time it began, and is told to stop by a file in there."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from statistics import median
from typing import Any

from ...files import read_json, write
from .. import Plan, Seen, hearing, knowing

_STEP = re.compile(r"steps: (\d+) loss: ([-+.\w]+) .*?iter time \(s\): ([\d.]+)")

# A process of its own reads the pictures. When it or the trainer fails meanwhile, the other waits without end.
_DIED = re.compile(r"Process [\w-]+:\s*$(?=[\s\S]*^Traceback )|\[rank0\]: Traceback ", re.M)


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    settings, together = files["settings.toml"], plan.values.get("batch", 1) * plan.values.get("gather", 1)
    # It drops what does not fill a batch in each shape of picture. Every picture as often as a batch is large fills them all, and one round is then a step for each picture.
    files["data.toml"]["directory"][0]["num_repeats"] = together
    # The steps end it. A round that ended it first would leave the last version without its name.
    settings["epochs"] = plan.total // max(1, round(plan.look * together)) + 1
    if warmup := settings.get("warmup_steps"):
        settings["warmup_steps"] = round(warmup if warmup >= 1 else warmup * plan.total)
    if _too_old_for_lokr(plan):
        settings["adapter"]["type"] = "lora"
    if plan.resume:
        # Left by a version that was being written when the trainer was ended; it refuses to write over it.
        for half in Path(plan.resume).glob("step*/tmp"):
            shutil.rmtree(half, ignore_errors=True)
        # An order to stop that was never read would end it again after its first step.
        (Path(plan.resume) / "save_quit").unlink(missing_ok=True)
    return files


def leaves_out(plan: Plan) -> list[str]:
    # Moments drawn evenly have no middle to stray from: it reads the word and does nothing with it.
    even = plan.values.get("timesteps") == "uniform" and plan.values.get("timestep_scale", 1) != 1
    return ["network"] * _too_old_for_lokr(plan) + ["timestep_scale"] * even


def _too_old_for_lokr(plan: Plan) -> bool:
    """Before June 2026 it knew lora alone and ended at once over any other name."""
    said = knowing.words(Path(plan.source), [{"says": ["models/base.py"]}], "") if plan.values.get("network") == "lokr" else {}
    return bool(said) and "lokr" not in said


def _folder(place: Path, part: int) -> Path | None:
    """The one this start writes into: the one it goes on in, or the first that came after it."""
    start = place / "run" / f"part{part}" / "start.json"
    told = read_json(start)
    if not told:
        return None
    if told["resume"]:
        return Path(told["resume"])
    began = start.stat().st_mtime
    found = [path for path in (place / "run" / "all").glob("[0-9]*_*") if path.is_dir() and path.stat().st_mtime >= began - 1]
    return max(found, default=None)


def _state(folder: Path) -> int:
    """The step of the last state that was written to its end."""
    try:
        name = (folder / "latest").read_text(encoding="utf-8").strip()
    except OSError:
        return 0
    found = re.fullmatch(r"global_step(\d+)", name)
    return int(found[1]) if found and (folder / name).is_dir() else 0


def seen(plan: Plan, place: Path, part: int) -> Seen:
    said, folder = hearing.tail(hearing.log_of(place, part)), _folder(place, part)
    steps = [(int(step), loss, float(pace)) for step, loss, pace in _STEP.findall(said)]
    broken = bool(steps) and re.fullmatch(r"[-+]?(nan|inf)", steps[-1][1], re.I) is not None
    ended = "finished" if "TRAINING COMPLETE!" in said else "stopped" if "Manually quitting" in said else "failed" if not steps and _DIED.search(said) else ""
    versions, kept = {}, 0
    if folder:
        kept = _state(folder)
        for path in folder.glob("step*/*.safetensors"):
            if (number := path.parent.name[4:]).isdigit() and hearing.whole(path):
                versions[min(int(number), plan.total)] = str(path)
    return Seen(
        "training" if steps else "preparing" if "caching " in said else "starting",
        min(max([steps[-1][0] if steps else 0, kept, *versions]), plan.total),
        median(pace for *_, pace in steps[-20:]) if steps else 0, 0 if broken or not steps else float(steps[-1][1]),
        tuple(sorted(versions.items())), (), str(folder) if kept else "", kept, ended, "not a number" if broken else "",
    )


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    folder = _folder(place, part)
    if folder is None or seen(plan, place, part).phase != "training":
        return False
    write(folder / "save_quit", "")
    return True
