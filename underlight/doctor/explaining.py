"""Turns what ComfyUI says when it refuses or stops into a sentence of ours. What is not known here stays as it was."""
from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from pathlib import Path

from .. import machine
from ..hub import Call, Repair, Trouble, jobs, near, sheets
from ..models import called, terms, told_size
from . import known_messages, model_files, silent
from .around import Around
from .at_work import home_of
from .folders import drive_of
from .graphs import Graph, drawings, is_larger
from .last_run import last_run

Said = Callable[[Around, jobs.Failure, "re.Match[str]"], "Trouble | None"]
_rules: list[tuple[re.Pattern[str], Said]] = []
_CARD_FULL = r"OutOfMemoryError|Allocation on device|(?:CUDA|HIP) out of memory|CUDA error: out of memory|out of memory on your GPU"


def says(pattern: str) -> Callable[[Said], Said]:
    """What ComfyUI's words mean. The first rule that matches and has an answer is believed."""

    def register(rule: Said) -> Said:
        _rules.append((re.compile(pattern, re.I | re.S), rule))
        return rule

    return register


@jobs.explains
def explain(call: Call, failure: jobs.Failure) -> Trouble | None:
    around = Around(call)
    words = f"{failure.kind}: {failure.message}"
    for pattern, rule in _rules:
        if (found := pattern.search(words)) and (trouble := rule(around, failure, found)):
            return trouble
    pack = _pack_of_others(around, failure)
    if pack and pack.code == "pack_in_the_way":
        return pack
    return known_messages.known(failure) or pack


@says(r"Value not in list:? (\w+): '([^']*)' not in")
def not_in_list(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble | None:
    port, given = found[1], found[2]
    name = given.replace("\\", "/").rsplit("/", 1)[-1]
    if not re.search(r"\.(safetensors|sft|ckpt|pt|pth|bin|gguf|onnx)$", name, re.I):
        return Trouble("choice_not_known", input=port, given=given)
    if bundle := model_files.bundle_with(name):
        if any(path.name == name for path in around.files):
            return None
        return Trouble("model_missing", Repair("get_ready", {"model": bundle}), model=called(bundle), files=name, size=told_size(model_files.by_name()[name]["bytes"]), terms=terms(bundle))
    known = [path.name for path in around.files]
    return Trouble("file_not_here", file=name, nearest=", ".join(near(name, known)[:2]) or "-")


@says(r"Node '([^']+)' not found|Cannot execute because node (\S+) does not exist")
def node_not_known(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    failed = around.start.failed if around.start else {}
    node = found[1] or found[2]
    if failed:
        return Trouble("node_of_broken_pack", Repair("check_computer"), node=node, packs=", ".join(failed))
    return Trouble("node_not_known", node=node)


@says(r"Invalid (?:image|audio|video) file: ([^;\n]+)|No such file or directory: '([^']*[\\/]input[\\/][^']+)'")
def input_gone(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    return Trouble("input_picture_gone", file=re.split(r"[\\/]", (found[1] or found[2]).strip())[-1])


@says(r"UnidentifiedImageError|cannot identify image file|Truncated File Read|image file is truncated")
def input_unreadable(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    return Trouble("input_picture_unreadable", said=failure.message.splitlines()[0][:200])


@says(_CARD_FULL)
def card_full(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    sheet, version = jobs.place_of(failure)
    if not sheet and (run := last_run(around)) and run.graph == failure.graph:
        sheet, version = run.sheet, run.version
    return full_card(around, card_step(failure.node), failure.graph, sheet, version)


def full_card(around: Around, step: str, graph: Graph | None, sheet: str, version: str) -> Trouble:
    """With the way that is left. What was just tried is not offered again."""
    code = f"card_full_{step}"
    if _helps(around, step, graph or {}, sheet, version):
        return Trouble(code, Repair("repair", {"id": code}))
    return (jobs.less.lighter(around.call, sheet, version, step) if sheet and jobs.less else None) or Trouble(code)


def _helps(around: Around, step: str, graph: Graph, sheet: str, version: str) -> bool:
    if step == "drawing":
        return any(is_larger(graph, drawing.size) for drawing in drawings(graph))
    if step == "decoding":
        return any(node["class_type"] == "VAEDecode" for node in graph.values())
    paper = sheets.read(around.call, sheet) if sheet else None
    before = paper.version(version).source if paper else ""
    return not (before and (paper.version(before).trouble or {}).get("code") == "card_full_loading")


def card_step(node: str) -> str:
    return "loading" if "Loader" in node else "decoding" if "Decode" in node else "drawing"


def speaks_of_a_full_card(text: str) -> bool:
    return bool(re.search(_CARD_FULL, text, re.I))


@says(r"\S")
def after_a_full_card(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble | None:
    """ComfyUI passes on only the last exception. The full card that it came from stands in its window."""
    first = failure.message.strip().splitlines()[0]
    end = around.window.rfind(first) if first else -1
    if end < 0:
        return None
    memory_graph = "aimdo memory compile error" in failure.message
    marks = ("Prompt executed in",) if memory_graph else ("Prompt executed in", "!!! Exception during processing !!!")
    earlier = around.window[max(0, *(around.window.rfind(mark, 0, end) for mark in marks)):end]
    chained = memory_graph or "another exception occurred" in earlier or "direct cause of the following exception" in earlier
    return card_full(around, failure, found) if chained and speaks_of_a_full_card(earlier) else None


@says(r"DefaultCPUAllocator|not enough memory|WinError 1455|paging file is too small|MemoryError|std::bad_alloc|bad allocation")
def memory_full(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    return Trouble("memory_full", Repair("repair", {"id": "memory_full"}))


@says(r"No space left on device|WinError 112|not enough space on the disk|Errno 28")
def disk_full(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    drive, name = drive_of(around.call.places.output)
    try:
        free = told_size(shutil.disk_usage(drive).free)
    except OSError:
        free = "0 GB"
    return Trouble("disk_full", drive=name, free=free)


@says(r"extends past the end of the file|header is incomplete|corrupt or invalid|corrupt/incomplete|MetadataIncompleteBuffer|HeaderTooSmall|InvalidHeader|incomplete metadata|invalid header length|PytorchStreamReader failed|header too large")
def unreadable(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble | None:
    named = re.search(r"File path: (.+)", failure.message)
    path = Path(named[1].strip()) if named else _file_of(around, failure)
    if path is None:
        return None
    seen = model_files.fault_of(around, path)
    return seen.trouble if seen else Trouble("model_unreadable", Repair("repair", {"id": f"model_unreadable:{path.name}"}), file=path.name)


@says(r"Could not detect model type of: (.+?)(?:\n|$)")
def not_a_model_we_know(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    path = Path(found[1].strip())
    code = "lora_as_model" if silent.is_lora(path) else "model_not_known"
    return Trouble(code, file=path.name)


@says(r"(clip|vae) input is invalid: None|(vae) is invalid: None")
def checkpoint_without(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    return Trouble("checkpoint_without_vae" if "vae" in found[0].lower() else "checkpoint_without_reader")


@says(r"mat1 and mat2 shapes|size mismatch for|shapes cannot be multiplied|must match the size of tensor|expected input\S* to have \d+ channels|Sizes of tensors must match")
def shapes(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    for one in silent.faults(failure.graph, around.file_named):
        if one.trouble.code in ("wrong_partner_file", "lora_for_another"):
            return one.trouble
    return Trouble("parts_do_not_fit", Repair("check_computer"), node=failure.node, said=failure.message.splitlines()[0][:200])


@says(r"driver on your system is too old|CUDA driver version is insufficient")
def driver(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    seen = around.computer.graphics
    cards = [] if isinstance(seen, machine.Unknown) else [g for g in seen.gpus if g.vendor == "nvidia"]
    build = around.engine.torch.partition("+")[2]
    builds = cards[0].torch_builds if cards and isinstance(cards[0].torch_builds, tuple) else ()
    needs = next((b.needs_driver for b in builds if b.tag == build), "")
    return Trouble("driver_too_old", have=str(cards[0].driver_version) if cards else "?", needs=needs or "?")


@says(r"Torch not compiled with CUDA|no kernel image is available")
def wrong_torch(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    seen = around.computer.graphics
    card = next((g.name for g in seen.gpus if g.vendor == "nvidia"), "?") if not isinstance(seen, machine.Unknown) else "?"
    if "kernel" in found[0].lower():
        return Trouble("card_not_supported", card=card, build=around.engine.torch.partition("+")[2])
    return Trouble("torch_without_card", card=card)


@says(r"unspecified launch failure|GPU is lost|device not ready|CUDA error: unknown error|device-side assert")
def card_stopped(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    return Trouble("card_stopped", said=found[0])


@says(r"Expected all tensors to be on the same device|to have the same dtype|version_counter for inference tensor")
def half_loaded(around: Around, failure: jobs.Failure, found: re.Match) -> Trouble:
    in_the_way = _pack_of_others(around, failure)
    return in_the_way or Trouble("model_half_loaded", Repair("repair", {"id": "model_half_loaded"}))


def _pack_of_others(around: Around, failure: jobs.Failure) -> Trouble | None:
    """A pack whose code stands in the way of a node that is not its own, or whose own node failed."""
    passed = re.findall(r'File "[^"]*[\\/]custom_nodes[\\/]([^"\\/]+)[\\/]', failure.trace)
    packs = [name for name in passed if name in around.packs]
    if not packs:
        return None
    said = f"{failure.message.splitlines()[0] if failure.message else failure.kind}"[:200]
    home = home_of(failure.node)
    if packs[-1] == home:
        return Trouble("pack_failed", Repair("check_computer"), pack=home, node=failure.node, said=said)
    return Trouble("pack_in_the_way", Repair("repair", {"id": f"pack_in_the_way:{packs[-1]}"}), pack=packs[-1], node=failure.node, said=said)


def _file_of(around: Around, failure: jobs.Failure) -> Path | None:
    for node in failure.graph.values():
        if node.get("class_type") == failure.node:
            for value in node["inputs"].values():
                if isinstance(value, str) and (path := around.file_named(value)):
                    return path
    return None
