import ast
import errno
import json
import os
import subprocess
import sys
import string
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from unittest import mock

from underlight.cards.pretend import with_cards
from underlight.hub import guests, jobs, opening, operations, pictures, places, requests, settings, sheets, table, tasks, texts, watching
from underlight.hub.call import Answer, Call, Next, Talk
from underlight.hub.client import Desk, plain
from underlight.hub.troubles import Repair, Trouble

PACK = places.PACK


def written_out():
    """What follows a drawing in the background writes into the folder too."""
    for thread in threading.enumerate():
        if thread.name == "underlight after a drawing":
            thread.join(10)


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(written_out)
        root = Path(folder.name)
        self.call = Call("en", "chat", places.Places(PACK, root, root / "user", root / "input", root / "output", {}), mock.Mock())

    def during(self, patch):
        patch.start()
        self.addCleanup(patch.stop)


class PlainPython(unittest.TestCase):
    """The Python a person has before ComfyUI is there: 3.10 or newer, and nothing that has to be installed."""

    BARE = """
import runpy, sys
class Bare:
    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] not in {*sys.stdlib_module_names, "underlight"}:
            raise ModuleNotFoundError(name)
sys.meta_path.insert(0, Bare())
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""

    def test_the_terminal_answers_without_any_other_package(self):
        done = subprocess.run([sys.executable, "-B", "-c", self.BARE, str(places.PACK / "cli.py"), "help"], capture_output=True, timeout=120, env={**os.environ, "PYTHONUTF8": "1"})
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        for name in ("open_desk", "add_to_comfyui", "check_computer", *(["find_layers"] if (places.PACK / "drawings").is_dir() else [])):
            self.assertIn(name, done.stdout.decode("utf-8"))


@unittest.skipUnless(os.name == "nt", "elsewhere a file that is removed is gone")
class Folders(unittest.TestCase):
    READS, REMOVES, WITH_OTHERS, AS_IT_IS, GOES_WHEN_CLOSED = 0x80000000, 0x00010000, 7, 3, 0x04000000

    def test_a_file_that_windows_is_about_to_remove_does_not_end_the_work(self):
        import ctypes
        from ctypes import wintypes

        system = ctypes.WinDLL("kernel32")
        system.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        system.CreateFileW.restype = wintypes.HANDLE
        system.CloseHandle.argtypes = [wintypes.HANDLE]
        with places.ForNow() as folder:
            lock, other = Path(folder, "lockfile"), Path(folder, "other")
            lock.touch(), other.touch()
            held = system.CreateFileW(str(lock), self.READS, self.WITH_OTHERS, None, self.AS_IT_IS, 0, None)
            system.CloseHandle(system.CreateFileW(str(lock), self.READS | self.REMOVES, self.WITH_OTHERS, None, self.AS_IT_IS, self.GOES_WHEN_CLOSED, None))
            self.assertRaises(PermissionError, lock.unlink)
        self.assertFalse(other.exists())
        system.CloseHandle(held)
        Path(folder).rmdir()

    def test_a_folder_that_another_program_stands_in_does_not_end_the_work(self):
        with places.ForNow() as folder:
            inner, other = Path(folder, "inner"), Path(folder, "other")
            inner.mkdir(), other.touch()
            stands = subprocess.Popen([sys.executable, "-c", "print(1, flush=True); input()"], cwd=inner, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            stands.stdout.readline()
        self.assertFalse(other.exists())
        stands.communicate(b"\n")
        inner.rmdir(), Path(folder).rmdir()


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

    def test_no_word_is_written_twice_in_a_file(self):
        def once(pairs):
            keys = [key for key, _ in pairs]
            twice.update(key for key in keys if keys.count(key) > 1)
            return dict(pairs)

        for path in (one for one in PACK.rglob("*.json") if one.parent.name in ("texts", "known")):
            twice = set()
            json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=once)
            self.assertEqual(twice, set(), path)

    def test_every_trouble_and_repair_in_the_code_has_words(self):
        known = texts.load("en")
        for path in PACK.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Trouble" and node.args and isinstance(node.args[0], ast.Constant):
                    code = node.args[0].value
                    if path.name.startswith("test_") or path.parts[-2] == "machine":
                        continue
                    self.assertTrue(f"trouble.{code}" in known, f"{path}: no words for trouble.{code}")
                    for repair in node.args[1:]:
                        if isinstance(repair, ast.Call) and isinstance(repair.args[0], ast.Constant):
                            self.assertTrue(f"trouble.{code}.{repair.args[0].value}" in known, f"{path}: no words for trouble.{code}.{repair.args[0].value}")

    def test_language_tags_find_the_nearest_language(self):
        for tag, language in {"zh-TW,zh;q=0.9": "zh-Hant", "zh_CN": "zh-Hans", "ja-JP": "ja", "pt-BR": "en", "ko": "ko", "": "en"}.items():
            self.assertEqual(texts.nearest(tag), language)


class Facts(unittest.TestCase):
    def test_a_whole_number_is_said_whole(self):
        self.assertEqual([texts.worded("en", number) for number in (4343871.0, 3.5, "3.0")], [4343871, 3.5, "3.0"])
        self.assertNotIn(".", str(texts.worded("en", 4343871.0)))

    def test_a_fact_that_is_a_text_is_told_in_the_readers_language(self):
        kept = Trouble("our_fault", operation="draw", detail={"text": "desk.draw"}).told("en")
        self.assertIn(texts.load("en")["desk.draw"], kept["say"])
        self.assertIn(texts.load("ja")["desk.draw"], Trouble.again(kept).told("ja")["say"])


class Choices(Bench):
    def test_choices_that_cannot_be_read_just_now_are_not_written_over(self):
        settings.change(self.call, "desk", skin="paper")
        with mock.patch.object(settings, "opened", side_effect=PermissionError(13, "in use")):
            self.assertEqual(settings.read(self.call), {})
            with self.assertRaises(PermissionError):
                settings.change(self.call, "models", begun=["a"])
        self.assertEqual(settings.read(self.call), {"desk": {"skin": "paper"}})


class Operations(Bench):
    def setUp(self):
        super().setUp()
        self.every = {**operations._known}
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

    def test_a_place_written_as_four_numbers_in_a_list_is_read(self):
        field = {"type": "string"}
        self.assertEqual(operations._value("part", field, [0, 0.5, 1, 1]), "0,0.5,1,1")
        for wrong in ([], ["a"], [True, 1], [[0, 1]]):
            with self.assertRaises(Trouble):
                operations._value("part", field, wrong)

    def test_wrong_calls_say_what_would_have_worked(self):
        for given, code in (({}, "argument_missing"), ({"size": "big"}, "wrong_argument"), ({"size": True}, "wrong_argument"),
                            ({"size": 1, "how": "medium"}, "not_a_choice"), ({"siz": 1}, "unknown_argument")):
            self.assertEqual(operations.run("fetch", given, self.call)["trouble"]["code"], code, given)
        self.assertIn("fetch", operations.run("fetsh", {}, self.call)["trouble"]["say"])

    def test_a_sentence_holds_no_more_than_the_beginning_of_what_was_given(self):
        long = "a fox " * 50_000
        for name, given in ((long, {}), ("fetch", {long: 1}), ("fetch", {"size": 1, "how": long})):
            said = operations.run(name, given, self.call)["trouble"]["say"]
            self.assertIn("a fox a fox", said)
            self.assertLess(len(said), 500)

    def test_what_lies_inside_an_argument_is_checked_with_it(self):
        @operations.operation()
        def lay(call, files: list[str] = [], boxes: list[list[float]] = [], sizes: list[int] = [], lamps: list[dict] = [], share: float = 0, more: dict = {}) -> Answer:
            """Lay."""
            return Answer({"files": files, "boxes": boxes, "sizes": sizes, "lamps": lamps, "share": share, "more": more})

        box = [0.1, 0.2, 0.5, 1]
        for given, came in (
            ({"files": "a\0.png\ud83e"}, {"files": ["a.png\ufffd"]}), ({"files": '["a\\u0000", 2]'}, {"files": ["a", "2"]}), ({"more": {"a\0": ["\0b", float("nan"), 10**40]}}, {"more": {"a": ["b", None, None]}}),
            ({"boxes": box}, {"boxes": [box]}), ({"boxes": [box, box]}, {"boxes": [box, box]}), ({"sizes": 3}, {"sizes": [3]}), ({"lamps": {"x": 1}}, {"lamps": [{"x": 1}]}), ({"sizes": "", "share": "", "files": []}, {}),
        ):
            answer = operations.run("lay", given, self.call)
            self.assertEqual({name: value for name, value in answer["result"].items() if value}, came, given)
        for given, wanted in (({"files": ["a", None]}, "list of strings, not None"), ({"boxes": [[0.1, "x"]]}, "list of lists of numbers, not x"), ({"sizes": [1, "x"]}, "list of integers, not x"), ({"lamps": ["x"]}, "list of objects, not x"), ({"share": "[" * 5000}, "number, not [["), ({"share": "9" * 5000}, "number, not 99")):
            trouble = operations.run("lay", given, self.call)["trouble"]
            self.assertEqual(trouble["code"], "wrong_argument", given)
            self.assertIn(f"should be a {wanted}", trouble["say"])

    def test_only_the_person_may_allow_what_asks(self):
        asked = operations.run("fetch", {"size": 9}, self.call)["result"]
        self.assertEqual(asked["question"], "Fetch 9?")
        self.assertEqual(requests.read(asked["asked"]).given, {"size": 9})
        page = Call("en", "page", self.call.places, self.call.comfy)
        self.assertEqual(operations.run("fetch", {"size": 9}, page)["result"]["size"], 9)
        self.assertEqual(operations.run("fetch", {"size": 2}, self.call)["result"]["size"], 2)

    def test_asked_again_a_question_stays_one_and_tells_what_is_true_now(self):
        left = [9]
        self.during(mock.patch.dict(operations._known, fetch=replace(operations._known["fetch"], asks=lambda call, **_: {"size": left[0]})))
        first = operations.run("fetch", {"size": 9}, self.call)["result"]
        left[0] = 4
        again = operations.run("fetch", {"size": 9}, self.call)["result"]
        self.assertEqual((first["question"], again["question"], again["asked"]), ("Fetch 9?", "Fetch 4?", first["asked"]))
        self.assertEqual([request.told(self.call)["question"] for request in requests.waiting() if request.id == first["asked"]], ["Fetch 4?"])

    def test_two_calls_that_read_alike_are_one_question(self):
        first, more, other = (requests.file(self.call, "fetch", given, facts) for given, facts in (({"size": 9, "how": "fast"}, {"size": 9}), ({"size": 9, "more": {"a": 1}}, {"size": 9}), ({"size": 9, "how": "slow"}, {"size": 9})))
        self.addCleanup(requests.answer, first.id, False, self.fail)
        self.addCleanup(requests.answer, other.id, False, self.fail)
        self.assertEqual((more.id, more.given), (first.id, {"size": 9, "how": "fast", "more": {"a": 1}}))
        self.assertNotEqual(other.id, first.id)

    def test_a_terminal_gets_the_files_of_the_pictures(self):
        answer = {"ok": True, "result": {"pictures": [{"number": 4, "path": "/x", "file": "D:/shown/4.jpg"}, {"path": "/y"}]}, "next": None}
        self.assertIn("4: D:/shown/4.jpg", plain(answer))
        self.assertEqual(plain(answer, "chat"), "")

    def test_after_a_no_the_ai_is_told_not_to_ask_again(self):
        asked = operations.run("fetch", {"size": 9}, self.call)["result"]["asked"]
        requests.answer(asked, False, self.fail)
        told = table.wait(self.call, asked).result
        self.assertEqual(told["person_said"], "no")
        self.assertIn("Do not ask again", told["say"])

    def test_a_question_is_settled_once(self):
        asked = operations.run("fetch", {"size": 9}, self.call)["result"]["asked"]
        done = []
        wait = threading.Thread(target=lambda: done.append(requests.wait(asked, 5)))
        wait.start()
        requests.answer(asked, True, lambda request: {"ok": True, "result": request.given, "next": None})
        wait.join()
        self.assertEqual((done[0].state, done[0].answer["result"]), ("yes", {"size": 9}))
        with self.assertRaises(Trouble) as caught:
            requests.answer(asked, False, self.fail)
        self.assertEqual(caught.exception.code, "already_answered")

    def test_our_own_mistakes_are_told_and_not_raised(self):
        @operations.operation()
        def broken(call) -> Answer:
            """Break."""
            return Answer({"x": 1 / 0})

        with self.assertLogs("underlight", "ERROR"):
            self.assertEqual(operations.run("broken", {}, self.call)["trouble"]["code"], "our_fault")

    def test_what_is_not_in_a_piece_is_not_offered_and_a_program_with_few_parts_drops_nothing(self):
        trouble = Trouble("comfy_not_running", Repair("open_desk"))
        self.assertEqual(trouble.told("en")["repairs"], [])
        with mock.patch.object(operations, "_loaded", []):
            self.assertEqual([way["do"] for way in trouble.told("en")["repairs"]], ["open_desk"])

    def test_while_comfyui_is_closed_only_who_can_show_a_question_asks_one(self):
        self.during(mock.patch.dict(operations._known, fetch=replace(operations._known["fetch"], offline=True), open_desk=operations._known["fetch"], **{name: self.every[name] for name in ("wait", "answer_request")}))
        closed = replace(self.call, comfy=None)
        trouble = operations.run("fetch", {"size": 9, "more": {"a": 1}}, closed)["trouble"]
        self.assertEqual((trouble["code"], [way["do"] for way in trouble["repairs"]]), ("ask_on_the_desk", ["open_desk"]))
        self.assertIn('cli.py fetch --size 9 --more "{', trouble["details"])
        asked = operations.run("fetch", {"size": 9}, replace(closed, can_ask=True))["result"]["asked"]
        self.assertEqual(operations.run("wait", {"id": asked}, replace(closed, patience=0))["next"]["do"], "wait")
        operations.run("answer_request", {"id": asked, "yes": True}, replace(closed, door="page"))
        self.assertEqual(operations.run("wait", {"id": asked}, closed)["result"]["person_said"], "yes")
        self.assertEqual(operations.run("wait", {"id": "k7dq"}, closed)["trouble"]["code"], "comfy_not_running")

    def test_a_closed_comfyui_offers_to_open_it(self):
        self.during(mock.patch.dict(operations._known, open_desk=operations._known["fetch"]))
        trouble = operations.run("fetch", {"size": 1}, Call("ja", "chat", self.call.places, None))["trouble"]
        self.assertEqual((trouble["code"], trouble["repairs"][0]["do"]), ("comfy_not_running", "open_desk"))


class Asking(Bench):
    """An AI asks the person something, with pictures to choose from."""

    def setUp(self):
        super().setUp()
        self.during(mock.patch.object(watching, "in_front", lambda: watching.Page("", "", (), 0)))

    def test_with_no_page_open_the_question_is_asked_in_the_chat_and_waits_nowhere(self):
        with mock.patch.object(watching, "in_front", lambda: None):
            answer = operations.run("ask_person", {"question": "Which?", "choices": [{"words": "a"}]}, replace(self.call, ai="Claude"))
        self.assertEqual((answer["result"]["asked"], answer["next"]), (False, None))
        self.assertFalse([one for one in requests.waiting() if one.facts == {"question": "Which?"}])

    def test_an_ai_that_goes_on_without_the_answer_takes_its_question_back(self):
        asked = self.ask(question="Which way?")
        call = replace(self.call, ai="Claude")
        operations.run("read_sheet", {}, call), operations.run("stop", {}, call)
        self.assertEqual(requests.read(asked).state, "asked")
        operations.run("draw_again", {}, call)
        self.assertEqual(requests.read(asked).state, "asked", "nothing came of it")
        paper = sheets.new(self.call, "one")
        sheets.add(self.call, paper.id, card="c", choice="m")
        with mock.patch.object(jobs, "again"):
            operations.run("draw_again", {}, call)
        self.assertEqual(requests.read(asked).state, "no")

    def test_a_question_belongs_to_the_chat_that_asked_it_and_not_to_every_chat_of_its_program(self):
        one, other = (replace(self.call, ai="Claude", who=who) for who in ("one", "other"))
        asked = operations.run("ask_person", {"question": "Which sky?"}, one)["result"]["asked"]
        paper = sheets.new(self.call, "one")
        sheets.add(self.call, paper.id, card="c", choice="m")
        with mock.patch.object(jobs, "again"):
            operations.run("draw_again", {}, other)
            self.assertEqual(requests.read(asked).state, "asked", "somebody else goes on without the answer")
            self.assertIsNone(requests.open_of(other))
            operations.run("draw_again", {}, one)
        self.assertEqual(requests.read(asked).state, "no")

    def ask(self, **given):
        answer = operations.run("ask_person", {"question": "Which {one}?", **given}, replace(self.call, ai="Claude"))
        self.assertTrue(answer["ok"], answer)
        return answer["result"]["asked"]

    def answer(self, asked, **given):
        return operations.run("answer_request", {"id": asked, **given}, replace(self.call, door="page"))

    def test_the_choice_of_the_person_is_the_answer(self):
        paper = sheets.new(self.call, "a poster")
        version = sheets.add(self.call, paper.id, card="c", choice="d")
        asked = self.ask(choices=[{"words": "Upright", "sheet": paper.id}, {"words": "Small on top"}])
        page = next(one for one in operations.run("list_requests", {}, replace(self.call, door="page"))["result"]["requests"] if one["id"] == asked)
        self.assertEqual((page["question"], page["who"], page["choices"]), ("Which {one}?", "Claude", [{"words": "Upright", "sheet": paper.id, "version": version.id}, {"words": "Small on top", "sheet": "", "version": ""}]))
        self.assertEqual(self.answer(asked, choice=3)["trouble"]["code"], "not_a_choice")
        self.assertTrue(self.answer(asked, choice=1)["ok"])
        self.assertEqual(table.wait(self.call, asked).result["person_said"], {"chose": 1, "words": "Upright", "sheet": paper.id, "version": version.id})
        self.assertEqual(self.answer(asked, choice=2)["trouble"]["code"], "already_answered")

    def test_the_person_may_write_something_else_or_nothing(self):
        asked = self.ask(question="Which?", choices=[{"words": "one"}])
        self.answer(asked, words="neither, blue")
        self.assertEqual(table.wait(self.call, asked).result["person_said"], {"wrote": "neither, blue"})
        asked = self.ask(question="And now?")
        self.answer(asked, yes=False)
        self.assertEqual(table.wait(self.call, asked).result["person_said"], "nothing")

    def test_a_picture_that_is_not_there_is_not_offered(self):
        self.assertFalse(operations.run("ask_person", {"question": "Which?", "choices": [{"words": "a", "sheet": "zzzz"}]}, self.call)["ok"])


class Watching(Bench):
    """What the person has before their eyes, for an AI that is only told that something does not work."""

    def setUp(self):
        super().setUp()
        self.open = {"p1": 1}
        self.during(mock.patch.dict(sys.modules, server=mock.Mock(PromptServer=mock.Mock(instance=mock.Mock(sockets=self.open)))))
        self.during(mock.patch.dict(watching._pages, clear=True))
        self.call = replace(self.call, comfy=mock.Mock(url="http://127.0.0.1:1"))
        self.page = replace(self.call, door="page")
        self.paper = sheets.new(self.call, "a lighthouse")
        self.other = sheets.new(self.call, "something newer")

    def shows(self, **given):
        self.assertTrue(operations.run("page_shows", {"page": "p1", "sheet": self.paper.id, **given}, self.page)["ok"])

    def test_the_sheet_on_the_page_with_its_trouble_and_its_button_comes_first(self):
        self.shows(says="res_6s is not here.", buttons=[{"do": "make", "with": {"sheet": self.paper.id, "settings": {"sampler": "euler"}}, "say": "Use euler"}])
        answer = operations.run("read_sheet", {}, self.call)
        self.assertEqual(answer["result"]["sheet"], self.paper.id)
        first = next(iter(answer["result"].values()))
        for part in ("a lighthouse", "res_6s is not here.", "Use euler"):
            self.assertIn(part, first)
        self.assertEqual((answer["next"]["do"], answer["next"]["with"]["settings"]), ("make", {"sampler": "euler"}))
        self.assertNotIn("the_person_sees", operations.run("read_sheet", {"sheet": self.other.id}, self.call)["result"], "another sheet was asked for")

    def test_no_second_page_is_opened_beside_one_that_shows_the_sheet(self):
        self.shows()
        self.call.comfy.post.side_effect = lambda path, given, **_: operations.run(path.rpartition("/")[2], given, self.page)
        with mock.patch.object(opening, "webbrowser") as browser:
            for sheet, opened in ((self.paper.id, 0), ("", 0), (self.other.id, 1)):
                opening.open_desk(self.call, sheet)
                self.assertEqual(browser.open.call_count, opened, sheet)
            self.open.clear()
            opening.open_desk(self.call, self.paper.id)
            self.assertEqual(browser.open.call_count, 2)

    def test_a_page_that_was_closed_shows_nothing_any_more(self):
        self.shows()
        self.assertEqual(watching.address(self.call), {})
        self.open.clear()
        self.assertIsNone(watching.in_front())
        self.assertIn("http://127.0.0.1:1/underlight/", watching.address(self.call)["for_the_person"])


class Guests(Bench):
    def setUp(self):
        super().setUp()
        self.told = []
        self.during(mock.patch.object(guests, "_now", None))
        self.during(mock.patch.object(guests.events, "tell", lambda kind, **facts: self.told.append((facts["who"], facts["doing"])) if kind == "at_work" else None))
        self.during(mock.patch.object(guests, "QUIET", 30))
        self.claude = replace(self.call, ai="Claude")

    @with_cards("light")
    def test_an_ai_is_at_work_until_it_is_quiet(self):
        paper = sheets.new(self.call, "a fox")
        sheets.add(self.call, paper.id, card="light", choice="lamp")
        operations.run("make", {"idea": "a fox", "card": "no such card"}, self.claude)
        operations.run("look", {"sheet": "test"}, self.claude)
        guests.comes(self.claude, "make", {"sheet": paper.id})
        guests.comes(self.claude, "wait", {})
        self.assertEqual(self.told, [("Claude", {"text": "hub.doing.make"}), ("Claude", None), ("Claude", {"text": "hub.doing.look"}), ("Claude", {"text": "card.light.doing"})], "a call that was refused is over")
        self.assertEqual(guests.told(self.call), {"who": "Claude", "doing": {"text": "card.light.doing"}, "listens": ""})
        self.during(mock.patch.object(guests, "QUIET", 0.3))
        with guests._changed:
            guests._changed.notify_all()
        until = time.monotonic() + 10
        while len(self.told) < 5 and time.monotonic() < until:
            time.sleep(0.02)
        self.assertEqual(self.told[4:], [("Claude", None)])
        self.assertEqual(guests.told(self.call), {"who": "Claude", "doing": None, "listens": ""})

    def test_a_drawing_that_is_over_ends_what_the_ai_does(self):
        going = threading.Event()
        self.during(mock.patch.object(guests.jobs, "wait", lambda sheet, seconds: going.wait(10) and None))
        guests.comes(self.claude, "draw_again", {"sheet": "k7fp"})
        guests.made("draw_again", "k7fp")
        guests.comes(self.claude, "wait", {})
        time.sleep(0.1)
        self.assertEqual(self.told, [("Claude", {"text": "hub.doing.draw_again"})])
        going.set()
        until = time.monotonic() + 10
        while len(self.told) < 2 and time.monotonic() < until:
            time.sleep(0.02)
        self.assertEqual(self.told[1:], [("Claude", None)])

    def test_the_person_and_a_call_that_only_reads_are_no_guests(self):
        operations.run("look", {"sheet": "test"}, replace(self.call, door="page"))
        operations.run("list_models", {}, self.claude)
        self.assertEqual(self.told, [])


class Opening(Bench):
    def opened(self, **given):
        with mock.patch("webbrowser.open") as browser:
            answer = opening.open_desk(replace(self.call, comfy=mock.Mock(url="http://127.0.0.1:8188")), **given)
        return answer.result, [call.args[0] for call in browser.call_args_list]

    def test_an_ai_with_a_pane_of_its_own_gets_the_address_and_no_window_opens(self):
        desk, workflow = "http://127.0.0.1:8188/underlight/#k7fp", "http://127.0.0.1:8188/?underlight=k7fp"
        ran = self.call.say("hub.ran_already")
        self.assertEqual(self.opened(sheet="k7fp", beside=True), ({"open_in_your_pane": desk, "comfyui": ran, "as_a_workflow": workflow}, []))
        self.assertEqual(self.opened(sheet="k7fp"), ({"address": desk, "page": self.call.say("hub.opened"), "comfyui": ran, "as_a_workflow": workflow}, [desk]))

    def test_a_browser_that_does_not_open_is_not_said_to_have_opened(self):
        with mock.patch("webbrowser.open", return_value=False):
            answer = opening.open_desk(replace(self.call, comfy=mock.Mock(url="http://127.0.0.1:8188")), sheet="k7fp")
        self.assertIn("Give the person the address", answer.result["page"])

    def test_without_a_name_the_workflow_is_the_sheet_last_worked_on(self):
        self.assertEqual(self.opened()[0]["as_a_workflow"], "http://127.0.0.1:8188/")
        paper = sheets.new(self.call, "a lighthouse")
        self.assertEqual(self.opened()[0]["as_a_workflow"], f"http://127.0.0.1:8188/?underlight={paper.id}")


class WhereItIsAnswered(Bench):
    PAGES = {"hub": "page.desk", "training": "page.training"}

    def test_a_question_names_the_page_it_waits_on(self):
        self.during(mock.patch.dict(operations._known))
        for part, page in self.PAGES.items():
            if not texts.has(page):
                continue

            @operations.operation(writes=True, asks=lambda call: {})
            def trial(call: Call) -> Answer:
                """Try."""

            operations._known["trial"].function.__module__ = f"underlight.{part}.trial"
            for language in texts.LANGUAGES:
                call = replace(self.call, language=language, patience=0)
                known = texts.load(language)
                request = mock.Mock(id="r-1", do="trial", state="asked", choices=None, told=lambda call: {"id": "r-1", "question": "?", "for_person": "?"})
                with mock.patch.object(operations.requests, "file", return_value=request), mock.patch.object(table.requests, "wait", return_value=request):
                    said = [operations.run("trial", {}, call)["next"]["say"], table.wait(call, "r-1").next.say]
                for sentence in said:
                    self.assertIn(known[page], sentence, language)
                    self.assertEqual([other for other in self.PAGES.values() if other in known and known[other] in sentence], [page], language)
            operations._known.pop("trial")


class Kept(Bench):
    """The files the desk keeps for the person."""

    def setUp(self):
        super().setUp()
        self.file = self.call.places.data / "notes.json"
        places.write(self.file, '{"n": 1}')
        places.write(self.file, '{"n": 2}')

    def lies(self):
        return {path.name: path.read_text(encoding="utf-8") for path in self.file.parent.iterdir()}

    def test_a_file_is_written_whole_or_stays_as_it_was_and_nothing_is_left_beside_it(self):
        before = self.lies()
        self.assertEqual(before, {"notes.json": '{"n": 2}', "notes.json.before": '{"n": 1}'})
        self.during(mock.patch.object(places.time, "sleep"))
        for name, error in (("fsync", OSError(errno.ENOSPC, "no room")), ("replace", PermissionError(errno.EACCES, "held"))):
            with mock.patch.object(places.os, name, side_effect=error), self.assertRaises(OSError):
                places.write(self.file, '{"n": 3}')
            self.assertEqual(self.lies(), before, name)
        with mock.patch.object(places.shutil, "copy2", side_effect=OSError(errno.ENOSPC, "no room")), self.assertRaises(OSError):
            places.write(self.file, '{"n": 3}')
        self.assertEqual(self.lies(), before, "the one before it could not be kept")

    def test_a_full_drive_and_a_file_that_is_held_are_told_as_that(self):
        self.during(mock.patch.dict(operations._known))
        self.during(mock.patch.object(places.time, "sleep"))

        @operations.operation(offline=True)
        def note(call) -> Answer:
            """Note."""
            places.write(self.file, "{}")
            return Answer({})

        for name, error, code in (("fsync", OSError(errno.ENOSPC, "no room"), "drive_full"), ("replace", PermissionError(errno.EACCES, "held", "a", None, "b"), "file_held")):
            with mock.patch.object(places.os, name, side_effect=error), self.assertLogs("underlight", "ERROR"):
                trouble = operations.run("note", {}, self.call)["trouble"]
            self.assertEqual(trouble["code"], code)
        self.assertEqual(trouble["facts"], {"file": "notes.json", "folder": str(self.file.parent)})


class Sheets(Bench):
    def test_versions_added_at_the_same_time_are_all_kept(self):
        paper = sheets.new(self.call, "a fox")
        threads = [threading.Thread(target=sheets.add, args=(self.call, paper.id), kwargs={"card": "c", "choice": "m"}) for _ in range(12)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual({v.id for v in sheets.read(self.call, paper.id).versions}, {f"v{n}" for n in range(1, 13)})

    def test_an_older_version_lies_on_top_for_the_call_that_names_it_and_for_nobody_else(self):
        paper = sheets.new(self.call, "one")
        for _ in range(3):
            sheets.add(self.call, paper.id, card="c", choice="m")
        self.assertEqual([sheets.read(self.call, name).now for name in (f"{paper.id}/v1", "/v2", paper.id)], ["v1", "v2", "v3"])
        with self.assertRaises(Trouble) as caught:
            sheets.read(self.call, f"{paper.id}/v7")
        self.assertEqual(caught.exception.code, "unknown_version")
        answer = operations.run("read_sheet", {"sheet": paper.id, "version": "v2"}, self.call)
        self.assertEqual(answer["result"]["on_top"]["id"], "v2")
        self.assertEqual(sheets.read(self.call, paper.id).now, "v3")

    def test_an_empty_id_means_the_sheet_last_worked_on(self):
        first, second = sheets.new(self.call, "one"), sheets.new(self.call, "two")
        time.sleep(0.02)
        sheets.add(self.call, first.id, card="c", choice="m")
        self.assertEqual(sheets.read(self.call).id, first.id)
        self.assertNotEqual(first.id, second.id)

    def test_each_conversation_has_its_own_last_sheet_until_the_person_takes_another(self):
        mine, theirs, other = (sheets.new(replace(self.call, door="chat"), name).id for name in ("mine", "theirs", "other"))
        now = time.monotonic()
        me, them, new = (replace(self.call, door="chat", talk=talk) for talk in (Talk(mine, now), Talk(theirs, now), Talk()))
        with mock.patch.object(sheets, "_by_hand", Talk()):
            sheets.add(them, other, card="c", choice="m")
            self.assertEqual([sheets.read(call).id for call in (me, them, new)], [mine, theirs, other])
            sheets.add(replace(self.call, door="page"), other, card="c", choice="m")
            self.assertEqual([sheets.read(call).id for call in (me, them, new)], [other] * 3)
            self.assertEqual(sheets.read(replace(me, talk=Talk(mine, time.monotonic() + 1))).id, mine)
            self.assertEqual(sheets.read(replace(me, talk=Talk(mine, sheets._by_hand.at))).id, other, "at the same tick of the clock the person counts")
        self.assertEqual(sheets.read(replace(me, talk=Talk("gone", time.monotonic() + 1))).id, other)

    def test_a_conversation_tells_the_desk_which_sheet_it_was_on(self):
        desk, told = Desk("chat"), []
        comfy = mock.Mock(post=lambda path, given, timeout, headers: told.append(headers) or {"ok": True, "result": {"sheet": "abcd"}, "next": None})
        with mock.patch.object(Desk, "running", return_value=comfy):
            [desk.do("look", {}) for _ in range(2)]
        self.assertNotIn("X-Underlight-Talk", told[0])
        heard = Talk.heard(told[1]["X-Underlight-Talk"])
        self.assertEqual(heard.sheet, "abcd")
        self.assertAlmostEqual(heard.at, time.monotonic(), delta=5)
        self.assertEqual([Talk.heard(told) for told in ("", "../x 1", "abcd soon")], [Talk()] * 3)

    def test_readers_and_writers_do_not_get_in_each_others_way(self):
        paper = sheets.new(self.call, "a fox")
        sheets.add(self.call, paper.id, card="c", choice="m")
        wrong = []

        def busy(act):
            try:
                for n in range(40):
                    act(n)
            except Exception as error:
                wrong.append(error)

        acts = [lambda n: sheets.change(self.call, paper.id, "v1", seconds=n), lambda n: sheets.read(self.call, paper.id), lambda n: sheets.recent(self.call)]
        threads = [threading.Thread(target=busy, args=(act,)) for act in acts * 3]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(wrong, [])

    def test_a_damaged_file_costs_one_change_at_most(self):
        paper = sheets.new(self.call, "a fox")
        sheets.add(self.call, paper.id, card="c", choice="m")
        sheets.change(self.call, paper.id, "v1", state="done")
        path = self.call.places.data / "sheets" / f"{paper.id}.json"
        for damage in (b"", b"\x00" * 200, path.read_bytes()[:120], b"\xff\xfe{"):
            path.write_bytes(damage)
            self.assertEqual([v.id for v in sheets.read(self.call, paper.id).versions], ["v1"], damage[:10])
            self.assertEqual(sheets.recent(self.call)[0].id, paper.id)
        path.write_bytes(b"[]")
        path.with_name(path.name + ".before").write_bytes(b"")
        with self.assertRaises(Trouble) as caught:
            sheets.read(self.call, paper.id)
        self.assertEqual(caught.exception.code, "sheet_damaged")
        self.assertEqual(sheets.recent(self.call), [])

    def test_a_sheet_from_before_and_one_from_later_both_open(self):
        folder = self.call.places.data / "sheets"
        folder.mkdir(parents=True)
        old = {"id": "bbbb", "title": "old", "now": "v1", "versions": [{"id": "v1", "card": "c", "choice": "m", "touched": [], "state": "done", "picture": "underlight/a.png"}]}
        new = {**old, "id": "cccc", "smell": 1, "versions": [{**old["versions"][0], "weight": 3, "pieces": [{"file": "x.glb", "kind": "model", "bones": 4}]}]}
        for sheet in (old, new):
            (folder / f"{sheet['id']}.json").write_text(json.dumps(sheet), encoding="utf-8")
        self.assertEqual([p.file for p in sheets.read(self.call, "bbbb").version().pieces], ["underlight/a.png"])
        self.assertEqual(sheets.read(self.call, "cccc").version().pieces, (sheets.Piece("x.glb", "model"),))

    def test_an_id_cannot_leave_the_folder(self):
        with self.assertRaises(Trouble) as caught:
            sheets.read(self.call, "../../secret")
        self.assertEqual(caught.exception.code, "unknown_sheet")


class Words(Bench):
    """People know a sheet by its title. Its number is for the AI and the terminal."""

    def test_no_language_shows_a_person_the_number_of_a_sheet_or_a_task(self):
        page = replace(self.call, door="page")
        paper = sheets.new(self.call, "a fox at night")
        sheets.add(self.call, paper.id, card="c", choice="m", state="drawing", trouble={"code": "drawing_lost", "facts": {"sheet": paper.id, "version": "v1"}, "repairs": []})
        paper = sheets.read(self.call, paper.id)
        found = [jobs.lost_trouble(paper, "v1")]
        for act in (lambda: pictures.path_of(page, paper.id), lambda: pictures.path_of(page, paper.id, "", 9), lambda: jobs.again(page, paper.id, "v1"), lambda: paper.version("v7"),
                    lambda: sheets.read(page, "zzzz"), lambda: tasks.read("t-123456"), lambda: requests.read("r-123456")):
            with self.assertRaises(Trouble) as caught:
                act()
            found.append(caught.exception)
        sheets.change(self.call, paper.id, "v1", state="done")
        with self.assertRaises(Trouble) as caught:
            pictures.path_of(page, paper.id)
        found.append(caught.exception)
        for language in texts.LANGUAGES:
            said = [trouble.told(language)["say"] for trouble in found]
            self.assertNotRegex(" ".join(said), rf"{paper.id}|zzzz|[tr]-123456", language)
            self.assertGreaterEqual(sum("a fox at night" in line for line in said), 7, said)
            self.assertIn("a fox at night", paper.told(language)["versions"][0]["trouble"]["say"])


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

    def test_long_work_is_told_in_minutes_so_that_nobody_waits_without_a_word(self):
        began = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        for done, said in ((0, "It is still going."), (25, "about 15 minutes"), (99, "It is still going.")):
            with mock.patch.dict(tasks._tasks, {"t-1": tasks.Task("t-1", "download", done=done, total=100, made_at=began)}):
                self.assertIn(said, table.wait(replace(self.call, patience=0), "t-1").next.say)

    def test_what_comes_after_a_task_is_told_by_whoever_waits_for_it(self):
        for error, code in ((PermissionError(13, "no", "D:/there/a.part"), "file_held"), (OSError(28, "no"), "drive_full"), (OSError(5, "no"), "our_fault")):
            def work(_progress, error=error):
                raise error

            self.assertEqual(tasks.wait(tasks.start(self.call, "download", work).id, 5).trouble["code"], code)
        task = tasks.start(self.call, "fit_pack", lambda progress: {"pack": "a", "next": Next("restart_comfyui", {}, "Restart it.")})
        answer = operations.run("wait", {"id": task.id}, replace(self.call, door="chat", comfy=mock.Mock()))
        self.assertEqual((answer["result"]["pack"], "next" in answer["result"], answer["next"]), ("a", False, {"do": "restart_comfyui", "with": {}, "say": "Restart it."}))

    def test_a_trouble_ends_the_task_with_its_repairs(self):
        def work(progress):
            raise Trouble("comfy_not_running", Repair("open_desk"))

        self.assertEqual(tasks.wait(tasks.start(self.call, "repair", work).id, 5).trouble["repairs"][0]["do"], "open_desk")


if __name__ == "__main__":
    unittest.main()
