from __future__ import annotations

import math
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field, replace
from itertools import islice
from typing import Any, Literal

from ..hub import parsing, sheets

BLOCK = "underlight"
_LONGEST = 20_000
_LONGEST_NAME, _LONGEST_ID = 1000, 40
_MOST_STYLES = 100
_LONGEST_SEED = 32
_UNET = ("unet_name", "ckpt_name", "base")
_TEXTS = ("text", "prompt", "text_g", "text_l", "clip_l", "t5xxl", "value", "string", "string_a", "positive")
_WEIGHTS = re.compile(r"\.(?:safetensors|sft|gguf|ckpt|pt|pth|bin)$", re.I)
_TAG = re.compile(r"<lora:([^<>]*)>", re.I)
_SAID = re.compile(r'(?:^|,)\s*(\w[\w ./-]*):\s*("(?:\\.|[^\\"])*"|[^,]*)', re.S)
"""One of the values behind the words. A name begins right behind a comma, or a long line without one would be tried from every letter of it."""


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
    """Read what the desk, ComfyUI, the A1111 family and NovelAI write into their pictures. A text that is damaged takes no other one with it."""
    if told := said(texts, BLOCK):
        return _from_desk(told, said(texts, "prompt"))
    if graph := said(texts, "prompt"):
        return from_graph(graph)
    if "prompt" in (told := said(texts, "Comment")):
        return _from_novelai(told, texts)
    return _from_webui(texts["parameters"]) if "parameters" in texts else Memory()


def said(texts: dict[str, str], name: str) -> dict[str, Any]:
    """The object that stands under a name, empty when there is none that can be read."""
    try:
        told = parsing.parsed(texts.get(name, ""))
    except ValueError:
        return {}
    return told if isinstance(told, dict) else {}


def _from_desk(told: dict[str, Any], graph: dict[str, Any]) -> Memory:
    seen, own = from_graph(graph), of_block(told)
    return replace(own, base=own.base or seen.base, styles=own.styles or seen.styles, seed=seen.seed if own.seed is None else own.seed)


def of_block(told: dict[str, Any]) -> Memory:
    settings = {**told["settings"]} if isinstance(told.get("settings"), dict) else {}
    return Memory(
        made_by="desk", idea=_text(told.get("idea")), words=_text(told.get("words")), written_by=_name(told.get("written_by")), added=_text(told.get("added")),
        base=_name(settings.pop("base", "")), styles=tuple(_worn(settings.pop("styles", None))), seed=_seed(settings.pop("seed", None)), settings=settings,
        touched=tuple(name for name in _listed(told.get("touched")) if isinstance(name, str)), card=_name(told.get("card")), choice=_name(told.get("choice")),
        sheet=_name(told.get("sheet"), _LONGEST_ID), version=_name(told.get("version"), _LONGEST_ID), grew_from=_name(told.get("from"), _LONGEST_ID),
    )


def _worn(styles: Any) -> Iterator[dict[str, Any]]:
    """One without a strength is only words."""
    for one in _listed(styles)[:_MOST_STYLES]:
        if isinstance(one, dict) and (name := _name(one.get("name"))):
            yield {"name": name, **({"strength": _number(one["strength"])} if "strength" in one else {})}


def from_graph(graph: dict[str, Any]) -> Memory:
    """Follow the lines of a ComfyUI graph: which words reach the sampler, which files it loads."""
    nodes = {name: node for name, node in graph.items() if isinstance(node, dict) and isinstance(node.get("inputs"), dict)}
    inputs = [node["inputs"] for node in nodes.values()]
    words = _words(nodes, [given[port] for given in inputs for port in ("positive", "conditioning") if port in given]) or _words(nodes, [[name, 0] for name in nodes])
    negative = _words(nodes, [given["negative"] for given in inputs if "negative" in given])
    seed = next((value for given in inputs for port in ("seed", "noise_seed") if isinstance(value := _value(nodes, given.get(port)), int) and not isinstance(value, bool)), None)
    base = next((given[port] for given in inputs for port in _UNET if (name := _name(given.get(port))) and _WEIGHTS.search(name)), "")
    settings = {}
    for port in ("steps", "cfg", "sampler_name", "scheduler", "denoise"):
        value = next((value for given in inputs if (value := _setting(_value(nodes, given.get(port)))) is not None), None)
        if value is not None:
            settings[port] = value
    return Memory("comfyui", words=words, negative="" if negative == words else negative, base=base, styles=tuple(islice(_styles(inputs), _MOST_STYLES)), seed=seed, settings=settings)


def _styles(inputs: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    seen = set()
    for given in inputs:
        found = [(given.get("lora_name"), given.get("strength_model", 1)), (given.get("style"), given.get("strength", 1))]
        found += [(one.get("lora"), one.get("strength", 1)) for one in given.values() if isinstance(one, dict) and one.get("on", True)]
        rows = [port.removesuffix(".lora_name") for port in given if port.endswith(".lora_name")]
        found += [(given[f"{row}.lora_name"], given.get(f"{row}.strength", 1)) for row in rows if given.get(f"{row}.enabled", True)]
        for name, strength in found:
            if (name := _name(name)) and _WEIGHTS.search(name) and name not in seen and isinstance(strength, (int, float)) and strength:
                seen.add(name)
                yield {"name": name, "strength": round(strength, 3)}


def _words(nodes: dict[str, Any], links: list[Any]) -> str:
    """The longest text that reaches one of these places. No node is looked at twice."""
    waiting, seen, best = links[::-1], set(), ""
    while waiting:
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
    settings = {name: value for name in ("steps", "scale", "sampler") if (value := _setting(told.get(name))) is not None}
    return Memory("novelai", words=_text(told["prompt"]), negative=_text(told.get("uc")), base=_name(texts.get("Source")), settings=settings, seed=_seed(told.get("seed")))


def _from_webui(text: str) -> Memory:
    head, mark, tail = text.partition("\nSteps: ")
    if not mark and text.startswith("Steps: "):
        head, tail = "", text[7:]
    words, _, negative = head.partition("Negative prompt: ")
    told = {name.strip(): value.strip().strip('"') for name, value in _SAID.findall("Steps: " + tail)} if tail else {}
    seed = told.get("Seed", "")
    settings = {name: value for key, name in (("Steps", "steps"), ("CFG scale", "cfg"), ("Sampler", "sampler_name"), ("Schedule type", "scheduler")) if (value := _name(told.get(key)))}
    tags = (found[1].split(":") for found in islice(_TAG.finditer(words), _MOST_STYLES))
    styles = tuple({"name": tag[0], "strength": _number(tag[1] if tag[1:] else 1)} for tag in tags if _name(tag[0]))
    return Memory("webui", words=_text(words), negative=_text(negative), base=_name(told.get("Model")), styles=styles, settings=settings, seed=int(seed) if seed.isdecimal() and len(seed) <= _LONGEST_SEED else None)


def _number(value: Any) -> float:
    """A strength. What is no number stands for the usual one."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 1
    return number if math.isfinite(number) else 1


def _seed(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _setting(value: Any) -> int | float | str | None:
    return _name(value) or None if isinstance(value, str) else value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _listed(value: Any) -> list[Any]:
    return [*value] if isinstance(value, (list, tuple)) else []


def _name(value: Any, most: int = _LONGEST_NAME) -> str:
    """What is longer than any name is none."""
    return value if isinstance(value, str) and len(value) <= most else ""


def _text(value: Any) -> str:
    return value.strip()[:_LONGEST] if isinstance(value, str) else ""
