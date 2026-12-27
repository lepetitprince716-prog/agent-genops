import io
import zlib

import numpy as np
from PIL import Image

from .marks import Box


def _stream(entries: str, data: bytes) -> bytes:
    return f"<< {entries} /Length {len(data)} >>\nstream\n".encode("ascii") + data + b"\nendstream"


def pdf_bytes(rgb: np.ndarray, dpi: float, trim: Box, bleed: Box, icc: bytes, jpeg_quality: int | None) -> bytes:
    """One page holding one image; `rgb` is uint8 HxWx3 and the boxes are pixels counted from the top left."""
    height, width = rgb.shape[:2]
    point = 72.0 / dpi

    def rect(box: Box) -> str:
        left, top, right, bottom = box
        return f"[{left * point:.4f} {(height - bottom) * point:.4f} {right * point:.4f} {(height - top) * point:.4f}]"

    common = f"/Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace [/ICCBased 6 0 R] /BitsPerComponent 8"
    if jpeg_quality is None:
        rows = rgb.reshape(height, width * 3)
        filtered = np.empty((height, width * 3 + 1), np.uint8)
        filtered[:, 0] = 2
        filtered[0, 1:] = rows[0]
        filtered[1:, 1:] = rows[1:] - rows[:-1]
        parms = f"/Filter /FlateDecode /DecodeParms << /Predictor 12 /Colors 3 /BitsPerComponent 8 /Columns {width} >>"
        image = _stream(f"{common} {parms}", zlib.compress(filtered.tobytes(), 6))
    else:
        buffer = io.BytesIO()
        Image.fromarray(rgb).save(buffer, "JPEG", quality=jpeg_quality, subsampling=0)
        image = _stream(f"{common} /Filter /DCTDecode", buffer.getvalue())

    page_w, page_h = width * point, height * point
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            f"<< /Type /Page /Parent 2 0 R /MediaBox {rect((0, 0, width, height))} /BleedBox {rect(bleed)} /TrimBox {rect(trim)}"
            " /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>"
        ).encode("ascii"),
        _stream("", f"q {page_w:.4f} 0 0 {page_h:.4f} 0 0 cm /Im0 Do Q".encode("ascii")),
        image,
        _stream("/N 3 /Alternate /DeviceRGB /Filter /FlateDecode", zlib.compress(icc)),
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode("ascii")
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii")
    return bytes(out)
