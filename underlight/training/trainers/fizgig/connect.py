"""What data cannot say of Fizgig: it counts in looks at all pictures, and one look may have another number of steps than ours."""
from __future__ import annotations

import math
import os
import re
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

from ....hub import places
from ...files import write
from .. import Plan, Seen, hearing

_BAR = re.compile(r"steps:[^\r\n]*?\|\s*(\d+)/(\d+)\s*\[")
# Somebody who draws waits this long at most. A look that takes longer is given up, back to the last kept state.
_WORTH_WAITING = 25
# The presets of its window: names that its command line has in small letters, names that it has otherwise, what stands there when nothing special is asked, and switches that change nothing of the result.
_SAME = ("NETWORK_DIM", "NETWORK_ALPHA", "NETWORK_TYPE", "LEARNING_RATE", "OPTIMIZER_TYPE", "LR_SCHEDULER", "LR_WARMUP_STEPS", "CAPTION_DROPOUT", "MAX_TRAIN_EPOCHS", "SAVE_EVERY_N_EPOCHS", "BATCH_SIZE", "SEED")
_OTHERWISE = {"GRADIENT_ACCUMULATION": "gradient_accumulation_steps", "FAMILY_EMA": "ema_decay", "FAMILY_PRECISION": "precision", "BLOCKS_SWAP": "blocks_to_swap"}
_USUAL = {"MAX_GRAD_NORM": ("", "1", "1.0"), "STAGE_MP": ("", "off"), "CONTEXT_LORA_PATH": ("",)}
_ASIDE = ("SAVE_STATE", "SAVE_STATE_ON_TRAIN_END", "ENABLE_CACHE", "RECAPTION_REVISE", "FAMILY_FT_FUSED", "FAMILY_MP_FACECROPS_FIRST")
# The word lists that Anima needs, and the folders in which ComfyUI has the same ones.
_ANIMA = "models--circlestone-labs--Anima-Base-v1.0-Diffusers"
_FROM_COMFY = {**{f"tokenizer/{name}": "qwen25_tokenizer" for name in ("vocab.json", "merges.txt", "tokenizer_config.json")}, "t5_tokenizer/tokenizer.json": "t5_tokenizer"}


def counts(total: int, save_every: int, look: float) -> tuple[int, int]:
    """How many looks in all, and after how many a version is kept."""
    all_of_them = max(1, round(total / look))
    return all_of_them, max(1, round(all_of_them * save_every / total))


def looks(plan: Plan) -> tuple[int, int]:
    return counts(plan.total, plan.save_every, plan.look)


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    if plan.shows:
        write(_prompts(plan), "".join(" ".join(show["prompt"].split()).lstrip("# ") + "\n" for show in plan.shows))
    if plan.run and not plan.practice:
        _word_lists(plan, Path(plan.run) / "hub")
    return files


def _word_lists(plan: Plan, hub: Path) -> None:
    """It asks Hugging Face for the word lists of Anima, SDXL and MOSS-Image. ComfyUI brings those of Anima, the others lie in our folder. They are laid where the trainer looks first, and nothing goes online."""
    if folder := plan.files.get("folder"):
        for one in (Path(folder) / "hub").glob("models--*"):
            # Ours is the list of MOSS-Image-SFT. MOSS-Image-Base has the same one, and Fizgig asks for that.
            shutil.copytree(one, hub / one.name.replace("MOSS-Image-SFT", "MOSS-Image-Base"), dirs_exist_ok=True)
    if plan.base == "anima":
        last = places.last_start()
        comfy = (last.places if last else places.guessed()).comfy / "comfy" / "text_encoders"
        lists = {name: comfy / folder / name.split("/")[-1] for name, folder in _FROM_COMFY.items()}
        lists = lists if all(file.is_file() for file in lists.values()) else _fetched_before()
        for name, file in lists.items():
            (there := hub / _ANIMA / "snapshots" / "here" / name).parent.mkdir(parents=True, exist_ok=True)
            there.write_bytes(file.read_bytes())
        if lists:
            write(hub / _ANIMA / "refs" / "main", "here")


def _fetched_before() -> dict[str, Path]:
    """What Fizgig itself has laid into the cache of this computer."""
    cache = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub") / _ANIMA
    try:
        there = cache / "snapshots" / (cache / "refs" / "main").read_text(encoding="utf-8").strip()
    except OSError:
        return {}
    return {file.relative_to(there).as_posix(): file for name in ("tokenizer", "t5_tokenizer") for file in (there / name).glob("*") if file.is_file()}


def _prompts(plan: Plan) -> Path:
    return Path(plan.here) / "shows.txt"


def runs(plan: Plan, runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    all_of_them, apart = looks(plan)
    words = runs[-1]["words"]
    # A checkpoint of SDXL has everything in one file.
    one_file = plan.files.get("checkpoint", "").replace("\\", "/")
    given = {"{family}": "".join(_said(words, "--family")), **({"{vae}": one_file, "{text_encoder}": one_file} if one_file else {})}
    for run in runs[:-1]:
        run["words"] = [given.get(word, word) for word in run["words"]]
    _say(words, "--max_train_epochs", [str(all_of_them)])
    _say(words, "--save_every_n_epochs", [str(apart)])
    if warmup := plan.values.get("warmup"):
        _say(words, "--lr_warmup_steps", [str(round(warmup * plan.total if warmup < 1 else warmup))])
    _say(words, "--optimizer_args", [" ".join(plan.values.get("optimizer_args", ()))])
    # Left to itself it may take a base in four bits, and of that no block can wait in main memory.
    if _said(words, "--precision") == ["auto"] and _said(words, "--blocks_to_swap") not in ([], ["-1"]):
        _say(words, "--precision", ["int8"])
    if "--family_option" in words:
        first, *more = _said(words, "--family_option")
        _say(words, "--family_option", [first])
        words += [word for one in more for word in ("--family_option", one)]
    if plan.shows:
        words += _pictures(plan, apart)
    return runs


def as_today(told: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Its window saves a preset in capitals, with every choice as it reads there and with what other kinds of training need. Of that only a switch that is on is told."""
    if "NETWORK_DIM" not in told:
        return told, {}
    said = {name: (str(value).split("(")[0].lower().split() or [""])[-1] for name, value in told.items()}
    names = {name: name.lower() for name in _SAME} | _OTHERWISE
    idle = {name: told[name] for name in ("LEARNING_RATE", "LR_SCHEDULER", "LR_WARMUP_STEPS") if told.get("ADAPTIVE_LR") and said.get(name)}
    now = {theirs: "0" if said[name] == "off" else said[name] for name, theirs in names.items() if said.get(name) and name not in idle}
    now |= {name.lower(): told[name] for name in ("OPTIMIZER_ARGS", "ENABLE_BUCKET", "BUCKET_NO_UPSCALE") if said.get(name)}
    now["family_option"] = [f"{name.lower()}={said[f'SDXL_{name}']}" for name in ("MIN_SNR", "NOISE_OFFSET") if said.get(f"SDXL_{name}", "0") not in ("off", "0")]
    if size := said.get("DATASET_MEGAPIXELS"):
        now["resolution"] = round(math.sqrt(float(size) * 2**20))
    # What it may choose by itself is no value of ours.
    if now.get("precision") == "auto":
        now["squeeze"] = now.pop("precision")
    if now.get("blocks_to_swap") == "auto":
        now["blocks_to_swap"] = 0
    now |= {name: told[name] for name, usual in _USUAL.items() if said.get(name, "") not in usual}
    if now.get("network_type") == "lokr" and said.get("LOKR_FACTOR", "8") != "8":
        now["LOKR_FACTOR"] = told["LOKR_FACTOR"]
    return now | {name: True for name, value in told.items() if value is True and name not in _ASIDE and name.lower() not in now}, idle


def leaves_out(plan: Plan) -> list[str]:
    """Of a base in four bits no block waits in main memory, a LoKr there has one size, whatever the rank, and an optimizer that finds its own pace follows no schedule."""
    now = plan.values
    idle = ["blocks_out"] * (now.get("squeeze") == "nf4") + ["rank", "alpha"] * (now.get("network") == "lokr")
    if now.get("optimizer") in ("prodigy", "automagic"):
        idle += ["scheduler"] * (not now.get("scheduler", "constant").startswith("constant")) + ["warmup"]
    return [word for word in idle if now.get(word)]


def _said(words: list[str], flag: str) -> list[str]:
    after = words[words.index(flag) + 1:] if flag in words else []
    return after[: next((place for place, word in enumerate(after) if word.startswith("--")), len(after))]


def _say(words: list[str], flag: str, values: list[str]) -> None:
    if flag in words:
        place = words.index(flag) + 1
        words[place: place + len(_said(words, flag))] = values


def _pictures(plan: Plan, apart: int) -> list[str]:
    first = plan.shows[0]
    told = {"prompts": str(_prompts(plan)).replace("\\", "/"), "every_n_epochs": apart, "width": first["width"], "height": first["height"], "seed": first["seed"], "steps": first.get("sample_steps"), "cfg_scale": first.get("scale"), "negative": first.get("negative_prompt")}
    return [word for name, value in told.items() if value is not None for word in (f"--sample_{name}", str(value))] + ([] if plan.resume else ["--sample_at_first"])


def seen(plan: Plan, place: Path, part: int) -> Seen:
    # Its looks spread evenly over our steps, so that the last one ends where the plan ends.
    heard = hearing.hear(replace(plan, look=plan.total / looks(plan)[0]), place, part)
    done, whole = _bar(place, part)
    if not whole or heard.ended:
        return heard
    return replace(heard, step=max(round(done / whole * plan.total), heard.resume_step), seconds_per_step=heard.seconds_per_step * whole / plan.total)


def _bar(place: Path, part: int) -> tuple[int, int]:
    found = [*_BAR.finditer(hearing.tail(hearing.log_of(place, part)))]
    return (int(found[-1][1]), int(found[-1][2])) if found else (0, 0)


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    """It saves at the end of a look and not before. When that is near it is asked, otherwise the card is free at once."""
    now, (done, whole) = seen(plan, place, part), _bar(place, part)
    if not done or not now.seconds_per_step:
        return False
    look = whole / looks(plan)[0]
    if (look - done % look) * now.seconds_per_step * plan.total / whole > _WORTH_WAITING:
        return False
    write(place / "run" / f"part{part}" / ".pause_requested", "")
    return True
