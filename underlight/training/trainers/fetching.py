from __future__ import annotations

import hashlib
import tarfile
import zipfile
from pathlib import Path
from typing import Any

from ...hub import Call, Repair, Trouble, nearest, tasks


class Fetching:
    """Brings one pinned file after another and tells how far all of them are."""

    def __init__(self, call: Call, name: str, progress: tasks.Progress) -> None:
        self.call, self.name, self.progress = call, name, progress
        self.past = self.here = 0
        self._say("training.fetching")

    def file(self, pin: dict[str, Any], target: Path, proof: nearest.Proof | None = None) -> None:
        def report(done: int, _doing: str) -> None:
            self.here = self.past + done
            self.progress.at(self.here)

        try:
            nearest.fetch([place for address in places(pin) for place in nearest.also(address)], target, pin["bytes"], proof or pin["sha256"], report, lambda key, host: self._say(key, place=host))
        except nearest.Stopped as stopped:
            code = "training_download_changed" if stopped.damaged else "training_download_failed"
            raise Trouble(code, Repair("get_trainer", {"name": self.name}), file=target.name, address=pin["url"], folder=str(target.parent)) from None
        self.past = self.here = self.past + pin["bytes"]
        self.progress.at(self.past)

    def source(self, pin: dict[str, Any], packed: Path, target: Path, inside: str = "") -> None:
        """Program text, packed. The host may pack it differently one day, so its contents are pinned and not the archive. `inside`: only this part of it is laid down."""
        self.file(pin, packed, lambda path: _digest(path) == pin["digest"])
        for name, content in _files(packed).items():
            if name != inside and not name.startswith(inside and f"{inside}/"):
                continue
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def all_here(self) -> None:
        self._say("training.putting_together")

    def _say(self, key: str, **facts: str) -> None:
        self.progress.at(self.here, said={"text": key, "name": self.name, **facts}, doing=self.call.say(key, name=self.name, **facts))


def places(pin: dict[str, Any]) -> list[str]:
    return [pin["url"], *pin.get("also", ())]


def _files(packed: Path) -> dict[str, bytes]:
    if not zipfile.is_zipfile(packed):
        with tarfile.open(packed) as opened:
            return {entry.name.split("/", 1)[1]: opened.extractfile(entry).read() for entry in opened if entry.isfile() and "/" in entry.name}
    with zipfile.ZipFile(packed) as opened:
        return {entry.filename.split("/", 1)[1]: opened.read(entry) for entry in opened.infolist() if not entry.is_dir()}


def _digest(packed: Path) -> str:
    files = _files(packed)
    total = hashlib.sha256()
    for name in sorted(files):
        total.update(name.encode() + b"\0" + hashlib.sha256(files[name]).digest())
    return total.hexdigest()
