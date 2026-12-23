"""The model files and the node packs a job needs, and which of them this computer has."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any

from ..hub import Call
from ..models import catalogue, told_size
from ..packs import on_offer
from .job import Graph
from .wiring import Definitions

_FILE = re.compile(r"\.(safetensors|ckpt|pt|pth|bin|gguf|onnx|sft)$", re.I)
_SPLIT = re.compile(r"[\\/]")
Place = tuple[str, str]


@dataclass(frozen=True)
class Model:
    """A model file. `here` is the name ComfyUI has for it, empty when it is missing. `bundle` brings it, `page` is where its author keeps it."""

    file: str
    at: tuple[str, ...]
    here: str = ""
    bundle: str = ""
    size: str = ""
    folder: str = ""
    page: str = ""
    like: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pack:
    """Nodes of others. `offer` is the id under which the desk can add it."""

    nodes: tuple[str, ...]
    name: str
    offer: str = ""
    page: str = ""


@dataclass(frozen=True)
class Needs:
    models: tuple[Model, ...] = ()
    packs: tuple[Pack, ...] = ()
    here: tuple[str, ...] = field(default=())

    @property
    def missing(self) -> tuple[Model, ...]:
        return tuple(model for model in self.models if not model.here)


def models(graph: Graph, definitions: Definitions, document: dict[str, Any] | None = None) -> tuple[Model, ...]:
    said = _said_by_author(document)
    found: dict[str, Model] = {}
    for name, node in graph.items():
        ports = {port: given for group in (definitions.get(node["class_type"], {}).get("input") or {}).values() if isinstance(group, dict) for port, given in group.items()}
        for port, value in node["inputs"].items():
            if not isinstance(value, str) or not _FILE.search(value):
                continue
            options = _options(ports.get(port))
            if options is None:
                continue
            here = value if value in options else nearest_name(value, options)
            known = found.get(value)
            place = f"{name}.{port}"
            found[value] = replace(known, at=(*known.at, place)) if known else Model(plain(value), (place,), here, **({} if here else _way(value, options, said)))
    return tuple(found.values())


def nearest_name(wanted: str, options: list[str]) -> str:
    """The same file in another folder, or written a little differently. Never another file."""
    file = plain(wanted).lower()
    same = [option for option in options if plain(option).lower() == file]
    return (same or [option for option in options if _bare(option) == _bare(file)] or [""])[0]


def packs(document: dict[str, Any] | None, graph: Graph, known: Definitions, strangers: tuple[str, ...]) -> tuple[Pack, ...]:
    made_by = {node["type"]: _maker(node) for node in _nodes(document)}
    offered = {node: one for one in on_offer().values() for node in one.nodes}
    found: dict[str, Pack] = {}
    for kind in strangers:
        offer, (maker, page) = offered.get(kind), made_by.get(kind, ("", ""))
        name = offer.name if offer else maker or kind
        before = found.get(name, Pack((), name, offer.id if offer else "", offer.home if offer else page))
        found[name] = replace(before, nodes=(*before.nodes, kind))
    return tuple(found.values())


def of_others(graph: Graph, definitions: Definitions) -> tuple[str, ...]:
    """The packs of others whose nodes this job uses, by the folder they lie in."""
    modules = {str(definitions.get(node["class_type"], {}).get("python_module", "")) for node in graph.values()}
    return tuple(sorted({module.partition(".")[2].partition("@")[0] for module in modules if module.startswith("custom_nodes.") and "underlight" not in module}))


def renamed(graph: Graph, found: tuple[Model, ...]) -> Graph:
    """The job with every file under the name this ComfyUI has for it."""
    names = {place: model.here for model in found if model.here for place in model.at}
    return {name: {**node, "inputs": {port: names.get(f"{name}.{port}", value) for port, value in node["inputs"].items()}} for name, node in graph.items()}


def plain(name: str) -> str:
    return _SPLIT.split(name)[-1]


def _bare(name: str) -> str:
    return re.sub(r"[^a-z0-9.]", "", plain(name).lower())


def options(definitions: Definitions, kind: str, port: str) -> list[str] | None:
    said = next((group[port] for group in (definitions.get(kind, {}).get("input") or {}).values() if isinstance(group, dict) and port in group), None)
    return _options(said)


def _options(said: Any) -> list[str] | None:
    """The list of files a node offers. None when it is no list, so that a plain text with a dot in it is left alone."""
    if not said:
        return None
    options = said[0] if isinstance(said[0], list) else (said[1].get("options") if len(said) > 1 and isinstance(said[1], dict) and str(said[0]).startswith("COMBO") else None)
    return None if options is None else [str(option) for option in options]


def _way(value: str, options: list[str], said: dict[str, dict[str, Any]]) -> dict[str, Any]:
    file = next((file for file in catalogue()["files"].values() if file["name"].lower() == plain(value).lower()), None)
    author = said.get(plain(value).lower(), {})
    bundle = next((name for part in ("bundles", "styles") for name, one in catalogue()[part].items() if file and file["id"] in one["files"]), "")
    return {
        "bundle": bundle, "size": told_size(file["bytes"]) if file else "", "folder": str(author.get("directory") or (file or {}).get("folder") or ""),
        "page": str(author.get("url") or "") if str(author.get("url") or "").startswith("https://") else "", "like": _alike(value, options),
    }


def _alike(value: str, options: list[str]) -> tuple[str, ...]:
    """Files of the same list whose names share the most words. Whether one can stand in is for whoever chooses to judge."""
    words = {*re.findall(r"[a-z]+\d*|\d+[a-z]*", plain(value).lower())} - {"safetensors", "ckpt", "pth", "pt", "fp", "fp8", "fp16", "bf16", "int8", "scaled"}
    shares = {option: len(words & {*re.findall(r"[a-z]+\d*|\d+[a-z]*", plain(option).lower())}) for option in options}
    return tuple(sorted((option for option, share in shares.items() if share >= min(2, len(words))), key=lambda option: -shares[option])[:4])


def _said_by_author(document: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Some workflows name the address and the folder of their models beside the node, others for the whole sheet."""
    lists = [(document or {}).get("models"), *((node.get("properties") or {}).get("models") for node in _nodes(document))]
    return {str(one["name"]).lower(): one for each in lists if isinstance(each, list) for one in each if isinstance(one, dict) and one.get("name")}


def _nodes(document: dict[str, Any] | None) -> list[dict[str, Any]]:
    inside = ((document or {}).get("definitions") or {}).get("subgraphs") or []
    return [node for each in [document or {}, *inside] for node in each.get("nodes") or [] if isinstance(node, dict)]


def _maker(node: dict[str, Any]) -> tuple[str, str]:
    said = node.get("properties") or {}
    if isinstance(name := said.get("cnr_id"), str) and re.fullmatch(r"[\w.-]+", name):
        return name, f"https://registry.comfy.org/nodes/{name}"
    if isinstance(name := said.get("aux_id"), str) and re.fullmatch(r"[\w.-]+/[\w.-]+", name):
        return name, f"https://github.com/{name}"
    return "", ""


def installed(call: Call, kinds: set[str]) -> Definitions:
    """What ComfyUI says about these nodes, asked one by one: the whole list takes seconds."""
    from urllib.parse import quote

    comfy = call.running()
    return {name: entry for kind in sorted(kinds) for name, entry in (comfy.get(f"/object_info/{quote(kind, safe='')}") or {}).items()}
