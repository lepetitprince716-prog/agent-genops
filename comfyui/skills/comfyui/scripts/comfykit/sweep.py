# SPDX-License-Identifier: Apache-2.0
"""Fixed-seed parameter grids with a contact sheet, so one change can be judged at a time."""

from __future__ import annotations

import csv
import html
import itertools
from pathlib import Path
from typing import Any

from . import png
from .graph import GraphError, Patch, parse_set

SIMPLE_KEYS = {"steps": int, "cfg": float, "denoise": float, "sampler": str, "scheduler": str, "seed": int}


def parse_vary(specs: list[str]) -> list[tuple[str, list[str]]]:
    axes = []
    for spec in specs:
        if "=" not in spec:
            raise GraphError(f"--vary expects KEY=V1,V2 (e.g. cfg=4,5,6), got {spec!r}")
        key, raw = spec.split("=", 1)
        values = [v.strip() for v in raw.split(",") if v.strip()]
        if not values:
            raise GraphError(f"--vary {key}: no values")
        axes.append((key.strip(), values))
    return axes


def cells(axes: list[tuple[str, list[str]]]) -> list[dict[str, str]]:
    keys = [k for k, _ in axes]
    return [dict(zip(keys, combo)) for combo in itertools.product(*(v for _, v in axes))]


def cell_patch(base: Patch, cell: dict[str, str]) -> Patch:
    patch = Patch(**{**base.__dict__, "sets": list(base.sets)})
    for key, raw in cell.items():
        if key in SIMPLE_KEYS:
            try:
                value: Any = SIMPLE_KEYS[key](raw)
            except ValueError:
                kind = "a whole number" if SIMPLE_KEYS[key] is int else "a number"
                raise GraphError(f"--vary {key}: {raw!r} is not {kind}") from None
            if key == "seed" and value < 0:
                raise GraphError(f"--vary seed: a seed is a whole number from 0 up, got {raw}")
            attr = {"sampler": "sampler_name"}.get(key, key)
            setattr(patch, attr, value)
        elif key == "size":
            w, h = parse_size(raw)
            patch.width, patch.height = w, h
        elif "." in key:
            node_id, name, value = parse_set(f"{key}={raw}")
            patch.sets.append((node_id, name, value))
        else:
            raise GraphError(f"--vary {key}: use steps, cfg, denoise, sampler, scheduler, seed, size or NODE.INPUT")
    return patch


def parse_size(raw: str) -> tuple[int, int]:
    try:
        w, h = raw.lower().replace("×", "x").split("x")
        return int(w), int(h)
    except ValueError:
        raise GraphError(f"size must look like 1024x1024, got {raw!r}") from None


def label(cell: dict[str, str]) -> str:
    return " ".join(f"{k}={v}" for k, v in cell.items())


def measure(files: list[str]) -> float | None:
    for f in files:
        if f.lower().endswith(".png"):
            try:
                return round(png.sharpness(Path(f)), 1)
            except png.PNGError:
                return None
    return None


def write_sheet(out_dir: Path, rows: list[dict], heading: str) -> Path:
    with (out_dir / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["cell", "settings", "status", "seconds", "sharpness", "file"])
        for i, row in enumerate(rows, start=1):
            writer.writerow([i, row["label"], row["status"], row["seconds"], row["sharpness"], row["file"] or ""])
    figures = []
    for i, row in enumerate(rows, start=1):
        img = (f'<img src="{html.escape(Path(row["file"]).name)}" loading="lazy">' if row["file"]
               else '<div class="missing">no image</div>')
        figures.append(
            f"<figure>{img}<figcaption><b>{i}</b> {html.escape(row['label'])}<br>"
            f"{row['status']} · {row['seconds']} s · sharpness {row['sharpness']}</figcaption></figure>"
        )
    page = (
        "<!doctype html><meta charset=utf-8><title>sweep</title>"
        "<style>body{font:14px system-ui;margin:16px;background:#111;color:#ddd}"
        "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}"
        "img{width:100%;display:block}figure{margin:0}.missing{aspect-ratio:1;background:#222}</style>"
        f"<h1>{html.escape(heading)}</h1><main>{''.join(figures)}</main>"
    )
    sheet = out_dir / "index.html"
    sheet.write_text(page, encoding="utf-8")
    return sheet
