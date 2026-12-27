from __future__ import annotations

import numpy as np


def in_one_colour(rgb: np.ndarray) -> bool:
    """Black and white, or toned like an old photo: how light a place is says already which colour it has. Toned photos with grain reach 0.007, the palest picture in colour 0.027."""
    seen = rgb[:: max(1, rgb.shape[0] // 200), :: max(1, rgb.shape[1] // 200)].reshape(-1, 3).astype(np.float64)
    light = seen @ (0.299, 0.587, 0.114)
    known = np.stack([np.ones_like(light), light, light**2], 1)
    colour = np.stack([seen[:, 0] - seen[:, 1], seen[:, 2] - seen[:, 1]], 1)
    unknown = colour - known @ np.linalg.lstsq(known, colour, rcond=None)[0]
    return float(np.sqrt((unknown**2).sum(1).mean())) < 0.012
