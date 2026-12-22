from __future__ import annotations

import base64
import ctypes
import json
import mimetypes
import msvcrt
import os
import posixpath
import subprocess
import tempfile
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from ctypes import wintypes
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

# The proxy address has nothing listening behind it, so traffic that request
# interception cannot see (WebSocket, telemetry, popups) dies there as well.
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
)


class BrowserNotFound(RuntimeError):
    pass


class RenderTimeout(RuntimeError):
    pass


class RenderError(RuntimeError):
    pass


def find_browser() -> Path:
    for variable, tail in _CANDIDATES:
        root = os.environ.get(variable)
        if root and (path := Path(root) / tail).is_file():
            return path
    raise BrowserNotFound(
        "Microsoft Edge or Google Chrome is needed to set the lettering, and neither was found. "
        "Edge normally comes with Windows; install or repair it from https://www.microsoft.com/edge "
        "and try again."
    )


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_EXTENDED_LIMIT_INFORMATION = 9
_KILL_ON_JOB_CLOSE = 0x2000
_CREATE_SUSPENDED = 0x4

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE
_kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_kernel32.SetInformationJobObject.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
]
_kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_ntdll = ctypes.WinDLL("ntdll")
_ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]


class _Job:
    """Windows ends every process in the job when the handle closes, even if Python crashes."""

    def __init__(self) -> None:
        self._handle = _kernel32.CreateJobObjectW(None, None)
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
        if not self._handle or not _kernel32.SetInformationJobObject(
            self._handle, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def adopt(self, process: subprocess.Popen) -> None:
        handle = int(process._handle)
        if not _kernel32.AssignProcessToJobObject(self._handle, handle):
            error = ctypes.WinError(ctypes.get_last_error())
            process.kill()
            raise error
        _ntdll.NtResumeProcess(handle)

    def kill(self) -> None:
        _kernel32.TerminateJobObject(self._handle, 1)

    def close(self) -> None:
        _kernel32.CloseHandle(self._handle)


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
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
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

    with tempfile.TemporaryDirectory(
        prefix="poster-", dir=work_dir, ignore_cleanup_errors=True
    ) as profile:
        child_in, parent_out = os.pipe()
        parent_in, child_out = os.pipe()
        handles = [msvcrt.get_osfhandle(fd) for fd in (child_in, child_out)]
        for handle in handles:
            os.set_handle_inheritable(handle, True)
        startup = subprocess.STARTUPINFO(lpAttributeList={"handle_list": handles})
        command = [
            str(program),
            *_FLAGS,
            f"--remote-debugging-io-pipes={handles[0]},{handles[1]}",
            f"--user-data-dir={profile}",
            "about:blank",
        ]
        job = _Job()
        expired = threading.Event()

        def expire() -> None:
            expired.set()
            job.kill()

        watchdog = threading.Timer(timeout, expire)
        watchdog.daemon = True
        process = None
        try:
            with open(parent_out, "wb") as to_browser, open(parent_in, "rb") as from_browser:
                try:
                    process = subprocess.Popen(
                        command,
                        startupinfo=startup,
                        close_fds=True,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=_CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW,
                    )
                finally:
                    os.close(child_in)
                    os.close(child_out)
                job.adopt(process)
                watchdog.start()
                try:
                    page = Page(to_browser, from_browser, files)
                    page.open(viewport)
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
                    job.kill()
                    try:
                        to_browser.close()
                    except OSError:
                        pass
        finally:
            watchdog.cancel()
            if process is not None:
                process.wait(10)
            job.close()
