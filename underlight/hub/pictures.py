from __future__ import annotations

import io
import mimetypes
from pathlib import Path

from . import sheets
from .call import Call
from .troubles import Trouble


def path_of(call: Call, sheet: str, version: str = "") -> Path:
    found = sheets.read(call, sheet).version(version)
    path = (call.places.output / found.picture).resolve() if found.picture else None
    if path is None or not path.is_relative_to(call.places.output.resolve()) or not path.is_file():
        raise Trouble("picture_gone", sheet=sheet, version=found.id)
    return path


def shown(call: Call, sheet: str, version: str, width: str = "", part: str = "") -> tuple[bytes, str]:
    """The picture as it is, or reduced to a width, or one part of it given as shares `left,top,right,bottom` of the whole."""
    path = path_of(call, sheet, version)
    if not width and not part:
        return path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    from PIL import Image

    with Image.open(path) as opened:
        image = opened.convert("RGB")
    if part:
        left, top, right, bottom = (min(max(float(share), 0), 1) for share in part.split(","))
        image = image.crop((round(left * image.width), round(top * image.height), round(right * image.width), round(bottom * image.height)))
    if width:
        image.thumbnail((int(width), int(width) * 4))
    out = io.BytesIO()
    image.save(out, "WEBP", quality=88)
    return out.getvalue(), "image/webp"
