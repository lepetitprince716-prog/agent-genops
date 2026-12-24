"""Looks for trainers where people have them. Asks for names it knows, opens no folder that does not sound like training, and is through after a few seconds."""
from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from pathlib import Path

from ..files import read_json
from .about import About
from .copies import Copy, copy_in, python_in

LONGEST = 5.0
_MANY = 400
_SOUNDS_LIKE = re.compile(r"(?<![a-z])(ai|sd|ml|sdxl|flux)(?![a-z])|aigc|lora|train|diffusion|comfy|stable|模型|训练|訓練|炼丹|煉丹|学習|学习|绘画|繪圖|画像|학습", re.I)
_NEVER = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information", "recovery", "perflogs", "appdata", "proc", "sys", "dev", "node_modules"}


def everywhere(abouts: dict[str, About], longest: float = LONGEST) -> list[Copy]:
    """Every copy in the usual places, those of a program that runs now first. A slow disk loses its turn, the others do not wait for it."""
    ends = time.monotonic() + longest
    names = called(abouts)
    searches = [lambda: _running(abouts), lambda: _of_managers(abouts), *(lambda root=root: _below(abouts, names, root) for root in roots())]
    found: list[list[Copy]] = [[] for _ in searches]

    def search(number: int) -> None:
        try:
            for copy in searches[number]():
                found[number].append(copy)
                if time.monotonic() > ends:
                    return
        except OSError:
            return

    workers = [threading.Thread(target=search, args=(number,), daemon=True) for number in range(len(searches))]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(max(0.0, ends - time.monotonic()))
    once: dict[str, Copy] = {}
    for copy in (copy for some in found for copy in list(some)):
        place = os.path.normcase(copy.source)
        # Its folder may lack a Python that a running program or a start file shows.
        if place not in once or once[place].python is None and copy.python:
            once[place] = copy
    return list(once.values())


def called(abouts: dict[str, About]) -> list[str]:
    """What folders of these trainers are named, as cloned, as unpacked and as their authors call them."""
    names = [name for told in abouts.values() for name in (told.name, told.home.rstrip("/").rsplit("/", 1)[-1], *(name for house in told.houses for name in (house.name, *house.called)))]
    return list(dict.fromkeys(name + end for name in names for end in ("", "-main", "-master")))


def roots() -> list[Path]:
    home = Path.home()
    near = [home, *(home / name for name in ("Desktop", "Documents", "Downloads", "OneDrive/Desktop", "OneDrive/Documents"))]
    if os.name != "nt":
        # A desktop puts a second disk below the name of whoever opened it.
        opened = [disk for place in ("/media", "/run/media") for person in _folders(Path(place)) for disk in _folders(person)]
        return [*near, Path("/opt"), Path("/workspace"), *_folders(Path("/mnt")), *opened]
    import ctypes

    fixed, there = 3, ctypes.windll.kernel32.GetLogicalDrives()
    drives = [f"{chr(65 + number)}:\\" for number in range(26) if there >> number & 1]
    return [*near, *(Path(drive) for drive in drives if ctypes.windll.kernel32.GetDriveTypeW(drive) == fixed)]


def _below(abouts: dict[str, About], names: list[str], root: Path) -> Iterator[Copy]:
    """`root/<name>` and `root/<any>/<name>`. Only where a folder sounds like it do we look at what is in there, one level further."""
    yield from _named(abouts, names, root)
    for folder in _folders(root):
        yield from _named(abouts, names, folder)
        yield from _carried(abouts, folder)
        if _SOUNDS_LIKE.search(folder.name):
            yield from _houses(abouts, folder)
            for inner in _folders(folder):
                yield from _houses(abouts, inner)
                yield from _named(abouts, names, inner)
                yield from _carried(abouts, inner)


def _named(abouts: dict[str, About], names: list[str], folder: Path) -> Iterator[Copy]:
    for name in names:
        if (folder / name).is_dir():
            yield from _houses(abouts, folder / name)


def _houses(abouts: dict[str, About], folder: Path) -> Iterator[Copy]:
    return (copy for told in abouts.values() if (copy := copy_in(told, folder)))


def _folders(folder: Path) -> list[Path]:
    found = []
    try:
        with os.scandir(folder) as there:
            for number, one in enumerate(there):
                if number > _MANY * 5 or len(found) == _MANY:
                    break
                if one.name.lower() not in _NEVER and not one.name.startswith(("$", ".")) and one.is_dir(follow_symlinks=False):
                    found.append(Path(one.path))
    except OSError:
        pass
    return found


def _of_managers(abouts: dict[str, About]) -> Iterator[Copy]:
    """Programs that install others keep them in one folder and write down where it is."""
    home, settings = Path.home(), Path(os.environ.get("APPDATA") or Path.home() / ".config")
    libraries = [_told(settings / "StabilityMatrix" / "library.json", "LibraryPath"), *(root / "StabilityMatrix" / "Data" for root in roots())]
    homes = [_told(file, "home") for file in (home / ".pinokio" / "config.json", settings / "Pinokio" / "config.json")]
    homes += [os.environ.get("PINOKIO_HOME"), *(root / "pinokio" for root in roots())]
    for place in _apart([*(Path(one) / "Packages" for one in libraries if one), *(Path(one) / "api" for one in homes if one)]):
        yield from _apps(abouts, place)


def _carried(abouts: dict[str, About], folder: Path) -> Iterator[Copy]:
    """Stability Matrix keeps all it installs beside itself, as its first window proposes, and writes that down nowhere else. A mark in there tells it from any other folder called Data."""
    if (folder / "Data" / ".sm-portable").is_file():
        yield from _apps(abouts, folder / "Data" / "Packages")


def _apps(abouts: dict[str, About], place: Path) -> Iterator[Copy]:
    for app in _folders(place):
        yield from _houses(abouts, app)
        for inner in _folders(app):
            yield from _houses(abouts, inner)


def _told(file: Path, name: str) -> str:
    there = read_json(file)
    return str(there.get(name) or "") if isinstance(there, dict) else ""


def _apart(places: Iterable[Path]) -> list[Path]:
    return list({os.path.normcase(place): place for place in places}.values())


def programs() -> list[tuple[Path, list[str], str]]:
    """The Python programs of this moment: which Python, its words, its folder."""
    try:
        import psutil
    except ImportError:
        return []
    found = []
    for process in psutil.process_iter(["name", "exe", "cmdline"]):
        if (process.info["name"] or "").lower().startswith("python") and process.pid != os.getpid():
            words = process.info["cmdline"] or []
            try:
                folder = process.cwd()
            except (psutil.Error, OSError):
                folder = ""
            # The Python of a venv hands on to the one it was made from; the first word still names the venv.
            python = words[0] if words and os.path.isabs(words[0]) else process.info["exe"]
            if python:
                found.append((Path(python), words[1:], folder))
    return found


def _running(abouts: dict[str, About], running: Callable[[], list[tuple[Path, list[str], str]]] | None = None) -> Iterator[Copy]:
    for python, words, folder in (running or programs)():
        scripts = [Path(os.path.normpath(Path(folder) / word)) for word in words if word.endswith(".py")]
        for place in _apart(parent for file in (*scripts, python) for parent in list(file.parents)[:4]):
            for copy in _houses(abouts, place):
                runs_it = any(copy.folder in script.parents or copy.source in script.parents for script in scripts)
                yield copy if copy.python or not runs_it or not python_in(python.parent) else replace(copy, python=python)
