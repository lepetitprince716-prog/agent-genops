import ast
import json
import string
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Annotated, Literal
from unittest import mock

from underlight.hub import jobs, operations, places, requests, sheets, tasks, texts
from underlight.hub.call import Answer, Call
from underlight.hub.troubles import Repair, Trouble

PACK = places.PACK


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.call = Call("en", "chat", places.Places(PACK, root, root / "user", root / "input", root / "output", {}), mock.Mock())

    def during(self, patch):
        patch.start()
        self.addCleanup(patch.stop)


class Texts(unittest.TestCase):
    def test_every_language_says_the_same_things_with_the_same_facts(self):
        def blanks(text):
            return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}

        english = texts.load("en")
        for language in texts.LANGUAGES[1:]:
            other = texts.load(language)
            self.assertEqual(set(english) ^ set(other), set(), language)
            for key, text in english.items():
                self.assertEqual(blanks(text), blanks(other[key]), f"{language} {key}")

    def test_every_trouble_and_repair_in_the_code_has_words(self):
        known = texts.load("en")
        for path in PACK.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Trouble" and node.args and isinstance(node.args[0], ast.Constant):
                    code = node.args[0].value
                    if path.name.startswith("test_") or path.parts[-2] == "machine":
                        continue
                    self.assertIn(f"trouble.{code}", known, path)
                    for repair in node.args[1:]:
                        if isinstance(repair, ast.Call) and isinstance(repair.args[0], ast.Constant):
                            self.assertIn(f"trouble.{code}.{repair.args[0].value}", known, path)

    def test_language_tags_find_the_nearest_language(self):
        for tag, language in {"zh-TW,zh;q=0.9": "zh-Hant", "zh_CN": "zh-Hans", "ja-JP": "ja", "pt-BR": "en", "ko": "ko", "": "en"}.items():
            self.assertEqual(texts.nearest(tag), language)


class Operations(Bench):
    def setUp(self):
        super().setUp()
        self.during(mock.patch.dict(operations._known, clear=True))

        @operations.operation(writes=True, asks=lambda call, size, **_: {"size": size} if size > 5 else None)
        def fetch(call, size: Annotated[int, "How much."], how: Literal["slow", "fast"] = "fast", more: dict = {}) -> Answer:
            """Fetch something."""
            return Answer({"size": size, "how": how, "more": more})

        self.during(mock.patch.dict(texts.load("en"), {"ask.fetch": "Fetch {size}?"}))

    def test_the_signature_becomes_the_schema(self):
        schema = operations.offered("chat")[0].schema
        self.assertEqual(schema["required"], ["size"])
        self.assertEqual(schema["properties"]["size"], {"type": "integer", "description": "How much."})
        self.assertEqual(schema["properties"]["how"], {"type": "string", "enum": ["slow", "fast"], "default": "fast"})

    def test_values_written_as_text_are_read(self):
        answer = operations.run("fetch", {"size": "3", "more": '{"a": 1}'}, self.call)
        self.assertEqual(answer["result"], {"size": 3, "how": "fast", "more": {"a": 1}})

    def test_wrong_calls_say_what_would_have_worked(self):
        for given, code in (({}, "argument_missing"), ({"size": "big"}, "wrong_argument"), ({"size": True}, "wrong_argument"),
                            ({"size": 1, "how": "medium"}, "not_a_choice"), ({"siz": 1}, "unknown_argument")):
            self.assertEqual(operations.run("fetch", given, self.call)["trouble"]["code"], code, given)
        self.assertIn("fetch", operations.run("fetsh", {}, self.call)["trouble"]["say"])

    def test_only_the_person_may_allow_what_asks(self):
        asked = operations.run("fetch", {"size": 9}, self.call)["result"]
        self.assertEqual(asked["question"], "Fetch 9?")
        self.assertEqual(requests.read(asked["asked"]).given, {"size": 9})
        page = Call("en", "page", self.call.places, self.call.comfy)
        self.assertEqual(operations.run("fetch", {"size": 9}, page)["result"]["size"], 9)
        self.assertEqual(operations.run("fetch", {"size": 2}, self.call)["result"]["size"], 2)

    def test_our_own_mistakes_are_told_and_not_raised(self):
        @operations.operation()
        def broken(call) -> Answer:
            """Break."""
            return Answer({"x": 1 / 0})

        with self.assertLogs("underlight", "ERROR"):
            self.assertEqual(operations.run("broken", {}, self.call)["trouble"]["code"], "our_fault")

    def test_a_closed_comfyui_offers_to_open_it(self):
        trouble = operations.run("fetch", {"size": 1}, Call("ja", "chat", self.call.places, None))["trouble"]
        self.assertEqual((trouble["code"], trouble["repairs"][0]["do"]), ("comfy_not_running", "open_desk"))


class Sheets(Bench):
    def test_versions_added_at_the_same_time_are_all_kept(self):
        paper = sheets.new(self.call, "a fox")
        threads = [threading.Thread(target=sheets.add, args=(self.call, paper.id), kwargs={"card": "c", "choice": "m"}) for _ in range(12)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual({v.id for v in sheets.read(self.call, paper.id).versions}, {f"v{n}" for n in range(1, 13)})

    def test_an_empty_id_means_the_sheet_last_worked_on(self):
        first, second = sheets.new(self.call, "one"), sheets.new(self.call, "two")
        time.sleep(0.02)
        sheets.add(self.call, first.id, card="c", choice="m")
        self.assertEqual(sheets.read(self.call).id, first.id)
        self.assertNotEqual(first.id, second.id)

    def test_an_id_cannot_leave_the_folder(self):
        with self.assertRaises(Trouble) as caught:
            sheets.read(self.call, "../../secret")
        self.assertEqual(caught.exception.code, "unknown_sheet")


class Jobs(Bench):
    def setUp(self):
        super().setUp()
        self.paper = sheets.new(self.call, "a fox")
        sheets.add(self.call, self.paper.id, card="c", choice="m")
        self.call.comfy.post.return_value = {"prompt_id": "p1"}
        jobs.start(self.call, {}, self.paper.id, "v1")

    def tell(self, kind, **data):
        jobs.hear({"type": kind, "data": {"prompt_id": "p1", **data}})

    def test_a_finished_picture_lands_on_its_sheet(self):
        self.tell("execution_start")
        self.tell("progress_state", nodes={"draw": {"value": 4, "max": 8}, "save": {"value": 1, "max": 1}})
        self.assertEqual(jobs.of(self.paper.id).share, 0.5)
        self.call.comfy.get.return_value = {"p1": {"outputs": {"save": {"images": [{"filename": "a.png", "subfolder": "underlight", "type": "output"}]}}}}
        self.tell("execution_success")
        version = sheets.read(self.call, self.paper.id).version()
        self.assertEqual((version.state, version.picture), ("done", "underlight/a.png"))
        self.assertIsNone(jobs.of(self.paper.id))

    def test_an_error_is_kept_with_its_node_and_wakes_the_waiting(self):
        threading.Timer(0.05, lambda: self.tell("execution_error", node_type="KSampler", exception_message="out of memory")).start()
        began = time.monotonic()
        self.assertIsNone(jobs.wait(self.paper.id, 5))
        self.assertLess(time.monotonic() - began, 2)
        version = sheets.read(self.call, self.paper.id).version()
        self.assertEqual(version.state, "failed")
        self.assertIn("KSampler", version.trouble["say"])

    def test_other_peoples_jobs_are_not_ours(self):
        jobs.hear({"type": "execution_error", "data": {"prompt_id": "somebody", "node_type": "X"}})
        self.assertEqual(sheets.read(self.call, self.paper.id).version().state, "waiting")


class Tasks(Bench):
    def test_progress_result_and_stop(self):
        go = threading.Event()

        def work(progress):
            progress.at(5, 10, file="a")
            go.wait(5)
            progress.at(6)
            return {"kept": 1}

        task = tasks.start(self.call, "download", work, total=10)
        tasks.stop(task.id)
        go.set()
        self.assertEqual(tasks.wait(task.id, 5).state, "stopped")
        done = tasks.wait(tasks.start(self.call, "download", work, total=10).id, 5)
        self.assertEqual((done.state, done.done, done.result, done.facts), ("done", 10, {"kept": 1}, {"file": "a"}))

    def test_a_trouble_ends_the_task_with_its_repairs(self):
        def work(progress):
            raise Trouble("comfy_not_running", Repair("open_desk"))

        self.assertEqual(tasks.wait(tasks.start(self.call, "repair", work).id, 5).trouble["repairs"][0]["do"], "open_desk")


class Doors(unittest.TestCase):
    def run_cli(self, *words, said=""):
        with tempfile.TemporaryDirectory() as away:
            return subprocess.run([sys.executable, "-B", str(PACK / "cli.py"), *words], input=said.encode(), capture_output=True, cwd=away, timeout=60)

    def test_the_terminal_lists_what_it_can_do(self):
        listed = self.run_cli()
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn(b"make --idea", listed.stdout)

    def test_the_chat_door_answers_line_by_line(self):
        said = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "clientInfo": {"name": "t"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "nope"},
        ]
        answers = [json.loads(line) for line in self.run_cli("mcp", said="\n".join(map(json.dumps, said)) + "\n").stdout.splitlines()]
        self.assertEqual([a["id"] for a in answers], [1, 2, 3])
        self.assertEqual(answers[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("make", [tool["name"] for tool in answers[1]["result"]["tools"]])
        self.assertEqual(answers[2]["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
