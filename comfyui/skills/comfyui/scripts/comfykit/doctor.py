# SPDX-License-Identifier: Apache-2.0
"""Health checks for a running ComfyUI server and for an install folder on disk."""

from __future__ import annotations

import ipaddress
import os
import re
import urllib.parse
from pathlib import Path
from typing import Any

from . import explain, kit, models as modellib
from .client import Client, ServerError, find_local_server
from .report import EXIT_HOLD, Report, shell_quote

GB = 1024 ** 3
INPUT_FOLDERS = {
    "ckpt_name": "checkpoints", "unet_name": "diffusion_models", "vae_name": "vae", "clip_name": "text_encoders",
    "clip_name1": "text_encoders", "clip_name2": "text_encoders", "clip_name3": "text_encoders",
    "lora_name": "loras", "control_net_name": "controlnet", "model_name": "upscale_models",
}
LOADER_KINDS = {
    "ckpt_name": "checkpoints",
    "unet_name": "diffusion models",
    "vae_name": "VAEs",
    "clip_name": "text encoders",
    "lora_name": "LoRAs",
}


def _gb(value: Any) -> str:
    try:
        return f"{float(value) / GB:.1f} GB"
    except (TypeError, ValueError):
        return "?"


def _on_this_computer(url: str) -> bool:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if host in ("localhost", "") or host.endswith(".localhost"):
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return addr.is_loopback or addr.is_unspecified


def server(report: Report, client: Client, explicit_url: bool) -> dict | None:
    """Fill the report with server checks; returns object_info when the server answered.

    A ServerError while reading the node list goes to the caller, after the system checks are in the report.
    """
    try:
        stats = client.system_stats()
    except ServerError as exc:
        report.fail(f"no ComfyUI at {client.base} ({exc})")
        report.code = EXIT_HOLD
        if exc.kind == "tls":
            report.next("the server answered, but Python does not trust its HTTPS certificate: use ComfyUI's own "
                        "http://127.0.0.1:PORT address, or set SSL_CERT_FILE to your certificate authority file")
            return None
        if exc.kind in ("timeout", "dns"):
            report.next("check the address; for ComfyUI on another computer start it with --listen and allow the port "
                        "through that computer's firewall")
            return None
        other = None if explicit_url else find_local_server()
        if other and other != client.base:
            report.info(f"found a ComfyUI at {other}")
            report.next(f"{report.prog} --url {other} doctor   (or set COMFY_URL={other})")
        else:
            report.next("start ComfyUI first: portable build = run_nvidia_gpu.bat (or run_cpu.bat); "
                        "manual install = python main.py; desktop app = open it")
            report.next("if it runs on another port or computer, pass --url http://HOST:PORT")
            report.next("if ComfyUI was never installed on this computer, follow references/first-image.md in this "
                        "skill's folder, one step at a time")
        return None

    system = stats.get("system") or {}
    report.ok(f"ComfyUI {system.get('comfyui_version', '?')} at {client.base}")
    if not _on_this_computer(client.base):
        report.info("ComfyUI is on another computer: downloads, installs and its folders are there; "
                    "references/remote.md in this skill's folder says what changes")
    report.info(f"python {str(system.get('python_version', '?')).split()[0]}, "
                f"pytorch {system.get('pytorch_version', '?')}, os {system.get('os', '?')}")
    if system.get("ram_total"):
        report.info(f"system RAM {_gb(system.get('ram_total'))} total, {_gb(system.get('ram_free'))} free")
    argv = [str(a) for a in (system.get("argv") or [])[1:]]
    if argv:
        report.info("launch flags: " + " ".join(argv))
    devices = stats.get("devices") or []
    report.data["devices"] = devices
    vram_gb = None
    for dev in devices:
        kind = str(dev.get("type", "?"))
        name = dev.get("name", "?")
        if kind == "cpu":
            report.info(f"device {name}: CPU only, uses system RAM")
            report.warn("ComfyUI is running on the CPU: one image can take many minutes")
            if "--cpu" in argv:
                report.next("ComfyUI was started with --cpu: if this computer has a GPU, restart ComfyUI without --cpu "
                            "(portable build: run_nvidia_gpu.bat instead of run_cpu.bat)")
            elif system.get("os") == "darwin":
                report.next("this Mac's PyTorch cannot use the GPU: install a current PyTorch as references/install.md "
                            "says under Mac")
            else:
                report.next("if this computer has an NVIDIA GPU: "
                            + report.cmd('explain "Torch not compiled with CUDA enabled"'))
            continue
        report.info(f"device {name} ({kind}): VRAM {_gb(dev.get('vram_total'))} total, {_gb(dev.get('vram_free'))} free")
        if dev.get("vram_total") and kind != "mps":
            vram_gb = float(dev["vram_total"]) / GB
    if vram_gb is not None:
        report.data["vram_gb"] = round(vram_gb, 1)
        if vram_gb < 6.5:
            report.warn(f"{vram_gb:.0f} GB VRAM: only small or heavily quantised models fit")
        picker = kit.sibling("model-picker", "hardware")
        if picker:
            python = "python" if os.name == "nt" else "python3"
            ram = f" --ram {float(system['ram_total']) / GB:.0f}" if system.get("ram_total") else ""
            report.info(f"which models fit {vram_gb:.0f} GB: {python} "
                        f"{shell_quote(str(picker / 'scripts' / 'pick.py'))} --vram {vram_gb:.0f}{ram}")

    try:
        running, pending = (len(client.queue().get(k) or []) for k in ("queue_running", "queue_pending"))
    except ServerError as exc:
        report.warn(f"cannot read the queue: {exc}")
    else:
        report.data["queue"] = {"running": running, "pending": pending}
        if running or pending:
            report.warn(f"queue busy: {running} running, {pending} pending (someone else may be using this server)")
        else:
            report.ok("queue idle")

    info = client.object_info()
    report.ok(f"{len(info)} node types loaded")
    options = modellib.loader_options(info)
    counts = {}
    for key, label in LOADER_KINDS.items():
        names = options.get(key, [])
        counts[label] = len(names)
    report.data["model_counts"] = counts
    report.info("models visible: " + ", ".join(f"{n} {label}" for label, n in counts.items()))
    if not counts["checkpoints"] and not counts["diffusion models"]:
        report.warn("no checkpoints and no diffusion models found")
        report.next("put all-in-one checkpoints in ComfyUI/models/checkpoints/ and split diffusion models in "
                    "ComfyUI/models/diffusion_models/, then press R in the ComfyUI page (or restart)")
    return info


def workflow(report: Report, graph: dict, info: dict, path: str) -> None:
    wf = shell_quote(path)
    missing, bad = modellib.check_graph(graph, info)
    report.data["missing_nodes"] = missing
    report.data["bad_values"] = [{k: v for k, v in b.items() if k != "options"} for b in bad]
    if missing:
        report.fail(f"{len(missing)} node type(s) not installed: {', '.join(missing)}")
        report.next("find the packs that provide them: " + report.cmd(f"nodes {wf} --lookup"))
    else:
        report.ok("every node type in the workflow is installed")
    for item in bad:
        value = str(item["value"])
        target = f"{item['node']}.{item['input']}"
        near = modellib.closest(item["options"], value)
        line = f"node #{item['node']} {item['class_type']}.{item['input']} = {item['value']!r} is not available"
        if near:
            line += f"; closest: {', '.join(near)}"
            fix = shell_quote(f"{target}={near[0]}")
            report.next(report.cmd(f"run {wf} --set {fix} --count 1") + "   (if that is the file you meant)")
        elif not value.lower().endswith(modellib.MODEL_SUFFIXES):
            line += f"; allowed: {explain.allowed(item['options'])}"
            report.next(f"pick one of the allowed values for {target} and pass it to run as --set {target}=VALUE")
        else:
            known = modellib.known_downloads(str(item["value"]))
            if known:
                pages = " or ".join(k["page"] for k in known[:2])
                size = f", {known[0]['size_gb']:.1f} GB" if known[0].get("size_gb") else ""
                report.next(f"download {item['value']} ({', '.join(known[0]['models'])}{size}) from {pages} into "
                            f"ComfyUI/models/{known[0]['folder']}/, then press R in the ComfyUI page")
            else:
                folder = INPUT_FOLDERS.get(item["input"], "the matching models folder")
                report.next(f"download {item['value']} into ComfyUI/models/{folder}/ (the workflow's README or the "
                            "model card says where to get it), then press R in the ComfyUI page")
        report.fail(line)
    if not bad and not missing:
        report.next(report.cmd(f"run {wf} --count 1") + "   (one smoke image before any batch)")


def find_root(path: Path) -> Path | None:
    candidates = [path, path / "ComfyUI"]
    for c in candidates:
        if (c / "main.py").is_file() and (c / "comfy").is_dir():
            return c
    return None


def install_folder(report: Report, folder: Path) -> None:
    root = find_root(folder)
    if root is None and (folder / "models").is_dir():
        root = folder
        report.ok(f"ComfyUI data folder {folder.name}/: models and custom nodes only, the program is elsewhere "
                  "(the desktop app keeps it apart)")
    elif root is None:
        report.fail(f"{folder} is not a ComfyUI folder (no main.py and comfy/ inside, nor in ComfyUI/, and no models/)")
        report.next("pass the folder that contains main.py or models/, or the portable folder that contains ComfyUI/")
        return
    else:
        version_file = root / "comfyui_version.py"
        version = "?"
        if version_file.is_file():
            found = re.search(r"__version__\s*=\s*['\"]([^'\"]+)", version_file.read_text(encoding="utf-8"))
            version = found.group(1) if found else "?"
        portable = (root.parent / "python_embeded").is_dir()
        report.ok(f"ComfyUI {version} in {root.name}/ ({'portable build' if portable else 'manual or desktop install'})")
    if (root / "extra_model_paths.yaml").is_file():
        report.info("extra_model_paths.yaml is present: some models may live outside models/")

    entries = modellib.scan_models_dir(root / "models")
    by_kind: dict[str, int] = {}
    misplaced = broken = False
    for folder_name, info in entries:
        by_kind[folder_name] = by_kind.get(folder_name, 0) + 1
        problem = modellib.misplacement(info, folder_name)
        if problem:
            report.fail(problem)
            misplaced = True
        for note in info.notes:
            level = report.fail if info.kind in ("broken", "lfs-pointer") else report.warn
            level(f"models/{folder_name}/{Path(info.path).name}: {note}")
            broken = broken or info.kind in ("broken", "lfs-pointer")
        if info.kind == "lora" and info.base:
            report.info(f"LoRA {Path(info.path).name}: trained for {info.base}")
    if misplaced:
        report.next("move each model file the FAIL lines name into the folder they give, then run the same command again")
    if broken:
        report.next("download each damaged model file again from its page, then run the same command again")
    report.data["model_files"] = by_kind
    if entries:
        report.info("model files: " + ", ".join(f"{k} {v}" for k, v in sorted(by_kind.items())))
    else:
        report.warn("no model files under models/")

    custom = root / "custom_nodes"
    if custom.is_dir():
        packs = sorted(p.name for p in custom.iterdir() if p.is_dir() and not p.name.startswith((".", "__")))
        disabled = [p for p in packs if p.endswith(".disabled")]
        report.info(f"{len(packs)} custom node folder(s)" + (f", {len(disabled)} disabled" if disabled else ""))
        report.data["custom_nodes"] = packs
    log = latest_log(root)
    failed = import_failures(log) if log else []
    for name in failed:
        report.fail(f"custom node failed to import at the last start: {name}")
    if failed:
        report.next(report.cmd(f"explain --log {shell_quote(log)}") + "   (shows why an import failed)")


def latest_log(root: Path) -> Path | None:
    # ComfyUI writes comfyui_detail.log into the folder it was started from: ComfyUI/ for a manual
    # install, the folder above it for the portable build.
    found = [p for folder in (root, root.parent, root / "user") for p in folder.glob("comfyui*.log")]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def import_failures(log: Path) -> list[str]:
    text = log.read_text(encoding="utf-8", errors="replace")
    names = re.findall(r"\(IMPORT FAILED\)[^\n]*?([^\s/\\]+)\s*$", text, re.MULTILINE)
    return sorted(set(names))
