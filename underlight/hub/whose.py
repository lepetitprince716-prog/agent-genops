"""Whose terminal this is. Some AI programs tell the commands they start which conversation they belong to."""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Whose:
    """`chat` is a name for the conversation, `thread` the id of the program and what that calls the conversation, where a message can be sent there."""

    program: str = ""
    who: str = ""
    chat: str = ""
    thread: str = ""


WAKES = ("claude_code",)
"""Programs that go on by themselves when a command they started in the background ends."""


def terminal() -> Whose:
    if thread := os.environ.get("CODEX_THREAD_ID", ""):
        return Whose("codex", "Codex", name_of(thread), f"codex {thread}")
    if os.environ.get("CLAUDECODE"):
        return Whose("claude_code", "Claude", name_of(os.environ.get("CLAUDE_CODE_SESSION_ID", "")))
    return Whose()


def name_of(conversation: str) -> str:
    return f"{OUTSIDE}{hashlib.sha256(conversation.encode()).hexdigest()[:12]}" if conversation else ""


OUTSIDE = "t-"
"""Begins the name of a chat that has no tools of ours and types its calls."""
