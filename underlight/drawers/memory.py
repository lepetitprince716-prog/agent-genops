from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Literal

from ..hub import sheets

BLOCK = "underlight"
_LONGEST = 20_000
_UNET = ("unet_name", "ckpt_name", "base")
_TEXTS = ("text", "prompt", "text_g", "text_l", "clip_l", "t5xxl", "value", "string", "string_a", "positive")
_WEIGHTS = re.compile(r"\.(?:safetensors|sft|gguf|ckpt|pt|pth|bin)$", re.I)
_TAG = re.compile(r"<lora:([^:>]+)(?::([-\d.]+))?[^>]*>", re.I)


@dataclass(frozen=True)
class Memory:
    """What a picture still knows about how it was made. `idea` is only ever what the person said on the desk."""

    made_by: Literal["", "desk", "comfyui", "webui", "novelai"] = ""
    idea: str = ""
    words: str = ""
    negative: str = ""
    written_by: str = ""
    added: str = ""
    base: str = ""
    styles: tuple[dict[str, Any], ...] = ()
    settings: dict[str, Any] = field(default_factory=dict)
    seed: int | None = None
    touched: tuple[str, ...] = ()
    card: str = ""
    choice: str = ""
    sheet: str = ""
    version: str = ""
    grew_from: str = ""

    def told(self) -> dict[str, Any]:
        return {name: value for name, value in asdict(self).items() if value not in ("", None, (), {})}


def again(told: dict[str, Any]) -> Memory:
    return Memory(**{**told, "styles": tuple(told.get("styles", ())), "touched": tuple(told.get("touched", ()))})


def block(sheet: str, version: sheets.Version) -> dict[str, Any]:
    """What the desk writes into its own picture files."""
    told = {
        "v": 1, "sheet": sheet, "version": version.id, "from": version.source, "card": version.card, "choice": version.choice, "idea": version.idea, "words": version.prompt,
        "written_by": version.written_by, "added": version.added, "settings": version.settings, "touched": list(version.touched),
    }
    return {name: value for name, value in told.items() if value}


def understand(texts: dict[str, str]) -> Memory:
    """Read what the desk, ComfyUI, the A1111 family and NovelAI write into their pictures."""
    try:
        if BLOCK in texts and isinstance(told := json.loads(texts[BLOCK]), dict):
            return _from_desk(told, texts)
        if "prompt" in texts and isinstance(graph := json.loads(texts["prompt"]), dict):
            return from_graph(graph)
        if "Comment" in texts and isinstance(told := json.loads(texts["Comment"]), dict) and "prompt" in told:
            return _from_novelai(told, texts)
        if "parameters" in texts:
            return _from_webui(texts["parameters"])
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        pass
    return Memory()


def _from_desk(told: dict[str, Any], texts: dict[str, str]) -> Memory:
    seen = from_graph(json.loads(texts["prompt"])) if "prompt" in texts else Memory()
    own = of_block(told)
    return replace(own, base=own.base or seen.base, styles=own.styles or seen.styles, seed=seen.seed if own.seed is None else own.seed)


def of_block(told: dict[str, Any]) -> Memory:
    settings = dict(told.get("settings") or {})
    styles = tuple({"name": str(one["name"]), **({"strength": one["strength"]} if "strength" in one else {})} for one in settings.pop("styles", None) or [])
    return Memory(
        made_by="desk", idea=_text(told.get("idea")), words=_text(told.get("words")), written_by=_text(told.get("written_by")), added=_text(told.get("added")),
        base=str(settings.pop("base", "")), styles=styles, seed=settings.pop("seed", None), settings=settings,
        touched=tuple(map(str, told.get("touched") or ())), card=_text(told.get("card")), choice=_text(told.get("choice")),
        sheet=_text(told.get("sheet")), version=_text(told.get("version")), grew_from=_text(told.get("from")),
    )


def from_graph(graph: dict[str, Any]) -> Memory:
    """Follow the lines of a ComfyUI graph: which words reach the sampler, which files it loads."""
    nodes = {name: node for name, node in graph.items() if isinstance(node, dict) and isinstance(node.get("inputs"), dict)}
    inputs = [node["inputs"] for node in nodes.values()]
    words = max((_words(nodes, given[port]) for given in inputs for port in ("positive", "conditioning") if port in given), key=len, default="")
    negative = max((_words(nodes, given["negative"]) for given in inputs if "negative" in given), key=len, default="")
    if not words:
        words = max((_words(nodes, [name, 0]) for name in nodes), key=len, default="")
    seed = next((value for given in inputs for port in ("seed", "noise_seed") if isinstance(value := _value(nodes, given.get(port)), int) and not isinstance(value, bool)), None)
    base = next((given[port] for given in inputs for port in _UNET if isinstance(given.get(port), str) and _WEIGHTS.search(given[port])), "")
    settings = {}
    for port in ("steps", "cfg", "sampler_name", "scheduler", "denoise"):
        value = next((value for given in inputs if isinstance(value := _value(nodes, given.get(port)), (int, float, str)) and not isinstance(value, bool)), None)
        if value is not None:
            settings[port] = value
    return Memory("comfyui", words=words, negative="" if negative == words else negative, base=base, styles=tuple(_styles(inputs)), seed=seed, settings=settings)


def _styles(inputs: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    seen = set()
    for given in inputs:
        found = [(given.get("lora_name"), given.get("strength_model", 1)), (given.get("style"), given.get("strength", 1))]
        found += [(one.get("lora"), one.get("strength", 1)) for one in given.values() if isinstance(one, dict) and one.get("on", True)]
        rows = [port.removesuffix(".lora_name") for port in given if port.endswith(".lora_name")]
        found += [(given[f"{row}.lora_name"], given.get(f"{row}.strength", 1)) for row in rows if given.get(f"{row}.enabled", True)]
        for name, strength in found:
            if isinstance(name, str) and _WEIGHTS.search(name) and name not in seen and isinstance(strength, (int, float)) and strength:
                seen.add(name)
                yield {"name": name, "strength": round(strength, 3)}


def _words(nodes: dict[str, Any], link: Any) -> str:
    """The longest text that reaches this place."""
    waiting, seen, best = [link], set(), ""
    while waiting and len(seen) < 200:
        link = waiting.pop()
        if not isinstance(link, list) or not link or (name := str(link[0])) in seen or name not in nodes:
            continue
        seen.add(name)
        given = nodes[name]["inputs"]
        best = max([best, *(given[port] for port in _TEXTS if isinstance(given.get(port), str) and not _WEIGHTS.search(given[port]))], key=len)
        waiting += [value for port, value in given.items() if isinstance(value, list) and port not in ("model", "clip", "vae", "negative", "image", "pixels", "samples", "latent_image")]
    return best[:_LONGEST]


def _value(nodes: dict[str, Any], given: Any) -> Any:
    for _ in range(8):
        if not isinstance(given, list) or not given:
            return given
        inside = nodes.get(str(given[0]), {}).get("inputs", {})
        given = next((inside[port] for port in ("seed", "noise_seed", "value", "int", "number") if port in inside), None)
    return None


def _from_novelai(told: dict[str, Any], texts: dict[str, str]) -> Memory:
    settings = {name: told[name] for name in ("steps", "scale", "sampler") if isinstance(told.get(name), (int, float, str))}
    seed = told.get("seed")
    return Memory("novelai", words=_text(told["prompt"]), negative=_text(told.get("uc")), base=_text(texts.get("Source")), settings=settings, seed=seed if isinstance(seed, int) else None)


def _from_webui(text: str) -> Memory:
    head, mark, tail = text.partition("\nSteps: ")
    if not mark and text.startswith("Steps: "):
        head, tail = "", text[7:]
    words, _, negative = head.partition("Negative prompt: ")
    told = {name.strip(): value.strip().strip('"') for name, value in re.findall(r'\s*([\w ./-]+):\s*("(?:\\.|[^\\"])*"|[^,]*)(?:,|$)', "Steps: " + tail)} if tail else {}
    seed = told.get("Seed", "")
    settings = {name: told[key] for key, name in (("Steps", "steps"), ("CFG scale", "cfg"), ("Sampler", "sampler_name"), ("Schedule type", "scheduler")) if told.get(key)}
    styles = tuple({"name": name, "strength": _number(strength)} for name, strength in _TAG.findall(words))
    return Memory("webui", words=_text(words), negative=_text(negative), base=_text(told.get("Model")), styles=styles, settings=settings, seed=int(seed) if seed.isdigit() else None)


def _number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return 1


def _text(value: Any) -> str:
    return value.strip()[:_LONGEST] if isinstance(value, str) else ""
