#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Which image models fit this computer: one build per use, with the files to download.
python3 pick.py --help"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info < (3, 10):
    sys.exit("pick.py needs Python 3.10 or newer")

SCRIPT = Path(__file__).absolute()
SKILL = SCRIPT.parents[1]
PICKS = SKILL / "data" / "picks.json"


def comfyui_places() -> list[Path]:
    # The comfyui skill sits next to this one in the kit, and in the comfyui module of the repository.
    # The path as installed and the resolved one both count, for skills linked into place.
    places = []
    for here in dict.fromkeys((SKILL, SCRIPT.resolve().parents[1])):
        places += [here.parent / "comfyui"] + [root / "comfyui" / "skills" / "comfyui" for root in here.parents[2:3]]
    return places


PLACES = comfyui_places()
COMFYUI = next((p for p in PLACES if (p / "scripts" / "comfykit").is_dir()), None)
if COMFYUI is None:
    sys.exit(f"pick.py needs the comfyui skill and found none in {', '.join(map(str, PLACES))}: copy the folder that "
             f"holds the comfyui skill's SKILL.md and scripts/ (comfyui/skills/comfyui in the repository) to "
             f"{SKILL.parent / 'comfyui'}, keeping the name comfyui")
sys.path.insert(0, str(COMFYUI / "scripts"))

# The one list of models, shared with the desk: inside this repository, or a copy in this skill's data folder.
LISTS = [SKILL / "data" / "models.json"] + [here.parents[2] / "underlight" / "models" / "models.json"
                                            for here in dict.fromkeys((SKILL, SCRIPT.resolve().parents[1]))
                                            if len(here.parents) > 2]
LIST = next((p for p in LISTS if p.is_file()), None)
if LIST is None:
    sys.exit(f"pick.py needs the model list and found none in {', '.join(map(str, LISTS))}: copy "
             f"underlight/models/models.json of the repository to {LISTS[0]}, or link this skill's folder instead of copying it")

from comfykit import presets  # noqa: E402
from comfykit.client import Client, ServerError, find_local_server  # noqa: E402
from comfykit.report import EXIT_USAGE, Report, shell_quote  # noqa: E402

USES = ("anime", "general", "edit")
GIB = 1024 ** 3
GB = 1e9  # file sizes are counted in 10^9 bytes
PYTHON = "python" if os.name == "nt" else "python3"


@dataclass
class Machine:
    vram: float  # bytes of memory the GPU can use
    ram: float | None  # bytes of system RAM; None when unknown
    mac: bool = False


@dataclass
class Build:
    name: str
    files: list[dict]  # file, folder, size_gb, page
    needs: dict = field(default_factory=dict)  # what the list says it takes; empty when nobody here tried it
    terms: str = ""
    marked: bool = False
    gpu_gb: float = 0
    notes: list[str] = field(default_factory=list)

    @property
    def size_gb(self) -> float:
        return sum(f["size_gb"] for f in self.files)

    def card_does(self, here: Machine, headroom_gb: float) -> bool:
        """The list decides for graphics cards. It says nothing about Macs, and nothing about builds that are not in it."""
        if self.needs and not here.mac:
            return round(here.vram / GIB) >= self.needs["card_gb"]
        return (self.gpu_gb + headroom_gb) * GB <= here.vram

    def ram_gb(self, here: Machine, os_ram_gb: float) -> float:
        """The system RAM it takes, in GiB."""
        if self.needs and not here.mac:
            return self.needs["memory_gb"]
        return (self.size_gb + os_ram_gb) * GB / GIB


def enough(ram: float | None, gb: float) -> bool:
    # Part of the memory may be set aside for built-in graphics; the desk allows for the same tenth.
    return ram is None or ram / GIB >= gb * 0.9


def load_picks() -> dict:
    return json.loads(PICKS.read_text(encoding="utf-8"))


def load_files() -> list[dict]:
    return json.loads((COMFYUI / "data" / "files.json").read_text(encoding="utf-8"))["files"]


def page_of(file: dict) -> str:
    if "login" in file:
        return file["login"]
    source = file["sources"][0]
    if source["host"] == "huggingface":
        return f"https://huggingface.co/{source['repo']}/blob/main/{urllib.parse.quote(source['path'])}"
    if source["host"] == "civitai":
        return f"https://civitai.com/api/download/models/{source['version']}"
    return source["url"]


def listed(use: dict) -> list[Build]:
    """The builds of the shared list for this use, in its order; those with special terms come last."""
    data = json.loads(LIST.read_text(encoding="utf-8"))
    files, terms = ({entry["id"]: entry for entry in data[part]} for part in ("files", "terms"))
    out = []
    for bundle in data["bundles"]:
        if use["job"] not in bundle["jobs"] or bundle.get("family") not in use["families"] or bundle["offer"] == "reserve":
            continue
        parts = [files[name] for name in bundle["files"]]
        notes = ["read its terms before you use it"] if bundle["offer"] == "marked" else []
        if "comfyui" in bundle:
            notes.append(f"needs ComfyUI {bundle['comfyui']} or newer")
        if any("login" in f for f in parts):
            notes.append("its page asks for a login")
        out.append(Build(bundle["name"], [{"file": f["name"], "folder": f["folder"], "size_gb": f["bytes"] / GB,
                                           "page": page_of(f)} for f in parts],
                         bundle["needs"], terms[bundle["terms"]]["url"], bundle["offer"] == "marked",
                         parts[0]["bytes"] / GB, notes))
    return sorted(out, key=lambda b: b.marked)


def wider(entries: list[dict], table: list[dict]) -> list[Build]:
    """The builds outside the list, with folder, size and page from files.json."""
    out = []
    for entry in entries:
        files = []
        for name in entry["files"]:
            rows = [f for f in table if f["file"] == name]
            if not rows:
                raise KeyError(f"{entry['name']}: {name} is not in files.json")
            files.append(next((f for f in rows if entry["source"] in f["models"]), rows[0]))
        out.append(Build(entry["name"], files, gpu_gb=entry.get("gpu_gb", files[0]["size_gb"]),
                         notes=[entry["note"]] if "note" in entry else []))
    return out


def runs_on_mac(build: Build) -> bool:
    return not any("fp8" in f["file"] for f in build.files)  # Metal has no fp8


def system_ram() -> float | None:
    """Total system RAM in bytes from the standard library; None where it cannot tell."""
    if os.name == "nt":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong)
                for name in ("total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended")
            ]

        status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
        return float(status.total) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
    try:
        return float(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except (AttributeError, OSError, ValueError):
        return None


def is_apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


def nvidia_gpu() -> tuple[str, float] | None:
    """Name and memory in bytes of the first NVIDIA GPU. nvidia-smi is asked for these two values only."""
    smi = shutil.which("nvidia-smi")
    if smi is None:
        return None
    try:
        out = subprocess.run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20, check=True).stdout
        name, _, mib = out.strip().splitlines()[0].rpartition(",")
        return name.strip() or "NVIDIA GPU", float(mib) * 2 ** 20
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None


def shared(total: float, ram: float | None = None) -> Machine:
    # Apple silicon shares one memory between the system and the GPU; macOS lets the GPU use about two thirds.
    return Machine(total * 2 / 3, ram or total, mac=True)


def same_computer(url: str) -> bool:
    try:
        host = urllib.parse.urlsplit(url if "://" in url else "http://" + url).hostname or ""
    except ValueError:
        return False
    return host in ("localhost", "::1") or host.startswith("127.") or host.endswith(".localhost")


def describe(report: Report, where: str, found: Machine, is_shared: bool) -> None:
    if is_shared:
        report.info(f"{where}: {found.ram / GIB:.0f} GB of memory shared with the GPU; counting two thirds of it as "
                    f"GPU memory, {found.vram / GIB:.0f} GB")
    else:
        report.info(f"{where}: GPU memory {found.vram / GIB:.0f} GB"
                    + (f", system RAM {found.ram / GIB:.0f} GB" if found.ram else ""))


def from_server(url: str, args, report: Report, comfy: str) -> tuple[Machine | None, str | None]:
    """The machine as a ComfyUI server reports it, or the reason it cannot tell."""
    try:
        stats = Client(url, timeout=10).system_stats()
    except ServerError as exc:
        return None, f"cannot read ComfyUI at {url}: {exc}"
    system = stats.get("system") if isinstance(stats, dict) else None
    devices = stats.get("devices") if isinstance(stats, dict) else None
    if not isinstance(system, dict) or not isinstance(devices, list) or not devices or not isinstance(devices[0], dict):
        return None, f"{url} answered, but not like ComfyUI: it gave no system and device information"
    device = devices[0]
    try:
        total = float(device.get("vram_total") or 0)
        ram = float(system.get("ram_total") or 0) or (args.ram * GIB if args.ram else None)
    except (TypeError, ValueError):
        return None, f"{url} answered, but not like ComfyUI: its memory figures are not numbers"
    kind, name = str(device.get("type", "")), str(device.get("name", "GPU"))
    if kind == "cpu" or total <= 0:
        report.next(f"to see why ComfyUI is not using a GPU, run: {PYTHON} {comfy} --url {shell_quote(url)} doctor")
        return None, f"ComfyUI at {url} runs on the CPU, so it does not show the GPU"
    found = shared(total, ram) if kind == "mps" else Machine(total, ram)
    describe(report, f"{name} at {url}", found, kind == "mps")
    return found, None


def from_this_computer(report: Report) -> Machine | None:
    ram = system_ram()
    if is_apple_silicon() and ram:
        found = shared(ram)
        describe(report, "this Mac (Apple silicon)", found, True)
        return found
    gpu = nvidia_gpu()
    if gpu is None:
        return None
    found = Machine(gpu[1], ram)
    describe(report, f"{gpu[0]} on this computer", found, False)
    return found


def ask_user(report: Report, why: str) -> None:
    report.fail(why)
    report.next("ask the user how many GB of memory the graphics card has and how many GB of RAM the computer has, "
                f"then run {report.prog} with --vram and --ram set to those numbers")
    report.next(f"for a Mac with Apple silicon, ask how many GB of memory it has, then run {report.prog} with --mac set "
                f"to that number")
    report.code = EXIT_USAGE


def machine(args, report: Report, comfy: str) -> Machine | None:
    """GPU memory and system RAM, from the flags, a running ComfyUI or this computer."""
    if args.mac is not None:
        found = shared(args.mac * GIB)
        describe(report, "a Mac with Apple silicon (as given)", found, True)
        return found
    if args.vram is not None:
        found = Machine(args.vram * GIB, args.ram * GIB if args.ram else None)
        describe(report, "as given", found, False)
        return found
    url = args.url or os.environ.get("COMFY_URL") or find_local_server()
    if url:
        found, problem = from_server(url, args, report, comfy)
        if found:
            return found
        if not same_computer(url):
            ask_user(report, problem)
            return None
        report.warn(f"{problem}; reading this computer instead")
    found = from_this_computer(report)
    if found is None:
        ask_user(report, "cannot tell how much GPU memory this computer has: no ComfyUI to ask, no NVIDIA GPU found, "
                         "and not a Mac with Apple silicon")
    return found


def pick(args) -> Report:
    report = Report("pick.py", prog=args.prog)
    comfy = shell_quote(str(COMFYUI / "scripts" / "comfy.py"))
    found = machine(args, report, comfy)
    if found is None:
        return report
    vram, ram = found.vram, found.ram
    report.data["gpu_gb"] = round(vram / GIB, 1)
    report.data["ram_gb"] = round(ram / GIB, 1) if ram else None
    picks, table = load_picks(), load_files()
    headroom, os_ram = picks["estimate"]["headroom_gb"], picks["estimate"]["os_ram_gb"]
    report.info(f"the model list says what each of its builds needs; one marked untried is offered when its "
                f"diffusion model plus {headroom} GB fits in GPU memory"
                + (f" and all its files plus {os_ram} GB fit in system RAM" if ram else ""))
    if not ram:
        report.info("system RAM unknown, so the RAM check is skipped (add --ram GB)")
    chosen = []
    report.data["untried"] = {}
    for use in dict.fromkeys(args.want or USES):
        known = [(b, found.mac) for b in listed(picks["uses"][use])]
        builds = [(b, untried) for b, untried in known + [(b, True) for b in wider(picks["wider"][use], table)]
                  if not found.mac or runs_on_mac(b)]
        needed = {b.name: b.ram_gb(found, os_ram) for b, _ in builds}
        on_card = [(b, untried) for b, untried in builds if b.card_does(found, headroom)]
        fits = [(b, untried) for b, untried in on_card
                if (not ram or needed[b.name] * GIB <= ram if untried else enough(ram, needed[b.name]))]
        short = [b for b, _ in on_card if b not in [fit for fit, _ in fits]]
        # A build that leaves room for other programs goes before one that does not, as on the desk.
        proven = sorted((b for b, untried in fits if not untried),
                        key=lambda b: (b.marked, not enough(ram, b.needs["easy_memory_gb"])))
        untried = [b for b, is_untried in fits if is_untried]
        report.data[use] = [b.name for b in proven]
        report.data["untried"][use] = [b.name for b in untried]
        if not proven and not untried:
            if short:
                build = min(short, key=lambda b: needed[b.name])
                report.warn(f"{use}: nothing fits the system RAM; {build.name} fits the GPU but needs about "
                            f"{needed[build.name]:.0f} GB of RAM")
            else:
                least = [(b.needs["card_gb"] if b.needs and not found.mac else (b.gpu_gb + headroom) * GB / GIB, b.name)
                         for b, _ in builds]
                gb, name = min(least, key=lambda pair: pair[0])
                report.warn(f"{use}: nothing fits; the smallest, {name}, needs about {gb:.1f} GB of GPU memory")
            continue
        build = (proven or untried)[0]
        notes = list(build.notes)
        if build in untried:
            notes.insert(0, "untried on a computer like this one")
        elif not enough(ram, build.needs["easy_memory_gb"]):
            notes.insert(0, "close other programs first, the system RAM is just enough")
        report.ok(f"{use}: {build.name} ({build.gpu_gb:.1f} GB in the diffusion model, {build.size_gb:.1f} GB to download)"
                  + "".join(f"; {note}" for note in notes))
        for f in build.files:
            report.info(f"  models/{f['folder']}/{f['file']}  {f['size_gb']:.1f} GB  {f['page']}")
        if build.terms:
            report.info(f"  terms: {build.terms}")
        for other in short:
            report.info(f"  {other.name} fits the GPU but needs about {needed[other.name]:.0f} GB of system RAM")
        for words, others in (("also fits", [b for b in proven if not b.marked]),
                              ("also fits, with terms to read first", [b for b in proven if b.marked]),
                              ("may fit, untried", untried)):
            if others := [b.name for b in others if b is not build]:
                report.info(f"  {words}: {', '.join(others)}")
        chosen.append((use, build.files))
    if chosen:
        report.next("show the user these picks; download only the build the user chooses, each file from its page "
                    "into the ComfyUI models subfolder printed beside it")
        for use, files in chosen:
            if presets.guess(files[0]["file"]):
                report.next(f"after downloading the {use} build: {PYTHON} {comfy} preset --guess {shell_quote(files[0]['file'])}")
    return report


def gigabytes(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of GB") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"{text!r}: give a number of GB above 0")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pick.py",
        description="Which image models fit this computer. With no flags it asks a running ComfyUI, "
                    "or reads this computer's GPU and RAM.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--vram", type=gigabytes, metavar="GB", help="GPU memory in GB, as the card is sold (6, 8, 12, 16, 24)")
    source.add_argument("--mac", type=gigabytes, metavar="GB", help="a Mac with Apple silicon and this much memory")
    source.add_argument("--url", help="read GPU memory and RAM from this ComfyUI server")
    parser.add_argument("--ram", type=gigabytes, metavar="GB", help="system RAM in GB")
    parser.add_argument("--want", choices=USES, action="append", help="only this use; repeat it for several")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    if args.mac is not None and args.ram is not None:
        parser.error("--mac already gives the memory: leave out --ram")
    args.prog = f"{PYTHON} {shell_quote(str(SCRIPT))}"
    report = pick(args)
    print(report.render(args.json))
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())
