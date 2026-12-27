"""Faults to break a bench with, on purpose. Each one is put right again by going back through the generator."""
from __future__ import annotations

import http.server
import json
import os
import re
import struct
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from ..hub import Call, places, sheets
from ..models import catalogue


@dataclass(frozen=True)
class Bench:
    call: Call
    packs: Path

    @property
    def kept(self) -> Path:
        """What was in the way of a fault, or is left of one. Nothing is deleted."""
        return self.packs.parent / "broken"

    def folder(self, kind: str) -> Path:
        return next(folder for folder in self.call.places.models[kind] if folder.name == kind)

    def model(self) -> Path:
        """The smallest file of our list that lies in this bench's own folders."""
        files = [self.folder(file["folder"]) / file["name"] for file in catalogue()["files"].values() if file["folder"] in self.call.places.models]
        here = [path for path in files if path.is_file()]
        if not here:
            raise SystemExit("This bench has no model file to break. Copy one of the list into its models folder, for example qwen_image_vae.safetensors into models/vae.")
        return min(here, key=lambda path: path.stat().st_size)


@dataclass(frozen=True)
class Fault:
    """`code` is what the doctor has to say. `restart`: it shows once ComfyUI has been started again."""

    name: str
    code: str
    about: str
    work: Callable[[Bench], Iterator[None]]
    restart: bool = False


faults: dict[str, Fault] = {}


def fault(code: str, restart: bool = False) -> Callable:
    def register(work: Callable[[Bench], Iterator[None]]) -> Callable[[Bench], Iterator[None]]:
        faults[work.__name__] = Fault(work.__name__, code, (work.__doc__ or "").strip(), work, restart)
        return work

    return register


@contextmanager
def broken(name: str, bench: Bench) -> Iterator[Fault]:
    going = faults[name].work(bench)
    next(going)
    try:
        yield faults[name]
    finally:
        next(going, None)


@fault("model_cut_short")
def model_cut_short(bench: Bench) -> Iterator[None]:
    """A model file whose download broke off."""
    path = bench.model()
    with path.open("rb") as file:
        start = file.read(path.stat().st_size * 2 // 5)
    yield from _file(bench, path, start)


@fault("model_is_no_model")
def web_page(bench: Bench) -> Iterator[None]:
    """A web page saved under the name of a model."""
    yield from _file(bench, bench.model(), b"<!DOCTYPE html><html><title>Sign in</title><p>You must be signed in to download this file.</html>")


@fault("model_missing")
def model_missing(bench: Bench) -> Iterator[None]:
    """A model that a card needs is gone."""
    yield from _away(bench, [bench.model()])


@fault("model_in_wrong_folder")
def model_in_wrong_folder(bench: Bench) -> Iterator[None]:
    """A model put into the folder for LoRAs."""
    path = bench.model()
    yield from _moved(path, bench.folder("loras") / path.name)


@fault("model_has_another_name")
def model_has_another_name(bench: Bench) -> Iterator[None]:
    """A model that the browser saved with a number behind its name."""
    path = bench.model()
    yield from _moved(path, path.with_name(f"{path.stem} (1){path.suffix}"))


@fault("pack_stops_start", restart=True)
def pack_stops_start(bench: Bench) -> Iterator[None]:
    """A node pack that closes ComfyUI while it starts."""
    yield from _pack(bench, "weather-nodes", 'import sys\n\nprint("weather-nodes: no licence found")\nsys.exit(1)\n')


@fault("pack_hangs_start", restart=True)
def pack_hangs_start(bench: Bench) -> Iterator[None]:
    """A node pack that waits for ever while ComfyUI starts."""
    yield from _pack(bench, "weather-nodes", "import threading\n\nthreading.Event().wait()\n")


@fault("packs_not_tried", restart=True)
def pack_ends_start_early(bench: Bench) -> Iterator[None]:
    """A node pack that kills ComfyUI before any other pack is read."""
    yield from _pack(bench, "a-weather-nodes", "NODE_CLASS_MAPPINGS = {}\n", prestartup="import os\n\nos._exit(3)\n")


@fault("pack_misses_module", restart=True)
def pack_misses_module(bench: Bench) -> Iterator[None]:
    """A node pack without the Python module it needs."""
    yield from _pack(bench, "weather-nodes", "import weather_forecasts\n\nNODE_CLASS_MAPPINGS = {}\n")


@fault("pack_not_loading", restart=True)
def pack_not_loading(bench: Bench) -> Iterator[None]:
    """A node pack made for an older ComfyUI."""
    yield from _pack(bench, "weather-nodes", "from comfy.utils import a_function_that_is_gone\n\nNODE_CLASS_MAPPINGS = {}\n")


@fault("pack_too_deep")
def pack_too_deep(bench: Bench) -> Iterator[None]:
    """A node pack unpacked into a folder of its own name."""
    yield from _pack(bench, "weather-nodes/weather-nodes", "NODE_CLASS_MAPPINGS = {}\n")


@fault("pack_twice")
def pack_twice(bench: Bench) -> Iterator[None]:
    """The same node pack from two downloads."""
    older = _pack(bench, "weather-nodes", "NODE_CLASS_MAPPINGS = {}\n")
    newer = _pack(bench, "weather-nodes-main", "NODE_CLASS_MAPPINGS = {}\n")
    next(older), next(newer)
    os.utime(bench.packs / "weather-nodes" / "__init__.py", (1_700_000_000, 1_700_000_000))
    yield
    next(newer, None), next(older, None)


@fault("pack_in_the_way", restart=True)
def pack_in_the_way(bench: Bench) -> Iterator[None]:
    """A node pack that changes how ComfyUI saves pictures, and fails at it."""
    yield from _pack(bench, "weather-nodes", (
        "import nodes\n\nkept = nodes.SaveImage.save_images\n\n\n"
        "def save_with_weather(self, images, *given, **named):\n    return kept(self, images.weather, *given, **named)\n\n\n"
        "nodes.SaveImage.save_images = save_with_weather\nNODE_CLASS_MAPPINGS = {}\n"
    ))


@fault("port_taken")
def port_taken(bench: Bench) -> Iterator[None]:
    """Another program on ComfyUI's port. ComfyUI has to be closed for this one."""
    port = int(places.last_start().url.rsplit(":", 1)[1])
    server = http.server.HTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield
    server.shutdown()
    server.server_close()


@fault("settings_damaged")
def settings_damaged(bench: Bench) -> Iterator[None]:
    """ComfyUI's settings file broken off in the middle."""
    yield from _file(bench, bench.call.places.user / "default" / "comfy.settings.json", b'{\n    "Comfy.Locale": "en",\n    "Comfy.ColorPalette": "light",\n    "Comfy.Queue')


@fault("folder_in_the_way")
def output_blocked(bench: Bench) -> Iterator[None]:
    """A file where the folder for our pictures should be."""
    folder = bench.call.places.output / "underlight"
    yield from _file(bench, folder, b"")


@fault("folder_is_gone")
def input_gone(bench: Bench) -> Iterator[None]:
    """The folder for pictures given to ComfyUI is gone."""
    yield from _away(bench, [bench.call.places.input])


@fault("words_rewritten")
def words_rewritten(bench: Bench) -> Iterator[None]:
    """A graph that lets a language model rewrite the person's words, as ComfyUI's own template for Krea 2 does."""
    graph = _card("krea2")
    graph["words"]["inputs"]["text"] = ["switch", 0]
    graph["writer"] = {"class_type": "TextGenerate", "inputs": {"clip": ["reader", 0], "prompt": "a red boat in the fog", "max_length": 256, "sampling_mode": "off"}}
    graph["switch"] = {"class_type": "ComfySwitchNode", "inputs": {"switch": True, "on_true": ["writer", 0], "on_false": "a red boat in the fog"}}
    yield from _drawn(bench, graph)


@fault("negative_ignored")
def negative_ignored(bench: Bench) -> Iterator[None]:
    """Words for what should not be in the picture, given to a model that does not read them."""
    graph = _card("anima")
    graph["nothing"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["reader", 0], "text": "rain, people, text"}}
    yield from _drawn(bench, graph)


@fault("lora_half_loaded")
def lora_half_loaded(bench: Bench) -> Iterator[None]:
    """A LoRA loaded with the node for debugging, which leaves most of it out."""
    yield from _drawn(bench, _with_lora(_card("moss"), "LoraLoaderBypassModelOnly", "ink_lines.safetensors"))


@fault("lora_not_connected")
def lora_not_connected(bench: Bench) -> Iterator[None]:
    """A LoRA that lies in the graph with nothing behind it."""
    graph = _card("anima")
    graph["style"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["model", 0], "lora_name": "ink_lines.safetensors", "strength_model": 1.0}}
    yield from _drawn(bench, graph)


@fault("lora_for_another")
def lora_for_another(bench: Bench) -> Iterator[None]:
    """A LoRA made for another model."""
    lora = _file(bench, bench.folder("loras") / "ink_lines.safetensors", _safetensors({"diffusion_model.transformer_blocks.0.attn.to_q.lora_A.weight": [16, 64], "diffusion_model.transformer_blocks.0.attn.to_q.lora_B.weight": [64, 16]}))
    graph = _with_lora(_card("anima"), "LoraLoaderModelOnly", "ink_lines.safetensors")
    name = graph["model"]["inputs"]["unet_name"]
    here = [path for folder in bench.call.places.models["diffusion_models"] for path in folder.glob(f"**/{name}")]
    model = iter(()) if here else _file(bench, bench.folder("diffusion_models") / name, _safetensors({"net.blocks.0.self_attn.q_proj.weight": [64, 64]}))
    drawn = _drawn(bench, graph)
    next(lora), next(model, None), next(drawn)
    yield
    next(drawn, None), next(model, None), next(lora, None)


@fault("wrong_partner_file")
def wrong_text_encoder(bench: Bench) -> Iterator[None]:
    """A text encoder of another model that still runs."""
    graph = _card("anima")
    graph["reader"]["inputs"]["clip_name"] = "qwen3vl_4b_int8_convrot.safetensors"
    yield from _drawn(bench, graph)


@fault("size_too_large")
def size_too_large(bench: Bench) -> Iterator[None]:
    """A picture larger than the model was trained for."""
    graph = _card("anima")
    graph["paper"]["inputs"].update(width=2560, height=1792)
    yield from _drawn(bench, graph)


def _card(model: str) -> dict[str, Any]:
    graph = json.loads((places.PACK / "cards" / "text_to_picture" / "graphs" / f"{model}.json").read_text(encoding="utf-8"))
    graph.pop("_sheet")
    graph["words"]["inputs"]["text"] = "a red boat in the fog"
    return graph


def _with_lora(graph: dict[str, Any], loader: str, name: str) -> dict[str, Any]:
    for node in graph.values():
        if node["inputs"].get("model") == ["model", 0]:
            node["inputs"]["model"] = ["style", 0]
    graph["style"] = {"class_type": loader, "inputs": {"model": ["model", 0], "lora_name": name, "strength_model": 1.0}}
    return graph


def _drawn(bench: Bench, graph: dict[str, Any]) -> Iterator[None]:
    """A finished picture on the desk that carries this graph, as ComfyUI writes it."""
    call = bench.call
    paper = sheets.new(call, "a red boat in the fog")
    picture = call.places.output / "underlight" / f"broken-{paper.id}.png"
    picture.parent.mkdir(parents=True, exist_ok=True)
    notes = PngInfo()
    notes.add_text("prompt", json.dumps(graph))
    Image.new("RGB", (152, 104), "#b9c4c9").save(picture, pnginfo=notes)
    sheets.add(call, paper.id, card="", choice="", idea="a red boat in the fog", prompt="a red boat in the fog", state="done", picture=f"underlight/{picture.name}")
    yield
    _aside(bench, picture)
    _aside(bench, call.places.data / "sheets" / f"{paper.id}.json")


def _pack(bench: Bench, name: str, code: str, prestartup: str = "") -> Iterator[None]:
    folder = bench.packs / name
    folder.mkdir(parents=True)
    (folder / "__init__.py").write_text(code, encoding="utf-8", newline="\n")
    if prestartup:
        (folder / "prestartup_script.py").write_text(prestartup, encoding="utf-8", newline="\n")
    yield
    top = name.split("/")[0]
    for left in bench.packs.iterdir():
        if re.fullmatch(rf"{re.escape(top)}(-\d+)?(\.disabled)?(-\d+)?", left.name):
            _aside(bench, left)


def _file(bench: Bench, path: Path, content: bytes) -> Iterator[None]:
    """Put this file there, and afterwards what was there before."""
    before = bench.kept / "away" / path.name
    before.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        os.rename(path, before)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    yield
    _aside(bench, path)
    if before.exists():
        os.rename(before, path)


def _moved(old: Path, new: Path) -> Iterator[None]:
    new.parent.mkdir(parents=True, exist_ok=True)
    os.rename(old, new)
    yield
    if new.exists():
        os.rename(new, old)


def _away(bench: Bench, paths: list[Path]) -> Iterator[None]:
    # A renamed model would be found again by its size, so it has to leave the models folder.
    several = [_moved(path, bench.kept / "away" / path.name) for path in paths]
    for one in several:
        next(one)
    yield
    for path, one in zip(paths, several):
        _aside(bench, path)
        next(one, None)


def _aside(bench: Bench, path: Path) -> None:
    if not path.exists():
        return
    bench.kept.mkdir(exist_ok=True)
    number = 1
    while (new := bench.kept / f"{number}-{path.name}").exists():
        number += 1
    os.rename(path, new)


def _safetensors(shapes: dict[str, list[int]]) -> bytes:
    """A small file in the form of a model."""
    table, at = {}, 0
    for name, (rows, columns) in shapes.items():
        table[name] = {"dtype": "F16", "shape": [rows, columns], "data_offsets": [at, at + rows * columns * 2]}
        at += rows * columns * 2
    head = json.dumps(table).encode()
    return struct.pack("<Q", len(head)) + head + bytes(at)
