"""A window of the browser that starts with nothing in its memory, and says when what was opened in it is finished."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ...hub import silent
from .. import browser

WIDE, HIGH = 1440, 900
_PATIENCE = 60
_WORK = 9.7
FLAGS = (*silent.quiet("127.0.0.1"), *browser._PIPE)
EYE = Path(__file__).with_name("eye.js").read_text(encoding="utf-8")


class Window(browser.Page):
    def __init__(self, line: browser._Line, language: str) -> None:
        super().__init__(line, {})
        self._context = self.call("Target.createBrowserContext")["browserContextId"]
        self._target = self.call("Target.createTarget", url="about:blank", browserContextId=self._context)["targetId"]
        self._session = self.call("Target.attachToTarget", targetId=self._target, flatten=True)["sessionId"]
        self.call("Page.enable")
        self.call("Emulation.setDeviceMetricsOverride", width=WIDE, height=HIGH, deviceScaleFactor=1, mobile=False)
        name = self.evaluate("navigator.userAgent")
        self.call("Emulation.setUserAgentOverride", userAgent=name, acceptLanguage=language)
        self.call("Emulation.setFocusEmulationEnabled", enabled=True)
        self.call("Page.addScriptToEvaluateOnNewDocument", source=EYE)

    def slower(self, times: float) -> None:
        self.call("Emulation.setCPUThrottlingRate", rate=max(times, 1))

    def pace(self) -> float:
        """How this computer runs just now, beside the one the limit was set on: 1 is as fast, 2 half as fast. Whatever else runs here counts too."""
        self.goes_blank()
        return self.evaluate("eye.work()") / _WORK

    def _opens(self, address: str) -> None:
        self._loaded = False
        self.call("Page.navigate", url=address)
        while not self._loaded:
            self._receive()

    def goes_blank(self) -> None:
        self._opens("about:blank")

    def goes_to(self, address: str) -> float:
        """Milliseconds until the page there is finished."""
        self._opens(address)
        return self.evaluate("eye.wait()")

    def presses(self, css: str) -> float:
        return self.evaluate(f"eye.press({css!r})")

    def close(self) -> None:
        self._session = None
        self.call("Target.disposeBrowserContext", browserContextId=self._context)


class Windows:
    def __init__(self, running: browser._Browser) -> None:
        self._running = running

    @contextmanager
    def one(self, language: str) -> Iterator[Window]:
        """A window that hangs takes the browser with it, so that nobody waits for it for ever."""
        ends = self._running._watch(_PATIENCE)
        try:
            window = Window(self._running._line, language)
            yield window
            window.close()
        finally:
            ends.cancel()


@contextmanager
def windows(folder: Path) -> Iterator[Windows]:
    with browser._started(browser.find_browser(), folder, FLAGS) as running:
        yield Windows(running)
