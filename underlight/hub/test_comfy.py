"""What only a running ComfyUI can prove. Starts one of its own on the processor when UNDERLIGHT_COMFY names a ComfyUI folder:

    UNDERLIGHT_COMFY=D:/ComfyUI/ComfyUI python underlight/check.py hub
"""
import asyncio
import contextlib
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

from underlight.hub.comfy import Comfy
from underlight.hub.places import PACK, ForNow

COMFY = os.environ.get("UNDERLIGHT_COMFY", "")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Home:
    """A ComfyUI folder of its own with a copy of this pack in it."""

    def __init__(self, base: Path):
        self.base, self.pack = base, base / "custom_nodes" / "underlight"
        shutil.copytree(PACK, self.pack, ignore=shutil.ignore_patterns("__pycache__", ".state", "tests", "showcase", "docs"))
        (base / "custom_nodes" / "zz_trial").mkdir()
        shutil.copy(PACK / "hub" / "trial_nodes.py", base / "custom_nodes" / "zz_trial" / "__init__.py")
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        self.comfy, self.process = Comfy(f"http://127.0.0.1:{self.port}"), None
        self.environment = {**os.environ, "PYTHONUTF8": "1", "UNDERLIGHT_DEV": "1", "CUDA_VISIBLE_DEVICES": "-1", "HF_HUB_OFFLINE": "1", "BROWSER": f'"{sys.executable}" -c pass %s'}

    def open(self):
        with (self.base / "log.txt").open("ab") as log:
            self.process = subprocess.Popen(
                [sys.executable, "-B", "-s", str(Path(COMFY) / "main.py"), "--port", str(self.port), "--base-directory", str(self.base), "--database-url", "sqlite:///:memory:",
                 "--disable-auto-launch", "--cpu"], stdout=log, stderr=log, env=self.environment, creationflags=_NO_WINDOW, cwd=self.base)
        until = time.monotonic() + 120
        while not self.comfy.has_underlight():
            if time.monotonic() > until or self.process.poll() is not None:
                raise RuntimeError((self.base / "log.txt").read_text(encoding="utf-8", errors="replace")[-3000:])
            time.sleep(0.3)

    def kill(self):
        self.process.kill()
        self.process.wait()

    def do(self, operation, given=None, door="chat", **headers):
        return self.comfy.post(f"/underlight/do/{operation}", given or {}, timeout=90, headers={"X-Underlight-Door": door, **headers})

    def made(self, operation, given=None):
        return self.do(operation, given)["result"]

    def version(self, sheet, version=""):
        paper = self.do("read_sheet", {"sheet": sheet}, door="page")["result"]
        return next(v for v in paper["versions"] if v["id"] == (version or paper["now"]))

    def until(self, sheet, *states, version="", seconds=30):
        end = time.monotonic() + seconds
        while (found := self.version(sheet, version))["state"] not in states:
            if time.monotonic() > end:
                raise AssertionError(f"still {found['state']}, not {states}")
            time.sleep(0.05)
        return found


class Listener:
    """A page, or somebody who took our name: a websocket with the messages it got."""

    def __init__(self, port, name):
        self.heard, self._stop, self.open = [], threading.Event(), threading.Event()
        self._thread = threading.Thread(target=lambda: asyncio.run(self._listen(port, name)), daemon=True)
        self._thread.start()
        self.open.wait(10)

    async def _listen(self, port, name):
        import aiohttp

        async with aiohttp.ClientSession() as session, session.ws_connect(f"ws://127.0.0.1:{port}/ws?clientId={name}") as line:
            self.open.set()
            while not self._stop.is_set():
                try:
                    message = await line.receive(timeout=0.2)
                except asyncio.TimeoutError:
                    continue
                if message.type is aiohttp.WSMsgType.TEXT:
                    self.heard.append(json.loads(message.data))

    def close(self):
        self._stop.set()
        self._thread.join(10)
        return [message["data"] for message in self.heard if message["type"] == "underlight"]


@unittest.skipUnless(COMFY, "needs a ComfyUI: set UNDERLIGHT_COMFY")
class Running(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ForNow(prefix="underlight ")
        cls.addClassCleanup(folder.cleanup)
        cls.home = Home(Path(folder.name).resolve())
        cls.home.open()
        cls.addClassCleanup(lambda: cls.home.kill())

    def test_comfyui_is_killed_in_the_middle_of_a_drawing(self):
        sheet = self.home.made("trial_draw", {"seconds": 60})["sheet"]
        waiting = self.home.made("trial_draw", {"seconds": 0.2})["sheet"]
        self.home.until(sheet, "drawing")
        cut = []
        call = threading.Thread(target=lambda: cut.append(self.chat("wait", {"id": sheet})))
        call.start()
        time.sleep(1)
        self.home.kill()
        call.join(60)
        self.assertIn("REPAIR: open_desk()", cut[0])
        self.assertIn("comfy_not_running", self.chat("wait", {"id": sheet}))
        self.assertIn("a slow fox", self.chat("read_sheet", {"sheet": sheet}))
        self.home.open()
        for lost in (sheet, waiting):
            trouble = self.home.do("wait", {"id": lost})["trouble"]
            self.assertEqual((trouble["code"], trouble["repairs"][0]["do"]), ("drawing_lost", "draw_again"))
        repair = trouble["repairs"][0]
        self.assertTrue(self.home.do(repair["do"], repair["with"])["ok"])
        self.assertEqual(self.home.do("wait", {"id": waiting})["result"]["state"], "done")
        self.assertEqual(len(self.home.do("read_sheet", {"sheet": waiting}, door="page")["result"]["versions"]), 1)

    def test_the_chat_opens_a_closed_comfyui(self):
        self.home.kill()
        try:
            until = time.monotonic() + 120
            while "address:" not in (said := self.chat("open_desk", {})) and time.monotonic() < until:
                self.assertIn("NEXT: open_desk(", said)
            self.assertIn(f"{self.home.port}/underlight/", said)
            started = json.loads((self.home.pack / ".state" / "last_start.json").read_text(encoding="utf-8"))["pid"]
            self.assertNotEqual(started, self.home.process.pid)
            self.assertIn("trial_draw", {op["name"] for op in self.home.comfy.get("/underlight/operations")})
            os.kill(started, signal.SIGTERM)
        finally:
            time.sleep(1)
            self.home.open()

    def test_somebody_takes_our_place_on_the_websocket(self):
        sheet = self.home.made("trial_draw", {"seconds": 2})["sheet"]
        self.home.until(sheet, "drawing")
        thief = Listener(self.home.port, "underlight")
        self.assertEqual(self.home.until(sheet, "done", seconds=25)["pieces"][0]["facts"], {"seed": 0})
        thief.close()
        self.assertEqual(self.home.do("wait", {"id": self.home.made("trial_draw", {"seconds": 0.3})["sheet"]})["result"]["state"], "done")

    def test_stop_leaves_other_peoples_work_alone(self):
        ours, second = self.home.made("trial_draw", {"seconds": 40})["sheet"], self.home.made("trial_draw", {"seconds": 40})["sheet"]
        theirs = self.home.comfy.post("/prompt", {"client_id": "somebody", "prompt": {
            "paper": {"class_type": "EmptyImage", "inputs": {"width": 64, "height": 64, "batch_size": 1, "color": time.time_ns() % 0xFFFFFF}},
            "slow": {"class_type": "TrialSlow", "inputs": {"image": ["paper", 0], "seconds": 3, "ends": "well"}},
            "save": {"class_type": "PreviewImage", "inputs": {"images": ["slow", 0]}}}})["prompt_id"]
        self.home.until(ours, "drawing")
        self.assertEqual(self.home.made("stop", {"id": second})["stopped"], True)
        self.assertEqual((self.home.version(second)["state"], self.home.version(ours)["state"]), ("stopped", "drawing"))
        self.assertEqual(self.home.made("stop", {"id": ours})["stopped"], True)
        self.assertEqual(self.home.version(ours)["state"], "stopped")
        time.sleep(0.5)
        self.assertEqual(self.home.made("stop", {"id": ours})["stopped"], False)
        until = time.monotonic() + 20
        while theirs not in (history := self.home.comfy.get(f"/history/{theirs}")) and time.monotonic() < until:
            time.sleep(0.2)
        self.assertEqual(history[theirs]["status"]["status_str"], "success")

    def test_stop_during_a_step_that_hears_nothing(self):
        sheet = self.home.made("trial_draw", {"seconds": 16, "ends": "deaf"})["sheet"]
        until = time.monotonic() + 20
        while "the slow step ends deaf" not in (self.home.base / "log.txt").read_text(encoding="utf-8", errors="replace") and time.monotonic() < until:
            time.sleep(0.1)
        answer = self.home.do("stop", {"id": sheet})
        self.assertEqual((answer["result"]["stopped"], (answer["next"] or {}).get("do")), (False, "wait"), answer)
        self.assertEqual(self.home.do("wait", {"id": sheet})["result"]["state"], "stopped")

    def test_a_failure_while_drawing_says_where_and_why(self):
        sheet = self.home.made("trial_draw", {"seconds": 0.2, "ends": "badly"})["sheet"]
        trouble = self.home.do("wait", {"id": sheet})["trouble"]
        self.assertIn("mat1 and mat2", json.dumps(trouble))
        self.assertEqual(self.home.version(sheet)["state"], "failed")

    def test_two_pages_and_a_chat_on_one_sheet(self):
        first, second = Listener(self.home.port, "page one"), Listener(self.home.port, "page two")
        sheet = self.home.made("trial_draw", {"seconds": 0.5})["sheet"]
        hands = [threading.Thread(target=self.home.do, args=("trial_draw", {"seconds": 0.2, "sheet": sheet}, door)) for door in ("page", "page", "chat", "shell") for _ in range(3)]
        [hand.start() for hand in hands]
        [hand.join() for hand in hands]
        self.assertEqual(self.home.do("wait", {"id": sheet})["result"]["state"], "done")
        paper = self.home.do("read_sheet", {"sheet": sheet}, door="page")["result"]
        self.assertEqual({(v["id"], v["state"]) for v in paper["versions"]}, {(f"v{n}", "done") for n in range(1, 14)})
        self.assertEqual(len({v["picture"] for v in paper["versions"]}), 13)
        time.sleep(0.5)
        for heard in (first.close(), second.close()):
            last = [told["sheet"] for told in heard if told["kind"] == "sheet"][-1]
            self.assertEqual({v["state"] for v in last["versions"]}, {"done"})
            self.assertTrue({"preview", "progress"} <= {told["kind"] for told in heard})

    def test_the_unfinished_picture_can_be_watched(self):
        sheet = self.home.made("trial_draw", {"seconds": 2})["sheet"]
        until = time.monotonic() + 10
        while not (seen := self.home.comfy.bytes(f"/underlight/preview/{sheet}")) and time.monotonic() < until:
            time.sleep(0.1)
        self.assertEqual(seen[:2], b"\xff\xd8")
        self.home.do("wait", {"id": sheet})
        self.assertEqual(self.home.comfy.bytes(f"/underlight/preview/{sheet}"), b"")

    def test_several_pictures_in_one_version(self):
        sheet = self.home.made("trial_draw", {"seconds": 0.1, "pictures": 5})["sheet"]
        self.home.do("wait", {"id": sheet})
        looked = self.home.made("look", {"sheet": sheet})
        self.assertIn("5 pictures", looked["you_see"])
        self.assertLess(len(self.home.comfy.bytes(looked["pictures"][0]["path"])), 700_001)
        self.assertEqual(self.home.do("look", {"sheet": sheet, "number": 6})["trouble"]["code"], "unknown_picture")

    def test_a_picture_that_was_moved_away_is_drawn_again(self):
        sheet = self.home.made("trial_draw", {"seconds": 0.1})["sheet"]
        self.home.do("wait", {"id": sheet})
        (self.home.base / "output" / self.home.version(sheet)["picture"]).rename(self.home.base / "elsewhere.png")
        trouble = self.home.do("look", {"sheet": sheet})["trouble"]
        self.assertEqual(trouble["code"], "picture_gone")
        self.home.do(trouble["repairs"][0]["do"], trouble["repairs"][0]["with"])
        self.home.do("wait", {"id": sheet})
        self.assertTrue(self.home.do("look", {"sheet": sheet})["ok"])

    def test_only_the_person_says_yes(self):
        asked = self.home.do("trial_ask", {"size": 3})
        self.assertEqual(asked["next"]["do"], "wait")
        for door in ("chat", "shell"):
            self.assertEqual(self.home.do("answer_request", {"id": asked["result"]["asked"], "yes": True}, door=door)["trouble"]["code"], "unknown_operation")
        self.home.do("answer_request", {"id": asked["result"]["asked"], "yes": True}, door="page")
        self.assertEqual(self.home.do("wait", {"id": asked["result"]["asked"]})["result"], {"person_said": "yes", "fetched": 3})
        self.assertEqual(self.home.do("trial_ask", {"size": 1})["result"], {"fetched": 1})
        self.assertIn("fetched: 4", self.chat("trial_ask", {"size": 4}, says="accept"))
        self.assertIn("person_said: no", self.chat("trial_ask", {"size": 4}, says="decline"))
        self.assertIn("desk_is_empty", self.chat("trial_ask", {"size": 4, "fails": True}, says="accept"))

    def test_other_websites_are_turned_away(self):
        here = f"127.0.0.1:{self.home.port}"
        good = {"Host": here, "X-Underlight": "1", "Content-Type": "application/json"}
        self.assertEqual(self.ask("POST", "/underlight/do/list_sheets", good), 200)
        self.assertEqual(self.ask("POST", "/underlight/do/list_sheets", {**good, "Origin": f"http://{here}"}), 200)
        self.assertEqual(self.ask("POST", "/underlight/do/list_sheets", {**good, "Host": f"localhost:{self.home.port}"}), 200)
        for wrong in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:1"}, {"Host": f"evil.example:{self.home.port}", "Origin": f"http://evil.example:{self.home.port}"},
                      {"Host": f"evil.example:{self.home.port}"}, {"X-Underlight": "0"}):
            self.assertEqual(self.ask("POST", "/underlight/do/list_sheets", {**good, **wrong}), 403, wrong)
        for kind in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x"):
            self.assertEqual(self.ask("POST", "/underlight/do/list_sheets", {"Host": here, "Content-Type": kind, "Origin": f"http://{here}"}), 403, kind)
        for path in ("/underlight/", "/underlight/operations", "/underlight/texts/en", "/underlight/picture/test/word?for=ai"):
            self.assertEqual(self.ask("GET", path, {"Host": here}), 200, path)
            self.assertEqual(self.ask("GET", path, {"Host": "evil.example"}), 403, path)
        self.assertEqual(self.ask("OPTIONS", "/underlight/do/list_sheets", {"Host": here, "Origin": "https://evil.example", "Access-Control-Request-Headers": "x-underlight"}), 403)
        for body in (b"[1]", b"5", b'{"a": '):
            self.assertIn(self.ask("POST", "/underlight/do/list_sheets", good, body), (200, 400))

    def test_the_client_disappears_in_the_middle_of_a_call(self):
        sheet = self.home.made("trial_draw", {"seconds": 2})["sheet"]
        program = self.program()
        program.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"wait","arguments":{"id":"%s"}}}\n' % sheet.encode())
        program.stdin.flush()
        time.sleep(0.7)
        program.kill()
        program.communicate()
        self.assertEqual(self.home.do("wait", {"id": sheet})["result"]["state"], "done")

    def test_twenty_waits_do_not_stop_the_desk(self):
        sheet = self.home.made("trial_draw", {"seconds": 600})["sheet"]
        waits = [threading.Thread(target=self.home.do, args=("wait", {"id": sheet})) for _ in range(20)]
        [w.start() for w in waits]
        self.home.until(sheet, "drawing")
        self.home.do("read_sheet", {"sheet": sheet})
        self.home.comfy.get("/system_stats")
        self.assertTrue(all(w.is_alive() for w in waits), "the desk answered before one of them did")
        self.home.do("stop", {"id": sheet})
        [w.join() for w in waits]

    def ask(self, method, path, headers, body=b"{}"):
        line = http.client.HTTPConnection("127.0.0.1", self.home.port, timeout=10)
        line.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for name, value in headers.items():
            line.putheader(name, value)
        if method == "POST":
            line.putheader("Content-Length", str(len(body)))
        line.endheaders(body if method == "POST" else None)
        with contextlib.closing(line):
            return line.getresponse().status

    def program(self):
        return subprocess.Popen([sys.executable, "-B", str(self.home.pack / "cli.py"), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.home.environment, creationflags=_NO_WINDOW)

    def chat(self, tool, given, says=""):
        """One tool call through the chat door, with a person who answers every window the same way."""
        with self.program() as program:
            def say(**message):
                program.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
                program.stdin.flush()

            say(id=0, method="initialize", params={"protocolVersion": "2025-11-25", "capabilities": {"elicitation": {}} if says else {}, "clientInfo": {"name": "t"}})
            say(id=1, method="tools/call", params={"name": tool, "arguments": given})
            for line in program.stdout:
                message = json.loads(line)
                if message.get("method") == "elicitation/create":
                    say(id=message["id"], result={"action": says})
                elif message.get("id") == 1:
                    program.stdin.close()
                    return message["result"]["content"][0]["text"]
        raise AssertionError("no answer")



if __name__ == "__main__":
    unittest.main()
