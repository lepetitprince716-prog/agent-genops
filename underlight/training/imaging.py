from __future__ import annotations

import io
import math
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from .bare import bare

_AS_IT_IS = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}
_SIDE = 16


class Unreadable(Exception):
    """`args[0]` names why: `broken`, `unknown_kind` or `too_large`."""


@dataclass(frozen=True)
class Prepared:
    file: str
    width: int
    height: int
    changes: tuple[str, ...]


def prepare(source: Path, target: Path, area: int) -> Prepared:
    """Write a copy the trainers can read next to `target`, without its suffix. The pixels of an ordinary picture are not packed anew. What a camera or a program wrote beside them stays behind."""
    try:
        with Image.open(source) as opened:
            kind = opened.format or ""
            moves = getattr(opened, "n_frames", 1) > 1
            image, changes = _plain(opened, moves)
    except Image.DecompressionBombError:
        raise Unreadable("too_large") from None
    except UnidentifiedImageError:
        raise Unreadable("unknown_kind" if source.suffix.lower() == ".avif" else "broken") from None
    except (OSError, ValueError, SyntaxError, EOFError):
        raise Unreadable("broken") from None
    width, height = image.size
    if width * height > area:
        scale = math.sqrt(area / (width * height))
        image = image.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.LANCZOS)
        changes.append("reduced")
    if not changes and kind in _AS_IT_IS and (body := bare(source.read_bytes())):
        file = target.with_suffix(_AS_IT_IS[kind])
        file.write_bytes(body)
    else:
        file = target.with_suffix(".png")
        image.save(file)
    return Prepared(file.name, width, height, tuple(changes))


def _plain(opened: Image.Image, moves: bool) -> tuple[Image.Image, list[str]]:
    changes = []
    if moves:
        opened.seek(0)
        changes.append("first_frame")
    opened.load()
    image = ImageOps.exif_transpose(opened)
    if image.size != opened.size or opened.getexif().get(0x0112, 1) != 1:
        changes.append("turned")
    if image.mode in ("I", "F") or image.mode.startswith("I;16"):
        image = _eight_bits(image)
        changes.append("colours")
    grey = image.mode in ("1", "L", "LA")
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        image = image.convert("LA" if grey else "RGBA")
    elif image.mode != "CMYK":
        image = image.convert("L" if grey else "RGB")
    profile = opened.info.get("icc_profile")
    if image.mode == "CMYK" or (profile and _is_wide(profile)):
        image = _to_srgb(image, profile)
        changes.append("colours")
    if image.mode in ("RGBA", "LA") and image.getchannel("A").getextrema()[0] < 250:
        image = image.convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
        changes.append("see_through")
    return image.convert("RGB"), changes


def _eight_bits(image: Image.Image) -> Image.Image:
    """White stands at 65535 in sixteen bits and at 1 in fractions. Longer numbers have no white of their own, so the largest one is it."""
    values = np.asarray(image, dtype=np.float32)
    most = float(values.max())
    white = max(most, 1) if image.mode == "F" else max(most, 65535)
    return Image.fromarray((values / white * 255).clip(0, 255).round().astype(np.uint8))


def _is_wide(profile: bytes) -> bool:
    try:
        name = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(profile)))
    except (ImageCms.PyCMSError, OSError):
        return False
    return "srgb" not in name.lower().replace(" ", "")


def _to_srgb(image: Image.Image, profile: bytes | None) -> Image.Image:
    """What is see-through stays so: a profile only speaks of what is painted."""
    alpha = image.getchannel("A") if image.mode in ("RGBA", "LA") else None
    image = image.convert(image.mode.removesuffix("A")) if alpha else image
    if profile:
        try:
            image = ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (ImageCms.PyCMSError, OSError):
            pass
    image = image.convert("RGB")
    if alpha:
        image.putalpha(alpha)
    return image


def traits(file: Path) -> dict[str, list[float]]:
    """What a picture looks like in numbers: a small grey copy, a few colours, and six measures compared across the set."""
    with Image.open(file) as opened:
        opened.draft("RGB", (512, 512))
        image = opened.convert("RGB")
    grey = np.asarray(image.convert("L").resize((_SIDE, _SIDE), Image.Resampling.BOX), dtype=np.float32)
    patches = np.asarray(image.resize((4, 4), Image.Resampling.BOX), dtype=np.float32)
    middle = image.copy()
    middle.thumbnail((256, 256), Image.Resampling.BOX)
    colours = np.asarray(middle, dtype=np.float32) / 255
    light = colours @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    detail = sum(np.abs(np.diff(light, axis=axis)).mean() for axis in (0, 1) if light.shape[axis] > 1)
    counts = np.unique((colours * 15).round().astype(np.int32) @ np.array([256, 16, 1]), return_counts=True)[1]
    measures = [light.mean(), light.std(), (colours.max(2) - colours.min(2)).mean(), detail, counts.max() / counts.sum(), _frame(np.asarray(middle, dtype=np.float32))]
    return {"grey": [round(float(v)) for v in grey.ravel()], "colours": [round(float(v)) for v in patches.ravel()], "measures": [round(float(v), 4) for v in measures]}


def _frame(pixels: np.ndarray) -> float:
    """The share of the picture taken by bars of one colour that end along a straight line, as in a screenshot or a film still."""
    taken = []
    for lines in (pixels, pixels[::-1], pixels.transpose(1, 0, 2), pixels.transpose(1, 0, 2)[::-1]):
        colour = lines[0].mean(0)
        differs = np.abs(lines - colour).max(2) > 20
        full = differs.mean(1)
        thick = int(np.argmax(full > 0.02)) if (full > 0.02).any() else 0
        ends = thick >= 0.03 * len(lines) and full[min(thick + 1, len(lines) - 1)] > 0.7
        taken.append(thick / len(lines) if ends else 0)
    pairs = [taken[0] + taken[1] if min(taken[:2]) else 0, taken[2] + taken[3] if min(taken[2:]) else 0]
    return max(pairs)


def small(file: Path, target: Path, width: int = 1024) -> Path:
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(file) as opened:
            image = opened.convert("RGB")
        image.thumbnail((width, width), Image.Resampling.LANCZOS)
        # Two requests may ask for the same one at once, and neither may see half a file.
        draft = target.with_name(f"{target.stem}.{uuid.uuid4().hex[:6]}.new")
        image.save(draft, "JPEG", quality=90)
        try:
            os.replace(draft, target)
        except PermissionError:
            pass
    return target
