"""Folders ComfyUI writes to and reads from, and the settings file it keeps."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

from .. import machine
from ..hub import Trouble
from ..models import told_size
from . import aside
from .around import Around
from .checks import Wrong, check, mendable
from .mending import Done, mends


@check("folders")
def folders(around: Around) -> Iterator[Wrong]:
    where = around.call.places
    for folder in (where.output, where.output / "underlight", where.input, where.data):
        if folder.is_dir():
            if not _writable(folder):
                yield Wrong(Trouble("folder_is_locked", folder=str(folder)), "stops", _about(folder))
        elif folder.is_file():  # not exists(): another check may just have made the folder
            yield mendable("folder_in_the_way", "stops", _about(folder), folder=str(folder))
        elif folder.name != "underlight":
            yield mendable("folder_is_gone", "stops", _about(folder), folder=str(folder))
    for file, folder in _named_in_yaml(around):
        if not folder.exists():
            if moved := _elsewhere(folder):
                yield mendable("models_moved", "stops", _about(folder), folder=str(folder), found=str(moved))
            else:
                yield Wrong(Trouble("models_folder_gone", folder=str(folder)), "stops", _about(folder))


@mends("folder_in_the_way", "folder_is_gone")
def make_room(around: Around, wrong: Wrong) -> Done:
    folder = Path(wrong.trouble.facts["folder"])
    with aside.changing(around.call, wrong.id) as hand:
        if folder.exists():
            hand.off(folder, ".before-repair")
        folder.mkdir(parents=True)
    return Done("folder_made", {"folder": str(folder)})


@mends("models_moved")
def point_there(around: Around, wrong: Wrong) -> Done:
    old, new = wrong.trouble.facts["folder"], wrong.trouble.facts["found"]
    file = next(file for file, folder in _named_in_yaml(around) if str(folder) == old)
    text = file.read_text(encoding="utf-8")
    drive = re.compile(re.escape(old).replace(re.escape("\\"), r"[\\/]+"), re.I)
    with aside.changing(around.call, wrong.id) as hand:
        hand.rewrite(file, drive.sub(lambda found: new[0] + found[0][1:], text))
    return Done("models_found", {"folder": new}, later="restart" if around.running else "")


@check("settings")
def settings(around: Around) -> Iterator[Wrong]:
    file = _settings_file(around)
    if not file.is_file():
        return
    try:
        if isinstance(json.loads(file.read_text(encoding="utf-8")), dict):
            return
    except ValueError:
        pass
    yield mendable("settings_damaged", "spoils")


@mends("settings_damaged")
def save_the_settings(around: Around, wrong: Wrong) -> Done:
    file = _settings_file(around)
    kept = _readable(file.read_text(encoding="utf-8", errors="replace"))
    with aside.changing(around.call, wrong.id) as hand:
        hand.rewrite(file, json.dumps(kept, ensure_ascii=False, indent=4))
    return Done("settings_kept", {"count": str(len(kept))})


@check("disk")
def disk(around: Around) -> Iterator[Wrong]:
    where = around.call.places
    pictures, _ = drive_of(where.output)
    drives = dict(drive_of(folder) for folder in (where.output, *(f for several in where.models.values() for f in several[:1])))
    for drive, name in drives.items():
        try:
            free = shutil.disk_usage(drive).free
        except OSError:
            continue
        if free < 10e9:
            tight = free < 1e9 and drive == pictures
            yield Wrong(Trouble("disk_full" if tight else "disk_nearly_full", drive=name, free=told_size(free)), "stops" if tight else "watch", name.strip("/"))


def drive_of(folder: Path) -> tuple[Path, str]:
    """Where the drive begins that a folder really lies on, and its name: `D:`, or the folder it is mounted at."""
    real = folder.resolve()
    # Windows turns the letter of a network drive into the name of its server.
    there = folder if real.drive.startswith("\\\\") else real
    drive = next((above for above in (there, *there.parents) if os.path.ismount(above)), Path(there.anchor))
    return drive, str(drive).rstrip("\\")


@check("place")
def place(around: Around) -> Iterator[Wrong]:
    seen = around.computer.troubles
    if isinstance(seen, machine.Unknown):
        return
    comfy = str(around.call.places.comfy)
    if any(one.kind == "onedrive" and one.where.startswith("ComfyUI at") for one in seen) and "onedrive" in comfy.lower():
        yield Wrong(Trouble("comfy_in_onedrive"), "watch")


def _about(folder: Path) -> str:
    return "/".join(folder.parts[-2:])


def _writable(folder: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def _settings_file(around: Around) -> Path:
    return around.call.places.user / "default" / "comfy.settings.json"


def _readable(text: str) -> dict:
    """The settings up to the place where the file breaks off."""
    decoder, found, at = json.JSONDecoder(), {}, 0
    for start in re.finditer(r'"((?:[^"\\]|\\.)+)"\s*:\s*', text):
        if start.start() < at:
            continue
        try:
            found[json.loads(f'"{start[1]}"')], at = decoder.raw_decode(text, start.end())
        except ValueError:
            continue
    return found


def _named_in_yaml(around: Around) -> list[tuple[Path, Path]]:
    """The base folders of extra model lists, each with the file that names it."""
    files = [around.call.places.comfy / "extra_model_paths.yaml"]
    words = list(around.last.arguments) if around.last else []
    for n, word in enumerate(words):
        if word == "--extra-model-paths-config":
            files += [Path(around.last.folder, w) for w in _until_flag(words[n + 1:])]
    named = []
    for file in files:
        if file.is_file():
            for found in re.finditer(r"^\s+base_path:\s*(.+?)\s*$", file.read_text(encoding="utf-8", errors="replace"), re.M):
                folder = Path(found[1].strip("\"'")).expanduser()
                if folder.is_absolute():
                    named.append((file, folder))
    return named


def _until_flag(words: list[str]) -> list[str]:
    return words[:next((n for n, word in enumerate(words) if word.startswith("--")), len(words))]


def _elsewhere(folder: Path) -> Path | None:
    """The same folder on another drive: letters change when a drive is plugged in elsewhere."""
    if not folder.drive:
        return None
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        other = Path(f"{letter}:\\", *folder.parts[1:])
        if other != folder and len(folder.parts) > 1 and other.is_dir():
            return other
    return None
