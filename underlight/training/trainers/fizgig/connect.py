"""What data cannot say of Fizgig: it counts in looks at all pictures, and one look may have another number of steps than ours."""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from ...files import write
from .. import Plan, Seen, hearing

_BAR = re.compile(r"steps:[^\r\n]*?\|\s*(\d+)/(\d+)\s*\[")
# Somebody who draws waits this long at most. A look that takes longer is given up, back to the last kept state.
_WORTH_WAITING = 25


def counts(total: int, save_every: int, look: float) -> tuple[int, int]:
    """How many looks in all, and after how many a version is kept."""
    all_of_them = max(1, round(total / look))
    return all_of_them, max(1, round(all_of_them * save_every / total))


def looks(plan: Plan) -> tuple[int, int]:
    return counts(plan.total, plan.save_every, plan.look)


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    if plan.shows:
        write(_prompts(plan), "".join(" ".join(show["prompt"].split()).lstrip("# ") + "\n" for show in plan.shows))
    return files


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
