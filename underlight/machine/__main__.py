from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__:
    from .model import Machine, Unknown
    from .survey import look
else:  # `python machine`, because the Python of ComfyUI's portable finds nothing here with `-m`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from machine.model import Machine, Unknown
    from machine.survey import look


def _say(value: object) -> str:
    return f"could not tell ({value.reason})" if isinstance(value, Unknown) else str(value)


def _report(machine: Machine) -> list[str]:
    lines = []
    s = machine.system
    lines.append(_say(s) if isinstance(s, Unknown) else f"System: {s.os} {s.release} build {s.build}")
    g = machine.graphics
    if isinstance(g, Unknown):
        lines.append(f"Graphics: {_say(g)}")
    else:
        for card in g.gpus:
            builds = card.torch_builds
            usable = _say(builds) if isinstance(builds, Unknown) else ", ".join(b.tag for b in builds if b.driver_ok is True) or "none"
            lines.append(f"Card {card.index}: {card.name}, {_say(card.vram_total_mb)} MB ({_say(card.vram_free_mb)} free), driver {_say(card.driver_version)}")
            busy = card.busy
            state = _say(busy) if isinstance(busy, Unknown) else ("in use: " + "; ".join(busy.reasons) if busy.in_use else "free")
            lines.append(f"  PyTorch builds: {usable}. Now: {state}")
        lines += [f"  Problem: {p}" for p in g.problems]
    m = machine.memory
    if isinstance(m, Unknown):
        lines.append(f"Memory: {_say(m)}")
    else:
        lines.append(f"Memory: {m.ram_total_mb} MB ({m.ram_free_mb} free), commit limit {_say(m.commit_limit_mb)} MB")
    d = machine.disks
    if isinstance(d, Unknown):
        lines.append(f"Drives: {_say(d)}")
    else:
        for disk in d:
            kind = "" if isinstance(disk.kind, Unknown) else f", {disk.kind}"
            lines.append(f"Drive {disk.drive} {_say(disk.free_gb)} GB free of {_say(disk.total_gb)}{kind}")
    c = machine.comfyui
    if isinstance(c, Unknown):
        lines.append(f"ComfyUI: {_say(c)}")
    else:
        lines.append(f"ComfyUI: {len(c.installs)} found, {c.unique_models.files} model files, {c.unique_models.bytes / 1024**3:.1f} GB")
        for i in c.installs:
            ports = f", running on port {', '.join(map(str, i.running_ports))}" if i.running_ports else ""
            lines.append(f"  {i.kind}: {i.folder} (ComfyUI {_say(i.comfyui_version)}, torch {_say(i.torch_version)}{ports})")
    a = machine.ai_clients
    if not isinstance(a, Unknown):
        lines.append("AI clients: " + (", ".join(x.name for x in a if x.found == "program") or "none"))
    t = machine.troubles
    if not isinstance(t, Unknown):
        lines += [f"Watch out ({x.where}): {x.detail}" for x in t]
    lines.append(f"Looked for {machine.seconds} s")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python machine", description="Report what this computer has for ComfyUI.")
    parser.add_argument("--json", action="store_true", help="print the full result as JSON")
    parser.add_argument("--target", help="folder you plan to install into")
    parser.add_argument("--min-free-gb", type=float, default=40, metavar="GB", help="warn when a drive has less room than this (40)")
    args = parser.parse_args(argv)
    machine = look(args.target, args.min_free_gb)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(machine.to_json() if args.json else "\n".join(_report(machine)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
