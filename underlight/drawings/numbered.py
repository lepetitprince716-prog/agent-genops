"""The areas with their numbers written on them, for somebody who says "make 7 red" instead of touching it."""
from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

from ..flats.areas import Areas, as_hex

_LONGEST = 1400


def drawn(areas: Areas, lines: Image.Image, most: int) -> Image.Image:
    height, width = areas.labels.shape
    share = max(1.0, _LONGEST / max(height, width))
    size = round(width * share), round(height * share)
    flats = Image.fromarray(np.rint((areas.picture() * 0.75 + 0.25) * 255).astype(np.uint8)).resize(size, Image.Resampling.NEAREST).convert("RGBA")
    flats.alpha_composite(lines.convert("RGBA").resize(size))
    picture = flats.convert("RGB")
    draw = ImageDraw.Draw(picture)
    for number, (x, y, room) in _middles(areas, most).items():
        font = ImageFont.load_default(float(np.clip(room * share * 1.1, 13, 34)))
        draw.text((x * share, y * share), str(number), font=font, anchor="mm", fill="#b0002a", stroke_width=3, stroke_fill="white")
    return picture


def told(areas: Areas, most: int) -> list[dict[str, Any]]:
    height, width = areas.labels.shape
    shares = areas.shares
    return [
        {"number": number, "colour": as_hex(areas.colours[number]), "share": round(float(shares[number]), 4), "at": [round(x / width, 3), round(y / height, 3)]}
        for number, (x, y, _) in _middles(areas, most).items()
    ]


def _middles(areas: Areas, most: int) -> dict[int, tuple[float, float, float]]:
    """The place in an area that is furthest from its edge, and how far that is."""
    found = {}
    for number, box in enumerate(ndi.find_objects(areas.labels, max_label=min(most, len(areas.colours) - 1)), 1):
        if box is None:
            continue
        room = ndi.distance_transform_edt(np.pad(areas.labels[box] == number, 1))[1:-1, 1:-1]
        y, x = np.unravel_index(int(room.argmax()), room.shape)
        found[number] = (float(x + box[1].start), float(y + box[0].start), float(room.max()))
    return found
