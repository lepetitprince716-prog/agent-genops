"""What data cannot say of DiffSynth-Studio: it looks at one picture after the other and counts those, and it ends when it has gone through its list."""
from __future__ import annotations

import re
from itertools import cycle, islice
from math import isfinite
from pathlib import Path
from typing import Any

from ....hub import places
from ...files import read_json, write_json
from .. import Plan, Seen, hearing

_SDXL = "stabilityai/stable-diffusion-xl-base-1.0"
_FROM_COMFY = ("vocab.json", "merges.txt")
_LOSS = re.compile(r"^\d+,loss,(\S+)\r?\n", re.M)


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    """The list has a row for every look at a picture, so going through it once is the whole training."""
    steps, together = plan.total - plan.begins, _together(plan)
    files["steps.json"] = {"steps": steps, "save_every": plan.save_every, "pictures_a_step": together}
    pictures = [{"image": file.name, "prompt": words.read_text(encoding="utf-8").strip()} for file in sorted(Path(plan.pictures).glob("*")) if (words := file.with_suffix(".txt")) != file and words.is_file()]
    files["pictures.jsonl"] = list(islice(cycle(pictures), steps * together))
    if plan.run and not plan.practice:
        # Beside the pictures, because these go along to another computer and stay there when it begins anew.
        _word_lists(Path(plan.pictures).parent / "models" / _SDXL)
    return files


def runs(plan: Plan, runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words, together, warmup = runs[-1]["words"], _together(plan), plan.values.get("warmup", 0)
    counted = {
        "--save_steps": plan.save_every * together, "--gradient_accumulation_steps": together, "--max_pixels": plan.values["resolution"] ** 2,
        "--warm_up_steps": max(0, round(warmup if warmup >= 1 else warmup * plan.total) - plan.begins),
    }
    for flag, number in counted.items():
        if flag in words:
            words[words.index(flag) + 1] = str(number)
    return runs


def _together(plan: Plan) -> int:
    """How many pictures make a step. It has no batches, and pictures that are gathered one by one come to the same."""
    return plan.values.get("batch", 1) * plan.values.get("gather", 1)


def _word_lists(there: Path) -> None:
    """It asks the internet for the word lists of the two text encoders. ComfyUI brings the same list, so it is laid where the trainer looks first. The two differ in what fills up a short text."""
    last = places.last_start()
    here = (last.places if last else places.guessed()).comfy / "comfy" / "sd1_tokenizer"
    if not all((here / name).is_file() for name in _FROM_COMFY):
        return
    for folder, filling in (("tokenizer", "<|endoftext|>"), ("tokenizer_2", "!")):
        (there / folder).mkdir(parents=True, exist_ok=True)
        for name in _FROM_COMFY:
            (there / folder / name).write_bytes((here / name).read_bytes())
        write_json(there / folder / "tokenizer_config.json", {"tokenizer_class": "CLIPTokenizer", "model_max_length": 77, "bos_token": "<|startoftext|>", "eos_token": "<|endoftext|>", "unk_token": "<|endoftext|>", "pad_token": filling})


def as_today(told: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """It counts the pixels of a whole picture, where we name one side."""
    return {**told, "max_pixels": round(told["max_pixels"] ** 0.5)} if "max_pixels" in told else told, {}


def seen(plan: Plan, place: Path, part: int) -> Seen:
    here, begins = place / "run" / f"part{part}", hearing.begun(place, part)
    if not (told := read_json(here / "steps.json")):
        return Seen()
    together = told["pictures_a_step"]
    bar = rf"\| *(\d+)/{told['steps'] * together} \[(?:[^\]\r\n]*, *([\d.]+)(s/it|it/s))?"
    done, pace, unit = (re.findall(bar, hearing.tail(hearing.log_of(place, part))) or [("0", "", "")])[-1]
    seconds = float(pace or 0) if unit != "it/s" else 1 / max(float(pace), 1e-9)
    versions = {begins + int(path.stem[5:]) // together: str(path) for path in (here / "style").glob("step-*.safetensors") if path.stem[5:].isdigit() and hearing.whole(path)}
    kept = max(versions, default=0)
    # Each is the loss of a single picture, which says little.
    losses = [float(loss) for loss in _LOSS.findall(hearing.tail(here / "style" / "loss.csv"))[-100:]]
    broken, losses = bool(losses) and not isfinite(losses[-1]), [loss for loss in losses if isfinite(loss)]
    return Seen(
        "training" if int(done) else "starting", max(begins + int(done) // together, kept), seconds * together, 0 if broken or not losses else sum(losses) / len(losses),
        tuple(sorted(versions.items())), (), versions.get(kept, ""), kept, "", "not a number" if broken else "",
    )
