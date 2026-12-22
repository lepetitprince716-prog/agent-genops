from __future__ import annotations

import errno
import hashlib
import http.client
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO

from .model_list import link

log = logging.getLogger("underlight")

BLOCK = 1 << 20
SILENCE = 30
SLOWEST, SLOW_FOR = 20_000, 60
TRIES = 4
PAUSES = (1, 3, 8)

Report = Callable[[int, str], None]
"""Called with the bytes that are safely here and what is being done: download, check or copy. It may raise to stop."""


class Broken(Exception):
    """This attempt ended early. What arrived stays."""


class Useless(Exception):
    """This source cannot give us the file: gone, behind a login, or another file under the same name."""


class NotTheFile(Exception):
    """Every byte arrived and the hash is wrong."""


class Stopped(Exception):
    """All sources were tried. `damaged` when they answered with wrong bytes."""

    def __init__(self, done: int, damaged: bool) -> None:
        super().__init__(done, damaged)
        self.done, self.damaged = done, damaged


_worked_last = ""
_busy: dict[str, threading.Lock] = {}


def fetch(file: dict[str, Any], target: Path, report: Report) -> None:
    """Download into `<name>.part` and rename once the hash is right. Goes on where an earlier download stopped."""
    turn = _busy.setdefault(os.path.normcase(target), threading.Lock())
    while not turn.acquire(timeout=0.25):
        report(0, "download")
    try:
        if not _there(file, target):
            _fetch(file, target, report)
    finally:
        turn.release()


def _there(file: dict[str, Any], target: Path) -> bool:
    return target.is_file() and target.stat().st_size == file["bytes"]


def _fetch(file: dict[str, Any], target: Path, report: Report) -> None:
    global _worked_last
    target.parent.mkdir(parents=True, exist_ok=True)
    with _held(part_of(target), lambda: report(0, "download")) as part:
        if _there(file, target):
            return
        damaged = False
        sources = sorted(file["sources"], key=lambda s: s["host"] != _worked_last)
        while sources:
            source, begun = sources.pop(0), _size(part)
            try:
                _from(source, file, part, report)
                _worked_last = source["host"]
                break
            except NotTheFile:
                damaged = True
                log.warning("%s from %s had the wrong hash and was thrown away", file["name"], source["host"])
                part.truncate(0)
                if begun:
                    # the wrong bytes may be what an earlier source left
                    sources.insert(0, source)
            except (Useless, Broken) as reason:
                log.warning("%s from %s: %s", file["name"], source["host"], reason)
        else:
            raise Stopped(_size(part), damaged)
        part.flush()
        os.fsync(part.fileno())
    settle(part_of(target), target)


def take_over(file: dict[str, Any], lying: Path, target: Path, report: Report) -> bool:
    """Use a file that another ComfyUI on this computer has: linked on the same drive, copied from another. False when it is not the same file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with lying.open("rb") as source:
        if _hash(source, lambda done: report(done, "check")).hexdigest() != file["sha256"]:
            return False
    if not target.exists():
        try:
            os.link(lying, target)
            return True
        except OSError:
            pass
    with _held(part_of(target), lambda: report(0, "copy")) as part, lying.open("rb") as source:
        part.truncate(0)
        part.seek(0)
        whole = hashlib.sha256()
        while block := source.read(8 * BLOCK):
            part.write(block)
            whole.update(block)
            report(part.tell(), "copy")
        if whole.hexdigest() != file["sha256"]:
            part.truncate(0)
            return False
    settle(part_of(target), target)
    return True


def hash_of(path: Path, report: Callable[[int], None] = lambda done: None) -> str:
    with path.open("rb") as file:
        return _hash(file, report).hexdigest()


def part_of(target: Path) -> Path:
    return target.with_name(target.name + ".part")


def settle(part: Path, target: Path) -> None:
    """Give the finished file its name. A scanner may hold a new file for a moment."""
    for pause in (0.2, 0.5, 1, 2, 4, None):
        try:
            os.replace(part, target)
            return
        except PermissionError:
            if pause is None:
                raise
            time.sleep(pause)


def _from(source: dict[str, Any], file: dict[str, Any], part: BinaryIO, report: Report) -> None:
    failures = 0
    whole = _hash(part, lambda done: report(done, "check"), file["bytes"])
    if _size(part) > file["bytes"]:
        raise NotTheFile
    while _size(part) < file["bytes"]:
        before = _size(part)
        try:
            whole = _stream(source, file, part, whole, report)
        except Broken as reason:
            failures = 1 if _size(part) - before > 8 * BLOCK else failures + 1
            if failures >= TRIES:
                raise
            log.info("%s from %s broke off at %d: %s", file["name"], source["host"], _size(part), reason)
            _pause(PAUSES[min(failures, len(PAUSES)) - 1], lambda: report(_size(part), "download"))
    if whole.hexdigest() != file["sha256"]:
        raise NotTheFile


def _stream(source: dict[str, Any], file: dict[str, Any], part: BinaryIO, whole: Any, report: Report) -> Any:
    start = _size(part)
    headers = {"User-Agent": "Mozilla/5.0 (model downloader)", "Accept-Encoding": "identity"}
    if start:
        headers["Range"] = f"bytes={start}-"
    try:
        answer = urllib.request.urlopen(urllib.request.Request(link(source), headers=headers), timeout=SILENCE)
    except urllib.error.HTTPError as error:
        if error.code in (408, 425, 429) or error.code >= 500:
            raise Broken(f"answers {error.code}") from None
        raise Useless(f"answers {error.code}") from None
    except (OSError, http.client.HTTPException) as error:
        raise Broken(type(error).__name__) from None
    with answer:
        if start and answer.status != 206:
            start, whole = 0, hashlib.sha256()
            part.truncate(0)
        told = (answer.headers.get("Content-Range") or "").rsplit("/", 1)[-1] if answer.status == 206 else answer.headers.get("Content-Length")
        if told and told.isdigit() and int(told) != file["bytes"]:
            raise Useless(f"offers {told} bytes instead of {file['bytes']}")
        if start and not (answer.headers.get("Content-Range") or "").startswith(f"bytes {start}-"):
            raise Useless("goes on at another place than asked")
        if answer.headers.get_content_type() == "text/html":
            raise Useless("answers with a web page")
        part.seek(start)
        done, mark = start, (time.monotonic(), start)
        while True:
            try:
                block = answer.read1(BLOCK)
            except (OSError, http.client.HTTPException) as error:
                raise Broken(type(error).__name__) from None
            if not block:
                break
            if done + len(block) > file["bytes"]:
                raise NotTheFile
            part.write(block)
            whole.update(block)
            done += len(block)
            report(done, "download")
            now = time.monotonic()
            if now - mark[0] > SLOW_FOR:
                if done - mark[1] < SLOWEST * SLOW_FOR:
                    raise Broken("too slow")
                mark = (now, done)
    if done < file["bytes"]:
        raise Broken("the connection was closed early")
    return whole


def _hash(file: BinaryIO, report: Callable[[int], None], most: int | None = None) -> Any:
    whole = hashlib.sha256()
    file.seek(0)
    done = 0
    while block := file.read(8 * BLOCK):
        whole.update(block)
        done += len(block)
        report(done if most is None else min(done, most))
    return whole


def _size(part: BinaryIO) -> int:
    part.flush()
    return os.fstat(part.fileno()).st_size


def _pause(seconds: float, ask: Callable[[], None]) -> None:
    until = time.monotonic() + seconds
    while (left := until - time.monotonic()) > 0:
        ask()
        time.sleep(min(left, 0.25))


@contextmanager
def _held(path: Path, ask: Callable[[], None]) -> Iterator[BinaryIO]:
    """Open the part for one download only. The lock is the system's, so it is gone when the program is, however it ended."""
    file = open(path, "r+b" if path.exists() else "w+b")
    try:
        while not _locked(file):
            ask()
            time.sleep(0.25)
        yield file
    finally:
        file.close()


# far behind the end of any model, because Windows forbids others to read locked bytes
_LOCK_AT = 1 << 60

if os.name == "nt":
    import msvcrt

    def _locked(file: BinaryIO) -> bool:
        file.seek(_LOCK_AT)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EDEADLK):
                return False
            raise
        finally:
            file.seek(0)
else:
    import fcntl

    def _locked(file: BinaryIO) -> bool:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False
