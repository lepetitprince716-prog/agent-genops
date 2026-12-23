"""A page for the print shop: inks through a printing profile, bleed, cut marks, and letters as shapes that stay sharp on the plate."""
from __future__ import annotations

import io
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from .files import write_replacing
from .marks import MARK_MM
from .pictures import as_path
from .inks import _cmyk_profile, _convert, _srgb

POINT = 72 / 25.4
MARGIN_MM = MARK_MM + 1
SMALL_TYPE_MM = 9
"""Letters up to this height in one near-black colour are printed with black ink alone, over the picture: four inks never meet exactly."""


@dataclass(frozen=True)
class Shape:
    """Ink of one colour. `cover` is a mask from 0 to 255 that lies at `x`, `y` in millimetres from the cut edge at the top left. `type_mm` is how large its letters are."""

    cover: np.ndarray
    x: float
    y: float
    wide: float
    high: float
    ink: str
    type_mm: float = 100


def press_pdf(path: str | Path, ground: np.ndarray, trim_mm: tuple[float, float], bleed_mm: float, profile: str | Path, shapes: Sequence[Shape] = (), *, edge: int, registered_as: str = "", round_cut: bool = False) -> Path:
    """`ground` is uint8 RGB with `edge` pixels on each side beyond the cut. It keeps its pixels: only their colour becomes ink. `round_cut` draws the circle a sticker is cut along, in the spot colour that cutters look for."""
    icc, icc_bytes = _cmyk_profile(profile)
    inks = np.asarray(_convert(Image.fromarray(ground), _srgb(), icc, "CMYK", "relative"))
    height, width = inks.shape[:2]
    trim_w, trim_h = trim_mm
    each_x, each_y = trim_w / (width - 2 * edge), trim_h / (height - 2 * edge)
    border = bleed_mm + MARGIN_MM
    page_w, page_h = trim_w + 2 * border, trim_h + 2 * border

    def rect(spare: float) -> str:
        low, right, top = border - spare, border + trim_w + spare, border + trim_h + spare
        return f"[{low * POINT:.4f} {low * POINT:.4f} {right * POINT:.4f} {top * POINT:.4f}]"

    def placed(name: str, x: float, y: float, w: float, h: float) -> str:
        return f"q {w * POINT:.5f} 0 0 {h * POINT:.5f} {(border + x) * POINT:.5f} {(border + trim_h - y - h) * POINT:.5f} cm /{name} Do Q"

    bleed_box = rect(bleed_mm)
    left, low, right, top = (float(side) for side in bleed_box[1:-1].split())
    drawn = [f"q {left} {low} {right - left:.4f} {top - low:.4f} re W n", placed("Im", -edge * each_x, -edge * each_y, width * each_x, height * each_y), "Q"]
    masks = []
    for number, shape in enumerate(shapes):
        drawn += [f"q {_ink(shape, icc)}", placed(f"L{number}", shape.x, shape.y, shape.wide, shape.high), "Q"]
        masks.append(_mask(shape.cover))
    drawn.append(_marks(trim_w, trim_h, bleed_mm, border))
    if round_cut:
        drawn.append(_circle(border + trim_w / 2, border + trim_h / 2, trim_w / 2))

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R /OutputIntents [<< /Type /OutputIntent /S /GTS_PDFX /RegistryName (http://www.color.org) "
        + f"/OutputConditionIdentifier ({registered_as or 'Custom'}) /Info ({registered_as or 'Custom'}) /DestOutputProfile 6 0 R >>] >>".encode("ascii"),
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w * POINT:.4f} {page_h * POINT:.4f}] /BleedBox {bleed_box} /TrimBox {rect(0)} "
            f"/Resources << /ExtGState << /Over << /op true /OPM 1 >> >> /ColorSpace << /Inks [/ICCBased 6 0 R]{_CUT if round_cut else ''} >> /XObject << /Im 5 0 R {' '.join(f'/L{n} {7 + n} 0 R' for n in range(len(masks)))} >> >> /Contents 4 0 R >>"
        ).encode("ascii"),
        _packed("", "\n".join(drawn).encode("ascii")),
        _raster(f"/Width {width} /Height {height} /ColorSpace [/ICCBased 6 0 R] /BitsPerComponent 8", inks.reshape(height, -1), f"/Colors 4 /BitsPerComponent 8 /Columns {width}"),
        _packed("/N 4 /Alternate /DeviceCMYK", icc_bytes),
        *masks,
    ]
    write_replacing(as_path(path), _file(objects))
    return as_path(path)


def _ink(shape: Shape, icc: object) -> str:
    colour = tuple(int(shape.ink[at:at + 2], 16) for at in (1, 3, 5))
    if shape.type_mm <= SMALL_TYPE_MM and max(colour) < 64:
        return "/Over gs 0 0 0 1 k"
    inks = _convert(Image.new("RGB", (1, 1), colour), _srgb(), icc, "CMYK", "relative").getpixel((0, 0))
    return f"/Inks cs {' '.join(f'{part / 255:.4f}' for part in inks)} sc"


def _mask(cover: np.ndarray) -> bytes:
    """One bit for each dot at twice the resolution. The soft edge of a glyph says where between two pixels its outline runs."""
    height, width = cover.shape[0] * 2, cover.shape[1] * 2
    finer = np.asarray(Image.fromarray(cover).resize((width, height), Image.Resampling.BICUBIC))
    rows = np.packbits(finer < 128, axis=1)
    return _raster(f"/Width {width} /Height {height} /ImageMask true /BitsPerComponent 1", rows, f"/Colors 1 /BitsPerComponent 1 /Columns {width}")


def _marks(trim_w: float, trim_h: float, bleed: float, border: float) -> str:
    """Lines in all four inks, outside the bleed, so that the shop sees where to cut and whether the plates meet."""
    lines = []
    for x in (border, border + trim_w):
        lines += [(x, border - bleed - MARK_MM, x, border - bleed), (x, border + trim_h + bleed, x, border + trim_h + bleed + MARK_MM)]
    for y in (border, border + trim_h):
        lines += [(border - bleed - MARK_MM, y, border - bleed, y), (border + trim_w + bleed, y, border + trim_w + bleed + MARK_MM, y)]
    return "q 0.25 w 1 1 1 1 K " + " ".join(f"{a * POINT:.4f} {b * POINT:.4f} m {c * POINT:.4f} {d * POINT:.4f} l S" for a, b, c, d in lines) + " Q"


_CUT = " /Cut [/Separation /CutContour /DeviceCMYK << /FunctionType 2 /Domain [0 1] /C0 [0 0 0 0] /C1 [0 1 0 0] /N 1 >>]"


def _circle(x: float, y: float, radius: float) -> str:
    far = radius * 0.5522847
    turns = [((radius, far), (far, radius), (0, radius)), ((-far, radius), (-radius, far), (-radius, 0)), ((-radius, -far), (-far, -radius), (0, -radius)), ((far, -radius), (radius, -far), (radius, 0))]
    curves = " ".join(" ".join(f"{(x + a) * POINT:.4f} {(y + b) * POINT:.4f}" for a, b in turn) + " c" for turn in turns)
    return f"q /Cut CS 1 SCN 0.25 w {(x + radius) * POINT:.4f} {y * POINT:.4f} m {curves} s Q"


def _raster(entries: str, rows: np.ndarray, parms: str) -> bytes:
    packed, above, body = zlib.compressobj(6), np.zeros((1, rows.shape[1]), np.uint8), []
    for start in range(0, len(rows), 256):
        some = rows[start:start + 256]
        change = some - np.concatenate([above, some[:-1]])
        body.append(packed.compress(np.concatenate([np.full((len(some), 1), 2, np.uint8), change], axis=1).tobytes()))
        above = some[-1:]
    data = b"".join([*body, packed.flush()])
    return f"<< /Type /XObject /Subtype /Image {entries} /Filter /FlateDecode /DecodeParms << /Predictor 12 {parms} >> /Length {len(data)} >>\nstream\n".encode("ascii") + data + b"\nendstream"


def _packed(entries: str, data: bytes) -> bytes:
    small = zlib.compress(data)
    return f"<< {entries} /Filter /FlateDecode /Length {len(small)} >>\nstream\n".encode("ascii") + small + b"\nendstream"


def _file(objects: Sequence[bytes]) -> bytes:
    out = io.BytesIO()
    out.write(b"%PDF-1.6\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n")
    table = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    out.writelines(f"{offset:010d} 00000 n \n".encode("ascii") for offset in offsets)
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n".encode("ascii"))
    return out.getvalue()
