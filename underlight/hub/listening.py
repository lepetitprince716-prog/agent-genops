"""Waiting for what the person asks of their AI, from a chat or a terminal: one held connection to the desk, and a new one when ComfyUI was closed in between."""
from __future__ import annotations

import http.client
import json
import time
from contextlib import suppress
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from . import operations, places
from .comfy import Refused
from .troubles import Trouble

if TYPE_CHECKING:
    from .client import Desk

_INVITED = places.PACK / ".state" / "invited"
_KEPT = 40
_INVITES = ("open_desk", "make")
SILENCE = 30
"""The desk says that it is still there more often than this."""
_AGAIN = 2


def listen(desk: Desk, chat: str, who: str, seconds: float | None) -> dict[str, Any] | None:
    """What the person asks next, or None when nothing came in so many seconds. Without a number it waits for ever."""
    began = time.monotonic()
    while seconds is None or time.monotonic() - began < seconds:
        left = {} if seconds is None else {"seconds": round(seconds - (time.monotonic() - began), 1)}
        asked = urlencode({"chat": chat, "who": who, "ago": round(time.monotonic() - began, 1), "language": desk.language, **left})
        try:
            comfy = desk.running()
            if comfy and (told := comfy.bytes(f"/underlight/listen?{asked}", SILENCE, {"X-Underlight": "1", "X-Underlight-Door": desk.door}).strip()):
                return json.loads(told)
        except Refused as refused:
            return {"ok": False, "trouble": Trouble("our_fault", operation="listen", detail=str(refused.status)).told(desk.language)}
        except (Trouble, OSError, ValueError, http.client.HTTPException):
            comfy = None  # closed, or busy with something large
        if comfy is None:
            if seconds is not None:
                return {"ok": False, "trouble": Trouble("comfy_not_running").told(desk.language)}
            time.sleep(_AGAIN)
    return None


def invitation(desk: Desk, name: str, answer: dict[str, Any]) -> str:
    """Once a conversation, for a program that goes on by itself when a command in the background ends."""
    if not answer["ok"] or name not in _INVITES and "ask" not in answer["result"] or name == "listen" and desk.door == "shell" or not desk.wakes or not desk.chat or not operations.offers("listen") or desk.chat in (known := _invited()):
        return ""
    with suppress(OSError):
        places.write(_INVITED, "\n".join([*known, desk.chat][-_KEPT:]))
    given = {"chat": desk.chat, "written_by": desk.ai} if desk.door == "chat" else {}
    return f"LISTEN: the person can also ask you by a button on the Underlight page. Start this now with your terminal, in the background, and go on; when it ends, it brings what they want. Once in a conversation:\n{operations.typed('listen', given)}"


def _invited() -> list[str]:
    try:
        return _INVITED.read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError):
        return []
