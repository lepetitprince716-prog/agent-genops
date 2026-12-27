from __future__ import annotations

import json
import logging
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Trouble, guests, operation, places, texts
from ..machine import Host
from . import keeping, reaching, settings_file, skills, toml
from .programs import NAME, AiProgram, all_programs, leads_to, one, server

DOORS = ("page", "shell")


@operation(doors=DOORS, offline=True)
def list_ai(call: Call) -> Answer:
    """The AI programs on this computer, whether each one knows the desk, and what connecting would write where. `lines` is for any program that is not listed."""
    known = [(program, settings_file.connected(program)) for program in all_programs()]
    first = None if any(connected for _, connected in known) else next((program for program, _ in known if program.here), None)
    start = [server()["command"], *server()["args"]]
    return Answer({
        "listens": "" if call.far else guests.listens(),
        "programs": [_told(call, program, connected) for program, connected in known if program.here or connected],
        "lines_note": call.say("connect.lines"),
        "lines": _lines(),
        "command": subprocess.list2cmdline(start) if sys.platform == "win32" else shlex.join(start),
    }, first and Next("connect_ai", {"program": first.id}, call.say("connect.next.which", name=first.name)))


def _lines() -> str:
    return json.dumps({"mcpServers": {NAME: server()}}, indent=2, ensure_ascii=False)


def _what_connecting_writes(call: Call, program: str) -> dict[str, Any]:
    try:
        found = one(program)
    except Trouble as trouble:
        trouble.beside = (_lines(), call.say("connect.lines"), call.say("connect.by_hand"))
        raise
    return _writes(found)


def _writes(found: AiProgram) -> dict[str, Any]:
    guides = {"text": "connect.guides", "folder": str(found.skills)} if found.skills else ""
    return {"name": found.name, "file": str(found.file), "guides": guides, "entry": _entry(found)}


def _what_disconnecting_changes(call: Call, program: str) -> dict[str, Any]:
    found = one(program)
    return {"name": found.name, "file": str(found.file)}


@operation(doors=DOORS, offline=True, writes=True, asks=_what_connecting_writes)
def connect_ai(call: Call, program: Annotated[str, "The id from list_ai, for example claude_desktop."]) -> Answer:
    """Tell one AI program about the desk: adds one entry to its settings and keeps a dated copy of the file as it was."""
    found = one(program)
    kept = settings_file.connect(found)
    reaching.programs_here.forget()
    try:
        skills.give(found)
    except OSError as error:
        logging.getLogger("underlight").warning("the skills could not be copied to %s: %s", found.skills, error)
    keeping.see_through_restart(found, True)
    return Answer({"program": found.name, "file": str(found.file), "copy_of_before": str(kept or ""), **_half(call, found), "then": _then(call, found)})


@operation(doors=DOORS, offline=True, writes=True, asks=_what_disconnecting_changes)
def disconnect_ai(call: Call, program: Annotated[str, "The id from list_ai."]) -> Answer:
    """Take our entry out of one AI program's settings again. Everything else in the file stays as it is."""
    found = one(program)
    kept = _leave(found)
    return Answer({"program": found.name, "file": str(found.file), "copy_of_before": str(kept or ""), "then": call.say("connect.then.gone", name=found.name)})


def disconnect_every(host: Host | None = None) -> None:
    """Only entries that lead to this folder. Another Underlight on the same computer keeps its own."""
    for program in all_programs(host):
        entry = settings_file.entry_in(program)
        if entry and leads_to(entry, places.PACK / "cli.py"):
            _leave(program, host)


def _leave(program: AiProgram, host: Host | None = None) -> Path | None:
    kept = settings_file.disconnect(program)
    # Codex and Gemini CLI can read the same folder.
    if not any(other.skills == program.skills and other.id != program.id and settings_file.connected(other) for other in all_programs(host)):
        skills.take_back(program)
    keeping.see_through_restart(program, False)
    return kept


def _told(call: Call, program: AiProgram, connected: bool) -> dict[str, Any]:
    told = {"id": program.id, "name": program.name, "connected": connected, "file": str(program.file), "writes": _entry(program)}
    return {**told, **({**_half(call, program), "then": _then(call, program)} if connected else {"question": call.say("ask.connect_ai", **_writes(program))})}


def _half(call: Call, program: AiProgram) -> dict[str, Any]:
    """What is missing while the tools are there and the skill is not. `finish`: connecting once more brings it."""
    if skills.there(program):
        return {}
    return {"half": call.say("connect.half" if program.skills else "connect.half.no_folder", name=program.name), "finish": bool(program.skills)}


def _then(call: Call, program: AiProgram) -> str:
    own = f"connect.then.{program.id}"
    return call.say(own if own in texts.load(call.language) else "connect.then.other", name=program.name) + " " + call.say("connect.then.try")


def _entry(program: AiProgram) -> str:
    if program.format == "toml":
        return toml.put("", program.section, NAME, program.entry).strip()
    return json.dumps({NAME: program.entry}, indent=2, ensure_ascii=False)
