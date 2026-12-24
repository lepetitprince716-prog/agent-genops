from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class Unknown:
    """A probe could not tell; `reason` says why."""

    reason: str


Vendor = Literal["nvidia", "amd", "intel", "microsoft", "other"]


@dataclass(frozen=True)
class TorchBuild:
    tag: str
    cuda: str
    torch_first: str
    torch_last: str
    index_url: str
    needs_driver: str
    driver_ok: bool | Unknown


@dataclass(frozen=True)
class Busy:
    in_use: bool
    reasons: tuple[str, ...]
    used_mb: int | Unknown
    utilization_percent: int | Unknown


@dataclass(frozen=True)
class Gpu:
    index: int
    vendor: Vendor
    name: str
    vram_total_mb: int | Unknown
    vram_free_mb: int | Unknown
    driver_version: str | Unknown
    family: str | Unknown
    compute_capability: str | Unknown
    torch_builds: tuple[TorchBuild, ...] | Unknown
    busy: Busy | Unknown


@dataclass(frozen=True)
class Graphics:
    gpus: tuple[Gpu, ...]
    problems: tuple[str, ...]


@dataclass(frozen=True)
class PageFile:
    managed_by: Literal["system", "user", "off"] | Unknown
    drives: tuple[str, ...]
    size_mb: int | Unknown


@dataclass(frozen=True)
class Memory:
    ram_total_mb: int
    ram_free_mb: int
    commit_limit_mb: int | Unknown
    commit_free_mb: int | Unknown
    page_file: PageFile | Unknown


@dataclass(frozen=True)
class Disk:
    drive: str
    total_gb: float | Unknown
    free_gb: float | Unknown
    kind: Literal["ssd", "hdd"] | Unknown


@dataclass(frozen=True)
class System:
    os: str
    release: str | Unknown
    build: str | Unknown
    edition: str | Unknown
    long_paths_enabled: bool | Unknown
    proxy_set: bool | Unknown


@dataclass(frozen=True)
class Trouble:
    kind: Literal["non_ascii_path", "space_in_path", "onedrive", "long_path", "low_disk", "proxy_set"]
    where: str
    detail: str


@dataclass(frozen=True)
class ModelTotals:
    files: int
    bytes: int
    complete: bool


ComfyKind = Literal[
    "desktop", "desktop_legacy", "portable", "aki", "stability_matrix", "pinokio", "git", "folder"
]


@dataclass(frozen=True)
class ComfyInstall:
    kind: ComfyKind
    folder: str
    code_folder: str | Unknown
    comfyui_version: str | Unknown
    python_version: str | Unknown
    torch_version: str | Unknown
    model_folders: tuple[str, ...]
    models: ModelTotals
    running_ports: tuple[int, ...]
    found_by: tuple[str, ...]


@dataclass(frozen=True)
class Server:
    port: int
    folder: str | Unknown


@dataclass(frozen=True)
class Comfy:
    installs: tuple[ComfyInstall, ...]
    servers: tuple[Server, ...] | Unknown
    uninspected_processes: int
    unique_models: ModelTotals
    search_complete: bool


@dataclass(frozen=True)
class ConfigPath:
    path: str
    exists: bool


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    found: Literal["program", "settings_only", "no"]
    mcp_config: ConfigPath | None
    skills_folder: ConfigPath | None


@dataclass(frozen=True)
class Machine:
    graphics: Graphics | Unknown
    memory: Memory | Unknown
    disks: tuple[Disk, ...] | Unknown
    system: System | Unknown
    troubles: tuple[Trouble, ...] | Unknown
    comfyui: Comfy | Unknown
    ai_clients: tuple[Client, ...] | Unknown
    seconds: float

    def to_dict(self) -> dict[str, Any]:
        return _plain(self)

    def to_json(self, indent: int | None = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


def _plain(value: Any) -> Any:
    if isinstance(value, Unknown):
        return {"unknown": value.reason}
    if dataclasses.is_dataclass(value):
        return {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return value
