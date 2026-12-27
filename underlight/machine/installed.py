from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .host import Host

_UNINSTALL = (
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
)


@dataclass(frozen=True)
class Program:
    name: str
    folder: Path | None


def programs(host: Host) -> list[Program]:
    """Programs registered for uninstall."""
    found = []
    for hive, key in _UNINSTALL:
        for sub in host.reg_subkeys(hive, key):
            try:
                values = host.reg_values(hive, f"{key}\\{sub}") or {}
            except OSError:
                continue
            name = str(values.get("DisplayName") or "")
            if not name:
                continue
            location = str(values.get("InstallLocation") or "").strip().strip('"')
            if not location:
                icon = str(values.get("DisplayIcon") or "").split(",")[0].strip().strip('"')
                location = str(Path(icon).parent) if icon.lower().endswith(".exe") else ""
            found.append(Program(name, Path(location) if location else None))
    return found
