"""A picture of the person's own behind the desk. A smaller copy without its notes lies in their data folder, and there is one at a time. It never goes into a sheet, a shared picture or a workflow."""
from __future__ import annotations

import io
import re
import secrets
from pathlib import Path
from typing import Any

from ..hub import Call, Trouble, lying, pictures, places, sheets
from .colour import contrast, mixed, triple
from .palette import Tokens

LARGEST_FILE, LARGEST = 200_000_000, 120_000_000
"""Bytes, and pixels: what a computer opens within a few seconds."""
_WIDE = 2560
_NAME = re.compile(r"[0-9a-f]{12}\.webp")
_SHEET = re.compile(r"[\w-]+(?:/[\w-]+)?")


def sound(name: Any) -> str:
    return name if isinstance(name, str) and _NAME.fullmatch(name) else ""


def folder(call: Call) -> Path:
    return call.places.data / "wallpaper"


def path_of(call: Call, name: str) -> Path | None:
    path = folder(call) / name
    return path if sound(name) and path.is_file() else None


def find(call: Call, given: str) -> Path:
    """One of their pictures by its sheet, or a file by its path or its name."""
    sheet, _, version = given.partition("/")
    if _SHEET.fullmatch(given) and _is_sheet(call, sheet):
        return pictures.path_of(call, sheet, version)
    if call.door == "page":
        raise Trouble("wallpaper_not_read", given=Path(given).name)
    return lying.find(call, given, "choose", "wallpaper")[0]


def _is_sheet(call: Call, name: str) -> bool:
    try:
        return bool(sheets.read(call, name))
    except Trouble:
        return False


def lay(call: Call, source: Path | bytes, called: str = "") -> str:
    """Copy it, and forget the one before. Returns the name of the copy."""
    called = called or (source.name if isinstance(source, Path) else "")
    if (source.stat().st_size if isinstance(source, Path) else len(source)) > LARGEST_FILE:
        raise Trouble("wallpaper_too_large", given=called)
    body = _smaller(source, called)
    target = folder(call) / f"{secrets.token_hex(6)}.webp"
    with places.drafted(target) as draft:
        draft.write_bytes(body)
    clear(call, target.name)
    return target.name


def clear(call: Call, but: str = "") -> None:
    """These are our own copies, so nothing of the person's is lost."""
    for path in folder(call).glob("*.webp"):
        if path.name != but:
            try:
                path.unlink()
            except OSError:
                pass  # a browser is just reading it; the next change takes it along


def _smaller(source: Path | bytes, called: str) -> bytes:
    from PIL import Image

    try:
        with Image.open(source if isinstance(source, Path) else io.BytesIO(source)) as opened:
            if opened.width * opened.height > LARGEST:
                raise Trouble("wallpaper_too_large", given=called)
            opened.draft("RGB", (_WIDE, _WIDE))
            image = pictures.upright(opened)
        image.thumbnail((_WIDE, _WIDE))
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
        out = io.BytesIO()
        image.convert("RGB").save(out, "WEBP", quality=88)
    except Image.DecompressionBombError:
        raise Trouble("wallpaper_too_large", given=called) from None
    except (OSError, ValueError, SyntaxError):
        raise Trouble("wallpaper_not_read", given=called) from None
    return out.getvalue()


_ON_SHEETS = (("text", 4.7), ("soft", 4.7), ("wrong", 4.7), ("lead-off", 3.1), ("blue", 3.1), ("focus", 3.1))
_ON_THE_ROOM = (("bar", 4.7), ("name", 4.7), ("soft-out", 4.7), ("sign", 3.1), ("focus", 3.1))


def _table(known: Tokens) -> str:
    """What the picture fades into. By day that is paler than the table, or dark words would have no room left."""
    return known["ground"] if contrast(known["text"], "#000000") > 4.5 else mixed(known["ground"], "#FFFFFF", 0.4)


def laid_over(known: Tokens, dim: int) -> dict[str, float]:
    """How much of the picture may shine through, so that words can be read even over its whitest and its blackest spot: `sheet` for the sheets that are not lit, `room` for what stands on the table itself."""
    table = _table(known)
    spots = [mixed(table, spot, dim / 100) for spot in ("#FFFFFF", "#000000")]

    def needed(ground: str, fronts: tuple[tuple[str, float], ...], least: int) -> float:
        return next((share / 100 for share in range(least, 100, 2) if all(contrast(known[front], mixed(ground, spot, share / 100)) >= wanted for front, wanted in fronts for spot in spots)), 1.0)

    return {"sheet": needed(known["sheet"], _ON_SHEETS, 72), "room": needed(table, _ON_THE_ROOM, 40)}


def style(name: str, known: Tokens, dim: int, blur: int) -> str:
    """What the style sheet of the page needs to know of it."""
    over, table = laid_over(known, dim), triple(_table(known))
    return "; ".join((
        f"--wall: url(/underlight/wallpaper/{name})", f"--wall-dim: rgb({table} / {dim / 100:g})", f"--wall-blur: {blur * 0.4:g}px",
        f"--mat: {known['mat']}", f"--over-room: rgb({table} / {over['room']:g})", f"--through: {over['sheet'] * 100:g}%",
    ))
