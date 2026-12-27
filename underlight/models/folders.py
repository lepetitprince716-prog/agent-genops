from __future__ import annotations

import os
import stat
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from ..hub import Call, Repair, Trouble
from ..machine import Known, downloads_folder, free_bytes, model_folders
from .model_list import catalogue, files

Index = dict[str, dict[str, list[tuple[Path, int]]]]
_theirs: dict[Path, Known[list[tuple[Path, int]]]] = {}


def index(call: Call, kinds: Iterable[str]) -> Index:
    """Every file ComfyUI can list, by kind of folder and by name in small letters."""
    found: Index = {}
    for kind in set(kinds):
        names = found.setdefault(kind, {})
        for root in call.places.models.get(kind, ()):
            for path, size in _walk(root):
                names.setdefault(path.name.lower(), []).append((path, size))
    return found


def look_up(known: Index, file: dict[str, Any]) -> tuple[Path | None, bool]:
    """Where this file lies, and whether it is whole by its size."""
    lying = known.get(file["folder"], {}).get(file["name"].lower(), [])
    whole = next((path for path, size in lying if size == file["bytes"]), None)
    return (whole, True) if whole else (lying[0][0] if lying else None, False)


def missing(call: Call, bundle: str, known: Index | None = None) -> list[dict[str, Any]]:
    """Which files of this model ComfyUI does not have, or has only in part."""
    wanted = files(bundle)
    known = index(call, (f["folder"] for f in wanted)) if known is None else known
    return [file for file in wanted if not look_up(known, file)[1]]


def names_in_comfy(call: Call, bundle: str) -> dict[str, str]:
    """For each file of this model that lies in a subfolder: its plain name, and the name ComfyUI's own lists use."""
    wanted = files(bundle)
    known = index(call, (f["folder"] for f in wanted))
    names = {}
    for file in wanted:
        path, whole = look_up(known, file)
        root = next((r for r in call.places.models.get(file["folder"], ()) if path and path.is_relative_to(r)), None)
        if whole and root and (listed := str(path.relative_to(root))) != file["name"]:
            names[file["name"]] = listed
    return names


def listed_now(call: Call, bundle: str) -> dict[str, str]:
    """The plain name of every file of this model, and the name ComfyUI's lists use now."""
    return {**{file["name"]: file["name"] for file in files(bundle)}, **names_in_comfy(call, bundle)} if bundle else {}


def as_comfy_names(call: Call, bundle: str, graph: dict[str, Any]) -> dict[str, Any]:
    """The graph with the files of this model under the names ComfyUI's own lists use."""
    names = names_in_comfy(call, bundle) if bundle else {}
    if not names:
        return graph

    def named(given: Any) -> Any:
        return names.get(given, given) if isinstance(given, str) else given

    return {part: {**node, "inputs": {port: named(value) for port, value in node["inputs"].items()}} for part, node in graph.items()}


def home(call: Call, kind: str) -> Path:
    """Where a new file of this kind belongs: beside the models the person already has, on whatever drive that is."""
    roots = call.places.models.get(kind, ())
    beside: dict[Path, int] = {}
    own: dict[Path, int] = {}
    for root in {root for found in call.places.models.values() for root in found}:
        own[root] = sum(size for _, size in _walk(root))
        beside[root.parent] = beside.get(root.parent, 0) + own[root]
    ranked = sorted(roots, key=lambda root: (-beside[root.parent], -own[root], root.name != kind))
    for root in ranked:
        if _writable(root):
            return root
    raise Trouble("no_model_folder", Repair("check_computer"), kind=kind)


_unlike: set[tuple[Path, int]] = set()
"""Files elsewhere whose contents were read and are not what their size promised."""


def is_unlike(path: Path) -> None:
    _unlike.add((path, path.stat().st_mtime_ns))


def elsewhere(call: Call, wanted: list[dict[str, Any]], walk: Callable[[Path], Iterable[tuple[Path, int]]] | None = None) -> dict[str, Path]:
    """Files of the right size in another ComfyUI on this computer, or in the browser's downloads. The hash is not checked here."""
    sizes = {file["bytes"] for file in wanted}
    if not sizes:
        return {}
    own = {os.path.normcase(os.path.realpath(root)) for found in call.places.models.values() for root in found}
    lying: dict[int, list[Path]] = {}

    def offer(path: Path, size: int) -> None:
        if size in sizes and path.suffix != ".part" and not _below(path, own) and (not _unlike or (path, path.stat().st_mtime_ns) not in _unlike):
            lying.setdefault(size, []).append(path)

    downloads = downloads_folder()
    for entry in _entries(downloads) if downloads else []:
        try:
            if entry.is_file():
                offer(Path(entry.path), entry.stat().st_size)
        except OSError:
            continue
    for folder in model_folders():
        if len(_by_name(wanted, lying)) == len(wanted):
            break
        for path, size in (walk or _walk)(folder):
            offer(path, size)
    return _by_name(wanted, lying)


def _by_name(wanted: list[dict[str, Any]], lying: dict[int, list[Path]]) -> dict[str, Path]:
    """Models of one family are often equally large: then the name says which is which. A single file of its size may have any name."""
    alike = Counter(file["bytes"] for file in catalogue()["files"].values())
    found = {}
    for file in wanted:
        paths = lying.get(file["bytes"], [])
        named = next((path for path in paths if path.name.lower() == file["name"].lower()), None)
        if named or paths and alike[file["bytes"]] < 2:
            found[file["id"]] = named or paths[0]
    return found


def to_fetch(call: Call, bundles: Iterable[str], known: Index) -> dict[str, int]:
    """The bytes to download for each of these models. A file that lies elsewhere on this computer is only taken from there."""
    absent = {bundle: missing(call, bundle, known) for bundle in bundles}
    lying = elsewhere(call, list({file["id"]: file for wanted in absent.values() for file in wanted}.values()), lately)
    return {bundle: sum(file["bytes"] for file in wanted if file["id"] not in lying) for bundle, wanted in absent.items()}


def lately(folder: Path) -> list[tuple[Path, int]]:
    """What lay in the folder of another ComfyUI a moment ago: good enough for a number that is only shown. Whoever takes a file from there looks again."""
    return _theirs.setdefault(folder, Known(lambda: [*_walk(folder)], 60))()


def free(folder: Path) -> int:
    return free_bytes(_existing(folder))


def volume(folder: Path) -> int:
    return os.stat(_existing(folder)).st_dev


def _below(path: Path, roots: set[str]) -> bool:
    real = os.path.normcase(os.path.realpath(path))
    return any(real.startswith(root + os.sep) for root in roots)


def _existing(folder: Path) -> Path:
    return next(path for path in (folder, *folder.parents) if path.is_dir())


def _writable(folder: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=_existing(folder)):
            return True
    except (OSError, StopIteration):
        return False


def _entries(folder: Path) -> list[os.DirEntry]:
    try:
        with os.scandir(folder) as found:
            return list(found)
    except OSError:
        return []


def _leads_away(folder: os.DirEntry) -> bool:
    """A symlink, or a junction of Windows, which `is_symlink` does not count."""
    return folder.is_symlink() or bool(getattr(folder.stat(follow_symlinks=False), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _walk(root: Path) -> Iterator[tuple[Path, int]]:
    visited = set()
    queue = [(str(root), os.path.realpath(root))]
    while queue:
        folder, real = queue.pop()
        if real in visited:
            continue
        visited.add(real)
        for entry in _entries(Path(folder)):
            try:
                if entry.is_dir():
                    # Windows takes longer to say where a folder really lies than to list it, and only a link lies elsewhere
                    queue.append((entry.path, os.path.realpath(entry.path) if _leads_away(entry) else os.path.join(real, entry.name)))
                else:
                    # a symlink reports its own size on Windows
                    yield Path(entry.path), (os.stat(entry.path) if entry.is_symlink() else entry.stat()).st_size
            except OSError:
                continue
