from __future__ import annotations

import numpy as np
import torch

from ..circle import pixels


def larger(before: pixels.Pixels | None, colours: np.ndarray) -> pixels.Pixels:
    """The colours in the numbers of the file they came from, and its transparency at their size."""
    if before is None:
        return pixels.Pixels((colours * 255).round().clip(0, 255).astype(np.uint8))
    kind = before.values.dtype
    values = (colours * before.most).round().clip(0, before.most).astype(kind)
    if before.values.shape[2] in (2, 4):
        clear = torch.from_numpy(before.values[..., -1].astype(np.float32))[None, None]
        clear = torch.nn.functional.interpolate(clear, size=colours.shape[:2], mode="bicubic", antialias=True, align_corners=False)[0, 0]
        values = np.concatenate([values, clear.round().clamp(0, before.most).numpy().astype(kind)[..., None]], 2)
    return pixels.Pixels(values, before.profile)
