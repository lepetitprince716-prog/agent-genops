from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ..hub import Call, Repair, Trouble, places
from ..hub.comfy import Comfy

RUNNER = Path(__file__).with_name("run_comfyui.py")
_NOTE = places.PACK / ".state" / "starting.json"
_MAIN = "main.py"
_MUCH = 4_000_000
_COLOUR = re.compile(r"\x1b\[[\d;]*m")
_OPENED, _LEFT = re.compile(rb"\A\[Underlight\] process (\d+)"), re.compile(r"^\[Underlight\] ended (-?\d+)\s*\Z", re.M)
_BROKE = re.compile(r"^Fatal Python error: .*", re.M)
_SPEAKS = re.compile(r"^(?:\[(?:DEBUG|DETAIL|INFO|WARNING|ERROR|CRITICAL)\]|got prompt|Prompt executed)", re.M)
_OWN_THREAD = re.compile(r'main\.py", line \d+ in (?:prompt_worker|start_all|run)\b')
_ADDRESS = re.compile(r"To see the GUI go to: (https?://[^\s/]+)")


@dataclass(frozen=True)
class Started:
    """The window we opened for ComfyUI. `began` tells it apart from a later process with the same number."""

    url: str
    pid: int
    began: float


@dataclass(frozen=True)
class Window:
    """What our window kept of one ComfyUI. `left` is the code it ended with, None while it runs and when the window was closed. `at`: when the last word came."""

    process: int
    text: str
    left: int | None
    at: float


def begin(call: Call) -> Started:
    """Starts ComfyUI, or returns the one that is on its way already."""
    last = places.last_start()
    if last and broken_down(last):
        raise Trouble("comfy_broke_and_stays", Repair("repair", {"id": "comfy_broke_and_stays"}))
    if (known := ours()) or (known := _busy(last)):
        return known
    if last is None or not Path(last.python).is_file():
        # also after the whole folder was moved
        last = first_time(call)
        _nobody_else_runs(last.places.comfy)
    address = urlsplit(last.url)
    port = free_port(address.hostname or "127.0.0.1", address.port or 80)
    line = _with_port(_quiet(last.arguments) + _wished(last.arguments), port)
    return _launch(call, last, line, f"http://{address.hostname}:{port}")


def ours() -> Started | None:
    """The ComfyUI that we started, while it runs."""
    try:
        note = Started(**places.read(_NOTE))
    except (OSError, ValueError, TypeError):
        return None
    return note if alive(note) else None


def alive(started: Started) -> bool:
    import psutil

    try:
        process = psutil.Process(started.pid)
        return abs(process.create_time() - started.began) < 2 and process.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def start_again() -> None:
    """Our window starts ComfyUI once more as soon as this ComfyUI has ended."""
    Path(str(log_file(places.last_start().places)) + ".again").touch()


def log_file(here: places.Places) -> Path:
    return here.data / "comfyui.log"


def window(log: Path) -> Window | None:
    try:
        with log.open("rb") as file:
            opened, whole = _OPENED.match(file.read(60)), file.seek(0, os.SEEK_END)
            file.seek(max(whole - _MUCH, 0))
            text = _COLOUR.sub("", file.read().decode("utf-8", "replace").replace("\r\n", "\n"))
            at = os.fstat(file.fileno()).st_mtime
    except OSError:
        return None
    left = _LEFT.search(text)
    return Window(int(opened[1]), text, int(left[1]) if left else None, at) if opened else None


def last_cry(text: str) -> str:
    """What Python wrote when ComfyUI broke down. Empty when ComfyUI went on speaking: then another program that writes into the same window broke down."""
    found = [*_BROKE.finditer(text)]
    cry = text[found[-1].start():] if found else ""
    return "" if _SPEAKS.search(cry) else cry


def broken_down(last: places.LastStart) -> Started | None:
    """A ComfyUI that broke down and whose process stays, often with all of the graphics card's memory.

    One that is only slow must never be taken for it. So three things have to come together: a last cry with nothing said after it,
    no answer, and the frames of ComfyUI's own thread in that cry. A program started by ComfyUI cries into the same window, and only
    a cry without any frames is believed when the process has stopped doing anything.
    """
    seen = window(log_file(last.places))
    if seen is None or seen.left is not None or not (cry := last_cry(seen.text)):
        return None
    try:
        import psutil
    except ImportError:
        return None
    try:
        process = psutil.Process(seen.process)
        began = process.create_time()
        # A number that was given to another program since belongs to one that began after the last word.
        if began > seen.at or not _is_comfyui(process):
            return None
    except psutil.Error:
        return None
    from ..doctor.process import work_of

    named = _ADDRESS.search(seen.text)
    url = named[1].replace("0.0.0.0", "127.0.0.1").replace("[::]", "[::1]") if named else last.url
    before = work_of(seen.process)
    for _ in range(2):
        if Comfy(url).answers():
            return None
        time.sleep(0.4)
    still = 'File "' not in cry and before is not None and work_of(seen.process) == before
    return Started(url, seen.process, began) if still or _OWN_THREAD.search(cry) else None


def end_broken(last: places.LastStart) -> None:
    """Ends the process of a ComfyUI that broke down, and the window around it. Looks once more first: the person may press much later."""
    seen = broken_down(last)
    if seen is None:
        return
    import psutil

    try:
        process = psutil.Process(seen.pid)
        if process.create_time() != seen.began:
            return
        # The Python of a venv is two processes, and the second one is ComfyUI.
        several = [process, *(child for child in process.children(recursive=True) if _is_comfyui(child))]
        for one in several:
            one.kill()
        stay = psutil.wait_procs(several, 15)[1]
    except psutil.NoSuchProcess:
        stay = []
    except psutil.AccessDenied:
        stay = [process]
    if stay:
        raise Trouble("comfy_does_not_leave")
    until = time.monotonic() + 5
    while (around := ours()) and time.monotonic() < until:
        time.sleep(0.1)
    if around:
        psutil.Process(around.pid).kill()


def _is_comfyui(process) -> bool:
    return any(word.replace("\\", "/").endswith(_MAIN) for word in process.cmdline())


def first_time(call: Call) -> places.LastStart:
    """The start line of a ComfyUI that has not run with us yet: the one of its own start file, without the browser."""
    here = places.guessed()
    root = here.comfy.parent
    if (here.comfy / _MAIN).is_file():
        portable = root / "python_embeded" / "python.exe"
        if portable.is_file():
            return _line(here, portable, ("-s", rf"{here.comfy.name}\{_MAIN}", "--windows-standalone-build"), root)
        for home in (here.comfy, root):
            for name in (".venv", "venv"):
                for python in (home / name / "Scripts" / "python.exe", home / name / "bin" / "python"):
                    if python.is_file():
                        return _line(here, python, (_MAIN,), here.comfy)
    raise Trouble("never_started")


def free_port(host: str, wanted: int) -> int:
    for port in range(wanted, wanted + 100):
        with socket.socket() as probe:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((host, port))
                return port
            except OSError:
                continue
    raise Trouble("no_free_port", port=str(wanted))


def _busy(last: places.LastStart | None) -> Started | None:
    """A ComfyUI the person started, which is still loading or too busy to answer. Starting a second one would not help."""
    import psutil

    if last is None:
        return None
    try:
        process = psutil.Process(last.pid)
        if _is_comfyui(process):
            return Started(last.url, last.pid, process.create_time())
    except psutil.Error:
        pass
    return None


def _nobody_else_runs(comfy: Path) -> None:
    """The ComfyUI we were put into may be open since before that. It takes us in at its next start."""
    if began_at(comfy):
        raise Trouble("restart_first", Repair("open_desk"), folder=str(comfy))


def began_at(comfy: Path) -> float:
    """When the ComfyUI in this folder was started, 0 when it does not run."""
    import psutil

    for process in psutil.process_iter(["name"]):
        if "python" not in (process.info["name"] or "").lower():
            continue
        try:
            script = next((word for word in process.cmdline()[1:] if word.replace("\\", "/").endswith(_MAIN)), None)
            if script and Path(process.cwd(), script).resolve() == (comfy / _MAIN).resolve():
                return process.create_time()
        except (psutil.Error, OSError):
            continue
    return 0


def _launch(call: Call, last: places.LastStart, line: tuple[str, ...], url: str) -> Started:
    log = log_file(last.places)
    command = [last.python, str(RUNNER), str(log), call.say("setup.window.title"), call.say("setup.window.close"), last.python, *line]
    window = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    # Some chat programs end everything they started when they close. ComfyUI is meant to stay.
    apart = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    process = None
    for flags in (window | apart, window):
        try:
            process = subprocess.Popen(command, cwd=last.folder, creationflags=flags, startupinfo=_minimised(), env=_clean())
            break
        except PermissionError:
            continue
        except OSError:
            break
    if process is None:
        raise Trouble("comfy_did_not_start", Repair("check_computer"), Repair("open_desk"), folder=last.folder)
    import psutil

    started = Started(url, process.pid, psutil.Process(process.pid).create_time())
    places.write(_NOTE, json.dumps(vars(started)))
    return started


def _minimised():
    if sys.platform != "win32":
        return None
    look = subprocess.STARTUPINFO()
    look.dwFlags, look.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 7
    return look


def _clean() -> dict[str, str]:
    """An AI program that starts us may point Python at its own packages."""
    return {name: value for name, value in os.environ.items() if name.upper() not in ("PYTHONHOME", "PYTHONPATH")}


def _line(here: places.Places, python: Path, arguments: tuple[str, ...], folder: Path) -> places.LastStart:
    return places.LastStart("http://127.0.0.1:8188", 0, str(python), arguments, str(folder), here)


def _quiet(arguments: tuple[str, ...]) -> tuple[str, ...]:
    kept = tuple(word for word in arguments if word != "--auto-launch")
    return kept if "--disable-auto-launch" in kept else (*kept, "--disable-auto-launch")


def _wished(known: tuple[str, ...]) -> tuple[str, ...]:
    """Such as `--lowvram`. ComfyUI's start line is remembered, so the wish counts from then on."""
    return tuple(word for word in os.environ.get("UNDERLIGHT_START_WITH", "").split() if word not in known)


def _with_port(line: tuple[str, ...], port: int) -> tuple[str, ...]:
    words = [word for word in line if not word.startswith("--port=")]
    if "--port" in words:
        at = words.index("--port")
        del words[at : at + 2]
    return (*words, "--port", str(port))
