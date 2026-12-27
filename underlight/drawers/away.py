from __future__ import annotations

import json
import os
import secrets
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ..cards import shelf
from ..hub import Call, Repair, Trouble, sheets
from . import ours
from .files import PUT_AWAY, Kind, same, together
from .gallery import Picture
from .hand import painter
from .library import Thing

_lock = threading.Lock()


def put_away(call: Call, thing: Thing | Picture, anyway: bool = False) -> dict[str, Any]:
    """Move a file and everything that belongs to it into a folder beside its own, on the same drive, where ComfyUI does not look."""
    if isinstance(thing, Thing) and thing.words_for:
        raise Trouble("only_words", name=thing.title)
    path, root, paths, what = _what(call, thing)
    id = thing.id if isinstance(thing, Picture) else thing.file.id
    once_more = {"id": id, "do": "put_away", **({"anyway": True} if anyway else {})}
    if not anyway and (names := used_by(call, thing)):
        raise Trouble("still_in_use", Repair("use_thing", {**once_more, "anyway": True}), name=_named(thing) or path.name, sheets=", ".join(names[:3]))
    if isinstance(thing, Thing) and call.comfy and (call.comfy.get("/queue") or {}).get("queue_running"):
        raise Trouble("drawing_now", Repair("use_thing", once_more))
    if path.is_symlink():
        raise Trouble("only_a_link", Repair("show_in_folder", {"id": id}), name=path.name)
    aside = root.parent / PUT_AWAY / root.name
    moves = _targets(paths, root, aside)
    note = {"id": f"a-{secrets.token_hex(4)}", "at": sheets.stamp(), "kind": what, "name": path.name, **({"called": named} if (named := _named(thing)) else {}), "bytes": sum(source.stat().st_size for source in paths), "moves": [[str(a), str(b)] for a, b in moves]}
    with _lock:
        _write(call, {**note, "state": "away"})
        _move(moves, path.name, once_more)
    return note


def put_aside(call: Call, path: Path, move: Callable[[Path, Path], Any] | None = None) -> None:
    """Move a file that no drawer shows, such as an older damaged model, to where put-away things lie."""
    root = next((root for roots in call.places.models.values() for root in roots if path.is_relative_to(root)), path.parent)
    moves = _targets([path], root, root.parent / PUT_AWAY / root.name)
    note = {"id": f"a-{secrets.token_hex(4)}", "at": sheets.stamp(), "kind": "file", "name": path.name, "bytes": path.stat().st_size, "moves": [[str(a), str(b)] for a, b in moves]}
    with _lock:
        _write(call, {**note, "state": "away"})
        if move:
            move(*moves[0])
        else:
            _move(moves, path.name, {})


def bring_back(call: Call, id: str) -> dict[str, Any]:
    """The way back. It never lays a file over another one."""
    note = next((note for note in lying_away(call) if note["id"] == id), None)
    if note is None:
        raise Trouble("nothing_put_away", given=id)
    moves = [(Path(away), Path(home)) for home, away in note["moves"] if Path(away).exists()]
    if taken := next((home for _, home in moves if home.exists()), None):
        raise Trouble("place_is_taken", Repair("show_in_folder", {"id": id}), name=taken.name)
    with _lock:
        _move(moves, note["name"], {"id": id, "do": "bring_back"})
        _write(call, {"id": id, "state": "back", "at": sheets.stamp()})
    return note


def lying_away(call: Call) -> list[dict[str, Any]]:
    """What is put away and still lies there, newest first. A move that was cut short is told as what it came to."""
    known: dict[str, dict[str, Any]] = {}
    try:
        lines = _journal(call).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            told = json.loads(line)
            known[told["id"]] = {**known.get(told["id"], {}), **told}
        except (ValueError, KeyError, TypeError):
            continue
    return [note for note in reversed(known.values()) if note["state"] == "away" and note.get("moves") and Path(note["moves"][0][1]).exists()]


def called(note: dict[str, Any]) -> str:
    """By the name it had for the person when it was put away, else by its file."""
    return note.get("called") or note["name"]


def _named(thing: Thing | Picture) -> str:
    return (thing.called or ours.named(thing.file)) if isinstance(thing, Thing) else ""


def used_by(call: Call, thing: Thing | Picture) -> list[str]:
    """The sheets that need this, by their titles, and the desk's own cards. A sheet that only shows a picture does without it."""
    if isinstance(thing, Picture):
        return [paper.title or paper.id for paper in sheets.holding(call, thing.file) if sheets.goes_on_from(paper, thing.file)]
    papers = sheets.recent(call, 1000)
    name = same(thing.file.name)
    cards = [call.say(f"card.{card.id}.model.{choice.id}") for card in shelf.cards().values() for choice in card.choices if thing.file.kind == "base" and same(painter(choice)) == name]

    def worn(settings: dict[str, Any]) -> Iterable[str]:
        return [settings.get("base", ""), *(style["name"] for style in settings.get("styles", ()))]

    return cards + [paper.title or paper.id for paper in papers if any(name in map(same, worn(version.settings)) for version in paper.versions)]


def _what(call: Call, thing: Thing | Picture) -> tuple[Path, Path, list[Path], Kind | str]:
    if isinstance(thing, Picture):
        return thing.path, call.places.output, [thing.path], "picture"
    return thing.file.path, thing.file.root, list(together(thing.file)), thing.file.kind


def _targets(paths: list[Path], root: Path, aside: Path) -> list[tuple[Path, Path]]:
    """The same places below the folder aside, or in a numbered one beside it when something with that name lies there already."""
    for number in range(1, 1000):
        folder = aside if number == 1 else aside.with_name(f"{aside.name} {number}")
        moves = [(source, folder / source.relative_to(root)) for source in paths]
        if not any(target.exists() for _, target in moves):
            break
    return moves


def _move(moves: list[tuple[Path, Path]], name: str, once_more: dict[str, Any]) -> None:
    done: list[tuple[Path, Path]] = []
    try:
        for source, target in moves:
            target.parent.mkdir(parents=True, exist_ok=True)
            os.rename(source, target)
            done.append((source, target))
    except OSError as error:
        for source, target in reversed(done):
            os.rename(target, source)
        raise Trouble("cannot_move", Repair("use_thing", once_more), name=name, detail=error.strerror or type(error).__name__) from None


def _journal(call: Call) -> Path:
    return call.places.data / "drawers" / "put_away.jsonl"


def _write(call: Call, note: dict[str, Any]) -> None:
    path = _journal(call)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(note, ensure_ascii=False) + "\n")
        file.flush()
        os.fsync(file.fileno())
