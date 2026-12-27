import io
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image, ImageCms

from .files import srgb_profile, write_replacing
from .pictures import as_path, as_picture, on_white, to_bytes
from .sheet import Sheet

Intent = Literal["perceptual", "relative", "saturation", "absolute"]
INTENTS = {
    "perceptual": ImageCms.Intent.PERCEPTUAL,
    "relative": ImageCms.Intent.RELATIVE_COLORIMETRIC,
    "saturation": ImageCms.Intent.SATURATION,
    "absolute": ImageCms.Intent.ABSOLUTE_COLORIMETRIC,
}
# CIELAB distance beyond which the change is visible as a different colour, above the noise of 8-bit profile tables.
GAMUT_DELTA_E = 6.0


@dataclass(frozen=True)
class Proof:
    picture: np.ndarray
    out_of_gamut: np.ndarray
    share: float


def _cmyk_profile(path: str | Path) -> tuple[ImageCms.ImageCmsProfile, bytes]:
    path = as_path(path)
    data = path.read_bytes()
    try:
        profile = ImageCms.ImageCmsProfile(io.BytesIO(data))
    except (OSError, ImageCms.PyCMSError) as error:
        raise ValueError(f"{path.name} is not a colour profile") from error
    if profile.profile.xcolor_space.strip() != "CMYK":
        raise ValueError(f"{path.name} is a {profile.profile.xcolor_space.strip()} profile; a CMYK printing profile is needed")
    return profile, data


def _convert(image: Image.Image, source, destination, out_mode: str, intent: str) -> Image.Image:
    if intent not in INTENTS:
        raise ValueError(f"intent is one of {', '.join(INTENTS)}")
    flags = ImageCms.Flags.NONE if intent == "absolute" else ImageCms.Flags.BLACKPOINTCOMPENSATION
    transform = ImageCms.buildTransform(source, destination, image.mode, out_mode, renderingIntent=INTENTS[intent], flags=flags)
    return ImageCms.applyTransform(image, transform)


def _srgb() -> ImageCms.ImageCmsProfile:
    return ImageCms.ImageCmsProfile(io.BytesIO(srgb_profile()))


def _lab(rgb: np.ndarray) -> np.ndarray:
    levels = np.arange(256, dtype=np.float32) / 255.0
    linear = np.where(levels <= 0.04045, levels / 12.92, ((levels + 0.055) / 1.055) ** 2.4).astype(np.float32)[rgb]
    matrix = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = linear @ matrix.T / np.array([0.9505, 1.0, 1.089], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def proof(picture: np.ndarray, profile_path: str | Path, intent: Intent = "relative") -> Proof:
    """Preview on screen how the picture prints in CMYK. `out_of_gamut` marks colours the inks cannot reach, whatever `intent` shows."""
    source = as_picture(picture)
    cover = source[..., 3] > 0 if source.shape[2] == 4 else np.ones(source.shape[:2], bool)
    profile, _ = _cmyk_profile(profile_path)
    screen = _srgb()
    image = Image.fromarray(to_bytes(on_white(source)))

    def through_inks(how: str) -> np.ndarray:
        inks = _convert(image, screen, profile, "CMYK", how)
        back = "absolute" if how == "absolute" else "relative"
        return np.asarray(_convert(inks, profile, screen, "RGB", back))

    shown = through_inks(intent)
    nearest = shown if intent == "relative" else through_inks("relative")
    rgb = np.asarray(image)
    outside = np.zeros(rgb.shape[:2], bool)
    for top in range(0, rgb.shape[0], 256):
        band = slice(top, top + 256)
        distance = np.linalg.norm(_lab(rgb[band]) - _lab(nearest[band]), axis=-1)
        outside[band] = distance > GAMUT_DELTA_E
    outside &= cover
    preview = shown.astype(np.float32) / 255.0
    if source.shape[2] == 4:
        preview = np.dstack([preview, source[..., 3]])
    share = float(outside.sum() / max(int(cover.sum()), 1))
    return Proof(preview, outside.astype(np.float32), share)


def save_cmyk(
    content: Sheet | np.ndarray,
    path: str | Path,
    profile_path: str | Path,
    intent: Intent = "relative",
    dpi: float | None = None,
) -> Path:
    path = as_path(path)
    if path.suffix.lower() not in (".tif", ".tiff"):
        raise ValueError("CMYK output is a .tif file")
    if isinstance(content, Sheet):
        picture = content.pixels
        dpi = content.dpi if dpi is None else dpi
    else:
        picture = as_picture(content)
        dpi = 300 if dpi is None else dpi
    if not dpi > 0:
        raise ValueError("dpi must be positive")
    profile, data = _cmyk_profile(profile_path)
    inks = _convert(Image.fromarray(to_bytes(on_white(picture))), _srgb(), profile, "CMYK", intent)
    buffer = io.BytesIO()
    inks.save(buffer, "TIFF", compression="tiff_adobe_deflate", dpi=(dpi, dpi), icc_profile=data)
    write_replacing(path, buffer.getvalue())
    return path
