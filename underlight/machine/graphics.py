from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import time
from pathlib import Path

from .host import Host
from .model import Busy, Gpu, Graphics, TorchBuild, Unknown

TABLE = json.loads((Path(__file__).parent / "torch_builds.json").read_text(encoding="utf-8"))
KNOWN_BUILDS = frozenset(entry["tag"] for entry in TABLE["builds"])

_VENDORS = {0x10DE: "nvidia", 0x1002: "amd", 0x1022: "amd", 0x8086: "intel", 0x1414: "microsoft"}
_FIELDS = "index,uuid,name,memory.total,memory.used,memory.free,driver_version,utilization.gpu"
_AI_PROGRAMS = ("python", "comfyui", "ollama", "llama-server", "lm studio", "koboldcpp", "blender", "invokeai")


def decode(raw: bytes) -> str:
    """Console output in UTF-8, the ANSI code page or GBK."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    ansi = ctypes.windll.kernel32.GetACP() if os.name == "nt" else None
    if ansi not in (932, 949, 950):  # other East Asian pages would read as plausible GBK
        try:
            text = raw.decode("gbk")
            if re.search("[\u4e00-\u9fff]", text):
                return text
        except UnicodeDecodeError:
            pass
    return raw.decode("mbcs" if os.name == "nt" else "utf-8", "replace")


def number(text: str) -> float | None:
    """A number as printed by a tool: units, digit grouping, decimal comma, or N/A."""
    cleaned = re.sub(r"(MiB|MB|GiB|%|W)\s*$", "", text.strip(), flags=re.I).strip()
    if re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f.,']\d{3})+", cleaned):
        return float(re.sub(r"\D", "", cleaned))
    if re.fullmatch(r"\d+(?:[.,]\d+)?", cleaned):
        return float(cleaned.replace(",", "."))
    return None


def _int(text: str, what: str) -> int | Unknown:
    value = number(text)
    return Unknown(f"nvidia-smi gave no {what}") if value is None else int(value)


def _text(text: str, what: str) -> str | Unknown:
    cleaned = text.strip()
    if not cleaned or cleaned.startswith("[") or cleaned in ("N/A", "ERR!"):
        return Unknown(f"nvidia-smi gave no {what}")
    return cleaned


def _rows(output: str, columns: int) -> list[list[str]]:
    rows = []
    for line in output.splitlines():
        cells = [c.strip() for c in line.split(", ")]
        if len(cells) == columns and cells[0]:
            rows.append(cells)
    return rows


def _ask(host: Host, smi: str, query: str, timeout: float) -> str:
    ran = host.run([smi, query, "--format=csv,noheader,nounits"], timeout)
    text = decode(ran.output)
    if ran.code != 0:
        first = next((line.strip() for line in text.splitlines() if line.strip()), "no message")
        raise RuntimeError(f"nvidia-smi exit code {ran.code}: {first[:200]}")
    return text


def family_of(name: str, capability: float | None) -> tuple[str | Unknown, float | None]:
    for entry in TABLE["families"]:
        if re.search(entry["pattern"], name, re.I):
            return entry["family"], capability if capability is not None else entry["capability"]
    if capability is not None:
        key = f"{capability:g}" if capability == int(capability) else f"{capability:.1f}"
        key = key if key in TABLE["capability_families"] else str(int(capability))
        if key in TABLE["capability_families"]:
            return TABLE["capability_families"][key], capability
    return Unknown("card name is not in the table"), capability


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", text))


def torch_builds(capability: float | None, driver: str | Unknown, platform: str) -> tuple[TorchBuild, ...] | Unknown:
    if capability is None:
        return Unknown("compute capability is not known")
    column = "driver_windows" if platform == "win32" else "driver_linux"
    builds = []
    for entry in TABLE["builds"]:
        # binaries run on any later card of the same major generation (8.6 code on 8.9)
        if not (entry["min_capability"] <= capability and int(capability) <= int(entry["max_capability"])):
            continue
        needed = entry[column]
        ok = Unknown("driver version is not known") if isinstance(driver, Unknown) else _version(driver) >= _version(needed)
        builds.append(
            TorchBuild(
                entry["tag"], entry["cuda"], entry["torch_first"], entry["torch_last"],
                f"https://download.pytorch.org/whl/{entry['tag']}", needed, ok,
            )
        )
    return tuple(builds)


def _busy(used: int | Unknown, total: int | Unknown, load: int | Unknown, programs: list[str] | None) -> Busy | Unknown:
    reasons = []
    if programs:
        reasons += [f"{name} is running on the card" for name in sorted(set(programs))]
    if isinstance(load, int) and load >= 30:
        reasons.append(f"card is {load}% busy")
    if isinstance(used, int) and isinstance(total, int) and used > max(3072, 0.4 * total):
        reasons.append(f"{used} MB of video memory is taken")
    if not reasons and isinstance(used, Unknown) and isinstance(load, Unknown):
        return Unknown("neither memory use nor load could be read")
    return Busy(bool(reasons), tuple(reasons), used, load)


def _nvidia(host: Host, smi: str, timeout: float) -> list[Gpu]:
    until = time.monotonic() + timeout
    rows = _rows(_ask(host, smi, f"--query-gpu={_FIELDS}", timeout), 8)
    if not rows:
        raise RuntimeError("nvidia-smi listed no card")
    capabilities: dict[str, float] = {}
    programs: dict[str, list[str]] | None = {}
    try:
        for index, value in _rows(_ask(host, smi, "--query-gpu=index,compute_cap", min(until - time.monotonic(), 2)), 2):
            parsed = number(value)
            if parsed is not None:
                capabilities[index] = parsed
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        pass  # older drivers lack this field; the name table covers them
    try:
        listing = _ask(host, smi, "--query-compute-apps=gpu_uuid,pid,process_name", min(until - time.monotonic(), 2))
        for uuid, pid, path in _rows(listing, 3):
            base = re.split(r"[\\/]", path)[-1].lower()
            match = next((p for p in _AI_PROGRAMS if base.startswith(p)), None)
            if match and pid != str(os.getpid()):
                programs.setdefault(uuid, []).append(match)
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        programs = None
    gpus = []
    for index, uuid, name, total, used, free, driver, load in rows:
        family, capability = family_of(name, capabilities.get(index))
        driver_version = _text(driver, "driver version")
        total_mb, used_mb = _int(total, "total memory"), _int(used, "used memory")
        gpus.append(
            Gpu(
                index=int(number(index) or 0),
                vendor="nvidia",
                name=name,
                vram_total_mb=total_mb,
                vram_free_mb=_int(free, "free memory"),
                driver_version=driver_version,
                family=family,
                compute_capability=Unknown("not reported") if capability is None else f"{capability:.1f}",
                torch_builds=torch_builds(capability, driver_version, host.platform),
                busy=_busy(used_mb, total_mb, _int(load, "load"), None if programs is None else programs.get(uuid, [])),
            )
        )
    return gpus


def graphics(host: Host, timeout: float = 5.0) -> Graphics | Unknown:
    problems: list[str] = []
    try:
        adapters = host.adapters()
        adapter_error = None
    except Exception as error:
        adapters, adapter_error = [], f"the list of display devices could not be read ({type(error).__name__})"
        problems.append(adapter_error)

    nvidia: list[Gpu] = []
    smi = host.nvidia_smi()
    nvidia_present = any(a.vendor_id == 0x10DE for a in adapters)
    smi_error = None
    if smi:
        try:
            nvidia = _nvidia(host, smi, timeout)
        except subprocess.TimeoutExpired:
            smi_error = f"nvidia-smi did not answer within {timeout:g} s"
        except (OSError, RuntimeError) as error:
            smi_error = str(error) if isinstance(error, RuntimeError) else f"nvidia-smi could not be started ({type(error).__name__})"
    elif nvidia_present:
        smi_error = "nvidia-smi is missing: the NVIDIA driver is not installed or is incomplete"
    if smi_error and (nvidia_present or adapter_error or "did not answer" in smi_error):
        problems.append(smi_error)

    others: list[Gpu] = []
    for adapter in adapters:
        vendor = _VENDORS.get(adapter.vendor_id, "other")
        if vendor == "nvidia" and nvidia:
            continue
        reason = smi_error or "not available without the NVIDIA tools"
        not_nvidia = Unknown("only read for NVIDIA cards")
        driver: str | Unknown = adapter.driver_version or Unknown("no driver version registered")
        family: str | Unknown = not_nvidia
        builds: tuple[TorchBuild, ...] | Unknown = not_nvidia
        capability: str | Unknown = not_nvidia
        if vendor == "nvidia":
            family, value = family_of(adapter.name, None)
            capability = Unknown(reason) if value is None else f"{value:.1f}"
            builds = Unknown(reason)
            driver = Unknown(reason)  # the Windows number is not the NVIDIA release number
        # Windows also calls a real card so while its own driver is missing
        if vendor != "nvidia" and ("Basic Display" in adapter.name or "Basic Render" in adapter.name):
            continue
        others.append(
            Gpu(
                index=len(nvidia) + len(others),
                vendor=vendor,
                name=adapter.name,
                vram_total_mb=adapter.vram_mb if adapter.vram_mb is not None else Unknown("no working driver reports it"),
                vram_free_mb=Unknown(reason if vendor == "nvidia" else "Windows offers no reliable figure for this vendor"),
                driver_version=driver,
                family=family,
                compute_capability=capability,
                torch_builds=builds,
                busy=Unknown(reason if vendor == "nvidia" else "not measured for this vendor"),
            )
        )
    if not nvidia and not others and (adapter_error or smi_error):
        return Unknown("; ".join(problems) or smi_error or "no information")
    return Graphics(tuple(nvidia + others), tuple(problems))
