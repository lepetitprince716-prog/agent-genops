import io
import os
import tempfile
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

from .pdf import pdf_bytes
from .pictures import as_path, as_picture, on_white, to_bytes
from .sheet import Sheet

FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP", ".tif": "TIFF", ".tiff": "TIFF", ".pdf": "PDF"}


@cache
def srgb_profile() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def write_replacing(path: Path, data: bytes) -> None:
    """A half-written file never takes the place of an existing one."""
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".writing-", suffix=path.suffix)
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save(content: Sheet | np.ndarray, path: str | Path, dpi: float | None = None, quality: int | None = None) -> Path:
    """Write by extension with the DPI and an sRGB profile. PDF and WebP are lossless unless `quality` is given; JPEG uses 95 by default."""
    path = as_path(path)
    kind = FORMATS.get(path.suffix.lower())
    if kind is None:
        raise ValueError(f"cannot write {path.suffix or 'a file without extension'}; use {', '.join(FORMATS)}")
    if quality is not None and not 1 <= quality <= 100:
        raise ValueError("quality is 1..100")
    if isinstance(content, Sheet):
        picture, trim, bleed = content.pixels, content.trim_box, content.bleed_box
        dpi = content.dpi if dpi is None else dpi
    else:
        picture = as_picture(content)
        trim = bleed = (0, 0, picture.shape[1], picture.shape[0])
        dpi = 300 if dpi is None else dpi
    if not dpi > 0:
        raise ValueError("dpi must be positive")
    if kind in ("JPEG", "PDF"):
        picture = on_white(picture)

    if kind == "PDF":
        write_replacing(path, pdf_bytes(to_bytes(picture), dpi, trim, bleed, srgb_profile(), quality))
        return path

    options: dict = {"icc_profile": srgb_profile(), "dpi": (dpi, dpi)}
    if kind == "JPEG":
        options.update(quality=quality or 95, subsampling=0)
    elif kind == "TIFF":
        options.update(compression="tiff_adobe_deflate")
    elif kind == "WEBP":
        exif = Image.Exif()
        exif[0x011A] = exif[0x011B] = float(dpi)
        exif[0x0128] = 2
        options = {"icc_profile": srgb_profile(), "exif": exif.tobytes(), "lossless": quality is None, "quality": quality or 80, "exact": True}
    buffer = io.BytesIO()
    Image.fromarray(to_bytes(picture)).save(buffer, kind, **options)
    write_replacing(path, buffer.getvalue())
    return path
