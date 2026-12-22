from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Annotated, Literal

from . import pictures, settings, sheets
from .call import Answer, Call, Next
from .operations import operation
from .troubles import Repair, Trouble

_NOT_IN_NAMES = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)$", re.IGNORECASE)


@operation(writes=True, offline=True)
def save_as(
    call: Call,
    sheet: Annotated[str, "Which sheet. Leave empty for the one last worked on."] = "",
    version: Annotated[str, "Which version. Leave empty for the one on top."] = "",
    kind: Annotated[Literal["png"], "What to save it as."] = "png",
    folder: Annotated[str, "Only when the person names one: its full path. It is remembered. Otherwise their Pictures folder."] = "",
    number: Annotated[int, "One picture of a version that holds several."] = 0,
) -> Answer:
    """Save a copy of a picture where the person finds it, named after their idea. Never replaces a file."""
    paper = sheets.read(call, sheet)
    wanted = paper.version(version)
    source = pictures.path_of(call, paper.id, wanted.id, number)
    chosen = folder or settings.read(call).get("saving", {}).get("folder", "")
    target = Path(chosen).expanduser() if chosen else pictures_folder()
    if not target.is_absolute():
        raise Trouble("folder_unclear", given=folder)
    try:
        target.mkdir(parents=not chosen, exist_ok=True)
        saved = _copy(source, target, name_from(wanted.idea or paper.title))
    except OSError as error:
        elsewhere = pictures_folder() if target != pictures_folder() else call.places.output / "saved"
        repair = Repair("save_as", {"sheet": paper.id, "version": wanted.id, "folder": str(elsewhere)})
        raise Trouble("cannot_save", repair, folder=str(target), detail=error.strerror or type(error).__name__) from None
    if folder:
        settings.change(call, "saving", folder=str(target))
    return Answer({"file": str(saved)}, Next("open_desk", {"sheet": paper.id}, call.say("hub.next.show_person")) if call.door == "chat" else None)


def name_from(idea: str) -> str:
    """A file name Windows accepts, from whatever the person said in whatever language."""
    line = _NOT_IN_NAMES.sub(" ", idea)
    name = " ".join(line.split())[:60].strip(" .")
    return f"{name} picture" if _RESERVED.match(name.split(".")[0].strip()) else name or "picture"


def pictures_folder() -> Path:
    """The person's own Pictures folder, wherever they or OneDrive moved it."""
    if sys.platform == "win32":
        import ctypes
        import uuid

        found = ctypes.c_wchar_p()
        pictures_id = uuid.UUID("33E28130-4E1E-4676-835A-98395C3BC3BB").bytes_le
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.create_string_buffer(pictures_id, 16), 0, None, ctypes.byref(found)) == 0:
            folder = Path(found.value or "")
            ctypes.windll.ole32.CoTaskMemFree(found)
            return folder
    return Path.home() / "Pictures"


def _copy(source: Path, folder: Path, name: str) -> Path:
    body = source.read_bytes() if source.suffix.lower() == ".png" else _as_png(source)
    number = 1
    while True:
        target = folder / f"{name}{f' {number}' if number > 1 else ''}.png"
        try:
            with target.open("xb") as file:
                file.write(body)
            return target
        except FileExistsError:
            number += 1


def _as_png(source: Path) -> bytes:
    import io

    from PIL import Image

    out = io.BytesIO()
    with Image.open(source) as image:
        image.save(out, "PNG")
    return out.getvalue()
