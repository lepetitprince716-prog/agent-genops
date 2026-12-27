from __future__ import annotations

import json
import secrets
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from . import events, places, texts, turned
from .call import Call, Talk
from .saving import shortened
from .troubles import Repair, Trouble

State = Literal["waiting", "drawing", "done", "failed", "stopped", "yours"]
"""`yours`: everything is laid out and nothing happens until the person does something, today or next week."""
Kind = Literal["picture", "clip", "model", "sound", "other"]
_LETTERS = "bcdfghjkmnpqrstvwxz23456789"
_KINDS: dict[Kind, tuple[str, ...]] = {
    "picture": (".png", ".jpg", ".jpeg", ".webp", ".avif", ".tif", ".tiff", ".exr"),
    "clip": (".mp4", ".webm", ".mkv", ".mov", ".gif"),
    "model": (".glb", ".gltf", ".obj", ".ply", ".stl", ".fbx", ".vrm", ".usdz", ".spz", ".splat"),
    "sound": (".wav", ".mp3", ".flac", ".opus", ".ogg"),
}
_GLANCE = 70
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
    `touched` names what the person holds. `given_back` are values the next version starts with instead of these: what the person set after
    a picture that they picked later was drawn.
    `turned` is what was turned since and is not drawn yet, see `turned.py`. `rating` is what the person thinks of its pictures, in the words of its card.
    `by` is who set what it was drawn with, by the name of the setting where somebody else than who drew it had turned it, and who drew it under "".
    `before` is the finished picture that lay on top then. It is not always the `source`: a graded picture starts from the one without colours.
    `batch` is what the next press goes on with: `count`, `variety` and `quality`, see `cards/batch.py`.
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
    turned: turned.Turned = field(default_factory=dict)
    rating: dict[str, Any] = field(default_factory=dict)
    by: dict[str, str] = field(default_factory=dict)
    before: str = ""
    batch: dict[str, Any] = field(default_factory=dict)

    @property
    def is_still(self) -> bool:
        """A picture and nothing else: no clip, no solid, no stage."""
        return bool(self.picture) and not any(piece.kind in ("clip", "model") for piece in self.pieces) and "stage" not in self.settings


@dataclass(frozen=True)
class Sheet:
    """One idea. `outside` names the values that lie on it to be turned, None for the ones its card brings. `turns` grows with every turn, so that
    a page can tell which news is newer. `highest` is the last number a version was given."""

    id: str
    title: str
    now: str = ""
    versions: tuple[Version, ...] = ()
    note: str = ""
    made_at: str = ""
    changed_at: str = ""
    outside: tuple[str, ...] | None = None
    turns: int = 0
    highest: int = 0

    def version(self, wanted: str = "") -> Version:
        for version in self.versions:
            if version.id == (wanted.removeprefix(f"{self.id}/") or self.now):
                return version
        if not self.versions and not wanted:
            raise Trouble("sheet_is_empty", sheet=self.title)
        raise Trouble("unknown_version", sheet=self.title, given=wanted, known=", ".join(v.id for v in self.versions))

    def told(self, language: str = "") -> dict[str, Any]:
        """Everything on the sheet. With a language, troubles and facts are worded in it instead of the one they were written down in."""
        told = asdict(self)
        for version in told["versions"] if language else ():
            for piece in version["pieces"]:
                piece["facts"] = {name: texts.worded(language, fact) for name, fact in piece["facts"].items()}
            if known := version["trouble"]:
                version["trouble"] = _again(self, known).told(language)
        return told


def _again(paper: Sheet, known: dict[str, Any]) -> Trouble:
    """What was written down before people saw titles holds the number of the sheet."""
    return Trouble.again({**known, "facts": {**known["facts"], "sheet": paper.title}} if known["facts"].get("sheet") == paper.id else known)


def undrawn(call: Call, paper: Sheet, version: Version) -> Trouble:
    """Why there is no picture of a version that never had one."""
    if version.trouble:
        return Trouble("never_drawn", Repair("draw_again", {"sheet": paper.id, "version": version.id}), sheet=paper.title, version=version.id, why=_again(paper, version.trouble).told(call.language)["say"])
    again = (Repair("draw_again", {"sheet": paper.id, "version": version.id}),) if version.state == "stopped" else ()
    return Trouble("nothing_drawn", *again, sheet=paper.title, version=version.id)


def on_top(paper: Sheet, version: str) -> Sheet:
    return replace(paper, now=paper.version(version).id)


def tried(version: Version) -> list[Piece]:
    """The pictures of a version that show several values of one setting. A node may add facts of its own to a picture; those are no values."""
    pictures = [piece for piece in version.pieces if piece.kind == "picture"]
    return pictures if len(pictures) > 1 and all(any(isinstance(fact, (int, float, str)) for fact in piece.facts.values()) for piece in pictures) else []


def under(paper: Sheet, version: Version) -> Version | None:
    """The picture a version goes on from, or the last one below it."""
    below = paper.versions[: next((place for place, one in enumerate(paper.versions) if one.id == version.id), 0)]
    return next((one for name in (version.before, version.source) for one in below if one.id == name and one.picture), None) or next((one for one in reversed(below) if one.picture), None)


def _on_top(paper: Sheet) -> str:
    """The last finished picture somebody saw there. Several values side by side are a question, not a picture."""
    known = {version.id: version for version in paper.versions}
    lies = known.get(paper.now)
    while lies and (lies.state != "done" or not lies.picture or tried(lies)):
        lies = known.get(lies.before)
    return lies.id if lies else ""


def turned_on(paper: Sheet) -> turned.Turned:
    """What was turned on this sheet and is not drawn yet."""
    return next((version.turned for version in _back(paper, paper.now) if version.turned), {})


def held_by(version: Version) -> list[str]:
    """What the person holds, by the names they say."""
    # a switch that is off and an empty field came along with the rest of a tool, and nobody holds them
    return plainly_named([*(name for name in version.touched if version.settings.get(name, name) not in (False, "", None)), *turned.held(version.turned)])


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
    held = held_by(version)
    going = version.state in ("waiting", "drawing")
    words = {str(piece.facts.get("prompt", "")) for piece in tried(version)}
    several = [f"1 to {len(version.pieces)}: the same words, each with another seed"] if words not in (set(), {""}) and len(words) == 1 else [f"{number}: {_apart(piece)}" for number, piece in enumerate(tried(version), 1) if piece.file or going]
    back = [_said(name, value) for name, value in version.given_back.items()]
    parts = [values_of(version), *(["Picture " + "; ".join(several)] if several else []), *([f"The person holds {', '.join(held)}"] if held else []), *([f"The next one has {', '.join(back)}"] if back else [])]
    return ". ".join(part for part in parts if part)


def _apart(piece: Piece) -> str:
    """What sets it apart. The words of one of many are told whole when it is looked at alone."""
    if words := str(piece.facts.get("prompt", "")):
        return words if len(words) <= _GLANCE else f"{words[:_GLANCE].rsplit(' ', 1)[0]} ..."
    return ", ".join(_said(name, value) for name, value in piece.facts.items() if isinstance(value, (int, float, str)))


def _said(name: str, value: Any) -> str:
    if name == "begins" and isinstance(value, dict):
        return f"begins from picture {', '.join(map(str, value['numbers']))} of {value['version']}, denoise {value['denoise']}"
    if name == "styles" and isinstance(value, list):
        return ", ".join(f"style {turned.style_called(style.get('name'))} {style.get('strength', '')}".strip() for style in value)
    if turned.has_parts(value):
        return f"{name} {turned.in_parts(value)}"
    if isinstance(value, (list, dict)):
        return name
    return f"{name} {value}"


def since(paper: Sheet, version: Version) -> Version | None:
    """The one somebody compares a version with: the last finished one below it that the same card drew, else the one it was made from."""
    below = paper.versions[: next((place for place, one in enumerate(paper.versions) if one.id == version.id), 0)]
    return next((one for one in reversed(below) if one.state == "done" and one.card == version.card), None) or next((one for one in below if one.id == version.source), None)


def changed(before: Version, now: Version) -> str:
    """What is different from a version before, and who made it so."""
    then, new = ({"idea": version.idea, "prompt": version.prompt, "card": version.card, "model": version.choice, **version.settings} for version in (before, now))
    if before.card != now.card:
        return f"since {before.id}: card {before.card} -> {now.card}" + (f", on the picture of {now.source}" if now.source else "")
    if then["prompt"] == then["idea"] and new["prompt"] == new["idea"]:
        del new["prompt"], then["prompt"]
    said: dict[str, list[str]] = {}
    for name in [*new, *(name for name in then if name not in new)]:
        one, other = then.get(name), new.get(name)
        if turned.alike(one, other) or all(value in (None, "", []) for value in (one, other)):
            continue
        what = turned.parts_changed(name, one, other, " -> ") if turned.has_parts(one) and turned.has_parts(other) else name if name in turned.WORDS or len(f"{one}{other}") > 120 else _said(name, other) if one is None else f"{_said(name, one or []) or 'none'} -> {_said(name, other or []) or 'none'}" if name == "styles" else f"{name} {one} -> {other}"
        said.setdefault(now.by.get(name, now.by.get("", "")), []).append(what)
    return f"since {before.id}: " + ("; ".join(f"{', '.join(what)}{f', by {by}' if by else ''}" for by, what in said.items()) or "nothing")


def since_then(paper: Sheet, version: Version) -> dict[str, str]:
    before = since(paper, version)
    return {"changed": changed(before, version)} if before else {}


def kind_of(file: str) -> Kind:
    """`.clear.png` is the picture beside it once more, with nothing behind it. Nobody needs to look at it twice."""
    if file.lower().endswith(".clear.png"):
        return "other"
    return next((kind for kind, endings in _KINDS.items() if file.lower().endswith(endings)), "other")


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new(call: Call, title: str, name: str = "") -> Sheet:
    with _lock:
        return _keep(call, Sheet(id=free_name(call, name), title=shortened(title.strip(), 80), made_at=stamp()))


def free_name(call: Call, wanted: str = "") -> str:
    """The wanted name when it looks like one of ours and no sheet has it, else a new one."""
    folder = _folder(call)
    name = wanted if len(wanted) == 4 and set(wanted) <= set(_LETTERS) else ""
    while not name or (folder / f"{name}.json").exists():
        name = "".join(secrets.choice(_LETTERS) for _ in range(4))
    return name


def read(call: Call, sheet: str = "") -> Sheet:
    """The sheet with this id, or the one last worked on. `k7dq/v3` is that sheet with v3 on top, for this call alone."""
    sheet, _, version = sheet.partition("/")
    if version:
        return on_top(read(call, sheet), version)
    if not sheet:
        return _last(call)
    path = _folder(call) / f"{sheet}.json"
    if not (sheet.isascii() and sheet.isalnum() and len(sheet) < 40) or not path.is_file():
        raise Trouble("unknown_sheet", given=sheet, known=", ".join(dict.fromkeys(s.title.rstrip(".。") if call.door == "page" else f"{s.id} ({s.title})" for s in recent(call, 5))) or "-")
    return _open(path)


def _last(call: Call) -> Sheet:
    """Several conversations may go on at once. Each has its own last sheet, until the person takes another in hand."""
    if call.talk.sheet:
        try:
            return read(call, max(_by_hand, call.talk, key=lambda talk: talk.at).sheet)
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
    return _recent(_folder(call), limit)


def lately(call: Call, limit: int = 50) -> tuple[Sheet, ...]:
    """The same for whoever asks many times in a row: they are read again when something was written since."""
    folder = _folder(call)
    # every change is a file moved into place, and that changes the folder's time
    return _lately(folder, limit, folder.stat().st_mtime_ns)


@lru_cache(maxsize=2)
def _lately(folder: Path, limit: int, changed: int) -> tuple[Sheet, ...]:
    return tuple(_recent(folder, limit))


def _recent(folder: Path, limit: int) -> list[Sheet]:
    found: list[Sheet] = []
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        if len(found) == limit:
            break
        try:
            found.append(_open(path))
        except Trouble:
            continue
    return found


def add(call: Call, sheet: str, begun_with: turned.Turned | None = None, **known: Any) -> Version:
    """What was turned meanwhile goes on with the new version. `begun_with` is what was turned when it was begun."""
    with _lock:
        paper = read(call, sheet)
        number = max(paper.highest, len(paper.versions)) + 1
        version = Version(id=f"v{number}", made_at=stamp(), by=_set_by(call, known, begun_with or {}), **{"before": _on_top(paper), **known})
        before = next((v for v in _back(paper, paper.now) if v.card == version.card), None)
        versions = paper.versions
        if before and before.turned:
            version = replace(version, turned=turned.left(before.turned, version, begun_with))
            versions = tuple(replace(v, turned={}) if v is before else v for v in versions)
        _keep(call, replace(paper, versions=(*versions, version), now=version.id, highest=number, turns=paper.turns + 1))
        return version


def _set_by(call: Call, known: dict[str, Any], turned_then: turned.Turned) -> dict[str, str]:
    drew = "the person" if call.door == "page" else call.ai or "an AI"
    now = {**known.get("settings", {}), "model": known.get("choice"), "idea": known.get("idea"), "prompt": known.get("prompt")}
    theirs = {name: "the person" if its["by"] == turned.PERSON else its["by"] for name, its in turned_then.items() if turned.alike(its["to"], now.get(name))}
    return {"": drew, **{name: by for name, by in theirs.items() if by != drew}}


class Moved(Exception):
    """Another version came on top since the sheet was read."""


def turn(call: Call, sheet: str, version: str, change: Callable[[turned.Turned], turned.Turned], outside: tuple[str, ...] | None | Literal["same"] = "same", top: str = "", **told: Any) -> Sheet:
    """Turn values of a version without drawing. Open pages hear of it in a short message, ten times a second if need be. `Moved` when `top` lies on top no more."""
    with _lock:
        paper = read(call, sheet)
        if top and top != paper.now:
            raise Moved
        its = paper.version(version)
        new = replace(its, turned=change(its.turned))
        paper = replace(paper, versions=tuple(new if v.id == version else v for v in paper.versions), outside=paper.outside if outside == "same" else outside, turns=paper.turns + 1)
        return _keep(call, paper, {"sheet": paper.id, "version": version, "turned": new.turned, "outside": paper.outside, "turns": paper.turns, **told})


def take_out(call: Call, sheet: str, version: str, begun_with: turned.Turned) -> Sheet:
    """A picture that was given up before it was there leaves nothing behind but what was turned for it."""

    def without(paper: Sheet) -> Sheet:
        gone = paper.version(version)
        rest = [v for v in paper.versions if v is not gone]
        under = next((v for v in rest if v.id == gone.source), rest[-1])
        rest = [replace(v, turned=turned.joined(turned.joined(v.turned, begun_with), gone.turned)) if v is under else v for v in rest]
        return replace(paper, versions=tuple(rest), now=under.id if paper.now == version else paper.now, turns=paper.turns + 1)

    return update(call, sheet, without)


def lay_on_top(call: Call, sheet: str, version: str, instead_of: str, touched: tuple[str, ...], turned_then: turned.Turned) -> Sheet:
    """Go back to a picture that was drawn before with the values that were turned. The person goes on holding what they hold, and what they turned since goes along."""

    def on_top(paper: Sheet) -> Sheet:
        since = turned.left(paper.version(instead_of).turned, paper.version(version), turned_then)
        changed = {version: {"touched": touched, "turned": since}, instead_of: {"turned": {}}}
        return replace(paper, now=version, turns=paper.turns + 1, versions=tuple(replace(v, **changed.get(v.id, {})) for v in paper.versions))

    return update(call, sheet, on_top)


def _back(paper: Sheet, id: str) -> Iterator[Version]:
    known, seen = {v.id: v for v in paper.versions}, set()
    while id in known and id not in seen:
        yield known[id]
        seen.add(id)
        id = known[id].source


def change(call: Call, sheet: str, version: str, **known: Any) -> Version:
    with _lock:
        paper = read(call, sheet)
        changed = replace(paper.version(version), **known)
        _keep(call, replace(paper, versions=tuple(changed if v.id == version else v for v in paper.versions), turns=paper.turns + ("turned" in known)))
        return changed


def update(call: Call, sheet: str, turn: Callable[[Sheet], Sheet]) -> Sheet:
    with _lock:
        return _keep(call, turn(read(call, sheet)))


def lies(call: Call, file: str) -> bool:
    """Whether a picture is still where it was drawn. The person may have put it away, or deleted it."""
    return (call.places.output / file).is_file()


def for_page(call: Call, paper: Sheet, language: str = "") -> dict[str, Any]:
    """Everything on the sheet, with a mark on what does not lie there any more, so that no hole is shown for it."""
    told = paper.told(language)
    for piece in (piece for version in told["versions"] for piece in version["pieces"]):
        if piece["file"] and not lies(call, piece["file"]):
            piece["away"] = True
    return told


def holding(call: Call, file: str) -> list[Sheet]:
    return [paper for paper in recent(call, 1000) if any(file in _files(version) for version in paper.versions)]


def went_or_came(call: Call, file: str) -> None:
    """A picture was put away or brought back: every page hears of the sheets that hold it."""
    for paper in holding(call, file):
        events.tell("sheet", sheet=for_page(call, paper))


def goes_on_from(paper: Sheet, file: str) -> bool:
    """Whether something else on the sheet was made from this picture."""
    alone = {version.id for version in paper.versions if _files(version) == {file}}
    return any(version.source in alone and file not in _files(version) or f"{file} [output]" in (version.settings.get("begins") or {}).get("files", ()) for version in paper.versions)


def _files(version: Version) -> set[str]:
    return {version.picture, *(piece.file for piece in version.pieces)} - {""}


def _folder(call: Call) -> Path:
    folder = call.places.data / "sheets"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _open(path: Path) -> Sheet:
    try:
        data = places.read(path)
        versions = tuple(_version(v) for v in data.pop("versions"))
        outside = data.pop("outside", None)
        return Sheet(**_known(Sheet, data), versions=versions, outside=None if outside is None else tuple(outside))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise Trouble("sheet_damaged", file=str(path)) from None


def _version(data: dict[str, Any]) -> Version:
    pieces = data.get("pieces") or ([{"file": data["picture"]}] if data.get("picture") else [])
    return Version(**{**_known(Version, data), "touched": tuple(data.get("touched", ())), "pieces": tuple(Piece(**_known(Piece, p)) for p in pieces)})


def _known(shape: type, data: dict[str, Any]) -> dict[str, Any]:
    """A file written by a newer Underlight may hold fields this one has never heard of."""
    names = {f.name for f in fields(shape)}
    return {name: value for name, value in data.items() if name in names}


def _keep(call: Call, sheet: Sheet, turn: dict[str, Any] | None = None) -> Sheet:
    sheet = replace(sheet, changed_at=stamp())
    places.write(_folder(call) / f"{sheet.id}.json", json.dumps(sheet.told(), ensure_ascii=False, indent=1))
    events.tell("turned", **turn) if turn else events.tell("sheet", sheet=for_page(call, sheet))
    if call.door == "page":
        in_hand(sheet.id)
    return sheet
