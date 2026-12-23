"""A second node pack for a desk without a graphics card, copied to `custom_nodes/zz_stand_in/__init__.py`. ComfyUI checks every graph as ever;
once it is in the queue, what a model would draw is a plain picture of the right kind and size. Cards without a model draw themselves."""
import json
import os
import sys
import time
from pathlib import Path

import folder_paths
import numpy as np
import torch
from PIL import Image, ImageChops, ImageDraw
from server import PromptServer


def _part(name):
    """A part of the pack, which ComfyUI may have loaded before this one or after it."""
    hub = next(name for name, module in list(sys.modules.items()) if name.endswith(".hub") and hasattr(module, "operation"))
    return sys.modules[hub.removesuffix("hub") + name]


class UnderlightStandIn:
    CATEGORY = "trial"
    FUNCTION = "draw"
    RETURN_TYPES = ()
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"kind": ("STRING",), "count": ("INT",), "width": ("INT",), "height": ("INT",), "says": ("STRING",), "at": ("STRING",)}}

    def draw(self, kind, count, width, height, says, at):
        folder = Path(folder_paths.get_output_directory(), "underlight")
        folder.mkdir(parents=True, exist_ok=True)
        stem = f"stand-in-{time.time_ns():x}"
        files = []
        for number in range(count):
            file = folder / f"{stem}-{number}.png"
            _picture(width, height, f"{says}\n{number + 1}").save(file)
            files.append(file.name)
        told = {"images": [{"filename": file, "subfolder": "underlight", "type": "output"} for file in files]}
        if kind == "clip":
            _film(folder / f"{stem}.mp4", width, height)
            told["images"].append({"filename": f"{stem}.mp4", "subfolder": "underlight", "type": "output"})
        if kind == "model":
            glb, form = _part("solid.glb"), _part("solid.form")
            solid = _block(glb)
            glb.write(solid, folder / f"{stem}.glb")
            told |= {"3d": [{"filename": f"{stem}.glb", "subfolder": "underlight", "type": "output"}], "underlight_facts": [{}, form.facts(solid)]}
        return {"ui": told}


class UnderlightStandInSight:
    """What the page asks for before anything is drawn: how deep a picture is, and what stands out in it."""

    CATEGORY = "trial"
    FUNCTION = "look"
    RETURN_TYPES = ("*",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"kind": ("STRING",)}, "optional": {"image": ("IMAGE",)}}

    def look(self, kind, image=None):
        if kind == "network":
            return (self,)
        high, wide = image.shape[1:3]
        return ({"depth": torch.linspace(0, 1, high)[None, :, None].expand(1, high, wide).clone()},)

    def encode_image(self, image):
        high, wide = image.shape[1:3]
        middle = torch.zeros(1, high, wide)
        middle[:, high // 4 : high * 3 // 4, wide // 4 : wide * 3 // 4] = 1
        return middle


_SIGHT = {"DA3Inference": "depth", "LoadBackgroundRemovalModel": "network"}


def _sees(graph):
    def standing_in(node):
        if node["class_type"] not in _SIGHT:
            return node
        kind = _SIGHT[node["class_type"]]
        return {"class_type": "UnderlightStandInSight", "inputs": {"kind": kind, **({"image": node["inputs"]["image"]} if kind == "depth" else {})}}

    return {id: standing_in(node) for id, node in graph.items()}


def _picture(width, height, says):
    across, down = np.meshgrid(np.linspace(60, 200, width), np.linspace(40, 180, height))
    picture = Image.fromarray(np.stack([across, down, np.full_like(across, 120)], 2).astype(np.uint8))
    ImageDraw.Draw(picture).multiline_text((width // 20, height // 20), says, fill="white", font_size=max(12, width // 20))
    return picture


def _film(path, width, height):
    import av

    with av.open(str(path), "w") as film:
        stream = film.add_stream("libx264", rate=16)
        stream.width, stream.height, stream.pix_fmt = width // 2 * 2, height // 2 * 2, "yuv420p"
        still = _picture(stream.width, stream.height, "clip")
        for number in range(8):
            film.mux(stream.encode(av.VideoFrame.from_image(ImageChops.offset(still, number * stream.width // 16, 0))))
        film.mux(stream.encode())


def _block(glb):
    corners = np.array([[x, y, z] for x in (0, 0.1) for y in (0, 0.2) for z in (0, 0.1)], float)
    sides = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return glb.Solid(corners, np.array([face for a, b, c, d in sides for face in ([a, b, c], [a, c, d])]))


def _stands_in(note):
    card = _part("cards.shelf").cards().get(note.get("card", ""))
    # Elsewhere than on Windows no browser sets the letters.
    return card and (card.choice(note["choice"]).model or card.id == "lettering" and os.name != "nt") and card


def _put(item):
    number, prompt_id, graph, extra, ends, *rest = item
    note = (((extra.get("extra_pnginfo") or {}).get("workflow") or {}).get("extra") or {}).get("underlight") or {}
    if not note:
        graph = _sees(graph)
    if card := _stands_in(note):
        settings, says = note.get("settings", {}), f"{card.id}\n{note['choice']}"
        kind = {"clip": "clip", "model": "model"}.get(card.gives, "picture")
        count = int(settings.get("count", 1)) if card.gives == "drafts" else 1
        size = {"width": int(settings.get("width") or 1024), "height": int(settings.get("height") or 768)}
        graph = {id: {"class_type": "UnderlightStandIn", "inputs": {"kind": kind, "count": count, **size, "says": says, "at": json.dumps(time.time_ns())}} for id in ends if graph[id]["class_type"] != "PreviewImage"}
        ends = [*graph]
    return _queue_put((number, prompt_id, graph, extra, ends, *rest))


_queue = PromptServer.instance.prompt_queue
_queue_put, _queue.put = _queue.put, _put
NODE_CLASS_MAPPINGS = {"UnderlightStandIn": UnderlightStandIn, "UnderlightStandInSight": UnderlightStandInSight}
