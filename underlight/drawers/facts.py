from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import blocks, header
from .blocks import Blocks
from .files import File

_LONGEST_NOTE = 4_000_000
_IN_EVERY_PICTURE = 0.98
_SAYS_NOTHING = re.compile(r"^(?:\d+(?:girl|boy|other)s?|solo|highres|absurdres|masterpiece|(?:best|high|good|normal|low|worst) quality|very aesthetic|aesthetic|newest|recent|safe|general|simple background|white background|looking at viewer)$")

_HELPS = re.compile(r"(?:^|_)(?:ref_adapter|control|control_channels)$")
_FOR_EDITING = re.compile(r'"format"\s*:\s*"[\w-]*(?:edit|control|adapter)')


@dataclass(frozen=True)
class Facts:
    """What a file and the notes beside it say. An empty field means that nobody says it.

    `triggers_sure` is False when the words are only what every training picture had in common. `page` is where its maker
    published it; a file without one is private to this person. `helper`: it lies among the styles and is none, a model
    loads it to follow a pose, to look at another picture or to draw in fewer steps.
    """

    title: str = ""
    made_for: str = ""
    maker: str = ""
    triggers: tuple[str, ...] = ()
    triggers_sure: bool = True
    strength: float | None = None
    page: str = ""
    mark: str = ""
    words: tuple[str, ...] = ()
    changes_reader: bool = False
    has_picture: bool = False
    readable: bool = True
    helper: bool = False

    def told(self) -> dict[str, Any]:
        return {name: value for name, value in asdict(self).items() if value != getattr(_NOTHING, name)}


_NOTHING = Facts()


def again(told: dict[str, Any]) -> Facts:
    return Facts(**{**told, "triggers": tuple(told.get("triggers", ())), "words": tuple(told.get("words", ()))})


def read(file: File) -> tuple[Facts, Blocks]:
    """Open the first bytes of a file and the notes beside it."""
    known = noted(file)
    found = header.read(file.path)
    if found is None:
        return Facts(**{**known, "readable": False}), {}
    try:
        for name, value in _from_header(found.notes).items():
            known.setdefault(name, value)
        if file.kind == "base":
            return Facts(**known), blocks.of_base(found.sizes)
        sizes, reader = blocks.of_style(found.sizes)
        return Facts(**known, changes_reader=reader), sizes
    except (AttributeError, TypeError, ValueError, IndexError, OverflowError):
        return Facts(**{**known, "readable": False}), {}


def noted(file: File) -> dict[str, Any]:
    """What the notes beside a file say. The first that says something counts."""
    known: dict[str, Any] = {}
    for path in file.notes:
        for name, value in _from_note(path).items():
            known.setdefault(name, value)
    return known


def picture_inside(file: File) -> bytes | None:
    """Some makers keep a small picture in the header."""
    found = header.read(file.path)
    sent = (found.notes.get("modelspec.thumbnail") or "") if found else ""
    if not sent.startswith("data:image/"):
        return None
    try:
        return base64.b64decode(sent.split(",", 1)[1])
    except (IndexError, binascii.Error):
        return None


def _from_header(notes: dict[str, str]) -> dict[str, Any]:
    known: dict[str, Any] = {
        "title": _line(notes.get("modelspec.title")), "maker": _line(notes.get("modelspec.author")),
        "made_for": plain_base(notes.get("ss_base_model_version") or notes.get("modelspec.architecture") or ""),
        "mark": _line(notes.get("sshs_model_hash") or notes.get("modelspec.hash_sha256")).removeprefix("0x").lower()[:12],
    }
    known["has_picture"] = notes.get("modelspec.thumbnail", "").startswith("data:image/")
    known["helper"] = any(_HELPS.search(name) and value not in ("", "0", "false") for name, value in notes.items()) or bool(_FOR_EDITING.search(notes.get("adapter_config", "")))
    if said := _listed(notes.get("modelspec.trigger_phrase")):
        known["triggers"] = said
    elif shared := _in_every_picture(notes):
        known |= {"triggers": shared, "triggers_sure": False}
    return {name: value for name, value in known.items() if value}


def _in_every_picture(notes: dict[str, str]) -> tuple[str, ...]:
    counted, folders = _json(notes.get("ss_tag_frequency")), _json(notes.get("ss_dataset_dirs"))
    pictures = sum(int(one.get("img_count", 0)) for one in folders.values() if isinstance(one, dict))
    total: dict[str, int] = {}
    for tags in counted.values():
        for tag, count in tags.items() if isinstance(tags, dict) else ():
            if isinstance(count, int):
                total[tag.strip()] = total.get(tag.strip(), 0) + count
    shared = [tag for tag, count in total.items() if pictures >= 5 and count >= _IN_EVERY_PICTURE * pictures and 2 < len(tag) < 60 and not _SAYS_NOTHING.match(tag.lower())]
    return tuple(shared[:3])


def _from_note(path: Path) -> dict[str, Any]:
    """Notes other programs leave beside a file: their own data, read only."""
    try:
        if path.stat().st_size > _LONGEST_NOTE or path.suffix.lower() == ".txt":
            return {}
        note = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(note, dict):
        return {}
    page = note.get("civitai") if isinstance(note.get("civitai"), dict) else note
    model = page.get("model") if isinstance(page.get("model"), dict) else {}
    creator = page.get("creator") if isinstance(page.get("creator"), dict) else {}
    tips = _json(note.get("usage_tips"))
    number = page.get("modelId")
    tags = [*_texts(note.get("tags")), *_texts(model.get("tags"))]
    known = {
        "title": _line(note.get("model_name") or model.get("name")), "maker": _line(creator.get("username")),
        "made_for": plain_base(note.get("base_model") or page.get("baseModel") or note.get("sd version") or ""),
        "triggers": _listed(page.get("trainedWords")) or _listed(note.get("activation text")),
        "strength": _number(tips.get("strength")) or _number(note.get("preferred weight")),
        "page": f"https://civitai.com/models/{number}" if isinstance(number, int) and number > 0 else "",
        "words": tuple(dict.fromkeys(tag for tag in tags if len(tag) < 60))[:20],
    }
    return {name: value for name, value in known.items() if value}


_BASES = {
    "sdxl": "SDXL", "sdxl_base": "SDXL", "stable-diffusion-xl-v1-base": "SDXL", "illustrious": "Illustrious", "noobai": "NoobAI", "pony": "Pony", "anima": "Anima",
    "moss_image": "MOSS-Image", "moss-image": "MOSS-Image", "moss image": "MOSS-Image", "krea2": "Krea 2", "krea-2": "Krea 2", "krea 2": "Krea 2",
    "qwen_image_2": "Qwen-Image 2.1", "sd_v1": "Stable Diffusion 1.5", "sd 1": "Stable Diffusion 1.5", "sd1": "Stable Diffusion 1.5", "stable-diffusion-v1": "Stable Diffusion 1.5",
}


def plain_base(said: Any) -> str:
    """One name for a base model that programs spell in many ways."""
    said = _line(said)
    if said.lower() in ("", "unknown", "other", "none"):
        return ""
    known = [start for start in _BASES if said.lower().startswith(start)]
    return _BASES[max(known, key=len)] if known else said.removesuffix("/lora")[:40]


def _line(value: Any) -> str:
    return " ".join(value.split())[:120] if isinstance(value, str) else ""


def _texts(value: Any) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _listed(value: Any) -> tuple[str, ...]:
    parts = _texts(value) if isinstance(value, list) else [value] if isinstance(value, str) else []
    return tuple(dict.fromkeys(line for part in parts if (line := " ".join(part.split()).strip(" ,"))))[:12]


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 2) if 0 < abs(number) <= 5 else None


def _json(value: Any) -> dict[str, Any]:
    try:
        told = json.loads(value) if isinstance(value, str) and value else value
    except (ValueError, RecursionError):
        return {}
    return told if isinstance(told, dict) else {}
