from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from . import events, places, texts
from .call import Call, Talk
from .troubles import Trouble

State = Literal["waiting", "drawing", "done", "failed", "stopped"]
Kind = Literal["picture", "clip", "model", "sound", "other"]
_LETTERS = "bcdfghjkmnpqrstvwxz23456789"
_KINDS: dict[Kind, tuple[str, ...]] = {
    "picture": (".png", ".jpg", ".jpeg", ".webp", ".avif", ".tif", ".tiff", ".exr"),
    "clip": (".mp4", ".webm", ".mkv", ".mov", ".gif"),
    "model": (".glb", ".gltf", ".obj", ".ply", ".stl", ".fbx", ".vrm", ".usdz", ".spz", ".splat"),
    "sound": (".wav", ".mp3", ".flac", ".opus", ".ogg"),
}
_lock = threading.RLock()
_by_hand = Talk()


@dataclass(frozen=True)
class Piece:
    """One file a card made, as a path inside ComfyUI's output folder. `facts` is what sets it apart from its neighbours, such as its own words or seed."""

    file: str
    kind: Kind = "picture"
    facts: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Version:
    """One try on a sheet. `idea` is what the person said; `prompt` is what the model read, and `written_by` wrote it.
    `wrote` is that prompt before the person changed words in it by hand.

    `pieces` is everything the card made, in the order people count it; `picture` is the one that stands for it.
    `touched` names what the person holds. `given_back` are values the next version starts with instead of these: what a setting goes back to
    when the person lets go of it, and what they set after a picture that they picked was drawn.
    """

    id: str
    card: str
    choice: str
    idea: str = ""
    prompt: str = ""
    written_by: str = ""
    wrote: str = ""
    added: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    touched: tuple[str, ...] = ()
    source: str = ""
    state: State = "waiting"
    picture: str = ""
    width: int = 0
    height: int = 0
    seconds: float = 0
    trouble: dict[str, Any] | None = None
    made_at: str = ""
    pieces: tuple[Piece, ...] = ()
    given_back: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Sheet:
    id: str
    title: str
    now: str = ""
    versions: tuple[Version, ...] = ()
    note: str = ""
    made_at: str = ""
    changed_at: str = ""

    def version(self, wanted: str = "") -> Version:
        for version in self.versions:
            if version.id == (wanted or self.now):
                return version
        raise Trouble("unknown_version", sheet=self.title, given=wanted, known=", ".join(v.id for v in self.versions))

    def told(self, language: str = "") -> dict[str, Any]:
        """Everything on the sheet. With a language, troubles and facts are worded in it instead of the one they were written down in."""
        told = asdict(self)
        for version in told["versions"] if language else ():
            for piece in version["pieces"]:
                piece["facts"] = {name: texts.worded(language, fact) for name, fact in piece["facts"].items()}
            if known := version["trouble"]:
                # Written down before people saw titles, it holds the number of the sheet.
                facts = {**known["facts"], "sheet": self.title} if known["facts"].get("sheet") == self.id else known["facts"]
                version["trouble"] = Trouble.again({**known, "facts": facts}).told(language)
        return told


def tried(version: Version) -> list[Piece]:
    """The pictures of a version that show several values of one setting. A node may add facts of its own to a picture; those are no values."""
    pictures = [piece for piece in version.pieces if piece.kind == "picture"]
    return pictures if len(pictures) > 1 and all(any(isinstance(fact, (int, float, str)) for fact in piece.facts.values()) for piece in pictures) else []


def plainly_named(settings: Iterable[str]) -> list[str]:
    """Settings by the names a person says: width and height are one thing."""
    return [*dict.fromkeys("size" if name in ("width", "height") else name for name in settings)]


def values_of(version: Version) -> str:
    """The values a version was drawn with, in one line an AI and a person can read."""
    values = dict(version.settings)
    size = [f"{values.pop('width')}x{values.pop('height')}"] if {"width", "height"} <= values.keys() else []
    return ", ".join([*size, *(_said(name, value) for name, value in values.items() if value not in (None, "", []))])


def settings_of(version: Version) -> str:
    """Its values, what sets each of several pictures apart, what the person holds, and what the next one starts with instead."""
    held = plainly_named(version.touched)
    going = version.state in ("waiting", "drawing")
    several = [f"{number}: {', '.join(_said(name, value) for name, value in piece.facts.items() if isinstance(value, (int, float, str)))}" for number, piece in enumerate(tried(version), 1) if piece.file or going]
    back = [_said(name, value) for name, value in version.given_back.items()]
    parts = [values_of(version), *(["Picture " + "; ".join(several)] if several else []), *([f"The person holds {', '.join(held)}"] if held else []), *([f"The next one has {', '.join(back)}"] if back else [])]
    return ". ".join(part for part in parts if part)


def _said(name: str, value: Any) -> str:
    if name == "styles" and isinstance(value, list):
        return ", ".join(f"style {_file_name(style.get('name'))} {style.get('strength', '')}".strip() for style in value)
    if isinstance(value, (list, dict)):
        return name
    return f"{name} {value}"


def _file_name(path: Any) -> str:
    return re.split(r"[\\/]", str(path or ""))[-1].removesuffix(".safetensors")


def kind_of(file: str) -> Kind:
    """`.clear.png` is the picture beside it once more, with nothing behind it. Nobody needs to look at it twice."""
    if file.lower().endswith(".clear.png"):
        return "other"
    return next((kind for kind, endings in _KINDS.items() if file.lower().endswith(endings)), "other")


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new(call: Call, title: str, name: str = "") -> Sheet:
    with _lock:
        return _keep(call, Sheet(id=free_name(call, name), title=title.strip()[:80], made_at=stamp()))


def free_name(call: Call, wanted: str = "") -> str:
    """The wanted name when it looks like one of ours and no sheet has it, else a new one."""
    folder = _folder(call)
    name = wanted if len(wanted) == 4 and set(wanted) <= set(_LETTERS) else ""
    while not name or (folder / f"{name}.json").exists():
        name = "".join(secrets.choice(_LETTERS) for _ in range(4))
    return name


def read(call: Call, sheet: str = "") -> Sheet:
    """The sheet with this id, or the one last worked on."""
    if not sheet:
        return _last(call)
    path = _folder(call) / f"{sheet}.json"
    if not sheet.isalnum() or not path.is_file():
        raise Trouble("unknown_sheet", given=sheet, known=", ".join(s.title if call.door == "page" else f"{s.id} ({s.title})" for s in recent(call, 5)) or "-")
    return _open(path)


def _last(call: Call) -> Sheet:
    """Several conversations may go on at once. Each has its own last sheet, until the person takes another in hand."""
    if call.talk.sheet:
        try:
            return read(call, max(call.talk, _by_hand, key=lambda talk: talk.at).sheet)
        except Trouble:
            pass
    found = recent(call, 1)
    if not found:
        raise Trouble("desk_is_empty")
    return found[0]


def in_hand(sheet: str) -> None:
    """The person works on this sheet now, on the page or in the editor."""
    global _by_hand
    _by_hand = Talk(sheet, time.monotonic())


def recent(call: Call, limit: int = 50) -> list[Sheet]:
    found: list[Sheet] = []
    for path in sorted(_folder(call).glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        if len(found) == limit:
            break
        try:
            found.append(_open(path))
        except Trouble:
            continue
    return found


def add(call: Call, sheet: str, **known: Any) -> Version:
    with _lock:
        paper = read(call, sheet)
        version = Version(id=f"v{len(paper.versions) + 1}", made_at=stamp(), **known)
        _keep(call, replace(paper, versions=(*paper.versions, version), now=version.id))
        return version


def change(call: Call, sheet: str, version: str, **known: Any) -> Version:
    with _lock:
        paper = read(call, sheet)
        changed = replace(paper.version(version), **known)
        _keep(call, replace(paper, versions=tuple(changed if v.id == version else v for v in paper.versions)))
        return changed


def update(call: Call, sheet: str, turn: Callable[[Sheet], Sheet]) -> Sheet:
    with _lock:
        return _keep(call, turn(read(call, sheet)))


def _folder(call: Call) -> Path:
    folder = call.places.data / "sheets"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _open(path: Path) -> Sheet:
    try:
        data = places.read(path)
        versions = tuple(_version(v) for v in data.pop("versions"))
        return Sheet(**_known(Sheet, data), versions=versions)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise Trouble("sheet_damaged", file=str(path)) from None


def _version(data: dict[str, Any]) -> Version:
    pieces = data.get("pieces") or ([{"file": data["picture"]}] if data.get("picture") else [])
    return Version(**{**_known(Version, data), "touched": tuple(data.get("touched", ())), "pieces": tuple(Piece(**_known(Piece, p)) for p in pieces)})


def _known(shape: type, data: dict[str, Any]) -> dict[str, Any]:
    """A file written by a newer Underlight may hold fields this one has never heard of."""
    names = {f.name for f in fields(shape)}
    return {name: value for name, value in data.items() if name in names}


def _keep(call: Call, sheet: Sheet) -> Sheet:
    sheet = replace(sheet, changed_at=stamp())
    places.write(_folder(call) / f"{sheet.id}.json", json.dumps(sheet.told(), ensure_ascii=False, indent=1))
    events.tell("sheet", sheet=sheet.told())
    if call.door == "page":
        in_hand(sheet.id)
    return sheet
