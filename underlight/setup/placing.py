"""Our one folder in a ComfyUI: put there, exchanged for a newer one, and moved aside."""
from __future__ import annotations

import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from ..hub import Repair, Trouble, places
from ..machine import ComfyInstall, Unknown, comfy_installs, comfyui_at, comfyui_version
from . import starting

WHOLE, PIECE = "underlight-sketchiii", "underlight-piece"
FOLDER = PIECE if places.IS_PIECE else WHOLE
EXTRAS = "extras"
"""Add-ons lie beside the pack in the repository and inside it once it is installed. They do nothing until somebody switches them on."""
TOO_LARGE = 50_000_000
"""No file of ours comes near it. Whoever lays ComfyUI's archive beside Install.bat may have laid it into the pack."""
_BY_NAME = shutil.ignore_patterns(".state", "__pycache__", ".git", "*.pyc")


def _left_out(place: str, names: list[str]) -> set[str]:
    return _BY_NAME(place, names) | {name for name in names if (path := Path(place, name)).is_file() and path.stat().st_size > TOO_LARGE}


@dataclass(frozen=True)
class ComfyUI:
    """`version` is empty when the program files lie elsewhere, as with older desktop apps."""

    root: Path
    nodes: Path
    version: str

    @property
    def pack(self) -> Path:
        return self.nodes / FOLDER


def comfyui_in(folder: str) -> ComfyUI:
    given = Path(os.path.expanduser(folder.strip().strip('"')))
    if not given.is_absolute() or not given.is_dir():
        raise Trouble("not_a_comfyui", Repair("list_comfyui"), folder=folder)
    if comfyui_at(given / "ComfyUI_windows_portable"):  # the folder that was chosen for a new one
        given /= "ComfyUI_windows_portable"
    # The person may point at a folder inside, or at the one around it.
    for place in (given, *given.parents[:2]):
        if (found := comfyui_at(place)) and given.is_relative_to(found[0] if place != given else given):
            root, code = found
            version = comfyui_version(code)
            return ComfyUI(root, code / "custom_nodes", "" if isinstance(version, Unknown) else version)
    if all((given / name).is_dir() for name in ("custom_nodes", "models", "user")) and (given != given.parent or _is_a_desktop_apps(given)):
        return ComfyUI(given, given / "custom_nodes", "")
    raise Trouble("not_a_comfyui", Repair("list_comfyui"), folder=folder)


def _is_a_desktop_apps(drive: Path) -> bool:
    """An older desktop app could keep its data right on a drive. After it is gone the folders are left, and nothing would load what is put there."""
    return any(Path(install.folder) == drive and has_program(install) for install in comfy_installs())


def has_program(install: ComfyInstall) -> bool:
    return not isinstance(install.code_folder, Unknown)


def put_in(comfyui: ComfyUI, source: Path = places.PACK) -> Path | None:
    """Copies the pack. Returns where an older one of ours was moved to."""
    if too_old(comfyui, source):
        raise Trouble("comfyui_too_old", folder=str(comfyui.root), version=comfyui.version, needs=_needs(source))
    pack = comfyui.pack
    if pack.exists() and os.path.samefile(pack, source):
        return None
    if pack.exists() and (_is_link(pack) or (pack / ".git").exists() or not _is_ours(pack)):
        raise Trouble("folder_is_taken", folder=str(pack))
    extras = _beside(source)
    if _content(pack) == {**_content(source), **{os.path.join(EXTRAS, name): inside for name, inside in _content(extras).items()}}:
        return None
    if pack.exists():
        only_when_closed(pack, comfyui.root)
    draft = pack.with_name(f"{FOLDER}.new.disabled")
    if draft.exists():
        aside(draft)
    try:
        shutil.copytree(source, draft, ignore=_left_out)
        if extras.is_dir():
            shutil.copytree(extras, draft / EXTRAS, ignore=_left_out, dirs_exist_ok=True)
    except OSError as error:
        raise _cannot_write(comfyui.nodes, error) from None
    return exchanged(draft, pack)


def only_when_closed(pack: Path, comfyui: Path) -> None:
    """An open ComfyUI holds files in our folder, and Windows then moves it no more."""
    if starting.is_open(pack):
        raise Trouble("comfyui_open", folder=str(comfyui))


def exchanged(draft: Path, pack: Path) -> Path | None:
    """The finished folder takes its place. Returns where the one before was moved to."""
    before = None
    try:
        if pack.exists():
            if (pack / ".state").is_dir():
                shutil.copytree(pack / ".state", draft / ".state")
            before = aside(pack)
        _patiently(lambda: draft.rename(pack), 180)
    except OSError as error:
        if before and not pack.exists():
            before.rename(pack)
        raise _cannot_write(pack.parent, error) from None
    return before


def _cannot_write(folder: Path, error: OSError) -> Trouble:
    return Trouble("cannot_write_there", folder=str(folder), detail=error.strerror or type(error).__name__)


def too_old(comfyui: ComfyUI, source: Path = places.PACK) -> bool:
    return bool(comfyui.version) and _numbers(comfyui.version) < _numbers(_needs(source))


def aside(folder: Path) -> Path:
    """ComfyUI passes over names that end in `.disabled`."""
    stamp = time.strftime("%Y-%m-%d")
    name = folder.name.split(".")[0]
    target = next(p for n in range(1, 1000) if not (p := folder.with_name(f"{name}.{stamp}{f'-{n}' if n > 1 else ''}.disabled")).exists())
    _patiently(lambda: folder.rename(target))
    return target


def _patiently(act, seconds: float = 20) -> None:
    """A virus scanner reads new files and holds them, on a slow computer for minutes, and with them the folder."""
    until = time.monotonic() + seconds
    while True:
        try:
            return act()
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.25)


def _beside(source: Path) -> Path:
    """The add-ons of the repository, or a folder that is not there: `custom_nodes` may hold something else of that name."""
    beside = source.parent / "addons"
    return beside if any(beside.glob("*/addon.json")) else source / "no add-ons"


def _content(folder: Path) -> dict[str, bytes]:
    found = {}
    for place, inside, names in os.walk(folder):
        skipped = _left_out(place, [*inside, *names])
        inside[:] = [name for name in inside if name not in skipped]
        found |= {os.path.relpath(os.path.join(place, name), folder): Path(place, name).read_bytes() for name in names if name not in skipped}
    return found


def _is_link(folder: Path) -> bool:
    return folder.is_symlink() or os.path.realpath(folder) != os.path.join(os.path.realpath(folder.parent), folder.name)


def _is_ours(folder: Path) -> bool:
    try:
        return f'name = "{FOLDER}"' in (folder / "pyproject.toml").read_text(encoding="utf-8")
    except OSError:
        return False


def _needs(source: Path) -> str:
    return re.search(r'requires-comfyui\s*=\s*">=([\d.]+)', (source / "pyproject.toml").read_text(encoding="utf-8"))[1]


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])
