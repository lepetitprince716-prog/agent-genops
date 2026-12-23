"""A card as ComfyUI's page would be given it, laid from a desk that exists only while the ruler runs."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from PIL import Image

from ...cards import on_the_canvas, shelf
from ...circle import bringing, desk
from ...hub import places, sheets
from ...hub.call import Call
from ...hub.comfy import Comfy

SIZE = (1344, 768)


def lay(home: Path, url: str, wanted: str, words: str, language: str, picture: Path | None) -> dict[str, Any]:
    """What `lay_sheet` answers for `card:choice` or `card:choice:pace`. With a picture the sheet is finished, without one it was never run."""
    card, choice, pace = [*wanted.split(":"), ""][:3]
    sys.modules.setdefault("folder_paths", SimpleNamespace(get_temp_directory=lambda: str(home / "temp")))
    for name in ("input", "output"):
        (home / name).mkdir(parents=True, exist_ok=True)
    call = Call(language, "shell", places.Places(places.PACK, home, home / "user", home / "input", home / "output", {}), Comfy(url))
    its = shelf.card(card)
    chosen = its.choice(choice)
    given: dict[str, Any] = {"seed": 7, **({"pace": pace} if pace else {})}
    if "mark" in its.takes.values():
        sheet = bringing.bring_picture(call, str(picture or _blank(home)), words[:40]).result["sheet"]
        given["mark"] = desk.mark_place(call, [[0.3, 0.3, 0.6, 0.7]], sheet=sheet).result["mark"]
    else:
        sheet = sheets.new(call, words[:40]).id
    done: dict[str, Any] = {}
    if picture:
        shutil.copy(picture, home / "output" / "finished.png")
        with Image.open(picture) as image:
            done = {"state": "done", "picture": "finished.png", "width": image.width, "height": image.height}
    kept = {**{name: value for name, value in given.items() if name in its.takes}, **its.settings(given, chosen)}
    sheets.add(call, sheet, card=card, choice=chosen.id, idea=words, prompt=words, settings=kept, **done)
    return on_the_canvas.lay_sheet(call, sheet).result


def files(home: Path) -> dict[str, str]:
    return {path.name: str(path) for folder in ("input", "output") for path in (home / folder).rglob("*.png")}


def _blank(home: Path) -> Path:
    path = home / "a picture.png"
    Image.new("RGB", SIZE, (120, 120, 120)).save(path)
    return path
