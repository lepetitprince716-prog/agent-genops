from __future__ import annotations

import re
from pathlib import Path

from .host import Host
from .model import Disk, Memory, PageFile, System, Unknown

_MB = 1024 * 1024
_GB = 1024**3


def _page_file(host: Host, limit_mb: int | None, ram_mb: int) -> PageFile | Unknown:
    if host.platform != "win32":
        return Unknown("only read on Windows")
    values = host.reg_values("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management")
    if values is None or "PagingFiles" not in values:
        return Unknown("the page file setting could not be read")
    entries = [e for e in (values.get("PagingFiles") or []) if e.strip()]
    existing = [e for e in (values.get("ExistingPageFiles") or []) if e.strip()]
    drives = sorted({m.upper() for e in (existing or entries) for m in re.findall(r"([A-Za-z]:)\\", e)})
    if not entries:
        managed = "off"
    elif any(e.startswith("?") or re.search(r"\s0\s+0\s*$", e) or " " not in e.strip() for e in entries):
        managed = "system"
    else:
        managed = "user"
    size: int | Unknown = Unknown("commit limit is not known")
    if limit_mb is not None:
        size = max(limit_mb - ram_mb, 0)
    return PageFile(managed, tuple(drives), size)


def memory(host: Host) -> Memory:
    numbers = host.memory()
    unknown = Unknown("not reported by the system")
    limit = None if numbers.commit_limit is None else numbers.commit_limit // _MB
    try:
        page = _page_file(host, limit, numbers.ram_total // _MB)
    except Exception as error:
        page = Unknown(f"the page file setting could not be read ({type(error).__name__})")
    return Memory(
        ram_total_mb=numbers.ram_total // _MB,
        ram_free_mb=numbers.ram_free // _MB,
        commit_limit_mb=unknown if limit is None else limit,
        commit_free_mb=unknown if numbers.commit_free is None else numbers.commit_free // _MB,
        page_file=page,
    )


def disks(host: Host) -> tuple[Disk, ...]:
    found = []
    for drive in host.fixed_drives():
        total: float | Unknown
        free: float | Unknown
        kind: str | Unknown
        try:
            total_bytes, free_bytes = host.disk_usage(drive)
            total, free = round(total_bytes / _GB, 1), round(free_bytes / _GB, 1)
        except OSError as error:
            total = free = Unknown(f"size could not be read ({type(error).__name__})")
        try:
            spins = host.rotational(drive)
            kind = Unknown("the drive does not say") if spins is None else ("hdd" if spins else "ssd")
        except OSError as error:
            kind = Unknown(f"drive type could not be read ({type(error).__name__})")
        found.append(Disk(str(drive), total, free, kind))
    return tuple(found)


def _attempt(read, what: str):
    try:
        value = read()
    except Exception as error:
        return Unknown(f"{what} could not be read ({type(error).__name__})")
    return Unknown(f"{what} is not recorded") if value is None else value


def proxy_set(host: Host) -> bool:
    values = host.reg_values("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") or {}
    # only whether something is configured; the address itself is never kept
    return bool(values.get("ProxyEnable")) or "AutoConfigURL" in values


def system(host: Host) -> System:
    release, build = host.release()
    if host.platform != "win32":
        unknown = Unknown("only read on Windows")
        return System(host.platform, release, build, unknown, unknown, unknown)
    current = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    number = build.split(".")[-1]
    if number.isdigit() and int(number) >= 22000:
        release = "11"

    def recorded(name: str):
        return (host.reg_values("HKLM", current) or {}).get(name)

    def long_paths():
        values = host.reg_values("HKLM", r"SYSTEM\CurrentControlSet\Control\FileSystem") or {}
        return bool(values["LongPathsEnabled"]) if "LongPathsEnabled" in values else False

    feature = _attempt(lambda: recorded("DisplayVersion"), "feature release")
    return System(
        os="Windows",
        release=release if isinstance(feature, Unknown) else f"{release} {feature}",
        build=build,
        edition=_attempt(lambda: recorded("EditionID"), "edition"),
        long_paths_enabled=_attempt(long_paths, "long path setting"),
        proxy_set=_attempt(lambda: proxy_set(host), "proxy setting"),
    )
