from __future__ import annotations

import atexit
import base64
import json
import mimetypes
import os
import posixpath
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

Asset = bytes | str | os.PathLike

ORIGIN = "https://page.invalid"

_CANDIDATES = (
    ("PROGRAMFILES(X86)", "Microsoft/Edge/Application/msedge.exe"),
    ("PROGRAMFILES", "Microsoft/Edge/Application/msedge.exe"),
    ("LOCALAPPDATA", "Microsoft/Edge/Application/msedge.exe"),
    ("PROGRAMFILES", "Google/Chrome/Application/chrome.exe"),
    ("PROGRAMFILES(X86)", "Google/Chrome/Application/chrome.exe"),
    ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe"),
)
_ELSEWHERE = (
    "google-chrome-stable", "google-chrome", "microsoft-edge-stable", "microsoft-edge", "chromium", "chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)

# The proxy address has nothing listening behind it, so traffic that request
# interception cannot see (WebSocket, telemetry, popups) dies there as well.
# Started by an administrator, the browser would start itself again without those rights, out of reach of our pipe.
_FLAGS = (
    "--headless=new",
    "--disable-gpu",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-extensions",
    "--disable-sync",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-breakpad",
    "--disable-crash-reporter",
    "--metrics-recording-only",
    "--mute-audio",
    "--hide-scrollbars",
    "--force-color-profile=srgb",
    "--disable-lcd-text",
    "--font-render-hinting=none",
    "--proxy-server=http://127.0.0.1:9",
    "--proxy-bypass-list=<-loopback>",
    "--host-resolver-rules=MAP * ~NOTFOUND",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--remote-debugging-pipe",
    "--do-not-de-elevate",
)

SYSTEM_FLAGS = () if os.name == "nt" else ("--no-sandbox", "--password-store=basic", "--disable-dev-shm-usage")
"""For every start of the browser. Many systems and every container refuse it its sandbox; the pages are our own."""

_PATIENCE = 20.0
"""Seconds for the first page. Once in a while a browser hangs at its start, and the next one comes up at once."""

_FORGOTTEN = 3600.0
_AT_EXIT = 5.0
_cleaners: set[threading.Thread] = set()


class BrowserNotFound(RuntimeError):
    pass


class RenderTimeout(RuntimeError):
    pass


class RenderError(RuntimeError):
    pass


def find_browser() -> Path:
    """The one named in `UNDERLIGHT_BROWSER`, or one that is installed."""
    if named := os.environ.get("UNDERLIGHT_BROWSER"):
        return Path(named)
    if os.name != "nt" and (found := next(filter(None, map(shutil.which, _ELSEWHERE)), None)):
        return Path(found)
    for variable, tail in _CANDIDATES if os.name == "nt" else ():
        root = os.environ.get(variable)
        if root and (path := Path(root) / tail).is_file():
            return path
    raise BrowserNotFound(
        "Microsoft Edge or Google Chrome is needed to set the lettering, and neither was found. "
        "Edge normally comes with Windows; it can be installed or repaired from https://www.microsoft.com/edge."
    )


@dataclass(frozen=True)
class Viewport:
    width: int
    height: int
    scale: float = 1.0


class Page:
    def __init__(self, to_browser: Any, from_browser: Any, files: Mapping[str, Asset]) -> None:
        self._out = to_browser
        self._in = from_browser
        self._files = files
        self._buffer = bytearray()
        self._next_id = 0
        self._loaded = False
        self._session: str | None = None
        self.blocked: list[str] = []

    def _send(self, method: str, params: dict[str, Any]) -> int:
        self._next_id += 1
        message: dict[str, Any] = {"id": self._next_id, "method": method, "params": params}
        if self._session:
            message["sessionId"] = self._session
        self._out.write(json.dumps(message).encode() + b"\0")
        self._out.flush()
        return self._next_id

    def _receive(self) -> dict[str, Any]:
        start = 0
        while (end := self._buffer.find(b"\0", start)) < 0:
            start = len(self._buffer)
            chunk = self._in.read1(1 << 20)
            if not chunk:
                raise EOFError
            self._buffer += chunk
        message = json.loads(self._buffer[:end])
        del self._buffer[: end + 1]
        if message.get("method") == "Fetch.requestPaused":
            self._answer(message["params"])
        elif message.get("method") == "Page.loadEventFired":
            self._loaded = True
        return message

    def _answer(self, params: dict[str, Any]) -> None:
        url = params["request"]["url"]
        parts = urlsplit(url)
        name = unquote(parts.path).lstrip("/")
        if f"{parts.scheme}://{parts.netloc}" != ORIGIN or name not in self._files:
            if parts.scheme in ("data", "blob"):
                self._send("Fetch.continueRequest", {"requestId": params["requestId"]})
                return
            self.blocked.append(url)
            self._send(
                "Fetch.failRequest",
                {"requestId": params["requestId"], "errorReason": "BlockedByClient"},
            )
            return
        content = self._files[name]
        body = content if isinstance(content, bytes) else Path(content).read_bytes()
        kind = "text/javascript" if name.endswith(".js") else mimetypes.guess_type(name)[0] or "application/octet-stream"
        if kind == "text/html":
            kind += "; charset=utf-8"
        self._send(
            "Fetch.fulfillRequest",
            {
                "requestId": params["requestId"],
                "responseCode": 200,
                "responseHeaders": [{"name": "Content-Type", "value": kind}],
                "body": base64.b64encode(body).decode(),
            },
        )

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        wanted = self._send(method, params)
        while (message := self._receive()).get("id") != wanted:
            pass
        if "error" in message:
            raise RenderError(f"The browser refused {method}: {message['error'].get('message')}")
        return message["result"]

    def open(self, viewport: Viewport) -> None:
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        attached = self.call("Target.attachToTarget", targetId=target, flatten=True)
        self._session = attached["sessionId"]
        self.call("Page.enable")
        self.call("Fetch.enable", patterns=[{"urlPattern": "*"}])
        self.call(
            "Emulation.setDeviceMetricsOverride",
            width=viewport.width,
            height=viewport.height,
            deviceScaleFactor=viewport.scale,
            mobile=False,
        )
        self.call("Page.navigate", url=f"{ORIGIN}/index.html")
        while not self._loaded:
            self._receive()

    def evaluate(self, expression: str) -> Any:
        result = self.call(
            "Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True
        )
        if "exceptionDetails" in result:
            details = result["exceptionDetails"]
            text = details.get("exception", {}).get("description") or details.get("text")
            raise RenderError(f"The page stopped with a script error: {text}")
        return result["result"].get("value")


def _check_assets(assets: Mapping[str, Asset] | None) -> dict[str, Asset]:
    files = dict(assets or {})
    for name, content in files.items():
        if name.startswith(("/", "..")) or name in ("", "index.html") or "\\" in name or posixpath.normpath(name) != name:
            raise ValueError(f"Asset names are plain relative paths such as 'fonts/title.otf': {name!r}")
        if not isinstance(content, bytes) and not Path(content).is_file():
            raise FileNotFoundError(f"The file for {name!r} does not exist: {content}")
    return files


@atexit.register
def finish_clearing(seconds: float = _AT_EXIT) -> None:
    """Wait until the browsers of finished pages are gone, and their folders with them."""
    end = time.monotonic() + seconds
    for cleaner in list(_cleaners):
        cleaner.join(max(0, end - time.monotonic()))


def _clear_away(process: subprocess.Popen | None, profile: str) -> None:
    if process is not None:
        process.wait()
    for _ in range(50):
        shutil.rmtree(profile, ignore_errors=True)
        if not os.path.exists(profile):
            return
        time.sleep(0.1)


def _clear_leftovers(folder: Path) -> None:
    """What stayed because the browser of an earlier page still held it, or because the program was closed."""
    long_ago = time.time() - _FORGOTTEN
    for profile in folder.glob("poster-*"):
        try:
            if profile.stat().st_mtime < long_ago:
                shutil.rmtree(profile, ignore_errors=True)
        except OSError:
            pass


@contextmanager
def open_page(
    html: str,
    viewport: Viewport,
    *,
    assets: Mapping[str, Asset] | None,
    work_dir: str | os.PathLike | None,
    browser: str | os.PathLike | None,
    timeout: float,
) -> Iterator[Page]:
    program = Path(browser) if browser else find_browser()
    if not program.is_file():
        raise BrowserNotFound(f"There is no browser at {program}. Leave it empty to find Edge or Chrome.")
    if timeout <= 0:
        raise ValueError("timeout must be more than zero seconds")
    files = {**_check_assets(assets), "index.html": html.encode("utf-8", "replace")}
    if work_dir is not None:
        Path(work_dir).mkdir(parents=True, exist_ok=True)

    _clear_leftovers(Path(work_dir or tempfile.gettempdir()))
    until = time.monotonic() + timeout
    with ExitStack() as held:
        try:
            page = held.enter_context(_opened(program, files, viewport, work_dir, min(_PATIENCE, timeout / 2), until, timeout))
        except RenderTimeout:
            page = held.enter_context(_opened(program, files, viewport, work_dir, until - time.monotonic(), until, timeout))
        yield page


@contextmanager
def _opened(program: Path, files: Mapping[str, Asset], viewport: Viewport, work_dir: str | os.PathLike | None, patience: float, until: float, timeout: float) -> Iterator[Page]:
    """One browser with the page in it. It has `patience` seconds to open the page and is closed at `until` in any case."""
    if os.name == "nt":
        from .windows_job import start
    else:
        from .posix_group import start

    profile = tempfile.mkdtemp(prefix="poster-", dir=work_dir)
    child_in, parent_out = os.pipe()
    parent_in, child_out = os.pipe()
    expired = threading.Event()
    process = family = watchdog = None

    def expire() -> None:
        expired.set()
        family.kill()

    def watch(seconds: float) -> threading.Timer:
        timer = threading.Timer(max(0, seconds), expire)
        timer.daemon = True
        timer.start()
        return timer

    try:
        with open(parent_out, "wb") as to_browser, open(parent_in, "rb") as from_browser:
            try:
                process, family = start([str(program), *_FLAGS, *SYSTEM_FLAGS, f"--user-data-dir={profile}", "about:blank"], child_in, child_out)
            finally:
                os.close(child_in)
                os.close(child_out)
            watchdog = watch(patience)
            try:
                page = Page(to_browser, from_browser, files)
                page.open(viewport)
                watchdog.cancel()
                watchdog = watch(until - time.monotonic())
                yield page
            except (EOFError, OSError) as error:
                if expired.is_set():
                    raise RenderTimeout(
                        f"The page was not ready after {timeout:g} seconds, so the browser was closed."
                    ) from error
                if isinstance(error, EOFError):
                    raise RenderError("The browser closed before the page was ready.") from error
                raise
            finally:
                # Buffered bytes for a dead browser must not surface as a second error.
                family.kill()
                try:
                    to_browser.close()
                except OSError:
                    pass
    finally:
        if watchdog:
            watchdog.cancel()
        if family:
            family.close()
        # Windows takes seconds to clear a killed browser away. The finished page does not wait for that, only the end of the program does.
        cleaner = threading.Thread(target=_clear_away, args=(process, profile), daemon=True)
        _cleaners.difference_update({one for one in _cleaners if not one.is_alive()})
        _cleaners.add(cleaner)
        cleaner.start()
