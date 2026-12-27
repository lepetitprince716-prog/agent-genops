# SPDX-License-Identifier: Apache-2.0
"""Load ComfyUI API-format graphs and change them by role (prompt, seed, steps, size...).

Roles are found by following links back from the sampler, so the same command works on a
plain KSampler graph, a SamplerCustomAdvanced graph (guider, noise, sigmas) or a two-pass graph.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import png

TEXT_INPUTS = ("text", "prompt", "text_g", "text_l", "clip_l", "t5xxl")
STRING_SOURCE_INPUTS = ("value", "string", "text", "prompt")
CONDITIONING_PREFIXES = ("conditioning", "cond")
# Inputs that never lead to the prompt text of the current conditioning path.
NON_CONDITIONING_INPUTS = {
    "clip", "model", "vae", "image", "images", "pixels", "mask", "control_net", "latent",
    "latent_image", "samples", "noise", "sigmas", "sampler", "style_model", "clip_vision_output",
}
PARAMETER_HOPS = ("sigmas", "guider", "noise", "sampler")
SEED_INPUTS = ("seed", "noise_seed")
# A seed input linked to another node takes its number from there: PrimitiveInt keeps it in value, seed nodes
# from node packs in seed or int.
SEED_SOURCE_INPUTS = ("seed", "noise_seed", "value", "int")
SIZE_INPUTS = ("width", "height")
# Sampler names as A1111/Forge and most model cards write them, keyed without case, spaces or punctuation.
WEBUI_SAMPLERS = {
    "euler": "euler", "eulera": "euler_ancestral", "eulerancestral": "euler_ancestral", "lms": "lms",
    "heun": "heun", "dpm2": "dpm_2", "dpm2a": "dpm_2_ancestral", "dpmpp2sa": "dpmpp_2s_ancestral",
    "dpmpp2m": "dpmpp_2m", "dpmppsde": "dpmpp_sde", "dpmpp2msde": "dpmpp_2m_sde", "dpmpp3msde": "dpmpp_3m_sde",
    "dpmfast": "dpm_fast", "dpmadaptive": "dpm_adaptive", "ddim": "ddim", "unipc": "uni_pc", "lcm": "lcm",
    "ddpm": "ddpm",
}
WEBUI_SCHEDULER_TAILS = (("sgmuniform", "sgm_uniform"), ("exponential", "exponential"), ("karras", "karras"))


class GraphError(Exception):
    """The file is not a usable API-format graph."""


def is_link(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and isinstance(value[0], (str, int))
        and isinstance(value[1], int)
    )


def load(path: Path) -> dict:
    """Load an API-format graph from a .json file or from a ComfyUI-made PNG."""
    if path.suffix.lower() == ".png":
        try:
            chunks = png.read_text_chunks(path)
        except png.PNGError as exc:
            raise GraphError(f"{path.name} cannot be read as a PNG: {exc}") from None
        if "prompt" not in chunks:
            raise GraphError(
                f"{path.name} has no ComfyUI graph in its metadata (it was not saved by "
                "ComfyUI's SaveImage, or the metadata was stripped)"
            )
        try:
            data = json.loads(chunks["prompt"])
        except ValueError:
            raise GraphError(f"{path.name}: the workflow stored in it is cut short or damaged") from None
    else:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise GraphError(f"{path.name} is not valid JSON: {exc}") from None
    return normalise(data, path.name)


def normalise(data: Any, name: str = "graph") -> dict:
    if isinstance(data, dict) and isinstance(data.get("prompt"), dict) and "class_type" not in data:
        data = data["prompt"]
    if isinstance(data, dict) and isinstance(data.get("nodes"), list) and "links" in data:
        raise GraphError(
            f"{name} is a UI workflow (canvas format). Commands need the API format: in ComfyUI open "
            "the workflow, then Comfy menu > File > Export (API). Or pass a PNG that ComfyUI saved."
        )
    if not isinstance(data, dict) or not data:
        raise GraphError(f"{name} does not contain a graph")
    graph: dict = {}
    for node_id, node in data.items():
        if not isinstance(node, dict) or "class_type" not in node:
            raise GraphError(f"{name}: node {node_id!r} has no class_type; this is not an API-format graph")
        node.setdefault("inputs", {})
        if not isinstance(node["inputs"], dict):
            raise GraphError(f"{name}: the inputs of node {node_id!r} are not a JSON object; this is not an "
                             "API-format graph")
        graph[str(node_id)] = node
    return graph


def node_types(graph: dict) -> list[str]:
    return sorted({node["class_type"] for node in graph.values()})


def title(graph: dict, node_id: str) -> str:
    node = graph[node_id]
    meta_title = (node.get("_meta") or {}).get("title")
    return f"#{node_id} {node['class_type']}" + (f" ({meta_title})" if meta_title and meta_title != node["class_type"] else "")


def topo_order(graph: dict) -> list[str]:
    seen: set[str] = set()
    order: list[str] = []

    def visit(nid: str, stack: set[str]) -> None:
        if nid in seen or nid not in graph or nid in stack:
            return
        stack.add(nid)
        for value in graph[nid]["inputs"].values():
            if is_link(value):
                visit(str(value[0]), stack)
        stack.discard(nid)
        seen.add(nid)
        order.append(nid)

    for nid in sorted(graph, key=_id_key):
        visit(nid, set())
    return order


def _id_key(node_id: str) -> tuple:
    head = node_id.split(":", 1)[0]
    return (0, int(head), node_id) if head.isdigit() else (1, 0, node_id)


def samplers(graph: dict) -> list[str]:
    """Sampler-like nodes: anything that takes a linked latent_image."""
    return [nid for nid in topo_order(graph) if is_link(graph[nid]["inputs"].get("latent_image"))]


def empty_latent_of(graph: dict, sampler_id: str) -> str | None:
    """The node with width/height that feeds this sampler's latent directly (txt2img pass)."""
    link = graph[sampler_id]["inputs"].get("latent_image")
    stack = [str(link[0])] if is_link(link) else []
    seen: set[str] = set()
    while stack:
        nid = stack.pop()
        if nid in seen or nid not in graph:
            continue
        seen.add(nid)
        inputs = graph[nid]["inputs"]
        if all(isinstance(inputs.get(k), int) for k in SIZE_INPUTS):
            return nid
        # Stop at anything that turns pixels into latents or samples: that is a later pass.
        if any(is_link(inputs.get(k)) for k in ("pixels", "samples", "latent_image")):
            continue
        for value in inputs.values():
            if is_link(value):
                stack.append(str(value[0]))
    return None


def main_sampler(graph: dict) -> str | None:
    found = samplers(graph)
    for nid in found:
        if empty_latent_of(graph, nid):
            return nid
    return found[0] if found else None


def parameter_nodes(graph: dict, sampler_id: str) -> list[str]:
    """The sampler plus the nodes that carry its settings (scheduler, guider, noise, sampler select)."""
    nodes = [sampler_id]
    for hop in PARAMETER_HOPS:
        link = graph[sampler_id]["inputs"].get(hop)
        if is_link(link) and str(link[0]) in graph:
            nodes.append(str(link[0]))
    return nodes


def _number(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _whole(value: Any) -> int | None:
    """The seed ComfyUI reads from `value`: a whole number from 0 up, also when it is written as text or a float."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    elif isinstance(value, str) and value.strip().isdecimal():
        value = int(value)
    return value if isinstance(value, int) and value >= 0 else None


@dataclass
class KeptSeed:
    """A seed input of the sampler chain that cannot take the seed: it is linked to a node whose number must not
    follow the seed, or it holds something other than an integer."""

    node: str
    name: str
    source: str
    why: str
    start: int


def _seed_source(graph: dict, source: str) -> tuple[str | None, str]:
    """The input of `source` that holds the seed, or why the seed cannot be set there.

    Only a constant that nothing but seed inputs read may change with the seed: a number that also feeds a width
    or a step count would change it too, and a node fed by another node has no number of its own to set."""
    for nid, node in graph.items():
        for name, value in node["inputs"].items():
            if is_link(value) and str(value[0]) == source and name not in SEED_INPUTS:
                return None, f"which also sets {name} on node {nid}"
    inputs = graph[source]["inputs"]
    feeder = next((str(v[0]) for v in inputs.values() if is_link(v)), None)
    if feeder:
        return None, f"which is fed by node {feeder}"
    keys = [k for k in SEED_SOURCE_INPUTS if _number(inputs.get(k))]
    if len(keys) > 1:
        return None, f"which holds more than one number ({', '.join(keys)})"
    if keys:
        return keys[0], ""
    odd = next((k for k in SEED_SOURCE_INPUTS if k in inputs), None)
    if odd:
        return None, f"where {odd} is {inputs[odd]!r}, not an integer"
    return None, "which holds no whole number in " + ", ".join(SEED_SOURCE_INPUTS)


def linked_seed_source(graph: dict, carriers: list[str]) -> KeptSeed | None:
    """A seed input of the sampler chain that seed_inputs cannot write to, and why.

    start is the number to give the sampler's own seed: the seed ComfyUI reads there now, when there is just one."""
    for nid in carriers:
        inputs = graph[nid]["inputs"]
        for name in SEED_INPUTS:
            value = inputs.get(name)
            if is_link(value) and str(value[0]) in graph:
                source = str(value[0])
                key, why = _seed_source(graph, source)
                if key is None:
                    found = [_whole(graph[source]["inputs"].get(k)) for k in SEED_SOURCE_INPUTS]
                    numbers = [n for n in found if n is not None]
                    return KeptSeed(nid, name, source, why, numbers[0] if len(numbers) == 1 else 1)
            elif name in inputs and not is_link(value) and not _number(value):
                start = _whole(value)
                return KeptSeed(nid, name, nid, f"where it is {value!r}, not an integer", 1 if start is None else start)
    return None


def seed_inputs(graph: dict, carriers: list[str]) -> list[tuple[str, str]]:
    """The (node, input) pairs that hold the sampler chain's seed as a number.

    A seed input linked to a constant node that feeds only seeds, such as a PrimitiveInt, counts as that
    node's number input."""
    found: list[tuple[str, str]] = []
    for nid in carriers:
        for name in SEED_INPUTS:
            value = graph[nid]["inputs"].get(name)
            target = (nid, name) if _number(value) else None
            if is_link(value) and str(value[0]) in graph:
                key, _ = _seed_source(graph, str(value[0]))
                target = (str(value[0]), key) if key else None
            if target and target not in found:
                found.append(target)
    return found


def guider_of(graph: dict, sampler_id: str) -> str | None:
    link = graph[sampler_id]["inputs"].get("guider")
    return str(link[0]) if is_link(link) and str(link[0]) in graph else None


@dataclass
class PromptTargets:
    positive: list[tuple[str, str]] = field(default_factory=list)  # (node_id, input_name)
    negative: list[tuple[str, str]] = field(default_factory=list)
    negative_state: str = "absent"  # "text", "zeroed", "shared", "absent"


def _text_inputs(graph: dict, node_id: str) -> list[str]:
    inputs = graph[node_id]["inputs"]
    return [k for k in TEXT_INPUTS if isinstance(inputs.get(k), str) or is_link(inputs.get(k))]


def _resolve_text_target(graph: dict, node_id: str, name: str) -> tuple[str, str] | None:
    value = graph[node_id]["inputs"].get(name)
    if isinstance(value, str):
        return (node_id, name)
    if is_link(value):
        src = str(value[0])
        if src in graph:
            for key in STRING_SOURCE_INPUTS:
                if isinstance(graph[src]["inputs"].get(key), str):
                    return (src, key)
    return None


def _trace_conditioning(graph: dict, link: Any, role: str) -> tuple[list[tuple[str, str]], bool]:
    """Follow one conditioning input back to the text encoders. Returns (targets, zeroed)."""
    targets: list[tuple[str, str]] = []
    zeroed = False
    stack = [link] if is_link(link) else []
    seen: set[str] = set()
    while stack:
        nid = str(stack.pop()[0])
        if nid in seen or nid not in graph:
            continue
        seen.add(nid)
        node = graph[nid]
        if node["class_type"] == "ConditioningZeroOut":
            zeroed = True
            continue
        names = _text_inputs(graph, nid)
        if names:
            for name in names:
                target = _resolve_text_target(graph, nid, name)
                if target and target not in targets:
                    targets.append(target)
            continue
        inputs = node["inputs"]
        if is_link(inputs.get(role)):
            stack.append(inputs[role])
            continue
        for key, value in inputs.items():
            if not is_link(value) or key in NON_CONDITIONING_INPUTS:
                continue
            if key.startswith(CONDITIONING_PREFIXES) or key in ("positive", "base_cond"):
                stack.append(value)
    return targets, zeroed


def prompt_targets(graph: dict, sampler_id: str) -> PromptTargets:
    node_inputs = graph[sampler_id]["inputs"]
    guider = guider_of(graph, sampler_id)
    if guider:
        node_inputs = graph[guider]["inputs"]
    pos_link = node_inputs.get("positive") or node_inputs.get("conditioning") or node_inputs.get("cond1")
    positive, _ = _trace_conditioning(graph, pos_link, "positive")
    result = PromptTargets(positive=positive)
    neg_link = node_inputs.get("negative")
    if not is_link(neg_link):
        result.negative_state = "absent"
        return result
    negative, zeroed = _trace_conditioning(graph, neg_link, "negative")
    pos_nodes = {nid for nid, _ in positive}
    own = [t for t in negative if t[0] not in pos_nodes]
    if own:
        result.negative = own
        result.negative_state = "text"
    elif zeroed:
        result.negative_state = "zeroed"
    elif negative:
        result.negative_state = "shared"
    else:
        result.negative_state = "absent"
    return result


@dataclass
class Change:
    node_id: str
    input_name: str
    old: Any
    new: Any


@dataclass
class Patch:
    prompt: str | None = None
    negative: str | None = None
    seed: int | None = None
    steps: int | None = None
    cfg: float | None = None
    denoise: float | None = None
    sampler_name: str | None = None
    scheduler: str | None = None
    width: int | None = None
    height: int | None = None
    batch: int | None = None
    sets: list[tuple[str, str, Any]] = field(default_factory=list)  # (node_id, input, value)


@dataclass
class PatchResult:
    graph: dict
    changes: list[Change]
    warnings: list[str]


def parse_set(spec: str) -> tuple[str, str, Any]:
    """Parse NODE.INPUT=VALUE; VALUE is JSON when it parses, else a plain string."""
    if "=" not in spec or "." not in spec.split("=", 1)[0]:
        raise GraphError(f"--set expects NODE.INPUT=VALUE, got {spec!r}")
    left, raw = spec.split("=", 1)
    node_id, name = left.split(".", 1)
    try:
        value: Any = json.loads(raw)
    except ValueError:
        value = raw
    return node_id.strip().lstrip("#"), name.strip(), value


def sampler_names(text: str) -> tuple[str, str | None]:
    """ComfyUI sampler and implied scheduler for a WebUI-style name ('DPM++ 2M Karras', 'Euler a');
    any other text comes back unchanged."""
    key = re.sub(r"[^a-z0-9]", "", text.lower().replace("++", "pp"))
    scheduler = None
    for tail, name in WEBUI_SCHEDULER_TAILS:
        if key.endswith(tail) and key != tail:
            key, scheduler = key[: -len(tail)], name
            break
    sampler = WEBUI_SAMPLERS.get(key)
    return (sampler, scheduler) if sampler else (text, None)


def apply(graph: dict, patch: Patch) -> PatchResult:
    g = copy.deepcopy(graph)
    changes: list[Change] = []
    warnings: list[str] = []

    def put(nid: str, name: str, value: Any) -> None:
        old = g[nid]["inputs"].get(name)
        if old != value:
            g[nid]["inputs"][name] = value
            changes.append(Change(nid, name, old, value))

    sampler = main_sampler(g)
    wants_sampler = any(
        v is not None
        for v in (patch.prompt, patch.negative, patch.seed, patch.steps, patch.cfg, patch.denoise,
                  patch.sampler_name, patch.scheduler, patch.width, patch.height, patch.batch)
    )
    if sampler is None and wants_sampler:
        warnings.append("no sampler node found (no node takes a linked latent_image); only --set applies")

    if sampler is not None:
        carriers = parameter_nodes(g, sampler)
        guider = guider_of(g, sampler)
        if guider:
            carriers.append(guider)

        def put_first(names: tuple[str, ...], value: Any, label: str) -> None:
            for nid in carriers:
                for name in names:
                    current = g[nid]["inputs"].get(name)
                    if current is not None and not is_link(current):
                        put(nid, name, value)
                        return
            warnings.append(f"--{label}: no {'/'.join(names)} input found on the main sampler chain")

        if patch.seed is not None:
            slots = seed_inputs(g, carriers)
            for nid, name in slots:
                put(nid, name, patch.seed)
            kept = None if slots else linked_seed_source(g, carriers)
            if kept and (kept.node, kept.name) not in {(n, i) for n, i, _ in patch.sets}:
                warnings.append(f"--seed: the sampler's seed comes from node {kept.source}, {kept.why}, "
                                "so it was left alone")
            elif not slots and not kept:
                warnings.append("--seed: no seed or noise_seed input found on the main sampler chain")
        if patch.steps is not None:
            put_first(("steps",), patch.steps, "steps")
        if patch.cfg is not None:
            put_first(("cfg",), patch.cfg, "cfg")
        if patch.denoise is not None:
            put_first(("denoise",), patch.denoise, "denoise")
        scheduler = patch.scheduler
        if patch.sampler_name is not None:
            sampler_name, implied = sampler_names(patch.sampler_name)
            put_first(("sampler_name",), sampler_name, "sampler")
            scheduler = scheduler or implied
        if scheduler is not None:
            put_first(("scheduler",), scheduler, "scheduler")
        others = [n for n in samplers(g) if n != sampler]
        changed = [name for name, value in (("steps", patch.steps), ("cfg", patch.cfg), ("denoise", patch.denoise),
                                            ("sampler", patch.sampler_name), ("scheduler", patch.scheduler))
                   if value is not None]
        if others and changed:
            warnings.append(f"--{', --'.join(changed)} changed the first sampler (#{sampler}) only; this graph has more "
                            f"samplers ({', '.join('#' + n for n in others)}): change them with --set NODE.INPUT=VALUE "
                            "if they should match")

        if any(v is not None for v in (patch.width, patch.height, patch.batch)):
            latent = empty_latent_of(g, sampler)
            if latent is None:
                warnings.append("--size/--batch: the main sampler does not start from an empty latent (image-to-image graph?)")
            else:
                if patch.width is not None:
                    put(latent, "width", patch.width)
                if patch.height is not None:
                    put(latent, "height", patch.height)
                if patch.batch is not None:
                    if "batch_size" in g[latent]["inputs"]:
                        put(latent, "batch_size", patch.batch)
                    else:
                        warnings.append("--batch: the latent node has no batch_size input")

        if patch.prompt is not None or patch.negative is not None:
            targets = prompt_targets(g, sampler)
            if patch.prompt is not None:
                if not targets.positive:
                    warnings.append("--prompt: no text encoder found on the positive path; use --set NODE.text=...")
                for nid, name in targets.positive:
                    put(nid, name, patch.prompt)
            if patch.negative is not None:
                if targets.negative_state == "text":
                    for nid, name in targets.negative:
                        put(nid, name, patch.negative)
                    cfg = next((g[n]["inputs"]["cfg"] for n in carriers
                                if isinstance(g[n]["inputs"].get("cfg"), (int, float))), None)
                    if cfg is not None and abs(cfg - 1.0) < 1e-6:
                        warnings.append("--negative has no effect at cfg 1: ComfyUI skips the negative prompt there")
                elif targets.negative_state == "zeroed":
                    warnings.append("--negative ignored: this graph zeroes the negative (typical for cfg 1 models)")
                elif targets.negative_state == "shared":
                    warnings.append("--negative ignored: negative and positive share one text encoder")
                else:
                    warnings.append("--negative ignored: this graph has no negative prompt input")

    for node_id, name, value in patch.sets:
        if node_id not in g:
            raise GraphError(f"--set: node {node_id!r} does not exist (ids: {', '.join(sorted(g, key=_id_key)[:30])})")
        put(node_id, name, value)

    return PatchResult(g, changes, warnings)


def describe(graph: dict) -> dict:
    """Summary of the roles found, for `comfy inspect`."""
    sampler = main_sampler(graph)
    info: dict[str, Any] = {
        "nodes": len(graph),
        "node_types": node_types(graph),
        "samplers": [title(graph, s) for s in samplers(graph)],
        "main_sampler": title(graph, sampler) if sampler else None,
    }
    if sampler:
        targets = prompt_targets(graph, sampler)
        info["positive"] = [f"#{n}.{k}" for n, k in targets.positive]
        info["negative"] = [f"#{n}.{k}" for n, k in targets.negative]
        info["negative_state"] = targets.negative_state
        latent = empty_latent_of(graph, sampler)
        if latent:
            inputs = graph[latent]["inputs"]
            info["size"] = [inputs.get("width"), inputs.get("height")]
            info["batch"] = inputs.get("batch_size")
        settings: dict[str, Any] = {}
        carriers = parameter_nodes(graph, sampler)
        guider = guider_of(graph, sampler)
        if guider:
            carriers.append(guider)
        for nid in carriers:
            for name in ("seed", "noise_seed", "steps", "cfg", "denoise", "sampler_name", "scheduler"):
                value = graph[nid]["inputs"].get(name)
                if value is not None and not is_link(value) and name not in settings:
                    settings[name] = value
        info["settings"] = settings
    outputs = [title(graph, nid) for nid in topo_order(graph) if graph[nid]["class_type"].startswith(("Save", "Preview"))]
    info["outputs"] = outputs
    return info
