from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

if os.name == "nt":
    import msvcrt

    def _grab(handle: int) -> None:
        msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
else:
    import fcntl

    def _grab(handle: int) -> None:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


class Lock:
    """Lives as long as the process that took it, however that process ends."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._handle: int | None = None

    def take(self, seconds: float = 0) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        until = time.monotonic() + seconds
        while True:
            handle = os.open(self.path, os.O_RDWR | os.O_CREAT)
            try:
                _grab(handle)
                self._handle = handle
                return True
            except OSError:
                os.close(handle)
            if time.monotonic() >= until:
                return False
            time.sleep(0.05)

    def leave(self) -> None:
        if self._handle is not None:
            os.close(self._handle)
            self._handle = None


def is_held(path: Path) -> bool:
    if not path.exists():
        return False
    lock = Lock(path)
    if lock.take():
        lock.leave()
        return False
    return True


@contextmanager
def alone(path: Path, seconds: float = 20) -> Iterator[None]:
    lock = Lock(path)
    if not lock.take(seconds):
        raise TimeoutError(f"{path.name} stayed busy")
    try:
        yield
    finally:
        lock.leave()


def write(path: Path, text: str) -> None:
    """Whole or not at all. Windows refuses to replace a file while somebody reads it, so try again."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.{os.getpid()}.new")
    draft.write_text(text, encoding="utf-8", newline="\n")
    for attempt in range(60):
        try:
            os.replace(draft, path)
            return
        except PermissionError:
            if attempt == 59:
                raise
            time.sleep(0.05)


def write_json(path: Path, data: Any) -> None:
    write(path, json.dumps(data, ensure_ascii=False, indent=1))


def read_json(path: Path) -> Any:
    """None while the file is missing or half written."""
    for _ in range(5):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            time.sleep(0.05)
    return None


def anew(folder: Path, seconds: float = 10) -> None:
    """An empty folder in the place of the old one. Windows keeps the old one until the last program has left it."""
    until = time.monotonic() + seconds
    while True:
        shutil.rmtree(folder, ignore_errors=True)
        try:
            return folder.mkdir(parents=True)
        except OSError:
            if time.monotonic() >= until:
                raise
            time.sleep(0.05)


def link(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)
