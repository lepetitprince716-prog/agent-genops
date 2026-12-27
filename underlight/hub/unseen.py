"""What a picture holds that nobody sees and that would go along to others."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

_HIDDEN = (b"stealth_pnginfo", b"stealth_pngcomp", b"stealth_rgbinfo", b"stealth_rgbcomp")


def without_hidden(values: np.ndarray) -> np.ndarray:
    """For a file that goes to others: without what lies under fully clear places, and without texts hidden in the last bit of the alpha channel or of the colours.
    Alpha loses its last bit always, colours only when a text is found."""
    import numpy as np

    values = values.copy()
    if values.shape[2] == 4:
        clear = values[..., 3] <= 1
        values[..., 3] |= 1
        values[clear] = 0
    start = max(map(len, _HIDDEN)) * 8
    bits = (values[..., :3].transpose(1, 0, 2).reshape(-1)[:start] & 1).astype(np.uint8)
    if np.packbits(bits).tobytes().startswith(_HIDDEN):
        values[..., :3] &= np.iinfo(values.dtype).max - 1
    return values
