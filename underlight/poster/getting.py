from __future__ import annotations

import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Next, Repair, Trouble, operation, tasks
from ..models import DownloadStopped, fetch_file, told_size
from .faces import OF_THIS_COMPUTER, Face, speaking

_starting = threading.Lock()
_going: dict[str, str] = {}


def folder(call: Call) -> Path:
    return call.places.data / "fonts"


def absent(call: Call, script: str, voices: Iterable[str] = ()) -> list[Face]:
    """What this script still needs, or only these voices of it, the plain face first, because every poster has small words."""
    files = {face.file: face for face in speaking(script, voices) if not face.ready(folder(call))}  # one file may speak with two voices
    return sorted(files.values(), key=lambda face: (face.voice != "plain", face.bytes))


def here(call: Call, script: str, voices: Iterable[str]) -> None:
    """Come back when the typefaces of these voices are here. When somebody has them fetched already, wait for them or tell how far they are. Otherwise nothing is fetched: the size is told, and a way to get them."""
    if not {*voices} - {*OF_THIS_COMPUTER} or not absent(call, script, voices):
        return
    if (going := _on_the_way(script)) is None:
        raise wanted(call, script)
    task = tasks.wait(going.id, min(call.patience, 40) - 5)
    if task.state == "running":
        raise Trouble("fonts_on_the_way", Repair("wait", {"id": task.id}), done=told_size(task.done), total=told_size(task.total))
    if task.trouble:
        raise Trouble.again(task.trouble)


def wanted(call: Call, script: str) -> Trouble:
    return Trouble("fonts_wanted", Repair("get_fonts", {"script": script}), size=size_of(call, script))


def size_of(call: Call, script: str) -> str:
    """How much there is to fetch for a script. Nothing when all of it is here."""
    left = sum(face.bytes for face in absent(call, script))
    return told_size(left) if left else ""


def _on_the_way(script: str) -> tasks.Task | None:
    return going if script in _going and (going := tasks.read(_going[script])).state == "running" else None


def _asks(call: Call, script: str) -> dict[str, Any] | None:
    size = size_of(call, script)
    return {"size": size} if size and not _on_the_way(script) else None


@operation(writes=True, asks=_asks)
def get_fonts(call: Call, script: Annotated[Literal["latin", "hans", "hant", "ja", "ko"], "The script the words are written in."]) -> Answer:
    """Fetch more typefaces for posters in one script. They are free. The person is asked first and sees the size; without them words are set in a typeface this computer has."""
    if not absent(call, script):
        return Answer({"ready": True})
    task = _begin(call, script)
    return Answer({"ready": False, "task": task.id, "here": [face.id for face in speaking(script) if face.ready(folder(call))]}, Next("wait", {"id": task.id}))


def _begin(call: Call, script: str) -> tasks.Task:
    with _starting:
        if going := _on_the_way(script):
            return going
        left = absent(call, script)
        task = tasks.start(call, "fonts", lambda progress: _work(call, script, left, progress), total=sum(face.bytes for face in left), said={"text": "poster.fetching"}, script=script)
        _going[script] = task.id
        return task


def _work(call: Call, script: str, left: list[Face], progress: tasks.Progress) -> dict[str, Any]:
    past = here = 0

    def arrived(done: int, _doing: str) -> None:
        nonlocal here
        here = past + done
        progress.at(here)

    def note(sentence: str, host: str) -> None:
        progress.at(here, said={"text": sentence, "name": {"text": "poster.fetching"}, "place": host}, doing=call.say(sentence, name=call.say("poster.fetching"), place=host))

    for face in left:
        target = face.path(folder(call))
        try:
            fetch_file({"name": face.file, "bytes": face.bytes, "sha256": face.sha256, "sources": list(face.sources)}, target, arrived, note)
        except DownloadStopped:
            raise Trouble("fonts_unreachable", Repair("get_fonts", {"script": script}), name=face.name, address=face.sources[0]["url"], folder=str(target.parent)) from None
        past += face.bytes
    return {"script": script}
