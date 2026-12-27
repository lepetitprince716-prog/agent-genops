from __future__ import annotations

import io
import math
import mimetypes
import re
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from . import places, sheets
from .call import Call
from .troubles import Repair, Trouble

if TYPE_CHECKING:
    from av.container import InputContainer
    from PIL.Image import Image

LARGEST = 700_000
"""Bytes. A chat program refuses a tool's answer above 1 MB, and base64 adds a third."""
_LONGEST_SIDE = 1024
_SMALL, _MANY, _GAP = 320, 12, 3
_MEDIA = "mov,matroska,webm,avi,asf,flv,mpeg,mpegts,m4v,gif,flac,mp3,aac,ogg,wav,png_pipe,tiff_pipe,apng"
_WORDS = (
    "ANCHOR APPLE BRIDGE BUTTON CANDLE CASTLE CHERRY CLOUD COMPASS COPPER DOLPHIN DRUM FALCON FEATHER FOREST GARDEN GINGER HAMMER HARBOR "
    "HONEY ISLAND JACKET KETTLE LADDER LANTERN LEMON MAGNET MARBLE MEADOW MIRROR ORANGE PAPER PEPPER PIANO PLANET POCKET RABBIT RIVER "
    "ROCKET SADDLE SILVER SPIDER THUNDER TICKET TIGER TUNNEL VELVET VIOLIN WALNUT WINDOW"
).split()
_test_word = ""


_strip: Callable[[Path], tuple[list[Image], list[str]]] | None = None


@contextmanager
def opened_media(source: Path | str | BinaryIO) -> Iterator[InputContainer]:
    """Read a file from its beginning, not a URL, with only demuxers that read the media itself."""
    import av

    if not isinstance(source, (Path, str)):
        source.seek(0)
    with (Path(source).open("rb") if isinstance(source, (Path, str)) else nullcontext(source)) as file:
        with av.open(file, options={"format_whitelist": _MEDIA}) as opened:
            yield opened


def films(strip: Callable[[Path], tuple[list[Image], list[str]]]) -> None:
    """Offer a function that takes moments out of a clip, each with its second, for an AI that cannot watch one."""
    global _strip
    _strip = strip


def path_of(call: Call, sheet: str, version: str = "", number: int = 0) -> Path:
    """The picture that stands for a version, or the picture with this number when a card made several."""
    paper = sheets.read(call, sheet)
    found = paper.version(version)
    files = [piece.file for piece in found.pieces if piece.kind == "picture"]
    going = found.state in ("waiting", "drawing")
    if number and (not 1 <= number <= len(files) or not files[number - 1] and not going):
        raise Trouble("unknown_picture", sheet=paper.title, given=number, count=sum(map(bool, files)))
    file = files[number - 1] if number else found.picture
    path = (call.places.output / file).resolve() if file else None
    if path is None or not path.is_relative_to(call.places.output.resolve()) or not path.is_file():
        if going:
            raise Trouble("still_drawing", Repair("wait", {"id": sheet}), sheet=paper.title)
        if not file:
            raise sheets.undrawn(call, paper, found)
        raise Trouble("picture_gone", Repair("draw_again", {"sheet": sheet, "version": found.id}), sheet=paper.title)
    return path


def clip_of(call: Call, version: sheets.Version) -> Path | None:
    """The film a version holds, if it is still there."""
    path = next((call.places.output / piece.file for piece in version.pieces if piece.kind == "clip" and piece.file), None)
    return path if path and path.is_file() else None


def of_card(here: places.Places, card: str, which: str, language: str) -> Path | None:
    """What a card shows of itself, `from` or `to`, or `to` as it `moves`, or `samples` of what can be chosen on it. One with letters in it lies there once more for other languages: `to.ja.webp`."""
    if not re.fullmatch(r"\w+", card) or which not in ("from", "to", "good", "moves", "samples"):
        return None
    names = [f"{which}.{language}.webp", *([] if language.startswith("zh") else [f"{which}.en.webp"]), f"{which}.webp"]
    folders = [root / card for root in (places.PACK / "cards", places.PACK / "desk", places.PACK / "dev", here.data / "cards")]
    return next((path for folder in folders for name in names if (path := folder / name).is_file()), None)


def shown(call: Call, sheet: str, version: str, width: str = "", part: str = "", number: str = "") -> tuple[bytes, str]:
    """The picture as it is, or reduced to a width, or one part of it."""
    if width and not number and not part and _whole("width", width) <= _SMALL and len(there := _there(call, sheet, version)) >= _MANY:
        image = _contact_sheet([_opened(path_of(call, sheet, version, n)) for n in there[:_MANY]], _whole("width", width))
        return _packed(image)
    path = path_of(call, sheet, version, _whole("number", number))
    if not width and not part:
        return path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    image = _cut(_opened(path), part)
    if width:
        image.thumbnail((limit := max(_whole("width", width), 16), limit * 4))
    return _packed(image)


def mark(call: Call, sheet: str, version: str, number: str = "") -> str:
    """Another one as soon as the file is another. A browser that has the picture with this mark need not get it again."""
    file = path_of(call, sheet, version, _whole("number", number)).stat()
    return f'"{file.st_mtime_ns:x}-{file.st_size:x}-{len(_there(call, sheet, version))}"'


def _packed(image: Image) -> tuple[bytes, str]:
    """Small ones come by the dozen and have to be light. A large one somebody waits for, and as WebP it would take half a second."""
    out = io.BytesIO()
    if image.width > 2 * _SMALL:
        image.save(out, "JPEG", quality=93, subsampling=0)
        return out.getvalue(), "image/jpeg"
    image.save(out, "WEBP", quality=90, method=0)
    return out.getvalue(), "image/webp"


def _contact_sheet(images: list[Image], width: int) -> Image:
    """In small, a wall of many pictures is seen as one."""
    from PIL import Image, ImageOps

    wide = (width - 3 * _GAP) // 4
    high = round(wide * images[0].height / images[0].width)
    sheet = Image.new("RGB", (4 * wide + 3 * _GAP, 3 * high + 2 * _GAP), "white")
    for n, image in enumerate(images):
        sheet.paste(ImageOps.fit(image, (wide, high)), (n % 4 * (wide + _GAP), n // 4 * (high + _GAP)))
    return sheet


def for_ai(call: Call, sheet: str, version: str, beside: str = "", part: str = "", number: str = "") -> tuple[bytes, str]:
    """What an AI is given to look at: one JPEG, which every chat program takes, small enough to arrive.

    A second version stands to the right of the first. A card's several pictures come as one sheet with their numbers.
    """
    if sheet == "test":
        return _small(_test_picture()), "image/jpeg"
    if not number and not beside and not part and _strip and (clip := clip_of(call, sheets.read(call, sheet).version(version))):
        return _small(_wall(*_strip(clip))), "image/jpeg"
    if not number and not beside and not part and len(there := _there(call, sheet, version)) > 1:
        return _small(_wall([_opened(path_of(call, sheet, version, n)) for n in there], _numbered(call, sheet, version, there))), "image/jpeg"
    images = [_cut(_opened(path_of(call, sheet, version, _whole("number", number))), part)]
    if beside:
        images.append(_cut(_opened(path_of(call, sheet, beside)), part))
        return _small(_side_by_side(images, [version, beside])), "image/jpeg"
    images[0].thumbnail((_LONGEST_SIDE, _LONGEST_SIDE))
    return _small(images[0]), "image/jpeg"


def facts(path: Path) -> dict[str, str]:
    """What a program can say about a picture for certain, for an AI that cannot see it."""
    from PIL import ImageStat

    image = _opened(path)
    told = {"size": f"{image.width}x{image.height}"}
    image.thumbnail((256, 256))
    if max(ImageStat.Stat(image).stddev) < 2:
        told["looks_empty"] = "one flat colour, #%02x%02x%02x" % image.getpixel((0, 0))
    return told


def draw_test_word() -> None:
    global _test_word
    _test_word = secrets.choice(_WORDS)


def is_test_word(said: str) -> bool:
    return bool(_test_word) and _test_word in said.upper()


def _there(call: Call, sheet: str, version: str) -> list[int]:
    """The numbers of the pictures that have arrived."""
    files = [piece.file for piece in sheets.read(call, sheet).version(version).pieces if piece.kind == "picture"]
    return [number for number, file in enumerate(files, 1) if file]


def _numbered(call: Call, sheet: str, version: str, there: list[int]) -> list[str]:
    """Each number with the value that sets its picture apart, where that is short enough to be read beside it."""
    pieces = [piece for piece in sheets.read(call, sheet).version(version).pieces if piece.kind == "picture"]
    said = [" x ".join(str(value) for name, value in pieces[number - 1].facts.items() if name != "style" and isinstance(value, (int, float, str))) for number in there]
    return [f"{number}   {value}" if value and len(value) <= 24 else str(number) for number, value in zip(there, said)]


def oriented(opened: Image) -> Image:
    """Turn the picture as the camera was held, or keep its pixels as they are if that note is damaged."""
    from PIL import ImageOps

    try:
        return ImageOps.exif_transpose(opened)
    except SyntaxError:
        image = opened.copy()
        image.info.pop("exif", None)
        return image


def upright(opened: Image) -> Image:
    """An oriented picture for display. Keep the grey that Pillow would clip when turning it into colours."""
    from PIL import Image

    image = oriented(opened)
    if image.mode.startswith("I") or image.mode == "F":
        import numpy

        values = numpy.asarray(image)
        grey = numpy.nan_to_num(values.clip(0, 1), copy=False) * 255 if image.mode == "F" else values.clip(0, 65535) / 257
        image = Image.fromarray(grey.round().astype(numpy.uint8))
    return image


def _opened(path: Path) -> Image:
    from PIL import Image

    with Image.open(path) as opened:
        image = upright(opened)
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        image = image.convert("RGBA")
        paper = Image.new("RGBA", image.size, "white")
        paper.alpha_composite(image)
        image = paper
    return image.convert("RGB")


def _cut(image: Image, part: str) -> Image:
    if not part:
        return image
    try:
        left, top, right, bottom = (min(max(float(share), 0), 1) for share in part.split(","))
        box = round(left * image.width), round(top * image.height), round(right * image.width), round(bottom * image.height)
    except ValueError:
        raise Trouble("wrong_part", given=part) from None
    if box[2] - box[0] < 1 or box[3] - box[1] < 1:
        raise Trouble("wrong_part", given=part)
    piece = image.crop(box)
    if max(piece.size) < _LONGEST_SIDE // 2:
        scale = _LONGEST_SIDE // 2 / max(piece.size)
        piece = piece.resize((round(piece.width * scale), round(piece.height * scale)))
    return piece


def _side_by_side(images: list[Image], names: list[str]) -> Image:
    height = min(768, max(image.height for image in images))
    images = [image.resize((max(1, round(image.width * height / image.height)), height)) for image in images]
    return _laid_out(images, names, len(images), max(image.width for image in images), height)


def _wall(images: list[Image], names: list[str]) -> Image:
    columns = math.ceil(math.sqrt(len(images)))
    side = 1440 // columns
    for image in images:
        image.thumbnail((side, side))
    return _laid_out(images, names, columns, max(i.width for i in images), max(i.height for i in images))


def _laid_out(images: list[Image], names: list[str], columns: int, width: int, height: int) -> Image:
    from PIL import Image, ImageDraw

    gap, strip = 12, 34
    rows = math.ceil(len(images) / columns)
    sheet = Image.new("RGB", (columns * (width + gap) - gap, rows * (height + strip + gap) - gap), "white")
    draw = ImageDraw.Draw(sheet)
    for n, (image, name) in enumerate(zip(images, names)):
        left, top = n % columns * (width + gap), n // columns * (height + strip + gap)
        draw.text((left + 6, top + 2), name, fill="black", font=_font(26))
        sheet.paste(image, (left, top + strip))
    return sheet


def _test_picture() -> Image:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (480, 200), "white")
    ImageDraw.Draw(image).text((240, 100), _test_word, fill="black", font=_font(72), anchor="mm")
    return image


def _font(size: int):
    from PIL import ImageFont

    return ImageFont.load_default(size)


def _small(image: Image) -> bytes:
    quality = 90
    while True:
        out = io.BytesIO()
        image.save(out, "JPEG", quality=quality, subsampling=0 if quality > 80 else 2)
        if out.tell() <= LARGEST:
            return out.getvalue()
        if quality > 60:
            quality -= 10
        else:
            image = image.resize((image.width * 3 // 4, image.height * 3 // 4))


def _whole(name: str, given: str) -> int:
    if not given:
        return 0
    if not given.isdecimal():
        raise Trouble("wrong_argument", argument=name, wanted="integer", given=given[:80])
    return int(given)
