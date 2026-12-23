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
    return sorted((face for face in speaking(script, voices) if not face.ready(folder(call))), key=lambda face: (face.voice != "plain", face.bytes))


def here(call: Call, script: str, voices: Iterable[str] = ()) -> None:
    """Come back when the typefaces are here, or tell how far they are. A poster that is set already needs those of its own voices only."""
    voices = {*voices}
    if voices and not voices - {*OF_THIS_COMPUTER} or not absent(call, script, voices):
        return
    task = tasks.wait(_begin(call, script).id, min(call.patience, 40) - 5)
    if task.state == "running":
        raise Trouble("fonts_on_the_way", Repair("wait", {"id": task.id}), done=told_size(task.done), total=told_size(task.total))
    if task.trouble:
        raise Trouble.again(task.trouble)


@operation(writes=True, doors=("page",))
def get_fonts(call: Call, script: Annotated[Literal["latin", "hans", "hant", "ja", "ko"], "The script the words are written in."]) -> Answer:
    """Fetch the free typefaces one script needs."""
    if not absent(call, script):
        return Answer({"ready": True})
    task = _begin(call, script)
    return Answer({"ready": False, "task": task.id, "here": [face.id for face in speaking(script) if face.ready(folder(call))]}, Next("wait", {"id": task.id}))


def _begin(call: Call, script: str) -> tasks.Task:
    with _starting:
        if script in _going and (going := tasks.read(_going[script])).state == "running":
            return going
        wanted = absent(call, script)
        task = tasks.start(call, "fonts", lambda progress: _work(call, script, wanted, progress), total=sum(face.bytes for face in wanted), said={"text": "poster.fetching"}, script=script)
        _going[script] = task.id
        return task


def _work(call: Call, script: str, wanted: list[Face], progress: tasks.Progress) -> dict[str, Any]:
    past = here = 0

    def arrived(done: int, _doing: str) -> None:
        nonlocal here
        here = past + done
        progress.at(here)

    def note(sentence: str, host: str) -> None:
        progress.at(here, said={"text": sentence, "name": {"text": "poster.fetching"}, "place": host}, doing=call.say(sentence, name=call.say("poster.fetching"), place=host))

    for face in wanted:
        target = face.path(folder(call))
        try:
            fetch_file({"name": face.file, "bytes": face.bytes, "sha256": face.sha256, "sources": list(face.sources)}, target, arrived, note)
        except DownloadStopped:
            raise Trouble("fonts_unreachable", Repair("get_fonts", {"script": script}), name=face.name, address=face.sources[0]["url"], folder=str(target.parent)) from None
        past += face.bytes
    return {"script": script}
