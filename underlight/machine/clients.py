from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path

from .host import Host
from .installed import Program
from .model import Client, ConfigPath
from .paths import entries

TABLE = json.loads((Path(__file__).parent / "clients.json").read_text(encoding="utf-8"))


def _matches(path: Path) -> list[Path]:
    """Existing paths matching a pattern whose parts may contain `*`."""
    found = [Path(path.anchor)] if path.anchor else [Path()]
    for part in path.parts[1 if path.anchor else 0 :]:
        if "*" in part:
            found = [Path(e.path) for base in found for e in entries(base) if fnmatch.fnmatch(e.name.lower(), part.lower())]
        else:
            found = [base / part for base in found]
    result = []
    for candidate in found:
        try:
            if candidate.exists():
                result.append(candidate)
        except OSError:
            continue
    return result


def _expand(pattern: str, host: Host, install: Path | None = None) -> list[Path]:
    folders, moved = host.folders, host.folders.moved
    cline = moved.get("CLINE_DIR", folders.home / ".cline")
    roots = {
        "{home}": [folders.home],
        "{claude_file}": [moved.get("CLAUDE_CONFIG_DIR", folders.home)],
        "{claude}": [moved.get("CLAUDE_CONFIG_DIR", folders.home / ".claude")],
        "{codex}": [moved.get("CODEX_HOME", folders.home / ".codex")],
        "{xdg}": [moved.get("XDG_CONFIG_HOME", folders.home / ".config")],
        "{qwen}": [moved.get("QWEN_HOME", folders.home / ".qwen")],
        "{kimi}": [moved.get("KIMI_CODE_HOME", folders.home / ".kimi-code")],
        "{cline}": [cline],
        "{cline_data}": [moved.get("CLINE_DATA_DIR", cline / "data")],
        "{qoder}": [moved.get("QODER_CONFIG_DIR", folders.home / ".qoder")],
        "{appdata}": [folders.appdata],
        "{localappdata}": [folders.localappdata],
        "{programfiles}": list(folders.program_files),
        "{install}": [install] if install else [],
    }
    token, _, rest = pattern.partition("/")
    return [root / rest for root in roots[token]]


def _config(patterns: list[str], host: Host) -> ConfigPath | None:
    for pattern in patterns:
        for expanded in _expand(pattern, host):
            for found in _matches(expanded):
                return ConfigPath(str(found), True)
            # Claude's own data folder wins over a file that an older Claude left elsewhere, also before it holds one
            for folder in _matches(expanded.parent) if "*" in pattern else []:
                return ConfigPath(str(folder / expanded.name), False)
    # a packaged app keeps its settings under a versioned folder; prefer that one when the package is there
    expected = []
    for pattern in patterns:
        head, star, tail = pattern.partition("*/")
        for expanded in _expand(head + star if star else pattern, host):
            expected += [match / tail for match in _matches(expanded)] if star else [expanded]
    return ConfigPath(str(expected[0]), False) if expected else None


def _one(entry: dict, host: Host, programs: list[Program]) -> Client:
    installs = [m.parent for pattern in entry["program"] for p in _expand(pattern, host) for m in _matches(p)]
    present = bool(installs)
    if "registered" in entry:
        for program in programs:
            if re.search(entry["registered"], program.name) and program.folder and program.folder.exists():
                installs.append(program.folder)
                present = True
    if present and "needs" in entry:
        present = any(_matches(p) for pattern in entry["needs"] for i in installs for p in _expand(pattern, host, i))
    used = any(_matches(p) for pattern in entry["settings"] for p in _expand(pattern, host))
    return Client(
        id=entry["id"],
        name=entry["name"],
        found="program" if present else "settings_only" if used else "no",
        mcp_config=_config(entry["mcp"], host),
        skills_folder=_config(entry["skills"], host),
    )


def ai_clients(host: Host, programs: list[Program]) -> tuple[Client, ...]:
    return tuple(_one(entry, host, programs) for entry in TABLE["clients"])
