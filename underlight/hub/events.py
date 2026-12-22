from __future__ import annotations

import sys
from typing import Any


def tell(kind: str, **facts: Any) -> None:
    """Send an `underlight` message to every open page over ComfyUI's own websocket. Outside ComfyUI nobody listens."""
    server = getattr(getattr(sys.modules.get("server"), "PromptServer", None), "instance", None)
    if server is not None:
        server.send_sync("underlight", {"kind": kind, **facts})
