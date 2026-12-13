# SPDX-License-Identifier: Apache-2.0
"""Repaint one area of a finished image with the image's own workflow: crop it, render it larger, paste it back."""

from __future__ import annotations

import copy
import random
from typing import Any

from . import graph as graphlib

AREAS = ("top-left", "top", "top-right", "left", "middle", "right", "bottom-left", "bottom", "bottom-right")
DECODERS = ("VAEDecode", "VAEDecodeTiled")
SAVERS = ("SaveImage", "PreviewImage")


class RepairError(Exception):
    """The workflow cannot be turned into a repaint."""


def area_box(area: str, width: int, height: int) -> tuple[int, int, int, int]:
    """The 45% tile of a 3x3 grid that the area names."""
    if area not in AREAS:
        raise RepairError(f"unknown area {area!r}; use one of: {', '.join(AREAS)}")
    row = 0 if area.startswith("top") else 2 if area.startswith("bottom") else 1
    col = 0 if area.endswith("left") else 2 if area.endswith("right") else 1
    tw, th = int(width * 0.45), int(height * 0.45)
    x, y = round(col * (width - tw) / 2), round(row * (height - th) / 2)
    return x, y, x + tw, y + th


def point_side(width: int, height: int) -> int:
    """Side of the square repainted around a point: 30% of the shorter side, at least 192 px."""
    short = min(width, height)
    return min(short, max(192, round(0.3 * short)))


def point_box(text: str, width: int, height: int) -> tuple[int, int, int, int]:
    """The square around a point given as fractions of the width and height (0.5,0.5 is the centre)."""
    try:
        fx, fy = (float(v) for v in text.split(","))
    except ValueError:
        raise RepairError(f"--at wants two fractions x,y between 0 and 1, got {text!r}") from None
    if not (0 <= fx <= 1 and 0 <= fy <= 1):
        raise RepairError(f"--at {text}: both numbers must be between 0 and 1 (fractions of the width and height)")
    side = point_side(width, height)
    x0 = min(max(0, round(fx * width - side / 2)), width - side)
    y0 = min(max(0, round(fy * height - side / 2)), height - side)
    return x0, y0, x0 + side, y0 + side


def parse_box(text: str, width: int, height: int) -> tuple[int, int, int, int]:
    try:
        x0, y0, x1, y1 = (int(round(float(v))) for v in text.split(","))
    except ValueError:
        raise RepairError(f"--box wants four pixel numbers x0,y0,x1,y1, got {text!r}") from None
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(width, x1), min(height, y1)
    if x1 - x0 < 32 or y1 - y0 < 32:
        raise RepairError(f"--box {text} leaves less than 32 pixels on a side inside a {width}x{height} image")
    return x0, y0, x1, y1


def _walk_up(g: dict, start: Any, want) -> str | None:
    stack = [start] if graphlib.is_link(start) else []
    seen: set[str] = set()
    while stack:
        nid = str(stack.pop(0)[0])
        if nid in seen or nid not in g:
            continue
        seen.add(nid)
        if want(nid):
            return nid
        stack.extend(v for v in g[nid]["inputs"].values() if graphlib.is_link(v))
    return None


def final_pass(g: dict) -> tuple[str, str]:
    """The VAE decode that feeds the first save node, and the sampler whose latent it decodes."""
    savers = [nid for nid in graphlib.topo_order(g) if g[nid]["class_type"] in SAVERS]
    if not savers:
        raise RepairError("the workflow has no SaveImage or PreviewImage node")
    decode = _walk_up(g, g[savers[0]]["inputs"].get("images"), lambda n: g[n]["class_type"] in DECODERS)
    if decode is None:
        raise RepairError("no VAE Decode feeds the saved image")
    sampler = _walk_up(g, g[decode]["inputs"].get("samples"),
                       lambda n: graphlib.is_link(g[n]["inputs"].get("latent_image")))
    if sampler is None:
        raise RepairError("no sampler feeds the VAE Decode of the saved image")
    if not graphlib.is_link(g[decode]["inputs"].get("vae")):
        raise RepairError("the VAE Decode has no VAE input")
    return decode, sampler


def _reachable(g: dict, root: str) -> set[str]:
    keep: set[str] = set()
    stack = [root]
    while stack:
        nid = stack.pop()
        if nid in keep or nid not in g:
            continue
        keep.add(nid)
        stack.extend(str(v[0]) for v in g[nid]["inputs"].values() if graphlib.is_link(v))
    return keep


def _even16(value: float) -> int:
    return max(64, int(round(value / 16)) * 16)


def build(workflow: dict, image_name: str, size: tuple[int, int], box: tuple[int, int, int, int], denoise: float,
          seed: int | None = None, add: str = "", long_side: int = 1024) -> tuple[dict, int | None]:
    """The repaint graph and the seed its sampler reads, None when the sampler takes no seed."""
    g = copy.deepcopy(workflow)
    decode, sampler = final_pass(g)
    vae = g[decode]["inputs"]["vae"]
    width, height = size
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    scale = long_side / max(w, h)
    numbers = [int(k) for k in g if str(k).isdigit()]
    ids = iter(str(n) for n in range(max(numbers, default=0) + 1, 10 ** 9))

    def add_node(class_type: str, **inputs: Any) -> str:
        nid = next(ids)
        g[nid] = {"class_type": class_type, "inputs": inputs}
        return nid

    load = add_node("LoadImage", image=image_name)
    crop = add_node("ImageCrop", image=[load, 0], width=w, height=h, x=x0, y=y0)
    big = add_node("ImageScale", image=[crop, 0], upscale_method="lanczos", width=_even16(w * scale),
                   height=_even16(h * scale), crop="disabled")
    latent = add_node("VAEEncode", pixels=[big, 0], vae=vae)
    g[sampler]["inputs"]["latent_image"] = [latent, 0]
    pixels = add_node("VAEDecode", samples=[sampler, 0], vae=vae)
    back = add_node("ImageScale", image=[pixels, 0], upscale_method="lanczos", width=w, height=h, crop="disabled")
    feather = max(4, min(w, h) // 8)
    solid = add_node("SolidMask", value=1.0, width=w, height=h)
    mask = add_node("FeatherMask", mask=[solid, 0], left=0 if x0 == 0 else feather, top=0 if y0 == 0 else feather,
                    right=0 if x1 == width else feather, bottom=0 if y1 == height else feather)
    paste = add_node("ImageCompositeMasked", destination=[load, 0], source=[back, 0], x=x0, y=y0,
                     resize_source=False, mask=[mask, 0])
    save = add_node("SaveImage", images=[paste, 0], filename_prefix="comfy_fix")
    keep = _reachable(g, save)
    g = {nid: node for nid, node in g.items() if nid in keep}

    carriers = graphlib.parameter_nodes(g, sampler)
    if not any(isinstance(g[n]["inputs"].get("denoise"), (int, float)) for n in carriers):
        raise RepairError("the sampler of this workflow has no denoise setting (for example KSamplerAdvanced), "
                          "so it cannot repaint part of an image")
    if add:
        for nid, name in graphlib.prompt_targets(g, sampler).positive:
            text = g[nid]["inputs"].get(name)
            if isinstance(text, str):
                g[nid]["inputs"][name] = f"{text.rstrip().rstrip(',')}, {add}" if text.strip() else add
    seed = random.randint(0, 2 ** 32 - 1) if seed is None else seed
    kept = None if graphlib.seed_inputs(g, carriers) else graphlib.linked_seed_source(g, carriers)
    if kept:
        # apply leaves alone a seed shared with another setting, fed by another node or not a number;
        # a repaint samples anew, so its sampler takes the seed itself.
        g[kept.node]["inputs"][kept.name] = seed
        keep = _reachable(g, save)
        g = {nid: node for nid, node in g.items() if nid in keep}
    if not graphlib.seed_inputs(g, carriers):
        return graphlib.apply(g, graphlib.Patch(denoise=denoise)).graph, None
    result = graphlib.apply(g, graphlib.Patch(denoise=denoise, seed=seed))
    return result.graph, seed
