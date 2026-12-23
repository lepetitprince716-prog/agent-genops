"""The editor door: the sheet of a drawn version, opened in ComfyUI's own editor and queued there."""
from __future__ import annotations

import time
from typing import Any

from .browser import Browser, PageFailed
from .desk import Desk, Failed

_READY = "return window.app?.graph?.extra?.underlight?.sheet === given[0] && !!window.app.extensionManager?.workflow?.activeWorkflow"
_LAYS_OUT = 3


class EditorDoor:
    def __init__(self, desk: Desk, browser: Browser) -> None:
        self.desk, self.browser = desk, browser

    def visit(self, sheet: str, name: str) -> dict[str, Any]:
        """The graph the editor would run."""
        sent: list[dict[str, Any]] = []
        self.browser.answers(prompt=lambda body: sent.append(body) or {"prompt_id": "tour", "number": 0, "node_errors": {}})
        try:
            self.browser.open(f"{self.desk.comfy.url}/?underlight={sheet}")
            self.browser.until(_READY, sheet, seconds=90, what="the sheet in the editor")
            time.sleep(_LAYS_OUT)  # the editor lays its nodes out and says so to nobody
            self.browser.shot(self.desk.out / "pictures" / f"{name}-editor.png")
            self.browser.js("await window.app.queuePrompt(0)")
            if not sent:
                raise PageFailed("nothing was queued")
        except PageFailed as failed:
            self.browser.shot(self.desk.out / "pictures" / f"{name}-editor.png")
            raise Failed({"code": "editor_stopped", "say": "The editor did not queue the sheet.", "detail": "\n".join([str(failed), *self.browser.said])}) from None
        finally:
            self.browser.answers()
        return {"graph": sent[0]["prompt"], "said": self.browser.said}
