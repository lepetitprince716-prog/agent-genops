"""A picture file with its own numbers: 8 or 16 bits, with or without transparency. ComfyUI's own loader and saver keep neither."""
from __future__ import annotations

import io
import os
import struct
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from PIL import ExifTags, Image, ImageCms

from ..hub import pictures

_KINDS = {1: 0, 2: 4, 3: 2, 4: 6}
_ROWS = 256


@dataclass(frozen=True)
class Pixels:
    values: np.ndarray
    profile: bytes = b""
    dots: tuple[float, float] | None = None
    texts: dict[str, str] = field(default_factory=dict)

    @property
    def most(self) -> int:
        return int(np.iinfo(self.values.dtype).max)

    @property
    def size(self) -> tuple[int, int]:
        return self.values.shape[1], self.values.shape[0]

    def shares(self) -> np.ndarray:
        """Red, green and blue from 0 to 1."""
        colours = self.values[..., :3] if self.values.shape[2] >= 3 else np.repeat(self.values[..., :1], 3, 2)
        return colours.astype(np.float32) / self.most

    def on_paper(self, left: int, top: int, width: int, height: int) -> Pixels:
        """These pixels on a larger sheet. What is new is solid."""
        high, wide, channels = self.values.shape
        values = np.zeros((height, width, channels), self.values.dtype)
        if channels in (2, 4):
            values[..., -1] = self.most
        values[top : top + high, left : left + wide] = self.values
        return replace(self, values=values)

    def with_change(self, changed: np.ndarray, colours: np.ndarray, at: tuple[int, int] = (0, 0)) -> Pixels:
        """These pixels, with new colours where `changed` is true. All others are not touched, and neither is any transparency. `at` is where the left upper corner of a smaller piece lies."""
        values = self.values
        if values.shape[2] < 3:
            values = np.concatenate([np.repeat(values[..., :1], 3, 2), values[..., 1:]], 2)
        values = values.copy()
        left, top = at
        values[top : top + changed.shape[0], left : left + changed.shape[1], :3][changed] = np.rint(np.clip(colours[changed].astype(np.float64), 0, 1) * self.most)
        return replace(self, values=values)


def read(path: Path) -> Pixels:
    with Image.open(path) as opened:
        profile, dots = opened.info.get("icc_profile") or b"", opened.info.get("dpi")
        deep = _deep(path) if _bits(path, opened) == 16 else None
        if deep is not None:
            try:
                held = opened.getexif().get(ExifTags.Base.Orientation)
            except SyntaxError:
                held = None
            return Pixels(_upright(deep, held), profile, dots)
        if opened.mode.startswith("I;16"):
            image = pictures.oriented(opened)
            return Pixels(np.asarray(image).astype(np.uint16)[..., None], profile, dots)
        image = pictures.upright(opened)
        if image.mode == "CMYK":
            image, profile = _on_screen(image, profile) or image, b""
        clear = image.has_transparency_data
        wanted = ("LA" if clear else "L") if image.mode in ("L", "LA", "1") else "RGBA" if clear else "RGB"
        if image.mode != wanted:
            image = image.convert(wanted)
        values = np.asarray(image)
    return Pixels(values.reshape(*values.shape[:2], -1), profile, dots)


def write(path: Path, picture: Pixels) -> None:
    """A PNG. Pillow cannot write 16-bit colour, and this way one function covers every kind."""
    values = picture.values
    height, width, channels = values.shape
    raw = values.astype(">u2") if values.dtype == np.uint16 else values
    lines = np.ascontiguousarray(raw).view(np.uint8).reshape(height, -1)
    parts = [(b"IHDR", struct.pack(">IIBBBBB", width, height, values.dtype.itemsize * 8, _KINDS[channels], 0, 0, 0))]
    if picture.profile:
        parts.append((b"iCCP", b"profile\0\0" + zlib.compress(picture.profile)))
    if picture.dots:
        parts.append((b"pHYs", struct.pack(">IIB", *(round(float(d) / 0.0254) for d in picture.dots), 1)))
    parts += [(b"tEXt", f"{name}\0{text}".encode("latin-1", "replace")) for name, text in picture.texts.items()]
    draft = path.with_name(path.name + ".new")
    with draft.open("wb") as file:
        file.write(b"\x89PNG\r\n\x1a\n")
        for kind, data in [*parts, *((b"IDAT", piece) for piece in _packed(lines)), (b"IEND", b"")]:
            file.write(struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data)))
    _into_place(draft, path)


def _packed(lines: np.ndarray) -> list[bytes]:
    """One zlib stream. Its pieces are packed beside each other, because a poster would otherwise keep one core busy for seconds."""
    starts = range(0, len(lines), _ROWS)

    def piece(start: int) -> tuple[bytes, bytes]:
        rows = lines[start : start + _ROWS]
        less = np.empty((len(rows), lines.shape[1] + 1), np.uint8)
        less[:, 0] = 2
        less[1:, 1:] = rows[1:] - rows[:-1]
        less[0, 1:] = rows[0] - lines[start - 1] if start else rows[0]
        plain, packer = less.tobytes(), zlib.compressobj(4, zlib.DEFLATED, -zlib.MAX_WBITS)
        return packer.compress(plain) + packer.flush(zlib.Z_FINISH if start == starts[-1] else zlib.Z_FULL_FLUSH), plain

    body, check = [b"\x78\x5e"], 1
    with ThreadPoolExecutor(min(8, len(starts), os.cpu_count() or 1)) as cores:
        for packed, plain in cores.map(piece, starts):
            body.append(packed)
            check = zlib.adler32(plain, check)
    return [*body, struct.pack(">I", check)]


def _into_place(draft: Path, path: Path) -> None:
    """Windows refuses while another program, often a virus scanner, holds the file for a moment."""
    for left in range(20, -1, -1):
        try:
            draft.replace(path)
            return
        except PermissionError:
            if not left:
                raise
            time.sleep(0.05)


def _bits(path: Path, opened: Image.Image) -> int:
    """Bits per colour as the file says it. Pillow tells only what it made of them."""
    if opened.format == "TIFF":
        # Tiles, inks, and colours multiplied with their transparency are read by Pillow, because FFmpeg makes another picture of them.
        other = 322 in opened.tag_v2 or opened.mode == "CMYK" or opened.tag_v2.get(338, ())[:1] == (1,)
        return 8 if other else max(opened.tag_v2.get(258, (8,)))
    if opened.format != "PNG":
        return 8
    with path.open("rb") as file:
        return file.read(25)[24]


def _on_screen(image: Image.Image, profile: bytes) -> Image.Image | None:
    """What a picture with this profile looks like in sRGB, or None when the profile is damaged or made for another kind of picture."""
    try:
        own = ImageCms.ImageCmsProfile(io.BytesIO(profile))
        return ImageCms.profileToProfile(image, own, ImageCms.createProfile("sRGB"), ImageCms.Intent.RELATIVE_COLORIMETRIC, "RGB", flags=ImageCms.Flags.BLACKPOINTCOMPENSATION)
    except (OSError, ImageCms.PyCMSError):
        return None


def _deep(path: Path) -> np.ndarray | None:
    """Sixteen bits per colour, which Pillow would cut down to eight."""
    import av

    try:
        with pictures.opened_media(path) as container:
            frame = next(container.decode(video=0))
            if "16" not in frame.format.name and "48" not in frame.format.name and "64" not in frame.format.name:
                return None
            if frame.format.name.startswith("ya16"):  # PyAV makes no array of grey with transparency
                values = np.frombuffer(frame.planes[0], ">u2" if frame.format.is_big_endian else "<u2").reshape(frame.height, -1)[:, : frame.width * 2]
            else:
                values = frame.to_ndarray()
    except (av.error.FFmpegError, StopIteration, ValueError):
        return None
    return values.reshape(frame.height, frame.width, -1).astype(np.uint16)


def _upright(values: np.ndarray, held: int | None) -> np.ndarray:
    """Turned and mirrored the way the camera was held, as `exif_transpose` does it for eight bits."""
    if held in (5, 6, 7, 8):
        values = values.swapaxes(0, 1)
    return np.ascontiguousarray(values[:: -1 if held in (3, 4, 7, 8) else 1, :: -1 if held in (2, 3, 6, 7) else 1])
