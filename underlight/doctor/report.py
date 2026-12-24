"""What the computer is, and a report that can be shown to strangers."""
from __future__ import annotations

import re
from typing import Any

from .. import machine
from ..hub import Call, texts
from .around import Around
from .checks import Looked
from .last_end import ended
from .last_run import last_run

_SECRET = re.compile(
    r"\b(hf_|sk-|sk_|ghp_|gho_|github_pat_|glpat-|AIza|xox[abp]-|civitai_)[\w-]{8,}|(?i:bearer\s+)[\w.~+/=-]{8,}"
    r"|(?i:\b[\w-]*(?:token|api[_-]?key|secret|password|passwd|cookie)\b[\"']?\s*[=:]\s*[\"']?)[^\s\"'&,;]+|(?<=://)[^/\s@]+@"
)
_ADDRESS = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])|(?<![\w:])(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}(?![\w:])|(?<![\w:])(?:[0-9a-f]{1,4}:){1,6}:(?:[0-9a-f]{1,4}(?::[0-9a-f]{1,4})*)?(?![\w:])", re.I)
_MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|(?<![\w.:/])/(?=[\w.-]+/))[^\"'<>|*?\r\n]*")
_KEEP_WORDS = {"--port", "--listen", "--base-directory", "--user-directory", "--output-directory", "--input-directory", "--temp-directory", "--extra-model-paths-config", "--database-url", "--tls-keyfile", "--tls-certfile", "--front-end-root"}


def computer(around: Around, language: str = "en") -> str:
    """One line. Empty places are left out."""
    seen = around.computer
    parts = [_system(seen.system), *_cards(seen.graphics, language), _memory(seen.memory, language), f"ComfyUI {around.engine.comfy}" if around.engine.comfy else "", f"PyTorch {around.engine.torch}" if around.engine.torch else ""]
    return ", ".join(part for part in parts if part)


def write(call: Call, around: Around, looked: Looked) -> str:
    """In English whatever the person speaks: forums and AIs read it."""
    lines = ["Underlight Sketchiii: check of a computer", "", computer(around)]
    if around.engine.python:
        lines.append(f"Python {around.engine.python}")
    if around.last and (flags := _flags(list(around.last.arguments))):
        lines.append(f"Started with: {flags}")
    lines += [f"ComfyUI is {'running' if around.running else 'closed'}", f"Node packs: {', '.join(around.packs) or 'none'}", ""]
    lines += [f"- {one.trouble.told('en')['say']} [{one.trouble.code}]" for one in looked.wrong] or ["Nothing wrong was found."]
    if looked.unknown:
        lines.append(f"Could not be checked: {', '.join(looked.unknown)}")
    run = last_run(around) if around.running else None
    if run and run.failure:
        words = run.failure
        lines += ["", f"ComfyUI's own words, at {words.node or 'the start'}:", f"{words.kind}: {words.message[:600]}", *_steps(words.trace)]
    if end := ended(around) if around.start else None:
        lines += ["", f"How ComfyUI ended the last time, at {end.node or 'a node that is not known'}:", texts.worded("en", end.said), *_steps(end.cry)]
    return without_private("\n".join(lines)) + "\n"


def without_private(text: str) -> str:
    """Takes out names, folders, addresses and keys. Of a path only the last name stays."""
    text = _SECRET.sub("<key>", text)
    text = _PATH.sub(_last_name, text)
    text = _MAIL.sub("<mail>", text)
    text = _ADDRESS.sub("<address>", text)
    return machine.redactor().text(text)


def _last_name(found: re.Match[str]) -> str:
    whole = found[0]
    path, stop, rest = re.match(r"(.*?\.\w{1,12})((?=[\s,;:)\]]|$))(.*)$", whole, re.S).groups() if re.match(r".*?\.\w{1,12}(?=[\s,;:)\]]|$)", whole) else (whole, "", "")
    parts = [part for part in re.split(r"[\\/]+", path.rstrip("\\/ ")) if part]
    pack = next((n for n, part in enumerate(parts[:-1]) if part == "custom_nodes"), None)
    return (".../" + "/".join(parts[pack:]) if pack is not None else f".../{parts[-1]}" if parts else "...") + rest


def _steps(trace: str) -> list[str]:
    found = re.findall(r'File "([^"]+)", line (\d+),? in (\S+)', trace)
    # Python writes a traceback with the last step at the end, and the cry of a crash with the last step first.
    last = found[:4] if "most recent call first" in trace else found[-4:]
    return [f"  {path}:{line} {name}" for path, line, name in last]


def _flags(words: list[str]) -> str:
    """The switches of the start, without the folders and addresses given to them."""
    shown, skip = [], False
    for word in words:
        if word.startswith("--"):
            skip = word in _KEEP_WORDS
            shown.append(word)
        elif not skip and shown:
            shown.append(word)
    return " ".join(shown)


def _system(seen: Any) -> str:
    if isinstance(seen, machine.Unknown):
        return ""
    known = [str(part) for part in (seen.os, seen.release) if not isinstance(part, machine.Unknown)]
    return " ".join(known if len(known) < 2 or not known[1].startswith(known[0]) else known[1:])


def _cards(seen: Any, language: str) -> list[str]:
    if isinstance(seen, machine.Unknown):
        return []
    strong = [g for g in seen.gpus if g.vendor == "nvidia"] or list(seen.gpus)
    told = []
    for card in strong:
        size = f"{card.vram_total_mb / 1024:.0f} GB" if isinstance(card.vram_total_mb, int) else ""
        driver = texts.say(language, "doctor.computer.driver", version=card.driver_version) if isinstance(card.driver_version, str) else ""
        inside = ", ".join(filter(None, (size, driver)))
        told.append(f"{card.name} ({inside})" if inside else card.name)
    return told


def memory_gb(seen: machine.Memory) -> int:
    """The size it was sold with; Windows keeps a little of it to itself."""
    return round(seen.ram_total_mb / 2048) * 2


def _memory(seen: Any, language: str) -> str:
    return "" if isinstance(seen, machine.Unknown) else texts.say(language, "doctor.computer.memory", size=memory_gb(seen))
