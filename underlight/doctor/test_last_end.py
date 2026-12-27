import json
import os
import subprocess
import sys
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.doctor import at_work, diary, last_end
from underlight.doctor.around import Around
from underlight.doctor.faults import _card, _pack
from underlight.doctor.stage import Stage
from underlight.hub import jobs, operations, places, sheets
from underlight.hub.comfy import Refused
from underlight.hub.troubles import Trouble
from underlight.setup import starting

CAPTURED = Path(__file__).with_name("samples").joinpath("card_full_then_aborted.log").read_text(encoding="utf-8")
ERROR, CRY = CAPTURED.split("Prompt executed in")[0], CAPTURED[CAPTURED.index("Fatal Python error"):]
CARD = {"en": "memory was full", "zh-Hans": "显存满了", "zh-Hant": "顯示記憶體滿了", "ja": "ビデオメモリがいっぱい", "ko": "그래픽 메모리가 가득"}
ENDS = {"answer_ended_comfy", "comfy_ended_in_pack", "comfy_ended_at", "comfy_ended", "card_full_ended", "comfy_broke_and_stays", "comfy_is_silent"}


class Ending(Stage):
    def window(self, text: str = "", left: int | None = None, before: bool = False) -> None:
        log = starting.log_file(self.places)
        log.parent.mkdir(parents=True, exist_ok=True)
        ended = "" if left is None else f"\n[Underlight] ended {left}\n"
        path = Path(f"{log}.before" if before else log)
        path.write_text(f"[Underlight] process 4194000\n{text}{ended}", encoding="utf-8", newline="\n")
        if before:
            # before Python 3.13 the clock of Windows goes in steps of 16 ms: a start right after this would seem to come first
            closed = time.time() - 30
            os.utime(path, (closed, closed))

    def was_up(self, *nodes: tuple[str, str], broke: dict | None = None) -> None:
        """A ComfyUI that was up a moment ago and is gone, with these nodes at work."""
        self.during(mock.patch.object(diary, "AT_WORK", self.root / "at_work.json"))
        self.during(mock.patch.object(diary, "DOUBTS", self.root / "doubts.json"))
        diary.AT_WORK.write_text(json.dumps({"pid": 4194000, "nodes": [{"node": node, "pack": pack} for node, pack in nodes]}) + "\nleft of an older line", encoding="utf-8")
        diary.write(diary.Start(pid=4194000, began=time.time() - 60, state="up", folders=[str(self.bench.packs)], good=["underlight-sketchiii"], broke=broke or {}))

    def pack(self, name: str = "number-nodes") -> Path:
        self.during(_during(_pack(self.bench, name, "NODE_CLASS_MAPPINGS = {}\n")))
        return self.bench.packs / name

    def ends(self) -> dict[str, dict]:
        return {code: told for code, told in self.codes().items() if code in ENDS}


    def cry(self, *before: str) -> str:
        """The captured cry as this ComfyUI would have written it, with these frames before its own."""
        own = CRY.replace("C:\\ComfyUI_windows_portable\\ComfyUI\\main.py", str(self.root / "main.py"))
        return own.replace("Stack (most recent call first):\n", "Stack (most recent call first):\n" + "".join(f'  File "{file}", line 5 in work\n' for file in before))

    def frame(self, pack: str) -> str:
        return str(self.bench.packs / pack / "work.py")


class _during:
    def __init__(self, going):
        self.going = going

    def __enter__(self):
        next(self.going)

    def __exit__(self, *_):
        next(self.going, None)


class ByItself(Ending):
    def test_the_node_whose_answer_ended_comfyui_is_named_with_its_pack_and_the_pack_can_be_put_aside(self):
        self.pack()
        self.was_up(broke={"said": "TypeError: Object of type int64 is not JSON serializable", "node": "BadNumber", "pack": "number-nodes"})
        told = self.ends()
        self.assertEqual(list(told), ["answer_ended_comfy"])
        for word in ("BadNumber", "number-nodes"):
            self.assertIn(word, told["answer_ended_comfy"]["say"])
        self.assertIn("int64", told["answer_ended_comfy"]["details"])
        way = told["answer_ended_comfy"]["repairs"][0]
        answer = self.do(way["do"], **way["with"])
        self.assertTrue(answer["ok"], answer)
        self.assertTrue((self.bench.packs / "number-nodes.disabled").is_dir())
        self.assertEqual(self.ends(), {})

    def test_a_crash_in_the_code_of_a_pack_names_the_pack(self):
        self.pack()
        for node, home in (("Falls", "number-nodes"), ("KSampler", "")):
            with self.subTest(node):
                self.was_up((node, home))
                self.window(self.cry("ctypes\\__init__.py", self.frame("number-nodes"), str(self.root / "nodes.py")), left=3)
                told = self.ends()
                self.assertEqual(list(told), ["comfy_ended_in_pack"])
                self.assertEqual(told["comfy_ended_in_pack"]["repairs"][0]["with"], {"id": "comfy_ended_in_pack:number-nodes"})
                self.assertIn("Fatal Python error: Aborted", told["comfy_ended_in_pack"]["details"])

    def test_an_exit_code_alone_names_no_pack_and_says_that_the_cause_is_not_certain(self):
        self.pack()
        self.was_up(("Falls", "number-nodes"))
        for code in (3, 0xC0000005, 0xC0000409, -11):
            with self.subTest(code):
                self.window("got prompt\n", left=code)
                told = self.ends()
                self.assertEqual(list(told), ["comfy_ended_at"])
                self.assertNotIn("number-nodes", json.dumps(told))
                self.assertIn("not certain", told["comfy_ended_at"]["say"])
                self.assertIn(str(code), told["comfy_ended_at"]["details"])
                self.assertEqual([way["do"] for way in told["comfy_ended_at"]["repairs"]], ["open_desk", "check_computer"])

    def test_a_cry_that_proves_nothing_against_a_pack_names_none(self):
        self.pack()
        passing_by = self.cry(str(self.root / "nodes.py"), self.frame("number-nodes"))
        of_another_program = CRY.replace("Stack (most recent call first):\n", f'Stack (most recent call first):\n  File "{self.frame("number-nodes")}", line 5 in work\n')
        for cry in (passing_by, of_another_program, self.cry(), self.cry(self.frame("number-nodes")).replace("Stack (", "Current thread 0x00007f3a (")):
            with self.subTest(cry):
                self.was_up(("Falls", "number-nodes"))
                self.window(cry, left=3)
                self.assertEqual(list(self.ends()), ["comfy_ended_at"])

    def test_a_node_that_ran_well_afterwards_is_no_longer_named(self):
        self.pack()
        self.was_up(("Falls", "number-nodes"))
        self.window(self.cry(self.frame("number-nodes")), left=3, before=True)
        note = diary.read()
        diary.write(diary.Start(pid=os.getpid(), began=time.time(), state="up", folders=note.folders, before=diary.run(note)))
        self.open()
        at_work._doubt()
        self.assertEqual(list(self.ends()), ["comfy_ended_in_pack"])
        at_work._went_well("KSampler", None)
        self.assertEqual(list(self.ends()), ["comfy_ended_in_pack"])
        at_work._went_well("Falls", None)
        self.assertEqual(self.ends(), {})

    def test_a_list_of_pictures_that_comfyui_cannot_write_down_hides_nothing(self):
        self.pack()
        self.was_up()
        note = diary.read()
        diary.write(diary.Start(pid=os.getpid(), began=time.time(), state="up", folders=note.folders, before={"began": 1, "at_work": [], "broke": {"said": "TypeError: x", "node": "BadNumber", "pack": "number-nodes"}}))
        with mock.patch.object(self.open(), "get", side_effect=Refused(500, "Server got itself in trouble")):
            self.assertEqual(list(self.ends()), ["answer_ended_comfy"])

    def test_a_node_whose_answer_ended_comfyui_proves_itself_only_before_a_page(self):
        self.was_up(broke={"said": "TypeError: x", "node": "BadNumber", "pack": "number-nodes"})
        note = diary.read()
        diary.write(diary.Start(before=diary.run(note)))
        at_work._doubt()
        server = mock.Mock(PromptServer=mock.Mock(instance=mock.Mock(client_id=None, sockets={"page": 1})))
        with mock.patch.dict(sys.modules, {"server": server}):
            at_work._went_well("BadNumber", mock.Mock(client_id="somebody who left"))
            self.assertEqual(diary.doubts(), {"BadNumber": "page"})
            at_work._went_well("BadNumber", mock.Mock(client_id="page"))
        self.assertEqual(diary.doubts(), {"BadNumber": "sound"})
        at_work._doubt()
        self.assertEqual(diary.doubts(), {"BadNumber": "page"})

    def test_what_a_person_reads_first_holds_no_code_and_no_path_in_any_language(self):
        for language in CARD:
            texts = json.loads(Path(__file__).with_name("texts").joinpath(f"{language}.json").read_text(encoding="utf-8"))
            for code in (*ENDS, "pack_misses_module"):
                for hidden in ("{said}", "{code}", "{python}", "{needs}"):
                    self.assertNotIn(hidden, texts[f"trouble.{code}"], (language, code))

    def test_when_the_node_cannot_be_known_nobody_is_named(self):
        self.pack()
        for nodes in ((), (("Falls", "number-nodes"), ("Rests", "underlight-sketchiii"))):
            with self.subTest(nodes):
                self.was_up(*nodes)
                self.window(self.cry(self.frame("number-nodes")), left=3)
                told = self.ends()
                self.assertEqual(list(told), ["comfy_ended"])
                self.assertNotIn("number-nodes", json.dumps(told))

    def test_a_node_of_our_own_is_not_hidden(self):
        self.was_up(("Desk", "underlight-sketchiii"))
        self.window(left=3)
        with mock.patch.object(places, "PACK", self.bench.packs / "underlight-sketchiii"):
            around = Around(self.call)
            self.assertEqual(last_end.ended(around).trouble(around).code, "comfy_ended_at")

    def test_a_comfyui_that_somebody_closed_did_not_end_by_a_fault(self):
        self.pack()
        self.was_up(("Falls", "number-nodes"))
        for left in (None, 0, 1, 15, 0xC000013A, 0xFFFFFFFF, -2, -9, -15):
            with self.subTest(left):
                self.window("[INFO] got prompt\n", left=left)
                self.assertEqual(self.ends(), {})

    def test_a_fault_that_comfyui_survived_is_not_its_end(self):
        self.was_up(("KSampler", ""))
        self.window("Windows fatal exception: access violation\n\nStack (most recent call first):\n[INFO] got prompt\n")
        self.assertEqual(self.ends(), {})

    def test_the_window_of_another_run_says_nothing_about_this_one(self):
        self.was_up(("KSampler", ""))
        self.window(CRY, left=3)
        os.utime(starting.log_file(self.places), (time.time() - 900, time.time() - 900))
        self.assertEqual(self.ends(), {})

    def test_after_the_next_start_the_run_before_is_still_told_and_after_one_more_it_is_not(self):
        self.pack()
        self.was_up(("Falls", "number-nodes"))
        self.window(self.cry(self.frame("number-nodes")), left=3, before=True)
        for start in (1, 2):
            with mock.patch.dict(sys.modules, {"folder_paths": mock.Mock(get_folder_paths=lambda _: [str(self.bench.packs)])}), mock.patch.object(diary, "_follow"), mock.patch.object(diary.atexit, "register"):
                diary.begin()
            note = diary.read()
            note.state = "up"
            diary.write(note)
            self.open()
            told = self.ends()
            if start == 1:
                self.assertEqual(list(told), ["comfy_ended_in_pack"])
        self.assertEqual(told, {})


class FullCard(Ending):
    def draws(self, message: str = "aimdo memory compile error") -> None:
        self.open({"p": {"prompt": [0, "p", _card("anima"), {}, []], "outputs": {}, "status": {"messages": [["execution_error", {
            "timestamp": int(time.time() * 1000), "node_type": "KSampler", "exception_type": "RuntimeError", "exception_message": message, "traceback": ["RuntimeError"]}]]}}})

    def test_the_captured_words_name_the_card_in_five_languages(self):
        self.window(CAPTURED)
        self.draws()
        for language, words in CARD.items():
            with self.subTest(language):
                self.call = replace(self.call, language=language)
                told = self.codes()
                self.assertIn(words, told["card_full_drawing"]["say"])
                self.assertNotIn("pack_changes_memory", told)

    def test_the_same_last_message_without_a_full_card_is_answered_as_before(self):
        self.window(CAPTURED.replace("CUDA error: out of memory", "CUDA error: unknown error"))
        self.draws()
        self.assertIn("pack_changes_memory", self.codes())

    def test_the_full_card_of_an_earlier_picture_does_not_count(self):
        self.window(f"{ERROR}Prompt executed in 3.00 seconds\ngot prompt\nRuntimeError: aimdo memory compile error\nPrompt executed in 1.00 seconds\n")
        self.draws()
        self.assertIn("pack_changes_memory", self.codes())

    def test_last_words_behind_an_open_progress_bar_are_heard(self):
        self.was_up(("KSampler", ""))
        self.window(f"got prompt\n{ERROR}\r 20%|##        | 4/20 [00:09<00:36,  2.29s/it]{self.cry()}", left=3)
        self.assertEqual(list(self.ends()), ["card_full_ended"])

    def test_a_comfyui_that_ended_after_a_full_card_blames_the_card_and_no_pack(self):
        self.pack()
        self.was_up(("KSampler", "number-nodes"))
        self.window(CAPTURED, left=3)
        for language, words in CARD.items():
            with self.subTest(language):
                self.call = replace(self.call, language=language)
                told = self.ends()
                self.assertEqual(list(told), ["card_full_ended"])
                self.assertIn(words, told["card_full_ended"]["say"])
                self.assertEqual(told["card_full_ended"]["repairs"][0]["do"], "open_desk")

    def test_one_that_stays_is_ended_and_started_with_one_press(self):
        self.was_up()
        self.window(CAPTURED)
        broken = starting.Started("http://127.0.0.1:1", 4194000, time.time())
        with mock.patch.object(starting, "broken_down", side_effect=lambda _: broken), mock.patch.object(starting, "end_broken") as end, mock.patch.object(starting, "begin") as begin:
            end.side_effect = lambda _: setattr(starting.broken_down, "side_effect", lambda _: None)
            told = self.ends()
            self.assertEqual(list(told), ["comfy_broke_and_stays"])
            way = told["comfy_broke_and_stays"]["repairs"][0]
            answer = self.do(way["do"], **way["with"])
        self.assertTrue(answer["ok"], answer)
        end.assert_called_once()
        begin.assert_called_once()

    def test_a_picture_that_was_lost_with_comfyui_says_why_on_its_sheet(self):
        self.pack()
        self.was_up(("Falls", "number-nodes"), broke={"said": "TypeError: x", "node": "Falls", "pack": "number-nodes"})
        note = diary.read()
        diary.write(diary.Start(pid=os.getpid(), began=time.time(), state="up", folders=note.folders, before=diary.run(note)))
        paper = sheets.new(self.call, "a boat")
        drawing = sheets.add(self.call, paper.id, card="", choice="", idea="a boat", prompt="a boat", state="drawing")
        (self.places.data / "drawing.json").write_text(json.dumps([[paper.id, drawing.id]]), encoding="utf-8")
        lost = last_end._being_drawn(self.places)
        self.assertEqual(lost, [(paper.id, drawing.id)])
        sheets.change(self.call, paper.id, drawing.id, state="failed", trouble={"code": "drawing_lost", "say": "", "repairs": []})
        with mock.patch.object(last_end, "Comfy", lambda _: self.open()):
            last_end._tell(self.places, lost, patience=5)
        self.assertEqual(sheets.read(self.call, paper.id).version(drawing.id).trouble["code"], "answer_ended_comfy")


class LostToAFullCard(Ending):
    """The chat and the sheet name the card, and what is offered first is smaller."""

    def lost(self, node: str = "KSampler", side: int = 1536) -> str:
        self.was_up((node, ""))
        paper = sheets.new(self.call, "a boat")
        drawing = sheets.add(self.call, paper.id, card="text_to_picture", choice="krea2", idea="a boat", prompt="a boat", settings={"width": side, "height": side}, state="drawing")
        graph = _card("anima")
        graph["paper"]["inputs"].update(width=side, height=side)
        for name, kept in (("drawing.json", [[paper.id, drawing.id]]), (f"graphs/{paper.id}/{drawing.id}.json", {"graph": graph})):
            (self.places.data / name).parent.mkdir(parents=True, exist_ok=True)
            (self.places.data / name).write_text(json.dumps(kept), encoding="utf-8")
        return paper.id

    def started_again(self, sheet: str) -> dict:
        self.window(CAPTURED, left=3, before=True)
        note = diary.read()
        diary.write(diary.Start(pid=os.getpid(), began=time.time(), state="up", folders=note.folders, before=diary.run(note)))
        sheets.change(self.call, sheet, "v1", state="failed", trouble={"code": "drawing_lost", "say": "", "facts": {}, "repairs": []})
        with mock.patch.object(last_end, "Comfy", lambda _: self.open()):
            last_end._tell(self.places, [(sheet, "v1")], patience=5)
        return sheets.read(self.call, sheet).version().trouble

    def test_while_comfyui_is_closed_waiting_names_the_card(self):
        sheet = self.lost()
        self.window(CAPTURED, left=3)
        told = operations.run("wait", {"id": sheet}, replace(self.call, door="chat"))["trouble"]
        self.assertEqual((told["code"], told["repairs"][0]["do"]), ("card_full_ended", "open_desk"))
        self.window("got prompt\n", left=1)
        self.assertEqual(operations.run("wait", {"id": sheet}, replace(self.call, door="chat"))["trouble"]["code"], "comfy_not_running")

    def test_a_drawing_of_another_day_is_not_blamed_on_the_card(self):
        sheet = self.lost()
        self.window(CAPTURED, left=3)
        (self.places.data / "drawing.json").write_text("[]", encoding="utf-8")
        self.assertEqual(operations.run("wait", {"id": sheet}, replace(self.call, door="chat"))["trouble"]["code"], "comfy_not_running")

    def test_once_it_runs_again_the_sheet_offers_a_smaller_picture(self):
        told = self.started_again(self.lost())
        self.assertEqual((told["code"], told["repairs"][0]["do"]), ("card_full_drawing", "repair"))
        self.assertEqual(told["repairs"][0]["with"], {"id": "card_full_drawing"})

    def test_a_model_that_did_not_fit_is_not_offered_once_more_as_it_was(self):
        less = mock.Mock()
        less.lighter.return_value = Trouble("card_full_least")
        with mock.patch.object(jobs, "less", less):
            self.assertEqual(self.started_again(self.lost("UNETLoader"))["code"], "card_full_least")
        self.assertEqual(less.lighter.call_args.args[-1], "loading")


class MissingModule(Ending):
    def fails(self, name: str, requirements: bool = False) -> dict:
        path = self.pack(name)
        if requirements:
            (path / "requirements.txt").write_text("some-package\n", encoding="utf-8")
        note = diary.read()
        note.failed = {name: "No module named 'some_package'"}
        diary.write(note)
        return next(told for code, told in self.codes().items() if code.endswith("pack_misses_module"))

    @unittest.skipUnless((places.PACK / "packs").is_dir(), "not in this piece: packs")
    def test_a_pack_of_our_list_is_brought_whole_first(self):
        told = self.fails("ComfyUI-See-through")
        self.assertEqual([(way["do"], way["with"]) for way in told["repairs"]], [("add_pack", {"pack": "see-through"}), ("repair", {"id": "offered_pack_misses_module:ComfyUI-See-through"})])
        self.assertTrue(self.do("repair", **told["repairs"][1]["with"])["ok"])
        self.assertTrue((self.bench.packs / "ComfyUI-See-through.disabled").is_dir())

    def test_for_any_other_pack_the_sentence_says_what_to_do(self):
        told = self.fails("weather-nodes", requirements=True)
        for word in ("weather-nodes", "some_package", "your AI"):
            self.assertIn(word, told["say"])
        for word in ("requirements.txt", places.last_start().python):
            self.assertNotIn(word, told["say"])
            self.assertIn(word, told["details"])
        self.assertEqual([way["with"] for way in told["repairs"]], [{"id": "pack_misses_module:weather-nodes"}])


GRAPH_ENDS = '''
import json, runpy, sys, types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
here = Path(sys.argv[2])
progress, nodes = types.ModuleType("comfy_execution.progress"), types.ModuleType("nodes")


class ProgressRegistry:
    def __init__(self, prompt_id, dynprompt):
        self.prompt_id, self.dynprompt, self.handlers = prompt_id, dynprompt, {}

    def register_handler(self, handler):
        self.handlers[handler.name] = handler
        handler.set_registry(self)


class Graph:
    def get_node(self, id):
        return {"class_type": {"7": "BadNumber", "8": "Rests"}[id]}


class BadNumber:
    RELATIVE_PYTHON_MODULE = "custom_nodes.number-nodes"


progress.ProgressRegistry, nodes.NODE_CLASS_MAPPINGS = ProgressRegistry, {"BadNumber": BadNumber}
sys.modules.update({"comfy_execution": types.ModuleType("comfy_execution"), "comfy_execution.progress": progress, "nodes": nodes})
from underlight.doctor import at_work, diary
diary.NOTE, diary.AT_WORK, diary.DOUBTS = here / "start.json", here / "at_work.json", here / "doubts.json"
diary.write(diary.Start(pid=__import__("os").getpid(), state="up"))
at_work.begin()
registry = ProgressRegistry("p", Graph())
follower = registry.handlers["underlight"]
follower.start_handler("8", None, "p")
follower.start_handler("7", None, "p")
follower.finish_handler("8", None, "p")
if sys.argv[3] == "exit":
    sys.exit(1)
server = {"__name__": "server"}
exec(compile("import json\\ndef send_json(event, data):\\n    json.dumps(data)\\n", "server.py", "exec"), server)
unknown = {1, 2}
server["send_json"]("x", {"executed": {"node": "7", "prompt_id": "p", "output": unknown}, "progress": {"prompt_id": "p", "nodes": {"8": {}, "7": {"value": unknown}}}, "status": {"status": unknown}}[sys.argv[3]])
'''


class AtWork(unittest.TestCase):
    def ends(self, how: str) -> tuple[dict, list]:
        with places.ForNow() as folder:
            Path(folder, "main.py").write_text(GRAPH_ENDS, encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", str(Path(folder, "main.py")), str(Path(__file__).resolve().parents[2]), folder, how], capture_output=True, text=True, encoding="utf-8", timeout=120)
            self.assertEqual(done.returncode, 1, done.stderr)
            self.assertIn("" if how == "exit" else "TypeError", done.stderr)
            self.assertTrue(Path(folder, "at_work.json").is_file(), done.stderr)
            return json.loads(Path(folder, "start.json").read_text(encoding="utf-8"))["broke"], json.loads(Path(folder, "at_work.json").read_bytes().split(b"\n")[0])["nodes"]

    def test_the_node_whose_answer_cannot_be_sent_is_written_down(self):
        for how in ("executed", "progress"):
            with self.subTest(how):
                broke, nodes = self.ends(how)
                self.assertEqual((broke["node"], broke["pack"]), ("BadNumber", "number-nodes"))
                self.assertIn("not JSON serializable", broke["said"])
                self.assertEqual(nodes, [{"node": "BadNumber", "pack": "number-nodes"}])

    def test_a_message_of_no_node_names_nobody(self):
        self.assertEqual(list(self.ends("status")[0]), ["said"])

    def test_a_wanted_end_is_not_written_down(self):
        self.assertEqual(self.ends("exit")[0], {})

    @unittest.skipUnless(hasattr(os, "fork"), "only Linux copies a process")
    def test_the_cry_of_a_copy_of_comfyui_has_another_heading(self):
        code = "import faulthandler, os, sys\nfrom underlight.doctor import at_work\nfaulthandler.enable(2, all_threads=False)\nat_work.begin()\nif os.fork() == 0: os.abort()\nos.wait()\nos.abort()"
        cry = subprocess.run([sys.executable, "-B", "-c", code], cwd=places.PACK.parent, capture_output=True, text=True, timeout=120).stderr
        copy, own = cry.split("Fatal Python error: Aborted")[1:]
        self.assertIn("Current thread", copy)
        self.assertIn("\nStack (most recent call first):", own)

    def test_a_mistake_of_ours_never_reaches_the_drawing(self):
        with mock.patch.object(at_work, "_change", side_effect=RuntimeError("x")):
            at_work._Follower(None).start_handler("1", None, "p")
