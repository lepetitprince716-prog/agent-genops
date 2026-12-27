from __future__ import annotations

import hashlib
import os
import threading
import urllib.request
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Next, Repair, Trouble, nearest, operation, tasks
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
def get_fonts(call: Call, script: Annotated[Literal["hans", "hant", "ja", "ko"], "The script the words are written in. Latin letters are here already."]) -> Answer:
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


def _from_an_archive(face: Face, target: Path, arrived: nearest.Report) -> None:
    """One font out of a large archive: only its own bytes are asked for."""
    first, length = face.packed
    for address in [place for source in face.sources for place in nearest.also(source["url"])]:
        try:
            asked = urllib.request.Request(address, headers={"Range": f"bytes={first}-{first + length - 1}", "User-Agent": "Mozilla/5.0 (file downloader)"})
            opened, whole = zlib.decompressobj(-zlib.MAX_WBITS), bytearray()
            with urllib.request.urlopen(asked, timeout=30) as answer:
                if answer.status != 206:
                    continue
                while block := answer.read(1 << 18):
                    whole += opened.decompress(block)
                    arrived(len(whole), "download")
        except (OSError, zlib.error):
            continue
        if hashlib.sha256(whole).hexdigest() == face.sha256:
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(f"{target.name}.part")
            part.write_bytes(whole)
            os.replace(part, target)
            return
    raise DownloadStopped(0, False)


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
            _from_an_archive(face, target, arrived) if face.packed else fetch_file({"name": face.file, "bytes": face.bytes, "sha256": face.sha256, "sources": list(face.sources)}, target, arrived, note)
        except DownloadStopped:
            raise Trouble("fonts_unreachable", Repair("get_fonts", {"script": script}), name=face.name, address=face.sources[0]["url"], folder=str(target.parent)) from None
        past += face.bytes
    return {"script": script}
