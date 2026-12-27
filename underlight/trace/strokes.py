from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi

from .ridge import LUMA, Scale, dark_ridge, hysteresis, smoothstep, soften


def noise_level(light: np.ndarray) -> float:
    residue = light - ndi.median_filter(light, 3)
    quiet = np.abs(residue[::2, ::2])
    return float(np.median(quiet) * 1.48)


def without_specks(mask: np.ndarray, area: float) -> np.ndarray:
    labels, count = ndi.label(~mask)
    if count == 0:
        return mask
    return mask | (np.bincount(labels.ravel(), minlength=count + 1) < area)[labels]


def rim_of_black(light: np.ndarray, scale: Scale) -> np.ndarray:
    """A single line just inside solid black shapes, whose own outline is swallowed by the fill."""
    reach = scale.px(5, 2)
    pen = max(1.5, 1.8 * scale.unit)
    solid = without_specks(soften(light, 0.5) < 0.16, 60 * scale.unit ** 2)
    core = ndi.distance_transform_edt(solid) > reach
    if not core.any():
        return np.zeros_like(light)
    body = ndi.distance_transform_edt(~core) <= reach + 1
    body &= solid
    inside = ndi.distance_transform_edt(body)
    around = ndi.maximum_filter(light, size=2 * scale.px(3, 2) + 1)
    return (np.clip(pen + 0.5 - inside, 0, 1) * body * smoothstep(around, 0.3, 0.45)).astype(np.float32)


def recover_strokes(rgb: np.ndarray, detail: float, guide: np.ndarray | None = None) -> np.ndarray:
    """Pencil and charcoal catch only the top of the paper, and every stroke crumbles into its grain. Such a drawing is looked at from further away, where a stroke is whole again; whoever asks for every small thing gets the grain."""
    lines = _strokes(rgb, detail, guide)
    if detail >= 0.8 or _crumbs(lines) < 0.5:
        return lines
    away = 1.5 * Scale.of(rgb.shape).unit
    whole = _strokes(np.stack([soften(rgb[..., i], away) for i in range(3)], -1), detail, guide)
    if _crumbs(whole) >= _crumbs(lines):
        return lines
    # What stands small beside the figure, such as a signature, would dissolve from afar.
    labels, long = _pieces(whole)
    empty, _ = ndi.label(ndi.distance_transform_edt(~long[labels]) > 25 * Scale.of(rgb.shape).unit)
    beside = np.setdiff1d(np.concatenate([empty[0], empty[-1], empty[:, 0], empty[:, -1]]), [0])
    return _without_dents(np.where(np.isin(empty, beside), lines, whole))


def _pieces(lines: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The connected pieces, and which of them are long."""
    labels, _ = ndi.label(lines > 0.3, np.ones((3, 3)))
    reach = [np.hypot(box[0].stop - box[0].start, box[1].stop - box[1].start) for box in ndi.find_objects(labels)]
    return labels, np.array([False, *(one >= 40 * Scale.of(lines.shape).unit for one in reach)])


def _crumbs(lines: np.ndarray) -> float:
    """The share of the ink that lies in short pieces."""
    labels, long = _pieces(lines)
    size = np.bincount(labels.ravel())
    return float(size[1:][~long[1:]].sum() / max(size[1:].sum(), 1))


def _without_dents(lines: np.ndarray) -> np.ndarray:
    """The edge of an old sheet is wavy and throws short shadows inwards."""
    labels, count = ndi.label(ndi.binary_dilation(lines > 0.1, iterations=max(1, Scale.of(lines.shape).px(2))), np.ones((3, 3)))
    if not count:
        return lines
    (height, width), rim = lines.shape, max(2, round(0.01 * max(lines.shape)))
    dent = [False, *(
        (box[0].start < rim or box[1].start < rim or box[0].stop > height - rim or box[1].stop > width - rim) and max(box[0].stop - box[0].start, box[1].stop - box[1].start) < 0.16 * max(lines.shape)
        for box in ndi.find_objects(labels))]
    return np.where(np.array(dent)[labels], 0, lines).astype(np.float32)


def _strokes(rgb: np.ndarray, detail: float, guide: np.ndarray | None) -> np.ndarray:
    scale = Scale.of(rgb.shape)
    light = rgb @ LUMA
    calm = soften(light, 0.45 * scale.unit)
    ridge = dark_ridge(calm, widest=7 * scale.unit, length=14 * scale.unit)

    grain = min(0.05, 3 * noise_level(light))
    faint = 0.10 * 4 ** (0.5 - detail)
    low, high = faint * 0.32 + grain, faint + grain
    score = ridge.along
    if guide is not None:
        support = ndi.maximum_filter(guide, size=2 * scale.px(2) + 1)
        score = score * (0.45 + 1.1 * smoothstep(support, 0.03, 0.3))
    ringing = 0.16 * ndi.maximum_filter(score, size=2 * scale.px(8) + 1)
    shallow = 0.12 * ndi.maximum_filter(ridge.depth, size=2 * scale.px(6) + 1)
    score = np.where((score > ringing) & (ridge.depth > shallow), score, 0)
    kept = hysteresis(score, low, high, shortest=9 * scale.unit)

    reach = scale.px(2)
    near = ndi.binary_dilation(kept, iterations=1)
    deepest = ndi.maximum_filter(np.where(kept, ridge.depth, 0), size=2 * reach + 1)
    deepest = np.maximum(soften(deepest, reach / 2), 1e-3)
    stroke = smoothstep(ridge.depth / deepest, 0.05, 0.95) * near
    pressure = 0.55 + 0.45 * smoothstep(soften(score, 1.2 * scale.unit), low, 2.2 * high)
    return np.maximum(stroke * pressure, rim_of_black(light, scale)).astype(np.float32)
