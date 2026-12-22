"""What draws without an error and is wrong all the same. Each rule reads a graph; some can also put it right."""
from __future__ import annotations

import copy
import json
import re
import struct
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from ..hub import Repair, Trouble
from .graphs import Drawing, Graph, about_a_megapixel, drawings, families, text_of, written_by

FileOf = Callable[[str], "Path | None"]
_BYPASS = "LoraLoaderBypassModelOnly"


@dataclass(frozen=True)
class Found:
    """A silent fault. `right` is the graph without it, or None when only the person or their AI can put it right."""

    trouble: Trouble
    about: str = ""
    right: Graph | None = None


def faults(graph: Graph, file_of: FileOf = lambda name: None) -> Iterator[Found]:
    """`file_of` finds a model file by the name a graph uses."""
    for drawing in drawings(graph):
        for rule in (_negative_ignored, _words_rewritten, _lora_without_effect, _lora_for_another, _lora_for_another_variant, _wrong_partner, _size_untrained):
            yield from rule(graph, drawing, file_of)


def _negative_ignored(graph: Graph, drawing: Drawing, file_of: FileOf) -> Iterator[Found]:
    words = text_of(graph, drawing.negative) if drawing.negative else ""
    if drawing.cfg == 1 and words and words.strip():
        yield Found(Trouble("negative_ignored", words=_short(words)))


def _words_rewritten(graph: Graph, drawing: Drawing, file_of: FileOf) -> Iterator[Found]:
    writer, switch = written_by(graph, drawing.positive)
    if not writer:
        return
    right = None
    if switch:
        right = copy.deepcopy(graph)
        right[switch]["inputs"]["switch"] = False
    yield Found(_told("words_rewritten", right, node=_title(graph, writer)), right=right)


def _lora_without_effect(graph: Graph, drawing: Drawing, file_of: FileOf) -> Iterator[Found]:
    wanted = families().get(drawing.family, {}).get("lora_loader")
    bypassed = [n for n in drawing.loras if graph[n]["class_type"] == _BYPASS]
    if wanted and bypassed and len(bypassed) == len(drawing.loras):
        right = copy.deepcopy(graph)
        for node in bypassed:
            right[node]["class_type"] = wanted
        name = _name(graph[bypassed[0]]["inputs"]["lora_name"])
        yield Found(_told("lora_half_loaded", right, name, lora=name, model=families()[drawing.family]["name"]), name, right)
    # A LoRA whose model nobody uses was meant to be in the picture.
    used = {n for d in drawings(graph) for n in d.loras}
    for id, node in graph.items():
        if "lora_name" in node["inputs"] and "model" in node["inputs"] and id not in used and not _feeds(graph, id):
            name = _name(node["inputs"]["lora_name"])
            right = copy.deepcopy(graph)
            right[id]["inputs"]["model"] = graph[drawing.guide]["inputs"]["model"]
            right[drawing.guide]["inputs"]["model"] = [id, 0]
            yield Found(_told("lora_not_connected", right, name, lora=name), name, right)


def _lora_for_another(graph: Graph, drawing: Drawing, file_of: FileOf) -> Iterator[Found]:
    model = file_of(drawing.file) if drawing.file else None
    for node in drawing.loras:
        lora = file_of(graph[node]["inputs"]["lora_name"])
        if model and lora and fitting(lora, model) == 0:
            name = _name(graph[node]["inputs"]["lora_name"])
            yield Found(Trouble("lora_for_another", lora=name, model=_model_name(drawing)), name)


def _lora_for_another_variant(graph: Graph, drawing: Drawing, file_of: FileOf) -> Iterator[Found]:
    for start, needed in families().get(drawing.family, {}).get("lora_needs", {}).items():
        for node in drawing.loras:
            name = _name(graph[node]["inputs"]["lora_name"])
            if name.lower().startswith(start) and "sft" not in drawing.file.lower():
                right = copy.deepcopy(graph)
                right[drawing.model]["inputs"]["unet_name"] = needed
                yield Found(_told("wrong_partner_file", right, name, file=name, model=_name(drawing.file), right=needed), name, right)


def _wrong_partner(graph: Graph, drawing: Drawing, file_of: FileOf) -> Iterator[Found]:
    known = families().get(drawing.family)
    if not known:
        return
    for node, port, allowed, right_file in ((drawing.encoder, "clip_name", known["text_encoders"], known["encoder_file"]), (drawing.vae, "vae_name", known["vaes"], known["vae_file"])):
        given = graph[node]["inputs"] if node else {}
        name = given.get(port)
        wrong_file = isinstance(name, str) and not any(re.search(a, name, re.I) for a in allowed)
        wrong_type = port == "clip_name" and isinstance(name, str) and given.get("type") != known.get("type", given.get("type"))
        if wrong_file or wrong_type:
            right = copy.deepcopy(graph)
            right[node]["inputs"].update({port: right_file} if wrong_file else {}, **({"type": known["type"]} if wrong_type else {}))
            shown = name if wrong_file else f"{name} ({given.get('type')})"
            needed = right_file if wrong_file else f"{name} ({known['type']})"
            yield Found(_told("wrong_partner_file", right, _name(name), file=_name(shown), model=known["name"], right=needed), _name(name), right)


def _size_untrained(graph: Graph, drawing: Drawing, file_of: FileOf) -> Iterator[Found]:
    known = families().get(drawing.family)
    size = graph[drawing.size]["inputs"] if drawing.size else {}
    width, height = size.get("width"), size.get("height")
    if not known or not drawing.whole or not isinstance(width, int) or not isinstance(height, int):
        return
    area = width * height / 1e6
    if known["smallest"] <= area <= known["largest"]:
        return
    right = copy.deepcopy(graph)
    new = dict(zip(("width", "height"), about_a_megapixel(width, height)))
    right[drawing.size]["inputs"].update(new)
    code = "size_too_large" if area > known["largest"] else "size_too_small"
    yield Found(_told(code, right, size=f"{width} x {height}", model=known["name"], right=f"{new['width']} x {new['height']}"), right=right)


def fitting(lora: Path, model: Path) -> float | None:
    """The share of a LoRA's parts that the model has a place for. None when the names cannot be compared."""
    ours, theirs = _names(lora), _names(model)
    parts = {_plain(name) for name in ours if re.search(r"lora_(A|down)|lora\.down|lokr_w1|hada_w1_a", name)}
    places = {_plain(name) for name in theirs}
    if not parts or not places:
        return None
    share = sum(part in places for part in parts) / len(parts)
    # SDXL files number their blocks in another way than their LoRAs do, so a zero proves nothing there.
    if share == 0 and any("input_blocks" in place or "down_blocks" in place for place in places) and any("down_blocks" in part or "input_blocks" in part for part in parts):
        return None
    return share


def is_lora(file: Path) -> bool:
    return any(re.search(r"lora_(A|down)|lora\.down|lokr_w1|hada_w1_a", name) for name in _names(file))


def _plain(name: str) -> str:
    name = re.sub(r"\.(lora_(A|B|up|down)|lora\.(up|down)|lokr_w\w+|hada_w\w+|alpha|dora_scale|weight|bias|default)\b.*$", "", name)
    name = re.sub(r"^(model\.diffusion_model|diffusion_model|transformer|base_model\.model|lora_unet|lora_transformer|net|model)[._]", "", name)
    return re.sub(r"[._]", "", name)


def _names(path: Path) -> list[str]:
    try:
        with path.open("rb") as file:
            (length,) = struct.unpack("<Q", file.read(8))
            return [name for name in json.loads(file.read(length)) if name != "__metadata__"] if length < 200_000_000 else []
    except (OSError, ValueError, struct.error):
        return []


def _feeds(graph: Graph, id: str) -> bool:
    return any(isinstance(v, list) and v and str(v[0]) == id for node in graph.values() for v in node["inputs"].values())


def _told(code: str, mended: Graph | None, about: str = "", /, **facts: str) -> Trouble:
    repairs = (Repair("repair", {"id": f"{code}:{about}" if about else code}),) if mended else ()
    return Trouble(code, *repairs, **facts)


def _name(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def _model_name(drawing: Drawing) -> str:
    return families()[drawing.family]["name"] if drawing.family else _name(drawing.file)


def _title(graph: Graph, node: str) -> str:
    return graph[node].get("_meta", {}).get("title") or graph[node]["class_type"]


def _short(words: str) -> str:
    return words if len(words) <= 60 else words[:57] + "..."
