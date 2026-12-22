import math
from dataclasses import dataclass

import numpy as np

from .crop import crop_window
from .marks import Box, crop_marks, guide_lines, mark_margin, round_cut
from .pictures import as_picture, on_white, resample
from .targets import MM_PER_INCH, Orientation, Target, resolve

POSTER_DPI = 150


@dataclass(frozen=True)
class Sheet:
    pixels: np.ndarray
    trim_box: Box
    bleed_box: Box
    dpi: float
    effective_dpi: float
    notes: tuple[str, ...]


def _resolution_notes(effective: float, dpi: float, trim_mm: tuple[float, float]) -> list[str]:
    if effective >= dpi * 0.9:
        return []

    def size_at(at: float) -> str:
        return " x ".join(f"{side * effective / at:.0f}" for side in trim_mm) + " mm"

    wanted = " x ".join(f"{side:g}" for side in trim_mm) + " mm"
    verdict = "will look soft or blocky" if effective < POSTER_DPI else "will look a little soft up close"
    text = (
        f"Not enough pixels for {wanted}: the picture gives {effective:.0f} per inch and {dpi:g} are wanted, so it {verdict}. "
        f"It prints sharply up to about {size_at(dpi)} held in the hand"
    )
    if dpi > POSTER_DPI:
        text += f", or about {size_at(POSTER_DPI)} on a wall seen from a step away"
    return [f"{text}. To print at {wanted}, first enlarge the picture {dpi / effective:.1f} times."]


def print_sheet(
    picture: np.ndarray,
    target: str | Target,
    dpi: float = 300,
    focus: tuple[float, float] = (0.5, 0.4),
    marks: bool = True,
    guides: bool = False,
    zoom: float = 1.0,
    orientation: Orientation = "auto",
) -> Sheet:
    """The trim area holds the largest crop of the paper's shape; bleed comes from the picture where it has more, else from a mirror of its edge."""
    source = as_picture(picture)
    target = resolve(target)
    if target.unit != "mm":
        raise ValueError(f"{target.id} is a screen size; use crop_to for it")
    if not 36 <= dpi <= 1200:
        raise ValueError("dpi is between 36 and 1200")
    notes: list[str] = []
    if source.shape[2] == 4:
        if (source[..., 3] < 1.0).any():
            notes.append("Transparent areas are printed as white paper.")
        source = on_white(source)
    height, width = source.shape[:2]
    trim_mm = target.size_for(width, height, orientation)

    def pixels(mm: float) -> int:
        return round(mm / MM_PER_INCH * dpi)

    trim_w, trim_h = pixels(trim_mm[0]), pixels(trim_mm[1])
    full_w, full_h = (pixels(side + 2 * target.bleed_mm) for side in trim_mm)
    pad_x, pad_y = (full_w - trim_w) // 2, (full_h - trim_h) // 2

    window = crop_window(width, height, trim_w / trim_h, focus, zoom)
    scale = trim_w / (window[2] - window[0])
    start_x, start_y = window[0] - pad_x / scale, window[1] - pad_y / scale

    def covered(start: float, length: int, limit: int) -> tuple[int, int]:
        first = max(0, math.ceil(-start * scale - 1e-6))
        last = min(length, math.floor((limit - start) * scale + 1e-6))
        return first, last

    x0, x1 = covered(start_x, full_w, width)
    y0, y1 = covered(start_y, full_h, height)
    art = resample(source, (start_x + x0 / scale, start_y + y0 / scale, start_x + x1 / scale, start_y + y1 / scale), (x1 - x0, y1 - y0))
    missing = ((y0, full_h - y1), (x0, full_w - x1), (0, 0))
    art = np.pad(art, missing, mode="symmetric")

    mirrored = [name for name, gap in zip(("top", "bottom", "left", "right"), (*missing[0], *missing[1])) if gap > 1]
    if mirrored:
        notes.append(
            f"The picture has nothing beyond its {', '.join(mirrored)} edge, so the {target.bleed_mm:g} mm bleed there is a mirror of the edge. "
            "It is cut off or folded away; check that no face or lettering sits right at that edge."
        )
        spare = max((window[2] - window[0]) * zoom * full_w / trim_w / width, (window[3] - window[1]) * zoom * full_h / trim_h / height)
        needed = math.ceil(spare * 100 + 1) / 100
        if needed > zoom:
            notes[-1] += f" To fill the bleed from the picture instead, set zoom to {needed:g} and keep the focus away from the edges."

    effective = (window[2] - window[0]) / (trim_mm[0] / MM_PER_INCH)
    notes += _resolution_notes(effective, dpi, trim_mm)
    if not target.confirmed:
        notes.append(f"The size of {target.en} has not been confirmed; check it with the print shop.")

    margin = mark_margin(dpi) if marks else 0
    canvas = np.ones((full_h + 2 * margin, full_w + 2 * margin, 3), np.float32)
    canvas[margin:margin + full_h, margin:margin + full_w] = art
    bleed_box = (margin, margin, margin + full_w, margin + full_h)
    trim_box = (margin + pad_x, margin + pad_y, margin + pad_x + trim_w, margin + pad_y + trim_h)
    if marks:
        if target.shape == "circle":
            round_cut(canvas, bleed_box, dpi)
        else:
            crop_marks(canvas, trim_box, bleed_box, dpi)
    if guides:
        guide_lines(canvas, trim_box, pixels(target.safe_mm), dpi, target.shape == "circle")
        notes.append("Guide lines are drawn over the artwork. This is a preview: do not send it to print.")
    return Sheet(canvas, trim_box, bleed_box, float(dpi), float(effective), tuple(notes))
