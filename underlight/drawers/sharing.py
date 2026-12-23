from __future__ import annotations

import getpass
import io
import re
import secrets
import socket
from pathlib import Path
from typing import Any

from ..hub import Call, Repair, Trouble
from .files import WEIGHTS
from .gallery import SHARED, Picture
from .library import library
from .memory import Memory
from .worn import only_words

_LETTERS = "bcdfghjkmnpqrstvwxz23456789"
_LARGEST = 200_000_000
_TAG = re.compile(r"<(?:lora|lyco|hypernet):[^>]*>", re.I)
_PATH = re.compile(r"(?:\b[a-z]:[\\/]|\\\\|(?<![\w/])/(?:home|users|mnt|media|root|tmp|var|volumes)/)[^\s,;\"'<>|]*", re.I)
_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_HIDDEN = (b"stealth_pnginfo", b"stealth_pngcomp", b"stealth_rgbinfo", b"stealth_rgbcomp")


def share(call: Call, picture: Picture, with_words: bool = False) -> dict[str, Any]:
    """Write a new file that holds the picture and nothing else, or also the lines in `how`. The picture itself stays as it is."""
    how = told(call, picture.memory or Memory(), picture) if with_words else ""
    body = clean(picture.path, how, picture.id)
    folder = call.places.output / SHARED
    folder.mkdir(parents=True, exist_ok=True)
    while (path := folder / f"picture-{''.join(secrets.choice(_LETTERS) for _ in range(5))}.png").exists():
        pass
    path.write_bytes(body)
    return {"file": str(path), "name": path.name, "how": how}


def clean(source: Path, how: str = "", id: str = "") -> bytes:
    """The pixels, written anew. Nothing of the old file is copied, not even what some programs hide in the last bit of the pixels."""
    from PIL import Image, ImageCms, ImageOps, PngImagePlugin

    try:
        with Image.open(source) as opened:
            if opened.width * opened.height > _LARGEST:
                raise Trouble("cannot_copy", Repair("show_in_folder", {"id": id}), name=source.name)
            profile = opened.info.get("icc_profile")
            image = ImageOps.exif_transpose(opened)
            clear = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if clear else "RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise Trouble("cannot_copy", Repair("show_in_folder", {"id": id}), name=source.name) from None
    if profile:
        try:
            image = ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"), outputMode=image.mode)
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass
    fresh = Image.frombytes(image.mode, image.size, _without_hidden(image))
    if clear and fresh.getchannel("A").getextrema()[0] >= 254:
        fresh = fresh.convert("RGB")
    note = PngImagePlugin.PngInfo()
    if how:
        note.add_itxt("parameters", how)
    out = io.BytesIO()
    fresh.save(out, "PNG", pnginfo=note, compress_level=6)
    return out.getvalue()


def _without_hidden(image: Any) -> bytes:
    """Without texts hidden in the last bit of the alpha channel or of the colours, and without what lies under fully clear places.
    Alpha loses its last bit always, colours only when a text is found."""
    import numpy

    pixels = numpy.array(image)
    if pixels.shape[2] == 4:
        clear = pixels[..., 3] <= 1
        pixels[..., 3] |= 1
        pixels[clear] = 0
    start = max(map(len, _HIDDEN)) * 8
    bits = (pixels[..., :3].transpose(1, 0, 2).reshape(-1)[:start] & 1).astype(numpy.uint8)
    if numpy.packbits(bits).tobytes().startswith(_HIDDEN):
        pixels[..., :3] &= 0xFE
    return pixels.tobytes()


def told(call: Call, memory: Memory, picture: Picture) -> str:
    """How it was made, in the lines other programs read. The person's own idea, their styles without a public page, and every name of this computer stay out."""
    words, negative = memory.words, memory.negative
    styles = []
    for style in memory.styles:
        name = _public_name(call, "style", style["name"])
        styles.append(name or call.say("drawers.private_style"))
        if not only_words(style):
            styles[-1] += f" {style.get('strength', 1):g}"
        if not name and (thing := library(call).find(call, "style", style["name"])):
            for word in thing.facts.triggers:
                words = words.replace(word, "")
    words, negative = _without_names(call, words), _without_names(call, negative)
    settings = memory.settings
    facts = {
        "Steps": settings.get("steps"), "Sampler": settings.get("sampler_name"), "CFG scale": settings.get("cfg"), "Seed": memory.seed,
        "Size": f"{picture.width}x{picture.height}" if picture.width else None, "Model": _public_name(call, "base", memory.base) or None, "Styles": f'"{", ".join(styles)}"' if styles else None,
    }
    line = ", ".join(f"{name}: {value}" for name, value in facts.items() if isinstance(value, (int, float)) or (isinstance(value, str) and value))
    return "\n".join(filter(None, [words, negative and f"Negative prompt: {negative}", _without_names(call, line)]))


def _public_name(call: Call, kind: Any, name: str) -> str:
    """A name may be told when its maker published the file, or when it is on our own list."""
    from ..models import catalogue

    if not name:
        return ""
    file = re.split(r"[\\/]", name)[-1]
    if any(known["name"] == file for known in catalogue()["files"].values()):
        return file.rsplit(".", 1)[0]
    thing = library(call).find(call, kind, name)
    return thing.title if thing and (thing.facts.page or thing.words_for) else ""


def _without_names(call: Call, text: str) -> str:
    text = _ADDRESS.sub("", _PATH.sub("", _TAG.sub("", text)))
    text = re.sub(rf"[^\s,;\"']*(?:{'|'.join(map(re.escape, WEIGHTS))})\b", "", text, flags=re.I)
    for name in names_of_this_computer(call):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "", text, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"(?:,\s*){2,}", ", ", text)).strip(" ,\n")


def names_of_this_computer(call: Call) -> set[str]:
    found = {socket.gethostname(), Path.home().name}
    try:
        found.add(getpass.getuser())
    except (OSError, KeyError, ImportError):
        pass
    return {name for name in found if len(name) > 1}
