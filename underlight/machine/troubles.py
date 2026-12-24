from __future__ import annotations

from pathlib import Path

from .host import Host
from .model import Disk, System, Trouble, Unknown
from .paths import within

_LONG = 90


def onedrive_folders(host: Host) -> list[Path]:
    root = r"Software\Microsoft\OneDrive\Accounts"
    found = []
    for account in host.reg_subkeys("HKCU", root):
        values = host.reg_values("HKCU", f"{root}\\{account}") or {}
        if values.get("UserFolder"):
            found.append(Path(str(values["UserFolder"])))
    return found


def _synced(path: Path, synced: list[Path]) -> bool:
    return any(within(path, root) for root in synced) or any(p.lower().startswith("onedrive") for p in path.parts)


def _path_troubles(path: Path, where: str, synced: list[Path]) -> list[Trouble]:
    text = str(path)
    found = []
    if not text.isascii():
        found.append(Trouble("non_ascii_path", where, f"{text} has characters outside ASCII; some tools fail on such paths"))
    if " " in text:
        found.append(Trouble("space_in_path", where, f"{text} has spaces; some scripts fail on such paths"))
    if _synced(path, synced):
        found.append(Trouble("onedrive", where, f"{text} is synced by OneDrive; files may be moved online or locked"))
    if len(text) > _LONG:
        found.append(Trouble("long_path", where, f"{text} is {len(text)} characters long; Windows limits many programs to 260"))
    return found


def troubles(
    host: Host,
    target: Path | None,
    install_folders: list[Path],
    disks: tuple[Disk, ...] | Unknown,
    system: System | Unknown,
    min_free_gb: float,
) -> tuple[Trouble, ...]:
    home = host.folders.home
    try:
        synced = onedrive_folders(host)
    except OSError:
        synced = []
    found = _path_troubles(home, "user folder", synced)
    for name, folder in (("Documents", host.folders.documents), ("Desktop", host.folders.desktops[0])):
        if _synced(folder, synced):
            found.append(Trouble("onedrive", name, f"the {name} folder is synced by OneDrive"))
    if target is not None:
        found += _path_troubles(target, "target", synced)
    for folder in install_folders:
        found += _path_troubles(folder, f"ComfyUI at {folder}", synced)
    if not isinstance(disks, Unknown):
        for disk in disks:
            wanted = within(target or home, disk.drive) or within(host.folders.system32, disk.drive)
            if wanted and not isinstance(disk.free_gb, Unknown) and disk.free_gb < min_free_gb:
                found.append(Trouble("low_disk", disk.drive, f"{disk.free_gb} GB free, less than {min_free_gb:g} GB"))
    if not isinstance(system, Unknown) and system.proxy_set is True:
        found.append(Trouble("proxy_set", "Windows settings", "a proxy is configured; downloads and local connections may need it"))
    return tuple(found)
