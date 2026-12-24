"""What data cannot say of ai-toolkit. It reads its orders from a small database, which is ours, and goes on by itself from the newest file it finds."""
from __future__ import annotations

import re
import sqlite3
import time
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import Plan, Seen, hearing

JOB = "underlight"
_SAVED = b"Saved optimizer to"
_TO_SAVE = 100
_KINDS_OF_JOB = ("diffusion_trainer", "ui_trainer")


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    process = files["config.yaml"]["config"]["process"][0]
    train = process["train"]
    if not plan.practice:
        process["type"] = _kind_of_job(Path(plan.source))
    if "ema_config" in train:
        train["ema_config"]["use_ema"] = True
    # Its other schedules break on a word they do not know, and there is none for a slow start.
    if warmup := train.pop("lr_scheduler_params", {}).get("num_warmup_steps"):
        if train.get("lr_scheduler", "constant").startswith("constant"):
            steps = round(warmup * plan.total) if warmup < 1 else round(warmup)
            train |= {"lr_scheduler": "constant_with_warmup", "lr_scheduler_params": {"num_warmup_steps": steps}}
    elif train.get("lr_scheduler") == "constant_with_warmup":
        # Without a number it takes a thousand steps, more than most trainings have.
        train["lr_scheduler"] = "constant"
    if _lacks_lion(plan):
        train.pop("optimizer", None)
    # A training that is only written down, to be taken elsewhere, has no folder yet.
    if plan.here and Path(plan.here).is_dir():
        _ready_to_ask(Path(plan.run) / "asks.db")
        _aside(Path(plan.here) / "style")
    return files


def leaves_out(plan: Plan) -> list[str]:
    slow = plan.values.get("warmup") and not plan.values.get("scheduler", "constant").startswith("constant")
    return [word for word, lost in (("warmup", slow), ("optimizer", _lacks_lion(plan))) if lost]


def _lacks_lion(plan: Plan) -> bool:
    """This optimizer comes from a package that its own list does not name. It looks for it only when model and pictures are ready, and ends there."""
    if plan.values.get("optimizer") != "lion" or plan.practice:
        return False
    near = Path(plan.python).parent
    return not any(any(folder.glob(shape)) for folder in (near, near.parent) for shape in ("Lib/site-packages/lion_pytorch", "lib/python3*/site-packages/lion_pytorch"))


def as_today(told: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Its window writes the pace of the average into every file, also when nothing is averaged. The older way to gather counts every batch as a step."""
    told, idle = dict(told), {}
    train = "config.process.0.train"
    if not told.pop(f"{train}.ema_config.use_ema", False) and f"{train}.ema_config.ema_decay" in told:
        idle["ema_decay"] = told.pop(f"{train}.ema_config.ema_decay")
    gather = told.get(f"{train}.gradient_accumulation_steps") or 1
    if gather >= 1:
        told.pop(f"{train}.gradient_accumulation_steps", None)
    if gather > 1:
        told[f"{train}.gradient_accumulation"] = gather
        for name in (f"{train}.steps", "config.process.0.save.save_every"):
            if told.get(name):
                told[name] /= gather
    return told, idle


def _kind_of_job(source: Path) -> str:
    try:
        said = (source / "extensions_built_in" / "sd_trainer" / "__init__.py").read_text(encoding="utf-8", errors="replace")
    except OSError:
        said = ""
    return next((kind for kind in _KINDS_OF_JOB if f'"{kind}"' in said or f"'{kind}'" in said), "sd_trainer" if said else _KINDS_OF_JOB[0])


def _ready_to_ask(place: Path) -> None:
    with closing(sqlite3.connect(place, timeout=30)) as asks, asks:
        asks.execute(
            "CREATE TABLE IF NOT EXISTS Job (id TEXT PRIMARY KEY, status TEXT DEFAULT 'queued', info TEXT DEFAULT '', step INTEGER DEFAULT 0, speed_string TEXT DEFAULT '', "
            "stop INTEGER DEFAULT 0, return_to_queue INTEGER DEFAULT 0, save_now INTEGER DEFAULT 0, sample_now INTEGER DEFAULT 0)"
        )
        asks.execute("INSERT OR REPLACE INTO Job (id) VALUES (?)", (JOB,))


def _aside(folder: Path) -> None:
    """It goes on from the newest file whose name begins with the training's, also from one that was cut off while it was written."""
    for file in folder.glob("style*.safetensors"):
        if not hearing.whole(file):
            file.replace(file.with_name(f"cut-{time.time_ns()}-{file.name}"))


def seen(plan: Plan, place: Path, part: int) -> Seen:
    heard = hearing.hear(plan, place, part)
    said = hearing.tail(hearing.log_of(place, part))
    step, path = max(heard.versions, default=(0, ""))
    error = "CUDA out of memory" if "OOM during training step 3 times" in said else heard.error or ("not a number" if _lost(said) else "")
    return replace(heard, resume=path, resume_step=step, error=error)


def _lost(said: str) -> bool:
    """It writes that the loss is no number, takes 0 instead and goes on, to an end that looks well. Five steps in a row do not come back.

    It draws its bar twice for a step, first with the new loss and then with the new number: what counts is the number, not the bar."""
    parts = re.split(r"\rstyle:[^\r\n]*?\| *(\d+)/\d+ \[[^\r\n]*?loss:", said)
    lost: dict[str, bool] = {}
    for before, step in zip(parts[::2], parts[1::2]):
        lost[step] = lost.get(step, False) or "loss is nan" in before
    return len(lost) > 5 and all(list(lost.values())[-6:-1])


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    """It has to have saved before it hears of the end: asked for both at once it ends without saving."""
    log = hearing.log_of(place, part)
    if hearing.hear(plan, place, part).phase != "training" or not _knows_how_to_save(Path(plan.source)):
        return False
    before = _count(log)
    asks = place / "run" / "asks.db"
    _ask(asks, "save_now")
    until = time.monotonic() + _TO_SAVE
    while _count(log) == before:
        if time.monotonic() > until:
            return False
        time.sleep(0.3)
    _ask(asks, "stop")
    return True


def _knows_how_to_save(source: Path) -> bool:
    try:
        return "save_now" in (source / "extensions_built_in" / "sd_trainer" / "DiffusionTrainer.py").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _ask(place: Path, what: str) -> None:
    with closing(sqlite3.connect(place, timeout=30)) as asks, asks:
        asks.execute(f"UPDATE Job SET {what} = 1 WHERE id = ?", (JOB,))


def _count(log: Path) -> int:
    try:
        return log.read_bytes().count(_SAVED)
    except OSError:
        return 0
