"""An AI at a terminal types a command for every step. With the first pictures it hears how its person gets rid of that."""
from __future__ import annotations

from ..hub import Call, Next, Sheet, Version, sheets, table, watching
from . import settings_file
from .programs import all_programs

_FIRST_FEW = 3


@table.goes_on
def offer(call: Call, paper: Sheet, version: Version, number: int) -> Next | None:
    # Who has no page open yet is shown the picture first. Who said no is not asked for ever.
    if call.door != "shell" or watching.in_front() is None or sum(bool(one.picture) for known in sheets.recent(call, _FIRST_FEW + 1) for one in known.versions) > _FIRST_FEW:
        return None
    return None if any(map(settings_file.connected, all_programs())) else Next("list_ai", {}, call.say("connect.next.offer"))
