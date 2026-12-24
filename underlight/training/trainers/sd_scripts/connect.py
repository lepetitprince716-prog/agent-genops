"""What data cannot say of sd-scripts. From 0.13.0 on it keeps files on how it stands and takes orders; before that its log has to do."""
from __future__ import annotations

import math
import os
import re
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from ...files import link, read_json, write_json
from .. import Plan, Seen, about, hearing, knowing

_KINDS = {**dict.fromkeys(("standard", "anima", "flux1", "lumina", "hunyuanimage-2.1", "lora", "locon"), "lora"), "loha": "loha", "lokr": "lokr", "diag-oft": "oft", "oft": "oft"}
_COUNTS_WITH = {"shift": ("shift", "sigma", "truncated_logit_normal"), "timestep_scale": ("sigmoid", "shift", "flux_shift")}
# For these the window of kohya_ss tells its trainer nothing of the small filters, though it saves a rank for them.
_NO_SMALL_FILTERS = ("Standard", "Anima", "Flux1", "Flux1 OFT", "Lumina", "HunyuanImage-2.1", "LoRA-FA", "LyCORIS/iA3", "LyCORIS/Native Fine-Tuning")
# The window of kohya_ss shows these for one family of models only. What it shows for the other families begins with their name.
_FAMILIES = {
    "flux1": ("timestep_sampling", "discrete_flow_shift", "model_prediction_type", "guidance_scale", "model_type", "t5xxl_max_token_length", "train_blocks", "train_double_block_indices", "train_single_block_indices", "ggpo_beta", "ggpo_sigma"),
    "sd3": ("weighting_scheme", "logit_mean", "logit_std", "mode_scale", "t5xxl_dtype"),
    "anima": (), "lumina": (), "hunyuan": (), "sdxl": (),
}
# Where the newer window of kohya_ss stands before anything is moved. The first of a pair counts no more once the second is told.
_AT_REST = {"network_dim": 8, "network_alpha": 1, "unet_lr": 1e-4, "optimizer_type": "AdamW8bit", "lr_scheduler": "cosine", "mixed_precision": "fp16", "gradient_accumulation_steps": 1, "train_batch_size": 1, "resolution": "512,512", "max_train_steps": 1600, "save_every_n_epochs": 1}
_NOISE_AT_REST = {"timestep_sampling": "sigma", "discrete_flow_shift": 3.0, "sigmoid_scale": 1.0, "weighting_scheme": "logit_normal"}
_INSTEAD = {"max_train_steps": "max_train_epochs", "save_every_n_epochs": "save_every_n_steps", "train_batch_size": "dataset_config", "resolution": "dataset_config"}
_BEFORE = {"pretrained_model_name_or_path": "dit_path", "qwen3": "qwen3_path", "vae": "vae_path"}
_CLIPS = ("openai_clip-vit-large-patch14", "laion_CLIP-ViT-bigG-14-laion2B-39B-b160k")
_ENDED = {"finished": "finished", "stopped": "stopped", "failed": "failed", "interrupted": "stopped", "aborted": "failed"}


def prepare(plan: Plan, files: dict[str, Any]) -> dict[str, Any]:
    settings = files["settings.toml"]
    settings |= {"max_data_loader_n_workers": 0} if os.name == "nt" else {"max_data_loader_n_workers": 2, "persistent_data_loader_workers": True}
    if warmup := settings.get("lr_warmup_steps"):
        # A number with a point is taken for a share of the whole training.
        settings["lr_warmup_steps"] = warmup if warmup < 1 else int(warmup)
        if settings.get("lr_scheduler") == "constant":
            settings["lr_scheduler"] = "constant_with_warmup"
    own = settings.get("optimizer_args", [])
    if settings.get("optimizer_type") == "AdaFactor" and not any(text.startswith("relative_step") for text in own):
        # Left to itself it finds a pace of its own, throws our learning rate and schedule away and refuses to warm up.
        settings["optimizer_args"] = ["relative_step=False", "scale_parameter=False", *own]
    if "timestep_sampling" in settings:
        settings["timestep_sampling"] = _draws(plan)
        if plan.base == "moss" and settings["timestep_sampling"] != "shift" and "shift" not in plan.values:
            # The shift of our own belongs to that one way. The others would be moved by it too.
            settings.pop("discrete_flow_shift")
    _as_it_was_before(plan, settings)
    # Ours has the tokenizers beside it. Nobody's copy is online while it trains, so any other is given them.
    if tokenizers := Path(plan.source).parent / "tokenizers" if plan.ours and plan.base != "moss" else _tokenizers(plan):
        settings["tokenizer_cache_dir"] = str(tokenizers).replace("\\", "/")
    else:
        settings.pop("tokenizer_cache_dir")
    if plan.shows:
        write_json(Path(plan.here) / "shows.json", plan.shows)
        settings |= {"sample_prompts": f"{plan.here}/shows.json".replace("\\", "/"), "sample_every_n_steps": plan.save_every, "sample_at_first": not plan.resume}
    return files


def _tokenizers(plan: Plan) -> Path | None:
    """The one of MOSS-Image where it lies, or the two of SDXL as it lays them down itself. Where these are missing it breaks off, or takes every caption for an empty one and trains on."""
    if plan.base == "moss":
        return next((file.parent for file in Path(plan.files.get("folder", plan.run)).glob("hub/*/snapshots/*/tokenizer/tokenizer_config.json")), None)
    there = Path(plan.run) / "tokenizers"
    for name, inside in zip(_CLIPS, ("tokenizer", "tokenizer_2")) if "folder" in plan.files else ():
        for file in Path(plan.files["folder"]).glob(f"hub/*/snapshots/*/{inside}/*"):
            if not (there / name / file.name).is_file():
                link(file, there / name / file.name)
    return there if there.is_dir() else None


def leaves_out(plan: Plan) -> list[str]:
    """What it takes and then never looks at, because of another word. Its log says so of some of them."""
    way, free = _draws(plan), plan.values.get("optimizer") == "adamw_schedulefree"
    idle = {
        "scheduler": free and plan.values.get("scheduler", "constant") != "constant",
        "warmup": free and plan.values.get("warmup"),
        "timesteps": way != plan.values.get("timesteps", way),
        "weighting": way != "sigma" and plan.values.get("weighting") in ("logit_normal", "mode"),
        **{word: way not in ways and plan.values.get(word, 1) != 1 for word, ways in _COUNTS_WITH.items()},
    }
    return [word for word, so in idle.items() if so]


def _draws(plan: Plan) -> str:
    """The way this copy draws its steps. A name that came after it would be taken for `sigma`, without a word."""
    way = plan.values.get("timesteps", "shift" if plan.base == "moss" else "sigmoid")
    known = knowing.words(Path(plan.source), [{"follows": "{program}"}], about.read(plan.about).bases[plan.base].program).get("timestep_sampling")
    return way if known is None or not known.choices or way in known.choices else "sigmoid"


def _as_it_was_before(plan: Plan, settings: dict[str, Any]) -> None:
    """Somebody taught a copy Anima before sd-scripts itself learned it. That one has names of its own for the files, and trains the modulation as well unless told not to."""
    program = about.read(plan.about).bases[plan.base].program
    if not plan.practice and "qwen3_path" in knowing.words(Path(plan.source), [{"follows": program}], program):
        settings |= {its: settings.pop(name) for name, its in _BEFORE.items()}
        settings["network_args"] = [*settings.get("network_args", []), "mod_dim=0"]


def as_today(told: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The window of kohya_ss saves everything it shows, also what the chosen kind has no use for. LyCORIS is one program with many kinds."""
    told, idle = _filled(_from_tables(told)), {}
    where = {name.split(".")[-1]: name for name in told}
    arguments = told.get(where.get("network_args", ""), [])
    arguments = arguments.split() if isinstance(arguments, str) else list(arguments)
    if window := told.pop("LoRA_type", None):
        told = _of_one_family(told)
        if told.pop("noise_offset_type", "Original") != "Original" and told.get("noise_offset"):
            idle["noise_offset"] = told.pop("noise_offset")
        kind = _KINDS.get(window.split("/")[-1].removeprefix("Kohya ").lower())
        filters = {name: told.pop(name) for name in ("conv_dim", "conv_alpha") if name in told}
        if window in _NO_SMALL_FILTERS:
            idle |= filters
        else:
            arguments += [f"{name}={value}" for name, value in filters.items()]
        told["network"] = kind or window
        if told.get("seed") == 0:
            idle["seed"] = told.pop("seed")
        percent, steps = (float(told.get(name) or 0) for name in ("lr_warmup", "lr_warmup_steps"))
        told.pop("lr_warmup", None)
        if percent and steps:
            idle["lr_warmup"] = percent
        elif percent:
            told["lr_warmup_steps"] = percent / 100
    elif module := str(told.get(where.get("network_module", ""), "")):
        algo = next((text.split("=", 1)[1].strip("\"'") for text in arguments if text.startswith("algo=")), "lora")
        name = algo if module == "lycoris.kohya" else "lora" if re.fullmatch(r"networks\.lora(_(?!fa)\w+)?", module) else module.removeprefix("networks.")
        told["network"] = _KINDS.get(name, algo if module == "lycoris.kohya" else module)
    if told.get(weighting := where.get("weighting_scheme", "")) == "uniform":
        told[weighting] = "none"  # two names for one thing, says the trainer
    if arguments:
        told[where.get("network_args", "network_args")] = [text for text in arguments if not text.startswith("algo=")]
    return told, idle


def _from_tables(told: dict[str, Any]) -> dict[str, Any]:
    """LoRA Easy Training keeps the words for the network and the optimizer in tables, and names the network only when it starts the trainer."""
    network, optimizer = "network_args.args", "optimizer_args.args"
    if f"{network}.network_dim" not in told:
        return told
    tables = {name: f"{section}.{name}." for section, name in ((network, "network_args"), (optimizer, "optimizer_args"))}
    words = {table: {name.removeprefix(start): value for name, value in told.items() if name.startswith(start)} for table, start in tables.items()}
    told = {name: value for name, value in told.items() if not name.startswith(tuple(tables.values()))}
    module = "networks.lora_fa" if told.pop(f"{network}.fa", False) else "lycoris.kohya" if "algo" in words["network_args"] else "networks.dylora" if "unit" in words["network_args"] else "networks.lora"
    if f"{optimizer}.lr_scheduler_type" not in told and (share := told.pop(f"{optimizer}.warmup_ratio", None)):
        told["lr_warmup_steps"] = share
    return {"network_module": module, **told, **{table: [f"{name}={','.join(map(str, value)) if isinstance(value, list) else value}" for name, value in there.items()] for table, there in words.items() if there}}


def _filled(told: dict[str, Any]) -> dict[str, Any]:
    """The newer window saves only what was moved. What it tells the trainer of the network stands there too, so its own fields for that are not needed."""
    # Its first family of models goes without a name. Then only this nought shows whose file it is.
    if not told.get("network_module") or "architecture" not in told and told.get("lr_decay_steps") != 0:
        return dict(told)
    without_noise = told.get("architecture", "sd15") in ("sd15", "sd2", "sdxl")
    rest = {**_AT_REST, **({} if without_noise else _NOISE_AT_REST), **({"learning_rate": 1e-4} if told.get("unet_lr") == 0 else {})}
    left = {"architecture", "LoRA_type", "conv_dim", "conv_alpha", *((*_NOISE_AT_REST, "blocks_to_swap") if without_noise else ())}
    return {**{name: value for name, value in rest.items() if not told.get(_INSTEAD.get(name, ""))}, **{name: value for name, value in told.items() if name not in left}}


def _of_one_family(told: dict[str, Any]) -> dict[str, Any]:
    """The window saves the fields of every family of models and sends those of the ticked one."""
    ticked = next((name for name in _FAMILIES if any(told.get(f"{name}{end}") is True for end in ("", "_checkbox", "_image_checkbox"))), "")
    others = {name for family, names in _FAMILIES.items() if family != ticked for name in names} | ({"blocks_to_swap"} if ticked in ("", "sdxl") else set())
    own = {name.removeprefix(f"{ticked}_"): value for name, value in told.items() if ticked and name.startswith(f"{ticked}_") and not name.endswith("_checkbox")}
    return {name: value for name, value in told.items() if name.split("_")[0] not in _FAMILIES and name not in others} | own


def _run(place: Path, part: int) -> Path:
    return place / "run" / f"part{part}" / "style_run"


def seen(plan: Plan, place: Path, part: int) -> Seen:
    heard = hearing.hear(plan, place, part)
    status = read_json(_run(place, part) / "status.json")
    if not status:
        return heard
    begins = hearing.begun(place, part)
    kept = status["last_state"] or {}
    resume = kept.get("path", "") if (Path(kept.get("path") or "-") / "train_state.json").is_file() else ""
    return replace(
        heard,
        phase="starting" if status["state"] == "starting" and not heard.step else "training",
        # Its files are written every few seconds, its bar at every step.
        step=min(max(heard.step, begins + status["progress"]["global_step"]), plan.total),
        seconds_per_step=status["speed"]["sec_per_step"] or heard.seconds_per_step,
        loss=loss if (loss := status["loss"]["average"]) and math.isfinite(loss) else heard.loss,
        resume=resume, resume_step=begins + kept.get("step", 0) if resume else 0,
        ended=_ENDED.get(status["state"], ""), error=heard.error or _said(status["error"]) or ("not a number" if loss and not math.isfinite(loss) else ""),
    )


def _said(error: Any) -> str:
    return " ".join(str(error[part]) for part in ("type", "message") if error.get(part)) if isinstance(error, dict) else str(error or "")


def ask_to_stop(plan: Plan, place: Path, part: int) -> bool:
    run = _run(place, part)
    status = read_json(run / "status.json")
    # What is sent before the first step is thrown away by the trainer.
    if not status or status["state"] not in ("running", "paused") or status["progress"]["global_step"] < 1:
        return False
    write_json(run / "commands" / f"{time.time_ns()}_stop.json", {"command": "stop", "save": True, "save_state": True})
    return True
