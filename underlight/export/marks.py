import numpy as np

from .targets import MM_PER_INCH

Box = tuple[int, int, int, int]

MARK_MM = 5.0
TRIM_COLOUR = (0.0, 0.62, 0.9)
SAFE_COLOUR = (0.9, 0.0, 0.55)


def mark_margin(dpi: float) -> int:
    return round((MARK_MM + 1.0) / MM_PER_INCH * dpi)


def _line_width(dpi: float) -> int:
    return max(1, round(dpi / 300))


def crop_marks(canvas: np.ndarray, trim: Box, bleed: Box, dpi: float) -> None:
    length = round(MARK_MM / MM_PER_INCH * dpi)
    thick = _line_width(dpi)
    left, top, right, bottom = trim
    for x in (left, right - thick):
        canvas[max(bleed[1] - length, 0):bleed[1], x:x + thick] = 0.0
        canvas[bleed[3]:bleed[3] + length, x:x + thick] = 0.0
    for y in (top, bottom - thick):
        canvas[y:y + thick, max(bleed[0] - length, 0):bleed[0]] = 0.0
        canvas[y:y + thick, bleed[2]:bleed[2] + length] = 0.0


def _radius(canvas: np.ndarray, box: Box) -> tuple[np.ndarray, float]:
    left, top, right, bottom = box
    ys = np.arange(canvas.shape[0], dtype=np.float32)[:, None] + 0.5 - (top + bottom) / 2
    xs = np.arange(canvas.shape[1], dtype=np.float32)[None, :] + 0.5 - (left + right) / 2
    return np.hypot(xs, ys), (right - left) / 2


def round_cut(canvas: np.ndarray, bleed: Box, dpi: float) -> None:
    """White outside the artwork disc and a thin line to cut along."""
    distance, radius = _radius(canvas, bleed)
    canvas[distance > radius] = 1.0
    canvas[np.abs(distance - radius - _line_width(dpi) / 2) <= _line_width(dpi) / 2] = 0.0


def guide_lines(canvas: np.ndarray, trim: Box, safe_px: int, dpi: float, circle: bool) -> None:
    thick = max(2, round(dpi / 100))
    inner = (trim[0] + safe_px, trim[1] + safe_px, trim[2] - safe_px, trim[3] - safe_px)
    for box, colour, dashed in ((trim, TRIM_COLOUR, False), (inner, SAFE_COLOUR, True)):
        dash = thick * 6
        if circle:
            distance, radius = _radius(canvas, box)
            on = np.abs(distance - radius) <= thick / 2
            if dashed:
                left, top, right, bottom = box
                ys, xs = np.nonzero(on)
                angle = np.arctan2(ys - (top + bottom) / 2, xs - (left + right) / 2)
                gap = (angle * radius // dash).astype(np.int64) % 2 == 1
                on[ys[gap], xs[gap]] = False
            canvas[on] = colour
            continue
        left, top, right, bottom = box
        along_x = np.ones(right - left, bool)
        along_y = np.ones(bottom - top, bool)
        if dashed:
            along_x = np.arange(right - left) // dash % 2 == 0
            along_y = np.arange(bottom - top) // dash % 2 == 0
        for y in (top, bottom - thick):
            canvas[y:y + thick, left:right][:, along_x] = colour
        for x in (left, right - thick):
            canvas[top:bottom, x:x + thick][along_y] = colour
