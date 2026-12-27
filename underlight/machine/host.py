from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


MOVED_BY = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME", "QWEN_HOME", "KIMI_CODE_HOME", "CLINE_DIR", "CLINE_DATA_DIR", "QODER_CONFIG_DIR")


@dataclass(frozen=True)
class Folders:
    home: Path
    appdata: Path
    localappdata: Path
    program_files: tuple[Path, ...]
    desktops: tuple[Path, ...]
    documents: Path
    downloads: Path
    start_menus: tuple[Path, ...]
    system32: Path
    moved: dict[str, Path] = field(default_factory=dict)  # where the person moved the settings of AI programs to, by variable


def moved_to(variable: str) -> Path | None:
    value = os.environ.get(variable, "").strip()
    return Path(value) if value and Path(value).is_absolute() else None


def moved_folders() -> dict[str, Path]:
    return {variable: folder for variable in MOVED_BY if (folder := moved_to(variable))}


@dataclass(frozen=True)
class Ran:
    code: int
    output: bytes


@dataclass(frozen=True)
class Adapter:
    vendor_id: int
    device_id: int
    name: str
    vram_mb: int | None
    driver_version: str | None


@dataclass(frozen=True)
class Process:
    pid: int
    name: str
    exe: str
    argv: tuple[str, ...]


@dataclass(frozen=True)
class MemoryNumbers:
    ram_total: int
    ram_free: int
    commit_limit: int | None
    commit_free: int | None


class Host:
    """Everything that is asked of the operating system goes through here."""

    platform: str = sys.platform
    folders: Folders

    def run(self, argv: list[str], timeout: float) -> Ran:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=flags
        )
        try:
            output, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.communicate(timeout=1)
            except subprocess.TimeoutExpired:
                pass  # a process stuck inside a driver call cannot be reaped; leave it
            raise
        return Ran(proc.returncode, output)

    def nvidia_smi(self) -> str | None:
        candidates = [self.folders.system32 / "nvidia-smi.exe"]
        candidates += [p / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe" for p in self.folders.program_files]
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
        return shutil.which("nvidia-smi")

    def reg_values(self, hive: str, key: str) -> dict[str, object] | None:
        return None

    def reg_subkeys(self, hive: str, key: str) -> list[str]:
        return []

    def fixed_drives(self) -> list[Path]:
        return [Path("/")]

    def disk_usage(self, path: Path) -> tuple[int, int]:
        usage = shutil.disk_usage(path)
        return usage.total, usage.free

    def rotational(self, drive: Path) -> bool | None:
        return None

    def memory(self) -> MemoryNumbers:
        raise NotImplementedError

    def adapters(self) -> list[Adapter]:
        return []

    def processes(self) -> tuple[list[Process], int]:
        """Python and ComfyUI processes, plus how many of them could not be inspected."""
        raise NotImplementedError

    def working_dir(self, pid: int) -> str | None:
        return None

    def identity(self) -> tuple[str, str]:
        raise NotImplementedError

    def release(self) -> tuple[str, str]:
        return platform.release(), platform.version()


class PosixHost(Host):
    def __init__(self) -> None:
        home = Path(os.path.expanduser("~"))
        config = home / ".config"
        self.folders = Folders(
            home=home,
            appdata=config,
            localappdata=home / ".local" / "share",
            program_files=(Path("/opt"),),
            desktops=(home / "Desktop",),
            documents=home / "Documents",
            downloads=home / "Downloads",
            start_menus=(),
            system32=Path("/usr/bin"),
            moved=moved_folders(),
        )

    def nvidia_smi(self) -> str | None:
        return shutil.which("nvidia-smi")

    def memory(self) -> MemoryNumbers:
        info = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            key, _, rest = line.partition(":")
            info[key] = int(rest.split()[0]) * 1024
        limit = info.get("CommitLimit")
        used = info.get("Committed_AS")
        # Linux hands out more than it has unless it was told not to, so what was promised says nothing about what is left.
        strict = Path("/proc/sys/vm/overcommit_memory").read_text(encoding="utf-8").strip() == "2"
        free = max(limit - used, 0) if strict and limit is not None and used is not None else info.get("MemAvailable", info["MemFree"]) + info.get("SwapFree", 0)
        return MemoryNumbers(info["MemTotal"], info.get("MemAvailable", info["MemFree"]), limit, free)

    def adapters(self) -> list[Adapter]:
        found = []
        for device in Path("/sys/bus/pci/devices").iterdir():
            if not (device / "class").read_text().startswith("0x03"):
                continue
            vendor = int((device / "vendor").read_text(), 16)
            ident = int((device / "device").read_text(), 16)
            found.append(Adapter(vendor, ident, f"PCI display device {vendor:04x}:{ident:04x}", None, None))
        return found

    def processes(self) -> tuple[list[Process], int]:
        found, blind = [], 0
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                raw = (entry / "cmdline").read_bytes()
                argv = tuple(a.decode("utf-8", "replace") for a in raw.split(b"\0") if a)
                if argv and Path(argv[0]).name.lower().startswith(("python", "comfyui")):
                    found.append(Process(int(entry.name), Path(argv[0]).name, argv[0], argv))
            except PermissionError:
                blind += 1
            except OSError:
                continue
        return found, blind

    def working_dir(self, pid: int) -> str | None:
        try:
            return os.readlink(f"/proc/{pid}/cwd")
        except OSError:
            return None

    def identity(self) -> tuple[str, str]:
        import pwd

        return pwd.getpwuid(os.getuid()).pw_name, platform.node()


def this_host() -> Host:
    if sys.platform == "win32":
        from .windows import WindowsHost

        return WindowsHost()
    return PosixHost()
