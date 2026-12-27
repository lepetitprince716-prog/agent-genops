from __future__ import annotations

import contextlib
import json
import os
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from underlight.hub import Call, Trouble, comfy, places
from underlight.hub.client import Desk
from underlight.machine import ComfyInstall, ModelTotals, Unknown
from underlight.setup import operations, placing, start_file, starting

SETUP = Path(__file__).parent
WINDOWS = SETUP / "windows"
LANGUAGES = ("en", "zh-Hans", "zh-Hant", "ja", "ko")


def comfyui(folder: Path, version: str = "0.49.0", portable: bool = True) -> Path:
    code = folder / "ComfyUI" if portable else folder
    for name in ("comfy", "custom_nodes", "models", "user", "app"):
        (code / name).mkdir(parents=True)
    for name in ("main.py", "nodes.py", "execution.py", "folder_paths.py"):
        (code / name).write_text("")
    (code / "comfyui_version.py").write_text(f'__version__ = "{version}"\n')
    if portable:
        (folder / "python_embeded").mkdir()
        (folder / "python_embeded" / "python.exe").write_text("")
    return code


def pack(folder: Path, mark: str = "new") -> Path:
    folder.mkdir(parents=True)
    (folder / "pyproject.toml").write_text(f'name = "{placing.FOLDER}"\nrequires-comfyui = ">=0.49.0"\n')
    (folder / "mark.txt").write_text(mark)
    return folder


def everything(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


class InAFolder(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory(prefix="underlight 画桌 ")
        self.addCleanup(holder.cleanup)
        self.home = Path(holder.name).resolve()


class Placing(InAFolder):
    def test_adds_one_folder_and_touches_nothing_else(self):
        root = self.home / "portable"
        code = comfyui(root)
        source = pack(self.home / "source")
        (source / ".state").mkdir()
        (source / ".state" / "start.json").write_text("of another ComfyUI")
        before = everything(root)
        placing.put_in(placing.comfyui_in(str(root)), source)
        after = everything(root)
        added = {name: after.pop(name) for name in list(after) if name.startswith(f"ComfyUI/custom_nodes/{placing.FOLDER}/")}
        self.assertEqual(before, after)
        self.assertEqual({name.rsplit("/", 1)[1] for name in added}, {"pyproject.toml", "mark.txt"})
        self.assertEqual([placing.FOLDER], os.listdir(code / "custom_nodes"))

    def test_finds_comfyui_from_the_folder_around_it_and_from_inside(self):
        root = self.home / "portable"
        code = comfyui(root)
        for given in (root, code, code / "custom_nodes"):
            self.assertEqual(placing.comfyui_in(str(given)).nodes, code / "custom_nodes", given)
        new = comfyui(self.home / "chosen" / "ComfyUI_windows_portable")
        self.assertEqual(placing.comfyui_in(str(self.home / "chosen")).nodes, new / "custom_nodes")
        for wrong in (self.home, self.home / "nowhere"):
            with self.assertRaises(Trouble) as caught:
                placing.comfyui_in(str(wrong))
            self.assertEqual("not_a_comfyui", caught.exception.code)

    def test_what_an_old_desktop_app_left_on_a_drive_is_no_comfyui(self):
        drive = Path(self.home.anchor)
        gone = ComfyInstall("desktop_legacy", str(drive), Unknown("gone"), Unknown("gone"), Unknown("gone"), Unknown("gone"), (), ModelTotals(0, 0, True), (), ())
        there = replace(gone, code_folder=str(self.home))
        kept = Path.is_dir
        with mock.patch.object(Path, "is_dir", lambda path: path.parent == drive and path.name in ("custom_nodes", "models", "user") or kept(path)):
            for found, listed in ((gone, []), (there, [str(drive)])):
                with mock.patch.object(placing, "comfy_installs", return_value=(found,)), mock.patch.object(operations, "comfy_installs", return_value=(found,)):
                    self.assertEqual(listed, [one["folder"] for one in operations.list_comfyui(None).result["comfyui"]])
                    if not listed:
                        with self.assertRaises(Trouble) as caught:
                            placing.comfyui_in(str(drive))
                        self.assertEqual("not_a_comfyui", caught.exception.code)

    def test_the_data_folder_of_a_desktop_app_is_one(self):
        for name in ("custom_nodes", "models", "user"):
            (self.home / "data" / name).mkdir(parents=True)
        self.assertEqual(self.home / "data" / "custom_nodes", placing.comfyui_in(str(self.home / "data")).nodes)

    def test_a_newer_one_moves_the_older_aside_and_keeps_what_it_remembered(self):
        code = comfyui(self.home / "git", portable=False)
        there = pack(code / "custom_nodes" / placing.FOLDER, "old")
        (there / ".state").mkdir()
        (there / ".state" / "start.json").write_text("kept")
        before = placing.put_in(placing.comfyui_in(str(code)), pack(self.home / "source"))
        self.assertEqual("new", (there / "mark.txt").read_text())
        self.assertEqual("kept", (there / ".state" / "start.json").read_text())
        self.assertEqual("old", (before / "mark.txt").read_text())
        self.assertRegex(before.name, rf"^{placing.FOLDER}\.\d{{4}}-\d\d-\d\d\.disabled$")

    @unittest.skipUnless(find_spec("psutil"), "needs psutil, which comes with ComfyUI")
    def test_a_comfyui_that_runs_since_before_is_closed_first_and_its_own_address_is_told(self):
        code = comfyui(self.home / "git", portable=False)
        place = placing.comfyui_in(str(code))
        pack(place.pack)
        (place.pack / "setup").mkdir()
        came = (place.pack / "setup").stat().st_ctime
        for began, first in ((0, False), (came - 100, True), (came + 100, False)):
            with mock.patch.object(starting, "began_at", return_value=began):
                self.assertEqual(first, operations._began_before(place), began)
        self.assertEqual("http://127.0.0.1:8188", operations._address(place))
        (place.pack / ".state").mkdir()
        (place.pack / ".state" / "last_start.json").write_text('{"url": "http://127.0.0.1:8189"}')
        self.assertEqual("http://127.0.0.1:8189", operations._address(place))

    def test_the_same_one_again_changes_nothing(self):
        code = comfyui(self.home / "git", portable=False)
        source = pack(self.home / "source")
        for _ in range(2):
            self.assertIsNone(placing.put_in(placing.comfyui_in(str(code)), source))
        self.assertEqual([placing.FOLDER], os.listdir(code / "custom_nodes"))

    def test_add_ons_beside_the_pack_come_along_and_a_folder_of_that_name_in_comfyui_does_not(self):
        code = comfyui(self.home / "git", portable=False)
        source = pack(self.home / "source" / "underlight")
        addon = self.home / "source" / "addons" / "something"
        addon.mkdir(parents=True)
        (addon / "addon.json").write_text("{}")
        for _ in range(2):
            self.assertIsNone(placing.put_in(placing.comfyui_in(str(code)), source))
        there = code / "custom_nodes" / placing.FOLDER
        self.assertTrue((there / "extras" / "something" / "addon.json").is_file())
        (code / "custom_nodes" / "addons").mkdir()
        self.assertIsNone(placing.put_in(placing.comfyui_in(str(code)), there))
        (addon / "addon.json").write_text('{"for": "us"}')
        self.assertIsNotNone(placing.put_in(placing.comfyui_in(str(code)), source))

    def test_leaves_what_is_not_ours(self):
        code = comfyui(self.home / "git", portable=False)
        there = code / "custom_nodes" / placing.FOLDER
        pack(there)
        (there / ".git").mkdir()
        with self.assertRaises(Trouble) as caught:
            placing.put_in(placing.comfyui_in(str(code)), pack(self.home / "source"))
        self.assertEqual("folder_is_taken", caught.exception.code)

    def test_an_old_comfyui_is_refused_before_anything_is_written(self):
        code = comfyui(self.home / "git", "0.42.1", portable=False)
        before = everything(code)
        with self.assertRaises(Trouble) as caught:
            placing.put_in(placing.comfyui_in(str(code)), pack(self.home / "source"))
        self.assertEqual("comfyui_too_old", caught.exception.code)
        self.assertEqual(before, everything(code))

    def test_a_large_file_that_somebody_laid_into_the_pack_is_not_copied(self):
        code = comfyui(self.home / "git", portable=False)
        source = pack(self.home / "source")
        with (source / "ComfyUI_windows_portable_nvidia.7z").open("wb") as archive:
            archive.truncate(60_000_000)
        placing.put_in(placing.comfyui_in(str(code)), source)
        self.assertEqual({"pyproject.toml", "mark.txt"}, set(everything(code / "custom_nodes" / placing.FOLDER)))
        self.assertIsNone(placing.put_in(placing.comfyui_in(str(code)), source), "nor does it make the pack another one")

    def test_nothing_of_ours_is_as_large_as_what_is_left_out(self):
        for folder in (places.PACK, places.PACK.parent / "addons"):
            for path in folder.rglob("*"):
                if path.is_file() and not {".state", "node_modules"} & {*path.parts}:
                    self.assertLess(path.stat().st_size, placing.TOO_LARGE, path)

    def test_an_open_comfyui_is_told_at_once_and_nothing_is_touched(self):
        code = comfyui(self.home / "git", portable=False)
        there = pack(code / "custom_nodes" / placing.FOLDER, "old")
        note = there / ".state" / "last_start.json"
        note.parent.mkdir()
        note.write_text(json.dumps({"pid": os.getpid()}))
        before, call = everything(code), Call("en", "page", places.guessed(), None)
        with mock.patch.object(places, "PACK", there), mock.patch.object(operations, "disconnect_every") as disconnected:
            for act in (lambda: placing.put_in(placing.comfyui_in(str(code)), pack(self.home / "source")), lambda: operations.remove_underlight(call)):
                began = time.monotonic()
                with self.assertRaises(Trouble) as caught:
                    act()
                self.assertEqual("comfyui_open", caught.exception.code)
                self.assertLess(time.monotonic() - began, 10)
            disconnected.assert_not_called()
        self.assertEqual(before, everything(code))
        os.utime(note, (1, 1))
        self.assertFalse(starting.is_open(there), "the number belongs to a program that began later")

    @unittest.skipUnless(find_spec("psutil"), "needs psutil, which comes with ComfyUI")
    def test_a_port_is_only_named_when_it_is_known(self):
        code = comfyui(self.home / "git", portable=False)
        ours, call = pack(self.home / "zip" / "underlight"), Call("en", "page", places.guessed(), None)
        with mock.patch.object(places, "PACK", ours):
            told = operations.add_to_comfyui(call, str(code)).result["then"]
            self.assertNotRegex(told, r":\d")
            self.assertIn("/underlight/", told)
            note = code / "custom_nodes" / placing.FOLDER / ".state" / "last_start.json"
            note.parent.mkdir()
            note.write_text('{"url": "http://127.0.0.1:8327", "pid": 0}')
            self.assertIn("http://127.0.0.1:8327/underlight/", operations.add_to_comfyui(call, str(code)).result["then"])

    def test_setting_aside_twice_a_day(self):
        names = {placing.aside(pack(self.home / placing.FOLDER)).name for _ in range(3)}
        self.assertEqual(3, len(names))


class Speaking(InAFolder):
    def test_the_desk_begins_in_the_language_the_installer_was_given_and_keeps_the_one_chosen_there(self):
        code, ours = comfyui(self.home), pack(self.home / "zip" / "underlight")
        chosen = code / "user" / "underlight" / "settings.json"
        call = Call("en", "page", places.guessed(), None)
        with mock.patch.object(places, "PACK", ours):
            operations.add_to_comfyui(call, str(self.home), speaks="en-GB")
            self.assertEqual("en", json.loads(chosen.read_text(encoding="utf-8"))["desk"]["language"])
            operations.add_to_comfyui(call, str(self.home), speaks="ko")
        self.assertEqual("en", json.loads(chosen.read_text(encoding="utf-8"))["desk"]["language"])


class StartFile(InAFolder):
    def setUp(self) -> None:
        super().setUp()
        comfyui(self.home / "portable")
        self.found = placing.comfyui_in(str(self.home / "portable"))
        self.links = self.home / "桌面"
        self.links.mkdir()

    def test_every_code_page_reads_the_start_file(self):
        start = start_file.write(self.found, "Open the desk", None)[0]
        raw = start.read_bytes()
        raw.decode("ascii")
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertIn(rb'"%~dp0portable\python_embeded\python.exe"', raw)
        self.assertNotIn(self.home.name.encode(), raw)

    @unittest.skipUnless(sys.platform == "win32", "shortcuts are a Windows thing")
    def test_the_shortcut_leads_to_the_start_file(self):
        start, link = start_file.write(self.found, "打开画桌", self.links)
        # Explorer's own reader. The one of WScript.Shell loses letters that the system's old code page lacks.
        script = (
            "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $folder = (New-Object -ComObject Shell.Application).NameSpace((Split-Path $env:LINK)); "
            "$s = $folder.ParseName((Split-Path -Leaf $env:LINK)).GetLink; $s.Path; $s.Description"
        )
        said = subprocess.run(["powershell", "-NoProfile", "-Command", script], env={**os.environ, "LINK": str(link)}, capture_output=True).stdout.decode("utf-8").splitlines()
        self.assertEqual([str(start), "打开画桌"], said)

    @unittest.skipUnless(sys.platform == "win32", "shortcuts are a Windows thing")
    def test_a_shortcut_to_another_underlight_is_not_ours(self):
        ours = start_file.write(self.found, "Open the desk", self.links)
        noted = {"setup": {"made": [str(path) for path in ours]}}
        with mock.patch.object(start_file.settings, "read", return_value=noted):
            self.assertEqual(ours, start_file.made(None))
            (self.home / "second").mkdir()
            comfyui(self.home / "second" / "portable")
            start_file.write(placing.comfyui_in(str(self.home / "second" / "portable")), "Open the desk", self.links)
            self.assertEqual(ours[:1], start_file.made(None))


class Starting(InAFolder):
    def test_a_taken_port_moves_on(self):
        import socket

        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            taken = other.getsockname()[1]
            self.assertGreater(starting.free_port("127.0.0.1", taken), taken)

    def test_the_persons_start_line_stays_except_port_and_browser(self):
        line = starting._with_port(starting._quiet(("-s", "main.py", "--auto-launch", "--port", "8188", "--lowvram", "--listen")), 8190)
        self.assertEqual(("-s", "main.py", "--lowvram", "--listen", "--disable-auto-launch", "--port", "8190"), line)
        self.assertEqual(("main.py", "--disable-auto-launch", "--port", "8190"), starting._with_port(("main.py", "--port=8188", "--disable-auto-launch"), 8190))

    def test_the_first_start_line_is_the_one_of_the_portable(self):
        code = comfyui(self.home / "portable")
        here = places.Places(code / "custom_nodes" / placing.FOLDER, code, code / "user", code / "input", code / "output", {})
        with mock.patch.object(places, "guessed", return_value=here):
            last = starting.first_time(None)
        self.assertEqual(("-s", r"ComfyUI\main.py", "--windows-standalone-build"), last.arguments)
        self.assertEqual(str(self.home / "portable"), last.folder)

    @unittest.skipUnless(find_spec("psutil"), "needs psutil, which comes with ComfyUI")
    def test_a_note_about_another_process_is_not_ours(self):
        import psutil

        me = psutil.Process()
        self.assertTrue(starting.alive(starting.Started("", me.pid, me.create_time())))
        self.assertFalse(starting.alive(starting.Started("", me.pid, me.create_time() - 100)))


class Runner(InAFolder):
    def test_keeps_the_log_and_starts_again_when_asked(self):
        log = self.home / "user" / "comfyui.log"
        child = self.home / "child.py"
        child.write_text(
            "import pathlib, sys\nseen = pathlib.Path(sys.argv[1] + '.seen')\nprint('画图', flush=True)\n"
            "if not seen.exists():\n    seen.touch(); pathlib.Path(sys.argv[1] + '.again').touch()\nelse:\n    print('second'); sys.exit(3)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(SETUP / "run_comfyui.py"), str(log), "title", "sentence", sys.executable, str(child), str(log)], capture_output=True, timeout=60)
        self.assertEqual(3, done.returncode)
        kept = log.read_bytes().decode("utf-8").replace("\r\n", "\n")
        self.assertRegex(kept, r"\A\[Underlight\] process \d+\n画图\nsecond\n\n\[Underlight\] ended 3\n\Z")
        self.assertEqual((starting.window(log).left, starting.window(Path(f"{log}.before")).left), (3, 0))
        self.assertEqual(2, done.stdout.count(b"sentence"))
        self.assertFalse(Path(str(log) + ".again").exists())


ENGINE = """
import socket, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
port, wait = int(sys.argv[1]), float(sys.argv[2])
def compute():
    while True: sum(range(10000))
class Slow(BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(wait)
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    def log_message(self, *_): pass
print("To see the GUI go to: http://127.0.0.1:%d" % port)
print(sys.stdin.read(), flush=True)
door = HTTPServer(("127.0.0.1", port), Slow)
door.serve_forever() if wait > 0 else time.sleep(600) if wait == 0 else compute()
"""
# Python writes the path of the file it runs; HOME stands for the folder of this ComfyUI.
CRY = 'Fatal Python error: Aborted\n\nStack (most recent call first):\n  File "HOME", line 464 in prompt_worker_loop\n  File "asyncio\\runners.py", line 196 in run\n  File "HOME", line 363 in prompt_worker\n  File "threading.py", line 1015 in _bootstrap\n\nExtension modules: numpy.random (total: 1)\n'


class Port(unittest.TestCase):
    def test_the_old_port_is_free_again_at_once_although_a_page_was_connected(self):
        with socket.socket() as door:
            if os.name != "nt":
                # as ComfyUI's own server does
                door.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            door.bind(("127.0.0.1", 0))
            door.listen()
            port = door.getsockname()[1]
            self.assertNotEqual(port, starting.free_port("127.0.0.1", port))
            page = socket.create_connection(("127.0.0.1", port))
            door.accept()[0].close()
        page.close()
        self.assertEqual(port, starting.free_port("127.0.0.1", port))


@unittest.skipIf(sys.platform == "win32", "there ComfyUI has a window of its own")
class ByItself(InAFolder):
    def test_comfyui_holds_nothing_of_whoever_started_it_and_goes_on_without_them(self):
        (self.home / "main.py").write_text("import os, time\nwindow = os.getppid()\nprint('loading', flush=True)\nwhile os.getppid() == window: time.sleep(0.05)\n", encoding="utf-8")
        here = places.Places(self.home, self.home, self.home / "user", self.home, self.home, {})
        last = places.LastStart("http://127.0.0.1:1", 0, sys.executable, (), str(self.home), here)
        clock = mock.Mock(Process=lambda pid: mock.Mock(create_time=lambda: 1.0))
        answer, pipe = os.pipe()
        own = os.dup(1)
        self.addCleanup(os.close, answer)
        with mock.patch.dict(sys.modules, psutil=clock), mock.patch.object(starting, "_NOTE", self.home / "starting.json"), mock.patch.object(subprocess, "Popen", side_effect=subprocess.Popen) as begun:
            os.dup2(pipe, 1)
            try:
                started = starting._launch(Call("en", "shell", here, None), last, ("main.py",), last.url)
            finally:
                os.dup2(own, 1)
                os.close(own)
                os.close(pipe)
        self.addCleanup(lambda: (os.kill(started.pid, signal.SIGKILL), os.waitpid(started.pid, 0)))
        self.assertTrue(select.select([answer], [], [], 20)[0], "an AI program waits for the end of the answer for as long as ComfyUI runs")
        self.assertEqual(b"", os.read(answer, 1000), "what ComfyUI says is no part of the answer")
        self.assertTrue(begun.call_args.kwargs["start_new_session"], "a terminal that closes ends what belongs to it")
        until = time.monotonic() + 20
        while not (seen := starting.window(starting.log_file(here))) or "loading" not in seen.text:
            self.assertLess(time.monotonic(), until)
            time.sleep(0.05)


@unittest.skipUnless(find_spec("psutil"), "needs psutil, which comes with ComfyUI")
class BrokenDown(InAFolder):
    def engine(self, says: str, wait: float = 0) -> places.LastStart:
        """A program called main.py in our window: it takes calls and answers after `wait` seconds. 0: never, below 0: never, and it calculates."""
        import psutil

        says = says.replace("HOME", str(self.home / "main.py"))
        (self.home / "main.py").write_text(ENGINE, encoding="utf-8")
        here = places.Places(self.home, self.home, self.home / "user", self.home, self.home, {})
        port, log = starting.free_port("127.0.0.1", 18700), starting.log_file(here)
        window = subprocess.Popen([sys.executable, str(SETUP / "run_comfyui.py"), str(log), "t", "s", sys.executable, str(self.home / "main.py"), str(port), str(wait)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        whole = psutil.Process(window.pid)
        window.stdin.write(says.encode("utf-8"))
        window.stdin.close()
        said = says.replace("\x1b[32m", "").replace("\x1b[0m", "").strip()
        self.addCleanup(lambda: (self.end(whole), window.wait(20)))
        until = time.monotonic() + 30
        while not (seen := starting.window(log)) or said not in seen.text.replace("\r", ""):
            self.assertLess(time.monotonic(), until)
            time.sleep(0.05)

        self.addCleanup(lambda: psutil.pid_exists(self.pid) and self.end(psutil.Process(self.pid)))
        self.window, self.pid = window, seen.process
        last = places.LastStart(f"http://127.0.0.1:{port}", self.pid, sys.executable, (), str(self.home), here)
        note = self.home / "starting.json"
        note.write_text(json.dumps({"url": last.url, "pid": window.pid, "began": whole.create_time()}))
        for what in (mock.patch.object(starting, "_NOTE", note), mock.patch.object(places, "last_start", lambda: last)):
            what.start()
            self.addCleanup(what.stop)
        return last

    def end(self, process) -> None:
        import psutil

        with contextlib.suppress(psutil.NoSuchProcess):
            several = [*process.children(recursive=True), process]
            for one in several:
                with contextlib.suppress(psutil.NoSuchProcess):
                    one.kill()
            psutil.wait_procs(several, 20)

    def stays(self, last: places.LastStart) -> None:
        import psutil

        self.assertIsNone(starting.broken_down(last))
        starting.end_broken(last)
        self.assertTrue(psutil.pid_exists(self.pid))
        self.assertEqual(self.window.pid, starting.begin(None).pid)

    def test_one_that_broke_down_and_stays_is_told_and_ended_with_its_window(self):
        import psutil

        last = self.engine(" 20%|##        | 4/20 [00:09<00:36,  2.29s/it]" + CRY)
        with self.assertRaises(Trouble) as told:
            starting.begin(None)
        self.assertEqual("comfy_broke_and_stays", told.exception.code)
        starting.end_broken(last)
        self.assertFalse(psutil.pid_exists(self.pid))
        self.assertIsNone(starting.ours())
        self.assertIsNone(starting.broken_down(last))

    def test_one_that_only_does_not_answer_is_left_alone(self):
        self.stays(self.engine("loading a large model"))

    def test_whoever_asks_a_busy_one_hears_so_at_once_through_every_door(self):
        self.engine("loading a large model")
        for door in ("chat", "shell"):
            for name, given in (("check_computer", {}), ("open_desk", {}), ("list_cards", {}), ("wait", {"id": "s"}), ("wait", {"id": "r-1"})):
                with self.subTest(door=door, name=name):
                    with mock.patch.object(comfy._direct, "open", side_effect=comfy._direct.open) as asked, mock.patch.object(time, "sleep", side_effect=time.sleep) as slept:
                        answer = Desk(door).do(name, given)
                    self.assertLess(sum(call.kwargs["timeout"] for call in asked.call_args_list) + sum(call.args[0] for call in slept.call_args_list), 3, "so long it waits for an answer that never comes")
                    self.assertEqual("comfy_is_busy", answer["trouble"]["code"])
                    self.assertEqual((name, given) if name == "wait" else ("check_computer", {}), (answer["trouble"]["repairs"][0]["do"], answer["trouble"]["repairs"][0]["with"]))

    def test_a_silent_program_at_the_address_of_a_closed_comfyui_is_not_comfyui(self):
        last = self.engine("another program")
        with mock.patch.object(places, "last_start", lambda: replace(last, pid=4194000)):
            self.assertIsNone(Desk("chat").running())
        with mock.patch.object(places, "last_start", lambda: replace(last, noted=1.0)):
            self.assertIsNone(Desk("chat").running(), "the number belongs to a program that began later")

    def test_the_desk_does_not_wait_for_one_that_broke_down(self):
        self.engine(CRY)
        self.assertIsNone(Desk("chat").running())

    def test_one_that_answers_slowly_is_left_alone_whatever_stands_in_its_window(self):
        self.stays(self.engine(CRY, wait=1.2))

    def test_the_cry_of_a_program_that_comfyui_started_is_not_its_own(self):
        import psutil

        for cry in (
            CRY.replace("HOME", "C:\\tools\\worker.py").replace("prompt_worker", "main"),
            CRY.replace("HOME", "C:\\tools\\main.py"),
            "Fatal Python error: Aborted\n",
            "Fatal Python error: Aborted\n\nStack (most recent call first):\n  <no Python frame>\n",
            CRY.replace("Stack (", "Current thread 0x00007f3a (").replace("Fatal", "a copy of ComfyUI's program broke down\nFatal"),
        ):
            with self.subTest(cry):
                self.stays(self.engine(cry))
                # The next one writes into the same file.
                self.end(psutil.Process(self.window.pid))
                self.window.wait(20)
                starting.log_file(places.last_start().places).unlink()

    def test_one_that_still_works_has_not_broken_down_whatever_stands_in_its_window(self):
        self.stays(self.engine(CRY, wait=-1))

    def test_a_bar_that_goes_on_is_a_sign_of_life(self):
        self.stays(self.engine(CRY + " 20%|##        | 4/20 [00:09<00:36,  2.29s/it]\n"))

    def test_windows_may_keep_the_start_line_of_a_dying_program_to_itself(self):
        import psutil

        last = self.engine(CRY)
        with mock.patch.object(psutil.Process, "cmdline", side_effect=psutil.AccessDenied):
            self.assertEqual(self.pid, starting.broken_down(last).pid)

    def test_one_that_goes_on_speaking_has_not_broken_down(self):
        self.stays(self.engine(CRY + "\x1b[32m[INFO]\x1b[0m got prompt\n"))

    def test_a_number_that_another_program_has_now_is_never_ended(self):
        last = self.engine(CRY)
        log = starting.log_file(last.places)
        other = Path(f"{log}.other")
        other.write_bytes(log.read_bytes().replace(b"process %d" % self.pid, b"process %d" % os.getpid()))
        with mock.patch.object(starting, "log_file", return_value=other):
            self.assertIsNone(starting.broken_down(last))

    def test_when_windows_does_not_let_go_it_is_said(self):
        import psutil

        last = self.engine(CRY)
        with mock.patch.object(psutil.Process, "kill", side_effect=psutil.AccessDenied), self.assertRaises(Trouble) as told:
            starting.end_broken(last)
        self.assertEqual("comfy_does_not_leave", told.exception.code)


class Words(unittest.TestCase):
    texts = {language: json.loads((SETUP / "texts" / f"{language}.json").read_text(encoding="utf-8")) for language in LANGUAGES}

    def test_every_language_says_everything_with_the_same_facts(self):
        for language, texts in self.texts.items():
            self.assertEqual(self.texts["en"].keys(), texts.keys(), language)
            for key, text in texts.items():
                self.assertEqual(set(re.findall(r"{(\w+)}", self.texts["en"][key])), set(re.findall(r"{(\w+)}", text)), (language, key))

    def test_what_can_be_said_on_every_system_names_none(self):
        """Only the installer is for Windows alone, and its words do not begin like these."""
        for part in ("connect", "hub", "setup"):
            for language in LANGUAGES:
                said = json.loads((places.PACK / part / "texts" / f"{language}.json").read_text(encoding="utf-8"))
                self.assertEqual([], [key for key, text in said.items() if key.startswith("trouble.") and "Windows" in text], (part, language))

    def test_the_installer_only_uses_words_that_exist(self):
        for script in WINDOWS.glob("*.ps1"):
            code = script.read_text(encoding="utf-8")
            used = set(re.findall(r"Say '([\w.]+)'", code)) | {f"setup.trouble.{code_}" for code_ in re.findall(r"Stop-With '(\w+)'", code)} | {f"setup.step.{step}" for step in re.findall(r"Start-Step '(\w+)'", code)}
            self.assertEqual(set(), {key for key in used if key not in self.texts["en"]}, script.name)


IN_REPOSITORY = placing.FOLDER == placing.WHOLE and (places.PACK.parent / ".claude-plugin").is_dir()
PAGES = [f"docs/sketchiii/README{language}.md" for language in ("", ".zh-CN", ".zh-TW", ".ja", ".ko")]


class Unpacked(unittest.TestCase):
    """What lies on the computer of somebody who took the zip and let Windows extract it."""

    HOME = "/".join(["C:", "Users", "Somebody With A Rather Long Name", "Downloads"])

    def test_every_path_is_short_enough_for_windows(self):
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=places.PACK.parent, capture_output=True)
        if listed.returncode:
            self.skipTest("not in the repository")
        # "Extract all" makes a folder of the zip's name, and the zip holds one of that name too
        around = f"{self.HOME}/agent-genops-main/agent-genops-main/"
        pack = r"\ComfyUI_windows_portable\ComfyUI\custom_nodes\underlight-sketchiii.new.disabled" + "\\"
        for name in filter(None, listed.stdout.decode("utf-8").split("\0")):
            self.assertLess(len(around + name), 250, name)
            if name.startswith("underlight/"):
                self.assertLess(73 + len(pack + name.removeprefix("underlight/")), 250, name)

    @unittest.skipUnless(placing.FOLDER == placing.WHOLE, "only in the whole pack")
    def test_the_pages_name_files_that_are_there(self):
        repo = places.PACK.parent
        named = {page: re.findall(r"underlight\\[\w\\.]+", (repo / page).read_text(encoding="utf-8")) for page in (*(PAGES if IN_REPOSITORY else ()), "underlight/INSTALL.md")}
        for page, paths in named.items():
            self.assertTrue(paths, page)
            for path in paths:
                self.assertTrue((repo / path.replace("\\", "/")).exists(), (page, path))
        self.assertTrue((WINDOWS / "Install.bat").is_file())
        self.assertIn("$(Join-Path $script:Pack 'INSTALL.md')", (WINDOWS / "window.ps1").read_text(encoding="utf-8"))
        self.assertTrue((places.PACK / "INSTALL.md").is_file())

    @unittest.skipUnless(IN_REPOSITORY, "only in the repository")
    def test_what_changing_a_picture_adds_is_named_where_the_disk_space_is(self):
        listed = json.loads((places.PACK / "models" / "models.json").read_text(encoding="utf-8"))
        needed = next(bundle for bundle in listed["bundles"] if bundle["id"] == "klein-4b")["files"]
        size = f"{sum(file['bytes'] for file in listed['files'] if file['id'] in needed) / 1e9:.1f}"
        for page in PAGES:
            line = next(line for line in (places.PACK.parent / page).read_text(encoding="utf-8").splitlines() if line.startswith("- ") and "MOSS-Image Turbo" in line)
            self.assertRegex(line, rf"{size} ?GB.*MOSS-Image Turbo", page)

    @unittest.skipUnless(placing.FOLDER == placing.WHOLE, "only in the whole pack")
    def test_the_first_page_leads_to_files_that_are_there_in_both_zips(self):
        from underlight.setup import build_zip

        def named(page: str) -> list[str]:
            return [path for path in re.findall(r'href="([^"]+)"', page) if not path.startswith(("#", "https:"))]

        page = (WINDOWS / "Read first.html").read_text(encoding="utf-8")
        self.assertEqual(11, len(named(page)), "the typefaces, and in each language INSTALL.md and the folder")
        for path in named(page):
            self.assertTrue((WINDOWS / path).exists(), path)
        self.assertEqual(5, page.count(r"underlight\setup\windows"))
        self.assertEqual(places.PACK, (WINDOWS / "../..").resolve())
        other = build_zip.first_page()
        for path in named(other):
            top, _, inside = path.partition("/")
            self.assertEqual(placing.WHOLE, top)
            self.assertTrue((places.PACK / inside).exists(), path)
        self.assertEqual(5, other.count(rf"{placing.WHOLE}\setup\windows"))

    def test_only_one_file_is_called_install_when_windows_hides_the_endings(self):
        self.assertEqual(["Install.bat"], [path.name for path in WINDOWS.iterdir() if path.stem.lower() == "install"])


class Scripts(unittest.TestCase):
    def test_the_first_models_are_as_large_as_the_list_says(self):
        first = json.loads((places.PACK / "setup" / "engine.json").read_text(encoding="utf-8"))["first_models"]
        listed = json.loads((places.PACK / "models" / "models.json").read_text(encoding="utf-8"))
        size = {file["id"]: file["bytes"] for file in listed["files"]}
        for one in first.values():
            bundle = next(bundle for bundle in listed["bundles"] if bundle["id"] == one["id"])
            self.assertEqual(one["bytes"], sum(size[file] for file in bundle["files"]), one["id"])

    def test_windows_powershell_reads_them_in_any_code_page(self):
        for script in WINDOWS.glob("*.ps1"):
            script.read_bytes().decode("ascii")

    @unittest.skipUnless(sys.platform == "win32", "needs Windows PowerShell")
    def test_powershell(self):
        try:
            done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(WINDOWS / "test_install.ps1")], capture_output=True, timeout=180)
        except subprocess.TimeoutExpired as late:
            self.fail(f"still not done after {late.timeout} s. Until then:\n" + b"".join(filter(None, (late.stdout, late.stderr))).decode("utf-8", "replace"))
        self.assertEqual(0, done.returncode, done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace"))


if __name__ == "__main__":
    unittest.main()
