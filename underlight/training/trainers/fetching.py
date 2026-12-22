from __future__ import annotations

import hashlib
import io
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

from ...hub import Repair, Trouble

_CHUNK = 1 << 20
_TRIES = 4


def fetch(url: str, target: Path, size: int, sha256: str, at: Callable[[int], None]) -> None:
    """Download into `target`, going on where an earlier try ended. A file that is not the pinned one never gets its name."""
    if target.is_file() and target.stat().st_size == size:
        at(size)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    for attempt in range(_TRIES):
        try:
            _more(url, part, size, at)
            break
        except (urllib.error.URLError, OSError) as error:
            if attempt == _TRIES - 1:
                raise Trouble("training_download_failed", Repair("check_computer"), file=target.name, detail=str(getattr(error, "reason", error))[:200]) from error
            time.sleep(2**attempt)
    if part.stat().st_size != size or _sum(part) != sha256:
        part.replace(part.with_suffix(".wrong"))
        raise Trouble("training_download_changed", file=target.name)
    part.replace(target)


def _more(url: str, part: Path, size: int, at: Callable[[int], None]) -> None:
    have = part.stat().st_size if part.exists() else 0
    if have >= size:
        return
    request = urllib.request.Request(url, headers={"User-Agent": "underlight", **({"Range": f"bytes={have}-"} if have else {})})
    with urllib.request.urlopen(request, timeout=60) as answer:
        goes_on = answer.status == 206
        have = have if goes_on else 0
        with open(part, "ab" if goes_on else "wb") as out:
            while chunk := answer.read(_CHUNK):
                out.write(chunk)
                have += len(chunk)
                at(have)
    if have < size:
        raise OSError("the connection ended early")


def _sum(path: Path) -> str:
    total = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(_CHUNK * 8):
            total.update(chunk)
    return total.hexdigest()


def fetch_source(url: str, target: Path, digest: str) -> None:
    """Program text as a zip. The host may pack it differently one day, so its contents are pinned and not the zip."""
    for attempt in range(_TRIES):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "underlight"}), timeout=60) as answer:
                packed = zipfile.ZipFile(io.BytesIO(answer.read()))
            break
        except (urllib.error.URLError, OSError, zipfile.BadZipFile) as error:
            if attempt == _TRIES - 1:
                raise Trouble("training_download_failed", Repair("check_computer"), file=target.parent.name, detail=str(getattr(error, "reason", error))[:200]) from error
            time.sleep(2**attempt)
    files = {entry.filename.split("/", 1)[1]: packed.read(entry) for entry in packed.infolist() if not entry.is_dir()}
    total = hashlib.sha256()
    for name in sorted(files):
        total.update(name.encode() + b"\0" + hashlib.sha256(files[name]).digest())
    if total.hexdigest() != digest:
        raise Trouble("training_download_changed", file=target.parent.name)
    for name, content in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
