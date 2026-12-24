"""Where a file or folder lies that somebody can only call by its name. A person says "the fox sketch in my downloads", and an AI without a hand on the disk cannot know more."""
from __future__ import annotations

import heapq
import os
import re
import sys
import time
import unicodedata
from collections.abc import Iterable, Iterator
from pathlib import Path

from . import settings, texts
from .call import Call
from .saving import known_folder, pictures_folder
from .troubles import Repair, Trouble

PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp", ".gif", ".tif", ".tiff")
_DEEP = 4
_SECONDS = 2.0
_NAMED = 5
_CLOUDS = ("OneDrive*", "Dropbox*", "iCloudDrive", "iCloudPhotos", "Library/Mobile Documents/com~apple~CloudDocs")


def find(call: Call, given: str, do: str, argument: str, endings: Iterable[str] = PICTURES, folder: bool = False, page: str = "/underlight/") -> tuple[Path, dict[str, str]]:
    """The file with this path or name, or with `folder` the folder, and what whoever asked should hear about the choice. `do` and `argument` are the call that a trouble offers again.
    Only names are read, and only where people keep their pictures."""
    said, endings = given.strip().strip('"').removesuffix(" [input]"), {*endings}
    names = [part for part in re.split(r"[\\/]", said) if part.strip() and not re.fullmatch(r"~|\.\.?|[A-Za-z]:", part)]
    for path in (Path(said).expanduser(), call.places.input / said):
        if path.is_absolute() and names:
            if is_there(path, "file") or folder and is_there(path, "dir"):
                return path.resolve(), {}
            if not folder and is_there(path, "dir"):
                raise _a_folder(call, path, endings)
    found = _called(call, names, endings, folder) if names else []
    if not found:
        raise Trouble("lies_nowhere", given=names[-1] if names else given, address=f"{call.running().url}{page}")
    if len(found) > 1:
        raise Trouble("several_lie_there", Repair(do, {argument: str(found[0])}), given=names[-1], count=len(found), files="; ".join(map(str, found[:_NAMED])))
    if not folder and is_there(found[0], "dir"):
        raise _a_folder(call, found[0], endings)
    return found[0], {"taken": call.say("hub.lying.taken", path=str(found[0]))}


def _a_folder(call: Call, path: Path, endings: set[str]) -> Trouble:
    """An AI hears names that match what the person said, and nobody said the names in here."""
    button = texts.say(settings.language(call), "desk.blank.pick") if texts.has("desk.blank.pick") else "+"
    return Trouble("is_a_folder", Repair("open_desk"), button=button, folder=str(path), count=sum(Path(entry.name).suffix.lower() in endings for entry in _inside(path)))


def _called(call: Call, names: list[str], endings: set[str], folder: bool) -> list[Path]:
    """Those that are called exactly so. Else those called nearly so, else those with all of its words in their name."""
    wanted = names[-1]
    as_said, nearly, words = [], [], []
    for path, is_folder in _names(call):
        if not is_folder and path.suffix.lower() not in endings:
            continue
        name, bare = path.name, path.name if is_folder else path.stem
        if _plain(wanted) in (_plain(name), _plain(bare)):
            as_said.append((path, is_folder))
        elif _bare(wanted) and _bare(wanted) in (_bare(name), _bare(bare)):
            nearly.append((path, is_folder))
        elif _all_words(wanted, bare):
            words.append((path, is_folder))
    for found in (as_said, nearly, words):
        kind = [path for path, is_folder in found if is_folder == folder] or [path for path, _ in found if found is as_said or not folder]
        if len(names) > 1 and (beside := [path for path in kind if _bare(path.parent.name) == _bare(names[-2])]):
            kind = beside
        if kind:
            return _newest_first(kind)
    return []


def _names(call: Call) -> Iterator[tuple[Path, bool]]:
    """Every file and folder where people keep their own, what lies at the top first, for as long as nobody minds waiting."""
    until, home = time.monotonic() + _SECONDS, Path.home()
    first = [call.places.input, pictures_folder(), *(known_folder(name) for name in ("Desktop", "Downloads", "Documents"))]
    clouds = [path for pattern in _CLOUDS for path in _glob(home, pattern)]
    seen: set[str] = set()
    waiting = [(0, number, path) for number, path in enumerate([*first, *clouds])]
    number = len(waiting)
    while waiting and time.monotonic() < until:
        depth, _, folder = heapq.heappop(waiting)
        if (known := os.path.normcase(os.path.abspath(folder))) in seen:
            continue
        seen.add(known)
        if not depth and folder != call.places.input:
            yield folder, True
        for entry in _inside(folder):
            is_folder = _entry_is_folder(entry)
            yield Path(entry.path), is_folder
            if is_folder and depth + 1 < _DEEP and entry.name != "node_modules":
                number += 1
                heapq.heappush(waiting, (depth + 1, number, Path(entry.path)))


def _inside(folder: Path) -> list[os.DirEntry]:
    try:
        with os.scandir(folder) as entries:
            return [entry for entry in entries if not entry.name.startswith((".", "~$")) and not entry.is_symlink()]
    except OSError:
        return []


def _entry_is_folder(entry: os.DirEntry) -> bool:
    try:
        return entry.is_dir(follow_symlinks=False)
    except OSError:
        return False


def _glob(folder: Path, pattern: str) -> list[Path]:
    try:
        return [*folder.glob(pattern)]
    except OSError:
        return []


def is_there(path: Path, kind: str) -> bool:
    """A folder that belongs to somebody else is as good as none."""
    try:
        return path.is_dir() if kind == "dir" else path.is_file()
    except (OSError, ValueError):
        return False


def _newest_first(paths: Iterable[Path]) -> list[Path]:
    def at(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0

    return sorted(paths, key=at, reverse=True)


def _plain(name: str) -> str:
    return unicodedata.normalize("NFKC", name).strip().casefold()


def _bare(name: str) -> str:
    return re.sub(r"[\s_\-.]+", "", _plain(name))


def _all_words(wanted: str, name: str) -> bool:
    words = re.findall(r"\w+", re.sub(r"[_.]", " ", _plain(Path(wanted).stem)))
    return len("".join(words)) > 2 and all(word in _plain(name) for word in words)
