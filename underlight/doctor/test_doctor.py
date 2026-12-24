import json
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest
import uuid
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight import machine
from underlight.doctor import aside, break_it, checks, computer, copy_known, explaining, known_messages, last_run, mending, report, silent
from underlight.doctor.around import Around, Engine
from underlight.doctor.faults import _card, _safetensors, _with_lora, broken
from underlight.doctor.graphs import drawings
from underlight.doctor.last_run import Run
from underlight.doctor.stage import Stage, computer as a_computer, getting
from underlight.hub import Call, Desk, Repair, Trouble, jobs, operations, places, requests, sheets, shell_door, texts
from underlight.models import choosing

HERE = Path(__file__).parent
SAMPLES = json.loads((HERE / "samples" / "comfyui_0_49.json").read_text(encoding="utf-8"))


class Words(unittest.TestCase):
    def test_everything_the_doctor_can_say_has_words(self):
        known = texts.load("en")
        code = "\n".join(path.read_text(encoding="utf-8") for path in HERE.glob("*.py") if not path.name.startswith("test_"))
        for id in checks._checks:
            self.assertIn(f"doctor.check.{id}", known)
        for trouble in set(re.findall(r'(?:Trouble|mendable|_told|_wrong)\(\s*"(\w+)"', code)):
            self.assertIn(f"trouble.{trouble}", known)
        for trouble, mend in mending._mends.items():
            self.assertIn(f"trouble.{trouble}.repair", known)
            self.assertEqual(mend.asks, f"doctor.ask.{trouble}" in known, trouble)
        for done in set(re.findall(r'Done\("(\w+)"', code)):
            self.assertIn(f"doctor.did.{done}", known)

    def test_every_word_is_used(self):
        code = "\n".join(path.read_text(encoding="utf-8") for path in HERE.glob("*.py"))
        for key in json.loads((HERE / "texts" / "en.json").read_text(encoding="utf-8")):
            for part in key.split(".")[1:2] if key.startswith("trouble.") else key.split(".")[-1:]:
                stem = re.sub(r"^card_full_\w+", "card_full_", part)
                self.assertIn(stem, code, key)


class Looking(Stage):
    def test_a_healthy_computer_has_nothing_wrong(self):
        told = self.do("check_computer")["result"]
        self.assertEqual(told["wrong"], [])
        self.assertIn("node packs", told["fine"])
        self.assertLess(told["seconds"], 5)

    def test_an_ai_hears_what_follows_when_nothing_is_wrong(self):
        self.open()
        chat = replace(self.call, door="chat")
        self.assertIn("nothing is restarted", operations.run("check_computer", {}, chat)["result"]["so"])
        with broken("settings_damaged", self.bench):
            self.assertNotIn("so", operations.run("check_computer", {}, chat)["result"])

    def test_the_worst_comes_first_and_is_the_next_step(self):
        with broken("model_missing", self.bench), broken("settings_damaged", self.bench), broken("pack_stops_start", self.bench):
            self.start()
            told = self.do("check_computer")
        self.assertEqual([one["code"] for one in told["result"]["wrong"]], ["pack_stops_start", "model_missing", "settings_damaged"], told["result"]["fine"])
        self.assertEqual(told["next"]["with"], {"id": "pack_stops_start:weather-nodes"})

    def test_an_ai_reads_the_same_as_the_person(self):
        self.open()
        with broken("model_cut_short", self.bench):
            page = self.do("check_computer")["result"]["wrong"]
            chat = operations.run("check_computer", {}, replace(self.call, door="chat"))["result"]["wrong"]
        self.assertEqual(len(page), len(chat))
        for seen, line in zip(page, chat):
            self.assertIn(seen["say"], line)

    def test_a_file_that_is_cut_short_is_told_by_the_name_of_its_model(self):
        with broken("model_cut_short", self.bench):
            (wrong,) = [one for one in self.do("check_computer")["result"]["wrong"] if one["code"] == "model_cut_short"]
        self.assertNotIn(".safetensors", wrong["say"])
        self.assertRegex(wrong["say"], r"is not whole on this computer: \S+ (GB|MB|KB) of \S+ (GB|MB|KB) are there\.$")

    def test_every_line_ends_with_its_name_and_says_who_can_do_it(self):
        self.open()
        chat = replace(self.call, door="chat")
        only_person = checks.Check("disk", frozenset(), lambda around: [checks.Wrong(Trouble("our_fault", operation="x", detail="y"), "watch")])
        with broken("model_cut_short", self.bench), mock.patch.dict(checks._checks, {"disk": only_person}):
            lines = operations.run("check_computer", {}, chat)["result"]["wrong"]
            ours, theirs = lines[0], lines[-1]
            self.assertRegex(ours, r"repair.* \[model_cut_short:[^\]]+\]$")
            self.assertRegex(theirs, r"Only the person can do this\..* \[our_fault\]$")
            answer = operations.run("repair", {"id": "our_fault"}, chat)
            self.assertEqual((answer["result"]["state"], answer["next"]), ("not repaired", None))
            self.assertEqual(operations.run("repair", {"id": "sampler_wrong"}, chat)["trouble"]["code"], "finds_nothing_called_so")

    def test_an_ai_hears_first_that_comfyui_is_closed(self):
        with broken("model_cut_short", self.bench):
            told = operations.run("check_computer", {}, replace(self.call, door="chat"))
            self.assertTrue(told["result"]["wrong"][0].startswith("ComfyUI is closed."), told["result"]["wrong"])
            self.assertEqual(told["next"]["do"], "open_desk")
            self.assertNotIn("the last start", told["result"]["fine"])
            self.open()
            self.assertNotIn("closed", operations.run("check_computer", {}, replace(self.call, door="chat"))["result"]["wrong"][0])

    def test_without_the_card_the_file_to_start_with_is_named(self):
        (self.root.parent / "run_nvidia_gpu.bat").touch()
        self.addCleanup((self.root.parent / "run_nvidia_gpu.bat").unlink)
        self.assertEqual(computer._with_card(Around(self.call))["file"], "run_nvidia_gpu.bat")

    def test_a_broken_check_is_never_called_fine(self):
        def fails(around):
            raise RuntimeError("a mistake of ours")

        with mock.patch.dict(checks._checks, {"disk": checks.Check("disk", frozenset(), fails)}), self.assertLogs("underlight"):
            fine = self.do("check_computer")["result"]["fine"]
        self.assertIn("Not looked at this time: free space.", fine)

    def test_a_late_check_does_not_hold_up_the_answer(self):
        import threading

        stop = threading.Event()
        self.addCleanup(stop.set)
        slow = checks.Check("disk", frozenset(), lambda around: stop.wait(20) and [])
        with mock.patch.dict(checks._checks, {"disk": slow}):
            looked = checks.look_over(self.call, seconds=1.5)
        self.assertIn("disk", looked.unknown)


class Surroundings(unittest.TestCase):
    def test_a_damaged_version_file_leaves_only_the_version_out(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            around = Around(SimpleNamespace(places=SimpleNamespace(comfy=Path(folder))))
            around._kept["last"] = None
            Path(folder, "comfyui_version.py").write_bytes(b'__version__ = "0.49.\xff\xfe')
            self.assertEqual(around.engine, Engine())


class Repairing(Stage):
    def test_a_model_nobody_asked_for_yet_comes_after_what_is_broken(self):
        for path in [path for path in (self.root / "models").rglob("*") if path.is_file()]:
            path.rename(self.root / path.name)
        (self.bench.packs / "weather-nodes").mkdir()
        (self.bench.packs / "weather-nodes" / "__init__.py").write_text("import weather_forecasts\n", encoding="utf-8")
        self.start()
        told = self.do("check_computer")
        self.assertEqual([one["code"] for one in told["result"]["wrong"]], ["pack_misses_module", "model_missing"])
        self.assertEqual(told["next"]["do"], "repair")

    def test_undo_puts_everything_where_it_was(self):
        with broken("pack_twice", self.bench):
            self.do("repair", id="pack_twice:weather-nodes")
            self.assertFalse((self.bench.packs / "weather-nodes").exists())
            self.assertEqual(self.do("repair", id="pack_twice:weather-nodes", undo=True)["result"]["state"], "undone")
            self.assertTrue((self.bench.packs / "weather-nodes").exists())
            self.assertEqual(self.do("repair", id="pack_twice:weather-nodes", undo=True)["trouble"]["code"], "nothing_to_put_back")

    def test_a_repair_that_fails_halfway_leaves_nothing_changed(self):
        failing = getting(mock.Mock(side_effect=Trouble("comfy_not_running")), needed=())
        with broken("model_cut_short", self.bench), mock.patch.dict(operations._known, {"get_ready": failing}):
            path = self.bench.model()
            before = path.read_bytes()
            self.assertEqual(self.do("repair", id=f"model_cut_short:{path.name}")["trouble"]["code"], "comfy_not_running")
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(self.do("repair", id=f"model_cut_short:{path.name}", undo=True)["trouble"]["code"], "nothing_to_put_back")

    def test_repaired_is_not_said_while_it_is_still_wrong(self):
        with broken("settings_damaged", self.bench), mock.patch.dict(mending._mends, {"settings_damaged": mending.Mend(lambda around, wrong: mending.Done("nothing"), False)}):
            answer = self.do("repair", id="settings_damaged")
        self.assertEqual(answer["trouble"]["code"], "repair_did_not_hold")
        self.assertIn("settings file is damaged", answer["trouble"]["say"])
        self.assertEqual(answer["trouble"]["repairs"], [], "nothing was moved, so nothing can be put back")

    def test_from_the_chat_the_person_is_asked_first(self):
        with broken("pack_twice", self.bench):
            chat = replace(self.call, door="chat")
            closed = operations.run("repair", {"id": "pack_twice:weather-nodes"}, chat)
            self.assertEqual((closed["trouble"]["code"], closed["trouble"]["repairs"][0]["do"]), ("ask_on_the_desk", "open_desk"))
            self.assertIn("cli.py repair --id pack_twice:weather-nodes", closed["trouble"]["details"])
            self.open()
            chat = replace(self.call, door="chat")
            asked = operations.run("repair", {"id": "pack_twice:weather-nodes"}, chat)["result"]
            self.assertIn("weather-nodes-main", requests.read(asked["asked"]).told(chat)["question"])
            self.assertTrue((self.bench.packs / "weather-nodes").exists())
            self.assertTrue(operations.run("repair", {"id": "pack_twice:weather-nodes"}, replace(chat, agreed=True))["ok"])
            self.assertFalse((self.bench.packs / "weather-nodes").exists())

    def test_what_was_not_seen_in_time_is_not_repaired_without_asking(self):
        self.during(mock.patch.object(checks.log, "exception"))
        packs = checks._checks["packs"]
        for came, first in (("too late", mock.Mock(side_effect=OSError)), ("a moment too early", lambda around: [])):
            looks = iter([first])
            blind = replace(packs, look=lambda around: next(looks, packs.look)(around))
            with self.subTest(came), broken("pack_twice", self.bench), mock.patch.dict(checks._checks, {"packs": blind}):
                told = operations.run("repair", {"id": "pack_twice:weather-nodes"}, replace(self.call, door="chat"))
                self.assertEqual(told["trouble"]["code"], "not_looked_at")
                self.assertTrue((self.bench.packs / "weather-nodes").exists())

    def test_in_a_terminal_the_person_says_yes_while_comfyui_is_closed(self):
        self.during(mock.patch.object(Desk, "running", return_value=None))
        at_the_keyboard = mock.Mock(isatty=lambda: True)
        for said, there in (("n", True), ("y", False)):
            with self.subTest(said), broken("pack_twice", self.bench), mock.patch.object(shell_door.sys, "stdin", at_the_keyboard), mock.patch.object(shell_door.sys, "stdout", at_the_keyboard), mock.patch("builtins.input", return_value=said) as asked, mock.patch("builtins.print") as told:
                self.assertEqual(shell_door.main(["repair", "--id", "pack_twice:weather-nodes"]), 0, told.call_args)
                self.assertIn("weather-nodes-main", asked.call_args.args[0])
                self.assertEqual((self.bench.packs / "weather-nodes").exists(), there)

    def test_a_file_that_another_program_holds_is_told_as_that(self):
        file = self.root / "held.txt"
        file.write_text("x", encoding="utf-8")
        with mock.patch.object(aside.os, "rename", side_effect=PermissionError), self.assertRaises(Trouble) as raised, aside.changing(self.call, "x") as hand:
            hand.off(file, ".disabled")
        self.assertEqual(raised.exception.code, "file_in_use")

    def test_a_model_with_the_same_size_but_another_content_is_not_renamed(self):
        with broken("model_has_another_name", self.bench):
            [stranger] = [path for path in (self.root / "models").rglob("* (1).safetensors")]
            stranger.write_bytes(stranger.read_bytes()[:-1] + b"\x01")
            answer = self.do("repair", id=f"model_has_another_name:{stranger.name}")
            self.assertEqual(answer["trouble"]["code"], "model_is_another")
            self.assertTrue(stranger.exists())

    def test_a_model_we_do_not_know_is_only_put_aside(self):
        path = self.root / "models" / "loras" / "my_own.safetensors"
        path.write_bytes(_safetensors({"a.lora_A.weight": [8, 8]})[:-10])
        self.assertIn("other_cut_short", self.codes())
        answer = self.do("repair", id="other_cut_short:my_own.safetensors")
        self.assertEqual(answer["result"]["state"], "repaired")
        self.assertTrue(path.with_name("my_own.safetensors.damaged").exists())
        self.assertIn("my_own.safetensors.damaged", answer["result"]["did"])
        path.write_bytes(_safetensors({"a.lora_A.weight": [8, 8]})[:-11])
        answer = self.do("repair", id="other_cut_short:my_own.safetensors")
        (kept,) = path.parent.glob("my_own.safetensors*.damaged*")
        self.assertIn(kept.name, answer["result"]["did"])
        self.assertTrue((self.root / "models" / "_put_away" / "loras" / "my_own.safetensors.damaged").exists())
        self.do("repair", id="other_cut_short:my_own.safetensors", undo=True)
        self.assertTrue(path.exists() and path.with_name("my_own.safetensors.damaged").exists())

    def test_drawing_again_after_a_full_card_empties_it_and_draws_smaller(self):
        graph = _card("anima")
        graph["paper"]["inputs"].update(width=1536, height=1536)
        comfy = self.open({"p": {"prompt": [0, "p", graph, {}, []], "outputs": {}, "status": {"messages": [["execution_error", {
            "timestamp": 5, "node_type": "KSampler", "exception_type": "torch.OutOfMemoryError", "exception_message": "Allocation on device 0 would exceed allowed memory. (out of memory)", "traceback": []}]]}}})
        self.assertIn("card_full_drawing", self.codes())
        self.assertEqual(self.do("repair", id="card_full_drawing")["result"]["state"], "drawing again")
        self.assertEqual(comfy.freed, 1)
        self.assertEqual({comfy.graphs[-1]["paper"]["inputs"][side] for side in ("width", "height")}, {1024})

    def test_a_size_that_was_brought_down_stands_on_the_sheet(self):
        self.open()
        graph = _card("anima")
        graph["paper"]["inputs"].update(width=1536, height=1536)
        sheet = sheets.new(self.call, "a boat").id
        sheets.add(self.call, sheet, card="", choice="", settings={"width": 1536, "height": 1536, "steps": 8}, state="failed")
        kept = Run(graph, sheet=sheet, version="v1")
        with mock.patch.object(last_run, "last_run", return_value=kept), mock.patch.object(jobs, "start") as started:
            last_run.draw_with_less(Around(self.call), checks.Wrong(Trouble("card_full_drawing"), "stops"))
        self.assertEqual(started.call_args.args[1]["paper"]["inputs"]["width"], 1024)
        self.assertEqual(sheets.read(self.call, sheet).version("v2").settings, {"width": 1024, "height": 1024, "steps": 8})


class FullCard(Stage):
    def told(self, step, sheet="", version="", **size):
        graph = _card("anima")
        graph["paper"]["inputs"].update(size)
        if step == "decoded in pieces":
            next(node for node in graph.values() if node["class_type"] == "VAEDecode")["class_type"] = "VAEDecodeTiled"
        less = mock.Mock()
        less.lighter.side_effect = lambda call, *place: Trouble("card_full_least")
        with mock.patch.object(jobs, "less", less):
            trouble = explaining.full_card(Around(self.call), step.partition(" ")[0].replace("decoded", "decoding"), graph, sheet, version)
        return trouble.code, [repair.do for repair in trouble.repairs]

    def test_what_was_just_tried_is_never_offered(self):
        self.assertEqual(self.told("drawing", width=1536, height=1536), ("card_full_drawing", ["repair"]))
        self.assertEqual(self.told("drawing"), ("card_full_drawing", []), "it was not larger than a megapixel")
        self.assertEqual(self.told("decoding"), ("card_full_decoding", ["repair"]))
        self.assertEqual(self.told("decoded in pieces"), ("card_full_decoding", []))
        self.assertEqual(self.told("loading"), ("card_full_loading", ["repair"]))
        sheet = sheets.new(self.call, "a boat").id
        sheets.add(self.call, sheet, card="", choice="", state="failed", trouble=Trouble("card_full_loading", Repair("repair", {"id": "card_full_loading"})).told("en"))
        self.assertEqual(self.told("loading", sheet, "v1"), ("card_full_loading", ["repair"]))
        sheets.add(self.call, sheet, card="", choice="", source="v1")
        self.assertEqual(self.told("loading", sheet, "v2"), ("card_full_least", []))
        for step in ("drawing", "decoded in pieces"):
            self.assertEqual(self.told(step, sheet, "v1"), ("card_full_least", []))

    def test_a_drawing_that_fails_now_knows_its_own_sheet(self):
        graph = _card("anima")
        job = SimpleNamespace(sheet="abcd", version="v3", graph=graph)
        with mock.patch.dict(jobs._running, {"p": job}, clear=True), mock.patch.object(jobs, "less") as less:
            explaining.explain(self.call, jobs.Failure("torch.OutOfMemoryError", "Allocation on device", "KSampler", "", graph))
        self.assertEqual(less.lighter.call_args.args[1:], ("abcd", "v3", "drawing"))


class Explaining(Stage):
    def explain(self, kind: str, message: str, node: str = "KSampler", graph: dict | None = None, trace: str = "") -> Trouble | None:
        return explaining.explain(self.call, jobs.Failure(kind, message, node, trace, graph or {}))

    def test_what_comfyui_0_49_really_says(self):
        wanted = {
            "file_not_listed": "file_not_here", "sampler_not_listed": "choice_not_known", "node_gone": "node_not_known", "picture_gone": "input_picture_gone", "cut": "other_cut_short",
            "header": "other_cut_short", "page": "other_is_no_model", "lora_as_model": "model_not_known", "memory": "memory_full", "picture_broken": "input_picture_unreadable",
        }
        lora = self.root / "models" / "diffusion_models"
        whole = _safetensors({"net.blocks.0.self_attn.q_proj.weight": [64, 64]})
        for name, content in {"t_cut.safetensors": whole[:3000], "t_header.safetensors": whole[:40], "t_page.safetensors": b"<!DOCTYPE html><html>not here</html>"}.items():
            (lora / name).write_bytes(content)
        for name, code in wanted.items():
            sample = SAMPLES[name]
            with self.subTest(name):
                if "refused" in sample:
                    body = sample["refused"]
                    details = [f"{node['class_type']}: {error['message']} {error['details']}" for node in body["node_errors"].values() for error in node["errors"]]
                    trouble = self.explain("refused", "; ".join(details) or body["error"]["message"], "", sample["graph"])
                else:
                    error = sample["error"]
                    trouble = self.explain(error["exception_type"], error["exception_message"].strip(), error["node_type"], sample["graph"], "".join(error["traceback"]))
                self.assertEqual(trouble and trouble.code, code)
                self.assertTrue(trouble.told("ja")["say"])

    def test_words_from_comfyuis_source_and_from_logs(self):
        for kind, message, node, code in (
            ("torch.OutOfMemoryError", "Allocation on device 0 would exceed allowed memory. (out of memory)", "UNETLoader", "card_full_loading"),
            ("torch.OutOfMemoryError", "CUDA out of memory. Tried to allocate 2.00 GiB.", "KSampler", "card_full_drawing"),
            ("torch.cuda.OutOfMemoryError", "Allocation on device", "VAEDecode", "card_full_decoding"),
            ("OSError", "The paging file is too small for this operation to complete. (os error 1455)", "CLIPLoader", "memory_full"),
            ("OSError", "[Errno 28] No space left on device", "SaveImage", "disk_full"),
            ("RuntimeError", "The NVIDIA driver on your system is too old (found version 12080).", "KSampler", "driver_too_old"),
            ("AssertionError", "Torch not compiled with CUDA enabled", "KSampler", "torch_without_card"),
            ("RuntimeError", "mat1 and mat2 shapes cannot be multiplied (77x2048 and 768x320)", "KSampler", "parts_do_not_fit"),
            ("RuntimeError", "Expected all tensors to be on the same device, but found at least two devices, cuda:0 and cpu!", "KSampler", "model_half_loaded"),
            ("RuntimeError", "ERROR: VAE is invalid: None", "VAEDecode", "checkpoint_without_vae"),
            ("RuntimeError", "CUDA error: unspecified launch failure", "KSampler", "card_stopped"),
        ):
            with self.subTest(message):
                trouble = self.explain(kind, message, node)
                self.assertEqual(trouble and trouble.code, code)

    def test_shapes_that_do_not_fit_name_the_part_from_another_model(self):
        graph = _card("anima")
        graph["reader"]["inputs"]["clip_name"] = "umt5_xxl_fp8.safetensors"
        self.assertEqual(self.explain("RuntimeError", "mat1 and mat2 shapes cannot be multiplied (77x4096 and 1024x320)", graph=graph).code, "wrong_partner_file")

    def test_a_model_of_our_list_that_is_not_there_can_be_fetched(self):
        with broken("model_missing", self.bench):
            name = next(file["name"] for file in self.models["files"].values() if file["folder"] == "vae" and file["name"].startswith("qwen"))
            here = [path.name for path in (self.root / "models").rglob("*.safetensors")]
            absent = next(self.models["files"][id]["name"] for id in self.models["bundles"]["anima-turbo"]["files"] if self.models["files"][id]["name"] not in here)
            trouble = self.explain("refused", f"VAELoader: Value not in list vae_name: '{absent}' not in []", "")
        self.assertEqual((trouble.code, trouble.repairs[0].given), ("model_missing", {"model": "anima-turbo"}), name)

    def test_a_download_is_not_offered_without_a_word_where_the_model_cannot_run(self):
        for memory, there in ((2, True), (64, False)):
            with self.subTest(memory=memory), broken("model_missing", self.bench), mock.patch.object(choosing, "computer", lambda memory=memory: machine.Computer("a card", 16, memory)):
                self.assertEqual("This computer has 2." in self.codes()["model_missing"]["say"], there)

    def test_what_nobody_knows_stays_as_it_was(self):
        self.assertIsNone(self.explain("ZeroDivisionError", "division by zero"))
        self.assertIn("division by zero", jobs.explained(self.call, jobs.Failure("ZeroDivisionError", "division by zero", "KSampler")).told("en")["say"])

    def test_the_messages_the_toolbox_knows_are_explained_in_every_language(self):
        for kind, message, code in (
            ("ModuleNotFoundError", "No module named 'nvvfx'", "module_missing"),
            ("ModuleNotFoundError", "No module named 'sageattention'", "speedup_missing"),
            ("refused", "UNETLoader: Required input is missing: unet_name", "input_open"),
            ("RuntimeError", "Given groups=1, weight of size [64, 4, 3, 3], expected input[1, 16, 128, 128] to have 4 channels, but got 16 channels instead", "vae_of_another"),
            ("RuntimeError", "HostBuffer.read_file_slice failed", "card_transfer_failed"),
            ("torch.AcceleratorError", "CUDA error: out of memory", "card_full_drawing"),
        ):
            with self.subTest(message):
                self.assertEqual(self.explain(kind, message).code, code)
        for code in set(known_messages.SENTENCE.values()):
            for language in ("en", "zh-Hans", "zh-Hant", "ja", "ko"):
                said = Trouble(code, node="KSampler", said="the words of ComfyUI").told(language)["say"]
                self.assertNotIn(code, said, language)
                self.assertNotIn("{", said, language)

    @unittest.skipUnless(copy_known.SOURCE.exists(), "the toolbox lies beside the pack only in the repository")
    def test_the_toolbox_and_the_doctor_know_the_same_messages(self):
        self.assertEqual(known_messages.HERE.read_text("utf-8"), copy_known.copied(), "run python underlight/doctor/copy_known.py")
        samples = json.loads((copy_known.SOURCE.parents[3] / "tests/fixtures/error_samples.json").read_text("utf-8"))["samples"]
        for name in known_messages.SENTENCE:
            for message in [samples[name]] if isinstance(samples[name], str) else samples[name]:
                with self.subTest(name, message=message[:80]):
                    self.assertIsNotNone(self.explain("", message))

    def test_a_pack_is_accused_only_when_its_code_ran(self):
        (self.bench.packs / "weather-nodes").mkdir()
        (self.bench.packs / "weather-nodes" / "__init__.py").write_text("", encoding="utf-8")
        self.assertIsNone(self.explain("ValueError", "x", trace='File "C:\\ComfyUI\\nodes.py", line 5, in sample'))
        trouble = self.explain("ValueError", "x", trace=f'File "{self.bench.packs}\\weather-nodes\\hook.py", line 5, in sample')
        self.assertEqual((trouble.code, trouble.facts["pack"]), ("pack_in_the_way", "weather-nodes"))


class Silent(unittest.TestCase):
    def codes(self, graph, file_of=lambda name: None):
        return [found.trouble.code for found in silent.faults(graph, file_of)]

    def test_our_own_graphs_are_without_fault(self):
        ours = sorted(places.PACK.glob("cards/*/graphs/*.json"))
        self.assertTrue(ours)
        for path in ours:
            with self.subTest(f"{path.parent.parent.name}/{path.stem}"):
                graph = json.loads(path.read_text(encoding="utf-8"))
                graph.pop("_sheet")
                self.assertEqual(self.codes(graph), [])
                self.assertTrue(all(drawing.family for drawing in drawings(graph)))

    def test_a_negative_that_is_read_or_empty_is_fine(self):
        graph = _card("anima")
        graph["nothing"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["reader", 0], "text": " "}}
        self.assertEqual(self.codes(graph), [])
        graph["nothing"]["inputs"]["text"] = "rain"
        graph["draw"]["inputs"]["cfg"] = 4.5
        self.assertEqual(self.codes(graph), [])

    def test_a_switch_that_is_off_rewrites_nothing(self):
        graph = _card("krea2")
        graph["words"]["inputs"]["text"] = ["switch", 0]
        graph["writer"] = {"class_type": "TextGenerate", "inputs": {"clip": ["reader", 0], "prompt": "a boat"}}
        graph["switch"] = {"class_type": "ComfySwitchNode", "inputs": {"switch": ["on", 0], "on_true": ["writer", 0], "on_false": "a boat"}}
        graph["on"] = {"class_type": "PrimitiveBoolean", "inputs": {"value": False}}
        self.assertEqual(self.codes(graph), [])
        graph["on"]["inputs"]["value"] = True
        self.assertEqual(self.codes(graph), ["words_rewritten"])
        [found] = silent.faults(graph)
        self.assertEqual(self.codes(found.right), [])

    def test_the_edit_lora_needs_the_other_moss(self):
        graph = _with_lora(_card("moss"), "LoraLoaderModelOnly", "moss_image_edit_lora_rank_64_bf16.safetensors")
        [found] = silent.faults(graph)
        self.assertEqual(found.trouble.code, "wrong_partner_file")
        self.assertIn("sft", found.right["model"]["inputs"]["unet_name"])

    def test_a_graph_without_a_model_we_know_is_left_alone(self):
        graph = _card("anima")
        graph["model"]["inputs"]["unet_name"] = "something_of_my_own.safetensors"
        graph["reader"]["inputs"]["clip_name"] = "clip_l.safetensors"
        self.assertEqual(self.codes(graph), [])


class Computer(Stage):
    def codes_of(self, check, engine: Engine = Engine(), arguments: tuple[str, ...] = (), **changed) -> list[str]:
        around = Around(self.call)
        around._kept = {"computer": a_computer(**changed), "engine": engine, "last": SimpleNamespace(arguments=arguments)}
        return [one.trouble.code for one in check(around)]

    def test_the_card_and_what_comfyui_makes_of_it(self):
        builds = (machine.TorchBuild("cu130", "13.0", "2.9", "2.14", "", "580", True), machine.TorchBuild("cu126", "12.6", "2.6", "2.9", "", "560", True))
        card = replace(a_computer().graphics.gpus[0], torch_builds=builds)
        old = replace(card, torch_builds=(replace(builds[0], driver_ok=False),))
        self.assertEqual(self.codes_of(computer.card, Engine(torch="2.14.1+cu130"), graphics=machine.Graphics((card,), ())), [])
        self.assertEqual(self.codes_of(computer.card, Engine(torch="2.14.1+cu130"), graphics=machine.Graphics((old,), ())), ["driver_too_old"])
        self.assertEqual(self.codes_of(computer.card, Engine(torch="2.4.0+cu118"), graphics=machine.Graphics((card,), ())), ["card_not_supported"])
        self.assertEqual(self.codes_of(computer.card, Engine(torch="2.14.1+cpu")), ["torch_without_card"])
        self.assertEqual(self.codes_of(computer.card, Engine(torch="2.14.1+cu130"), ("--cpu",)), ["draws_on_processor"])
        self.assertEqual(self.codes_of(computer.card, graphics=machine.Graphics((), ())), ["no_nvidia_card"])
        self.assertEqual(self.codes_of(computer.card, graphics=machine.Unknown("nvidia-smi says nothing")), ["card_does_not_answer"])

    def test_a_pytorch_that_the_table_does_not_know_is_not_said_to_be_wrong_for_the_card(self):
        card = replace(a_computer().graphics.gpus[0], torch_builds=(machine.TorchBuild("cu130", "13.0", "2.9", "2.14", "", "580", True),))
        for build, codes in (("cu121", []), ("cu129", []), ("cu134", []), ("cu118", ["card_not_supported"])):
            self.assertEqual(self.codes_of(computer.card, Engine(torch=f"2.8.0+{build}"), graphics=machine.Graphics((card,), ())), codes, build)

    def test_memory(self):
        off = replace(a_computer().memory, page_file=machine.PageFile("off", (), 0))
        full = replace(a_computer().memory, commit_free_mb=900)
        self.assertEqual(self.codes_of(computer.memory), [])
        self.assertEqual(self.codes_of(computer.memory, memory=off), ["no_page_file"])
        self.assertEqual(self.codes_of(computer.memory, memory=full), ["memory_nearly_full"])

    def test_a_file_that_a_security_program_took_from_the_engine(self):
        site = self.root / "site-packages"
        (site / "torch").mkdir(parents=True)
        (site / "torch-2.14.dist-info").mkdir()
        (site / "torch-2.14.dist-info" / "RECORD").write_text("torch/lib/torch_cuda.dll,sha256=x,1\ntorch/lib/c10.dll,,\ntorch/gone.txt,,\n../../Scripts/gone.exe,,\n", encoding="utf-8")
        (site / "torch" / "lib").mkdir()
        (site / "torch" / "lib" / "c10.dll").write_bytes(b"")
        self.assertEqual(self.codes_of(computer.engine, Engine("0.49.0", packages=site)), ["engine_file_gone"])
        (site / "torch" / "lib" / "torch_cuda.dll").write_bytes(b"")
        self.assertEqual(self.codes_of(computer.engine, Engine("0.49.0", packages=site)), [])
        self.assertEqual(self.codes_of(computer.engine, Engine("0.31.0")), ["comfy_too_old"])

    def test_only_what_lies_beside_an_installed_package_is_looked_for_and_a_damaged_list_names_nothing(self):
        site = self.root / "site-packages"
        for name, listed in {
            "damaged": b"damaged/\xff\xfe.dll,,\n", "endless": b"x" * 200_000 + b".dll,,\n", "longer": b"x" * 5000 + b".dll,,\n",
            "elsewhere": b"C:/gone.dll,,\n/gone.dll,,\n//nas/gone.dll,,\nx/../../gone.dll,,\n", "lines": b'"gone\nand gone.dll",,\n', "whole": b"whole/gone.dll,,\n",
        }.items():
            (site / f"{name}-1.dist-info").mkdir(parents=True)
            (site / f"{name}-1.dist-info" / "RECORD").write_bytes(listed)
        (site / "folder-1.dist-info" / "RECORD").mkdir(parents=True)
        around = Around(self.call)
        around._kept = {"engine": Engine("0.49.0", packages=site)}
        self.assertEqual([one.trouble.facts["package"] for one in computer.engine(around)], ["whole-1"])


class Folders(Stage):
    def on_a_drive_of_its_own(self, folder: Path, free: float):
        """This folder lies on another drive with so many bytes left; the first drive has room."""
        self.during(mock.patch.object(os.path, "ismount", lambda path: Path(path) in (folder, Path(folder.anchor))))
        self.during(mock.patch.object(shutil, "disk_usage", lambda path: SimpleNamespace(free=free if Path(path) == folder else 9e11)))

    def test_a_full_drive_is_found_where_the_pictures_lie(self):
        self.on_a_drive_of_its_own(self.places.output, 2e8)
        wrong = self.codes()["disk_full"]
        self.assertEqual(wrong["weight"], "stops")
        self.assertIn(str(self.places.output), wrong["say"])
        said = jobs.explained(self.call, jobs.Failure("OSError", "[Errno 28] No space left on device", "SaveImage")).told("en")["say"]
        self.assertEqual(said, wrong["say"])

    def test_a_full_drive_with_models_only_stops_no_picture(self):
        self.on_a_drive_of_its_own(self.root / "models", 2e8)
        told = self.codes()
        self.assertNotIn("disk_full", told)
        self.assertEqual(told["disk_nearly_full"]["weight"], "watch")

    def test_a_folder_of_models_that_is_gone_is_told_before_the_first_start(self):
        (self.root / "extra_model_paths.yaml").write_text(f"mine:\n  base_path: {self.root / 'gone'}\n  vae: vae\n", encoding="utf-8")
        (self.root / "last_start.json").unlink()
        self.assertIn("models_folder_gone", self.codes())


class Report(Stage):
    def test_nothing_private_is_in_the_bytes(self):
        home = Path.home()
        secrets = {
            "home": str(home), "user": home.name, "address": "203.0.113.17", "address6": "2001:db8:4::2", "mail": "somebody@example.org",
            "token": "hf_abcdefghijklmnopqrstuv", "key": "sk-proj-1234567890abcdef", "password": uuid.uuid4().hex, "folder": "Private Client Work",
        }
        message = (
            f"cannot open {secrets['home']}\\Private Client Work\\portrait of Anna.png at http://{secrets['address']}:8188/x?token={secrets['token']} [{secrets['address6']}] "
            f"for {secrets['mail']}, Authorization: Bearer {secrets['key']}, password={secrets['password']} in /srv/Private Client Work/model.safetensors"
        )
        self.open({"p": {"prompt": [0, "p", {}, {}, []], "outputs": {}, "status": {"messages": [["execution_error", {
            "timestamp": 5, "node_type": "LoadImage", "exception_type": "ValueError", "exception_message": message, "traceback": [f'  File "{secrets["home"]}\\Private Client Work\\ComfyUI\\custom_nodes\\some-pack\\nodes.py", line 12, in load\n']}]]}}})
        written = self.do("check_computer", report=True)["result"]["report"].encode("utf-8")
        for name, secret in secrets.items():
            self.assertNotIn(secret.lower().encode("utf-8"), written.lower(), name)
        self.assertNotIn(str(self.root).encode("utf-8"), written)
        for kept in (b"RTX 4060", b"driver 580.88", b"ValueError", b"custom_nodes/some-pack/nodes.py:12", b"model.safetensors"):
            self.assertIn(kept, written)
        self.assertLess(len(written), 6000)

    def test_a_folder_goes_also_when_the_path_begins_with_a_name(self):
        for home, name in (("/root", "root"), ("/anna", "anna")):
            with self.subTest(home), mock.patch.object(report.machine, "redactor", return_value=machine.Redactor([Path(home)], name, "anna-pc")):
                self.assertEqual(report.without_private(f"cannot open {home}/Private Client Work/portrait of a lady.png here"), "cannot open .../portrait of a lady.png here")
                self.assertEqual(report.without_private("cannot open //anna-pc/My Share/portrait of a lady.png here"), "cannot open .../portrait of a lady.png here")

    def test_versions_and_times_are_not_taken_for_addresses(self):
        text = "ComfyUI 0.49.0, driver 630.20, PyTorch 2.14.1+cu130, at 12:30:45, 1024x1024"
        self.assertEqual(report.without_private(text), text)


class OnlyABench(unittest.TestCase):
    def test_the_persons_own_comfyui_is_never_broken(self):
        for url, arguments in (("http://127.0.0.1:8188", ("main.py", "--base-directory", "x")), ("http://127.0.0.1:8188/", ("main.py", "--base-directory", "x")), ("http://127.0.0.1:8299", ("main.py",))):
            with self.subTest(url), mock.patch.object(places, "last_start", return_value=SimpleNamespace(url=url, arguments=arguments, places=None)), self.assertRaises(SystemExit):
                break_it._bench()


class Alone(unittest.TestCase):
    def test_the_scripts_the_readme_names_lie_where_it_says(self):
        for named in re.findall(r"python ([\w/]+\.py)", (HERE / "README.md").read_text(encoding="utf-8")):
            self.assertTrue((HERE.parent / named).is_file(), named)

    def test_without_the_toolbox_copying_says_where_a_message_goes(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder, "piece", "doctor", "copy_known.py")
            script.parent.mkdir(parents=True)
            shutil.copy(copy_known.__file__, script)
            done = subprocess.run([sys.executable, "-B", str(script)], capture_output=True, encoding="utf-8", check=False)
        self.assertEqual(done.returncode, 1)
        self.assertRegex(done.stderr, r"^The list .*/known_messages\.json yourself\.$")


class Headers(unittest.TestCase):
    def test_a_lora_fits_the_model_it_was_made_for(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            lora, model, other = (Path(folder, name) for name in ("lora", "model", "other"))
            lora.write_bytes(_safetensors({"diffusion_model.blocks.0.attn.to_q.lora_A.weight": [4, 8], "diffusion_model.blocks.1.attn.to_q.lora_A.weight": [4, 8]}))
            model.write_bytes(_safetensors({"model.diffusion_model.blocks.0.attn.to_q.weight": [8, 8], "model.diffusion_model.blocks.1.attn.to_q.weight": [8, 8]}))
            other.write_bytes(_safetensors({"layers.0.wq.weight": [8, 8]}))
            self.assertEqual((silent.fitting(lora, model), silent.fitting(lora, other)), (1, 0))
            other.write_bytes(struct.pack("<Q", 5) + b"xx")
            self.assertIsNone(silent.fitting(lora, other))
