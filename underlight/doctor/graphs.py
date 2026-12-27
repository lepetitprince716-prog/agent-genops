"""Reads what a graph in ComfyUI's API form draws, with which model, words and size."""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

MEGAPIXEL = 1024 * 1024
Graph = dict[str, dict[str, Any]]
_MODEL_FILE = re.compile(r"\.(safetensors|sft|ckpt|gguf|pt|pth|bin)$", re.I)


@dataclass(frozen=True)
class Drawing:
    """One drawing step of a graph. The names are node ids; empty where the graph has no such node."""

    sampler: str
    guide: str
    model: str = ""
    file: str = ""
    loras: tuple[str, ...] = ()
    positive: str = ""
    negative: str = ""
    cfg: float | None = None
    encoder: str = ""
    vae: str = ""
    size: str = ""
    whole: bool = True
    guided: bool = False
    """Some of its steps have a CFG of their own above 1, whatever the last node says."""

    @property
    def family(self) -> str:
        name = Path(self.file.replace("\\", "/")).name
        return next((id for id, known in families().items() if re.search(known["files"], name, re.I)), "")


@lru_cache(maxsize=None)
def families() -> dict[str, dict[str, Any]]:
    return json.loads(Path(__file__).with_name("families.json").read_text(encoding="utf-8"))


def drawings(graph: Graph) -> Iterator[Drawing]:
    for id, node in graph.items():
        given = node.get("inputs", {})
        if "latent_image" not in given or not ({"model", "guider"} & set(given)):
            continue
        guide = _source(graph, given.get("guider")) or id
        asks = graph[guide]["inputs"]
        chain = list(_up(graph, guide, "model"))
        loader = next((n for n in chain if _file_of(graph[n]) and not _is_lora(graph[n])), "")
        positive, negative = _words(graph, asks.get("positive") or asks.get("conditioning")), _words(graph, asks.get("negative"))
        cfg = asks.get("cfg")
        yield Drawing(
            sampler=id, guide=guide, model=loader, file=_file_of(graph[loader]) if loader else "",
            loras=tuple(n for n in chain if _is_lora(graph[n])),
            positive=positive, negative=negative, cfg=float(cfg) if isinstance(cfg, (int, float)) else None,
            encoder=next((n for n in _up(graph, positive, "clip") if _file_of(graph[n], "clip")), "") if positive else "",
            vae=_vae_after(graph, id), size=_size_before(graph, given["latent_image"]),
            whole=given.get("denoise", 1) in (1, 1.0), guided=any(graph[n]["class_type"] == "CFGOverride" and graph[n]["inputs"].get("cfg") != 1 for n in chain),
        )


def about_a_megapixel(width: int, height: int) -> tuple[int, int]:
    """The same shape in the size nearly every model was trained around."""
    scale = (MEGAPIXEL / (width * height)) ** 0.5
    return round(width * scale / 32) * 32, round(height * scale / 32) * 32


def is_larger(graph: Graph, node: str) -> bool:
    size = graph[node]["inputs"] if node else {}
    sides = size.get("width"), size.get("height")
    return all(isinstance(side, int) for side in sides) and sides[0] * sides[1] > MEGAPIXEL * 1.1


def text_of(graph: Graph, node: str) -> str | None:
    """The words a text node was given by hand, or None when another node writes them."""
    text = graph[node]["inputs"].get("text") if node else ""
    return text if isinstance(text, str) else None


def written_by(graph: Graph, node: str) -> tuple[str, str]:
    """The node that makes up the words of this text node, and the switch that let it, if both exist."""
    waiting, seen, switch = [graph[node]["inputs"].get("text")] if node else [], set(), ""
    while waiting:
        id = _source(graph, waiting.pop())
        if not id or id in seen:
            continue
        seen.add(id)
        given = graph[id]["inputs"]
        if graph[id]["class_type"].startswith("TextGenerate"):
            return id, switch
        if "on_true" in given and "on_false" in given:
            chosen = _value(graph, given.get("switch"))
            switch = id if chosen else switch
            waiting.append(given["on_true" if chosen else "on_false"])
        else:
            waiting += given.values()
    return "", ""


def _value(graph: Graph, given: Any) -> Any:
    id = _source(graph, given)
    return graph[id]["inputs"].get("value") if id else given


def _source(graph: Graph, given: Any) -> str:
    return str(given[0]) if isinstance(given, list) and len(given) == 2 and str(given[0]) in graph else ""


def _up(graph: Graph, node: str, port: str) -> Iterator[str]:
    seen = set()
    while (node := _source(graph, graph[node]["inputs"].get(port))) and node not in seen:
        seen.add(node)
        yield node


def _words(graph: Graph, given: Any) -> str:
    """The text node behind a conditioning, or nothing when it was zeroed on the way."""
    id, seen = _source(graph, given), set()
    while id and id not in seen:
        seen.add(id)
        node = graph[id]
        if "text" in node["inputs"]:
            return id
        if node["class_type"] == "ConditioningZeroOut":
            return ""
        id = next((s for name, value in node["inputs"].items() if name.startswith("conditioning") or name in ("positive", "negative") if (s := _source(graph, value))), "")
    return ""


def _file_of(node: dict[str, Any], port: str = "") -> str:
    return next((v for name, v in node["inputs"].items() if name.startswith(port) and isinstance(v, str) and _MODEL_FILE.search(v)), "")


def _is_lora(node: dict[str, Any]) -> bool:
    return "lora_name" in node["inputs"]


def _vae_after(graph: Graph, sampler: str) -> str:
    for node in graph.values():
        if "vae" in node["inputs"] and "samples" in node["inputs"] and sampler in _all_before(graph, node["inputs"]["samples"]):
            return _source(graph, node["inputs"]["vae"])
    return ""


def _size_before(graph: Graph, given: Any) -> str:
    id = _source(graph, given)
    return id if id and "width" in graph[id]["inputs"] and "height" in graph[id]["inputs"] else ""


def _all_before(graph: Graph, given: Any) -> set[str]:
    waiting, seen = [_source(graph, given)], set()
    while waiting:
        id = waiting.pop()
        if id and id not in seen:
            seen.add(id)
            waiting += [_source(graph, value) for value in graph[id]["inputs"].values()]
    return seen
