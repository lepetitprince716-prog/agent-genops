from __future__ import annotations

import json
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from ..hub import Trouble, near, places
from ..machine import Host, ai_programs

NAME = "underlight"
_KNOWN = json.loads(Path(__file__).with_name("programs.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class AiProgram:
    """`saves_over` names processes that write their settings back from memory while they run, and so undo ours.
    `called` is what people say to it, and `beside` how the browser in its own window is known. `sends` and `opens` are the ways into it, see `reaching.py`.
    `sends_since` is the first version that can take a message, and `opens_beside` the links for a page in its own window."""

    id: str
    name: str
    here: bool
    file: Path
    skills: Path | None
    format: Literal["json", "toml"]
    section: str
    entry: dict[str, Any]
    saves_over: tuple[str, ...] = field(default=())
    called: str = ""
    beside: str = ""
    sends: tuple[str, ...] = ()
    sends_since: str = ""
    opens: tuple[str, ...] = ()
    opens_beside: tuple[str, ...] = ()


def all_programs(host: Host | None = None) -> list[AiProgram]:
    found = []
    for client in ai_programs(host):
        known = _KNOWN.get(client.id)
        if known and client.mcp_config:
            found.append(AiProgram(
                client.id, client.name, _here(client.found, known.get("command")), Path(client.mcp_config.path),
                Path(client.skills_folder.path) if client.skills_folder else None,
                known["format"], known["section"], _entry(known), tuple(known.get("saves_over", ())),
                known.get("called", client.name), known.get("beside", ""), tuple(known.get("sends", ())), known.get("sends_since", ""), tuple(known.get("opens", ())), tuple(known.get("opens_beside", ())),
            ))
    return found


def _entry(known: dict[str, Any]) -> dict[str, Any]:
    start = server()
    if known.get("one_list"):
        start = {"command": [start["command"], *start["args"]]}
    return {**start, **known.get("entry", {})}


def leads_to(entry: dict[str, Any], file: Path) -> bool:
    command, args = entry.get("command"), entry.get("args")
    return str(file) in [*(command if isinstance(command, list) else []), *(args if isinstance(args, list) else [])]


def _here(found: str, command: str | None) -> bool:
    """A command can come from many installers, so its settings or its name on the search path count as well."""
    return found == "program" or command is not None and (found == "settings_only" or shutil.which(command) is not None)


def one(program: str, host: Host | None = None) -> AiProgram:
    known = {p.id: p for p in all_programs(host)}
    if program not in known:
        raise Trouble("unknown_ai", given=program, nearest=", ".join(near(program, known)))
    return known[program]


def server() -> dict[str, Any]:
    """How an AI program starts our chat door: with the Python that runs ComfyUI, wherever this was called from."""
    last = places.last_start()
    return {"command": last.python if last else sys.executable, "args": ["-s", str(places.PACK / "cli.py"), "mcp"]}
