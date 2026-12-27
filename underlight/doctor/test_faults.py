import json
import os
import subprocess
import sys
import threading
import time
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.doctor import checks, diary, operations, silent, starting, try_start
from underlight.doctor.faults import broken, faults
from underlight.setup.process import _age, process_began
from underlight.doctor.stage import Stage
from underlight.hub import places

SAMPLES = json.loads(Path(__file__).with_name("samples").joinpath("comfyui_0_49.json").read_text(encoding="utf-8"))
NEEDS_THE_PERSON = {"negative_ignored", "lora_for_another"}


class EveryFault(Stage):
    def test_there_are_at_least_twenty(self):
        self.assertGreaterEqual(len(faults), 20)


def prove(name: str):
    def test(self: Stage) -> None:
        fault = faults[name]
        self.assertNotIn(fault.code, self.codes())
        with broken(name, self.bench):
            comfy = None
            if fault.restart:
                hangs = fault.code == "pack_hangs_start"
                self.during(mock.patch.object(starting, "PATIENCE", 0.1))
                process = self.start(0) if hangs else self.start()
                if hangs:
                    self.until_loading("weather-nodes")
                self.assertEqual(process.poll() is None, hangs)
            if fault.code == "pack_in_the_way":
                self.open(_history(SAMPLES["pack_in_the_way"], self.root))
            elif name in SILENT:
                comfy = self.open()
            seen = self.codes()
            self.assertIn(fault.code, seen, fault.about)
            if fault.code in NEEDS_THE_PERSON:
                self.assertEqual(seen[fault.code]["repairs"], [])
                return
            for _ in range(2):
                way = seen[fault.code]["repairs"][0]
                answer = self.do(way["do"], **way["with"])
                self.assertTrue(answer["ok"], answer)
                if comfy:
                    self.assertEqual(answer["result"]["state"], "drawing again")
                    self.assertNotIn(fault.code, [f.trouble.code for f in silent.faults(comfy.graphs[-1])])
                    return
                seen = self.codes()
                if fault.code not in seen:
                    break
            self.assertNotIn(fault.code, seen)
            if fault.restart:
                self.start()
                self.call = self.closed
                self.assertFalse({"pack_stops_start", "pack_hangs_start", "start_broke_off", fault.code} & set(self.codes()))
        self.assertNotIn(fault.code, self.codes())

    test.__doc__ = f"{name}: {faults[name].about}"
    return test


SILENT = {"words_rewritten", "negative_ignored", "lora_half_loaded", "lora_not_connected", "lora_for_another", "wrong_text_encoder", "size_too_large"}
for _name in faults:
    setattr(EveryFault, f"test_{_name}", prove(_name))


class Starting(Stage):
    def test_a_hanging_start_is_closed_before_it_is_tried_again(self):
        self.during(mock.patch.object(starting, "PATIENCE", 0.1))
        with broken("pack_hangs_start", self.bench):
            process = self.start(0)
            self.until_loading("weather-nodes")
            self.do("repair", id="pack_hangs_start:weather-nodes")
            self.assertIsNotNone(process.wait(60))

    def test_two_packs_that_stop_the_start_are_both_put_aside(self):
        self.start()
        with broken("pack_stops_start", self.bench), broken("pack_ends_start_early", self.bench):
            self.start()
            answer = self.do("repair", id="packs_not_tried")
            self.assertEqual(answer["result"]["state"], "repaired", answer)
            left = {path.name for path in self.bench.packs.iterdir()}
            self.assertEqual({"weather-nodes.disabled", "a-weather-nodes.disabled", "underlight-sketchiii"}, left)

    def test_a_comfyui_that_is_closed_as_soon_as_it_is_up_did_start(self):
        main = self.root / "main.py"
        main.write_text(main.read_text(encoding="utf-8").replace("time.sleep(0.4)\n", ""), encoding="utf-8")
        self.start()
        self.assertEqual(diary.read().state, "up")
        self.assertNotIn("start_broke_off", self.codes())

    def test_a_pack_that_ends_the_start_after_the_note_began_is_found_too(self):
        # Linux gives folders in no fixed order, so our note may begin before the pack that ends the start.
        (self.bench.packs / "z-nodes").mkdir()
        (self.bench.packs / "z-nodes" / "__init__.py").write_text("", encoding="utf-8")
        (self.bench.packs / "z-nodes" / "prestartup_script.py").write_text("import os\n\nos._exit(3)\n", encoding="utf-8")
        self.start()
        self.assertIn("start_broke_off", self.codes())
        answer = self.do("repair", id="start_broke_off")
        self.assertEqual(answer["result"]["state"], "repaired", answer)
        self.assertTrue((self.bench.packs / "z-nodes.disabled").is_dir())

    def test_a_pack_that_fails_just_before_the_door_opens_is_noted(self):
        folder = str(self.bench.packs)
        log = SimpleNamespace(logs=[{"m": f"Cannot import {os.path.join(folder, 'weather-nodes')} module for custom nodes: No module named 'x'\n"}])
        up = SimpleNamespace(PromptServer=SimpleNamespace(instance=SimpleNamespace(port=1)))
        note = diary.Start(folders=[folder])
        with mock.patch.dict(sys.modules, {"app.logger": log, "server": up}), mock.patch.object(diary, "_look"):
            diary._follow(note)
        self.assertEqual((diary.read().state, diary.read().failed), ("up", {"weather-nodes": "No module named 'x'"}))

    def test_two_writers_never_spoil_the_note(self):
        note = diary.Start(failed={str(n): "x" * 200 for n in range(50)})

        def write() -> None:
            for _ in range(40):
                diary.write(note)

        writers = [threading.Thread(target=write) for _ in range(4)]
        for writer in writers:
            writer.start()
        for writer in writers:
            writer.join()
        note.state = "ended"
        diary.write(note)
        self.assertEqual(diary.read(), note)
        self.assertEqual([path.name for path in diary.NOTE.parent.iterdir()], [diary.NOTE.name])

    def test_a_note_that_a_scanner_holds_for_a_moment_is_still_written(self):
        held, naps = diary.NOTE.open(encoding="utf-8"), []
        self.addCleanup(held.close)

        def asleep(seconds):
            naps.append(seconds)
            if sum(naps) >= 0.3:
                held.close()

        with mock.patch.object(diary, "time", mock.Mock(sleep=asleep)):
            diary.write(diary.Start(state="ended", loading="weather-nodes"))
        self.assertEqual((diary.read().state, diary.read().loading), ("ended", "weather-nodes"))

    def test_a_pack_that_ends_the_start_at_once_is_named_and_not_the_one_before_it(self):
        for name, text in (("good-nodes", "import time\ntime.sleep(0.3)\n"), ("killer", "import os\nos._exit(3)\n")):
            (self.bench.packs / name).mkdir()
            (self.bench.packs / name / "__init__.py").write_text(text, encoding="utf-8")
        self.start()
        self.assertEqual(self.codes()["pack_stops_start"]["facts"]["pack"], "killer")
        self.assertEqual(self.do("repair", id="pack_stops_start:killer")["result"]["state"], "repaired")
        self.assertTrue((self.bench.packs / "good-nodes").is_dir() and (self.bench.packs / "killer.disabled").is_dir())

    def test_the_reason_is_told(self):
        with broken("pack_stops_start", self.bench):
            self.start()
            answer = self.do("repair", id="pack_stops_start:weather-nodes")
            self.assertIn("sys.exit(1)", answer["result"]["did"])

    def test_a_start_that_no_pack_stops_is_not_blamed_on_one(self):
        (self.bench.packs / "good-nodes").mkdir()
        (self.bench.packs / "good-nodes" / "__init__.py").write_text("", encoding="utf-8")
        self.start()
        (self.root / "server.py").write_text("raise RuntimeError('database is locked')\n", encoding="utf-8")
        main = self.root / "main.py"
        main.write_text(main.read_text(encoding="utf-8").replace("if args.quick_test_for_ci:", "import server\nif args.quick_test_for_ci:"), encoding="utf-8")
        self.start()
        self.assertIn("start_broke_off", self.codes())
        answer = self.do("repair", id="start_broke_off")
        self.assertEqual(answer["trouble"]["code"], "start_needs_help")
        self.assertIn("database is locked", answer["trouble"]["say"])
        self.assertTrue((self.bench.packs / "good-nodes").is_dir())

    def test_a_start_that_is_only_slow_accuses_nobody(self):
        (self.bench.packs / "slow-nodes").mkdir()
        (self.bench.packs / "slow-nodes" / "__init__.py").write_text("import time\nfor n in range(60):\n    print(n, flush=True)\n    time.sleep(0.1)\n", encoding="utf-8")
        self.start()
        note = diary.read()
        self.assertEqual(note.state, "up")
        note.good = []
        diary.write(note)
        with mock.patch.object(starting, "LONGEST_REPAIR", 2), mock.patch.object(starting, "SHORTEST_TRY", 1):
            answer = self.do("repair", id="packs_not_tried")
        self.assertFalse(answer["ok"], answer)
        self.assertEqual(answer["trouble"]["code"], "start_is_slow")
        self.assertTrue((self.bench.packs / "slow-nodes").is_dir())

    @unittest.skipUnless(find_spec("psutil"), "without psutil only the output tells whether a start goes on")
    def test_a_pack_that_works_in_silence_does_not_hang(self):
        (self.bench.packs / "slow-nodes").mkdir()
        (self.bench.packs / "slow-nodes" / "__init__.py").write_text("import time\nuntil = time.monotonic() + 60\nwhile time.monotonic() < until:\n    pass\n", encoding="utf-8")
        with mock.patch.object(try_start, "STUCK", 1):
            self.assertEqual(try_start.try_start(places.last_start(), ["slow-nodes"], 6).how, "slow")

    def test_the_pack_that_was_loading_when_somebody_closed_a_slow_start_stays(self):
        (self.bench.packs / "good-nodes").mkdir()
        (self.bench.packs / "good-nodes" / "__init__.py").write_text("", encoding="utf-8")
        diary.write(diary.Start(state="ended", loading="good-nodes", since=time.time(), folders=[str(self.bench.packs)]))
        answer = self.do("repair", id="pack_stops_start:good-nodes")
        self.assertEqual(answer["result"]["state"], "repaired", answer)
        self.assertTrue((self.bench.packs / "good-nodes").is_dir())

    def test_a_start_that_goes_on_is_not_called_fine(self):
        diary.write(diary.Start(pid=os.getpid(), began=process_began(os.getpid()), since=time.time() - 100, folders=[str(self.bench.packs)]))
        self.assertIn("start_goes_on", self.codes())
        self.assertEqual(self.do("repair", id="packs_not_tried")["trouble"]["code"], "start_goes_on")

    def test_what_nobody_had_time_to_look_at_is_neither_fine_nor_repaired(self):
        real, looks = checks.look_over, []

        def busy(call, around=None, seconds=6.5):
            looks.append(1)
            seen = real(call, around, seconds)
            return seen if len(looks) < now else replace(seen, wrong=(), unknown=("packs",))

        for now, told in ((1, "not_looked_at"), (2, "too busy")):
            looks.clear()
            with broken("pack_twice", self.bench), mock.patch.object(operations, "look_over", busy):
                id = next(one.id for one in real(self.call).wrong if one.trouble.code == "pack_twice")
                self.assertIn(told, str(self.do("repair", id=id)))

    def test_a_process_is_known_by_when_it_began(self):
        began = time.time()
        process = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        self.addCleanup(process.stdin.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        there = time.time()
        time.sleep(2)
        self.assertGreater(process_began(process.pid), began - 1)
        self.assertLess(process_began(process.pid), there + 1)
        process.kill()
        process.wait()
        self.assertIsNone(process_began(process.pid))
        self.assertIsNone(process_began(0))

    def test_a_number_that_another_program_has_now_is_not_our_start(self):
        diary.write(diary.Start(pid=os.getpid(), began=time.time() - 9000, since=time.time(), folders=[str(self.bench.packs)]))
        self.assertIn("start_broke_off", self.codes())
        with mock.patch.object(starting.os, "kill") as kill:
            starting._close(os.getpid(), time.time() - 9000)
        # Signal 0 only asks whether the process is there.
        self.assertEqual([call for call in kill.call_args_list if call.args[1] != 0], [])

    def test_a_line_of_proc_is_read(self):
        line = "4242 (python (3) x) {} 1 4242 4242 0 -1 4194304 100 0 0 0 5 1 0 0 20 0 1 0 12000 1000 50 18446744073709551615\n"
        self.assertEqual(_age(line.format("S"), 150.0, 100), 30.0)
        self.assertIsNone(_age(line.format("Z"), 150.0, 100))


def _history(sample: dict, root: Path) -> dict:
    """The entry as ComfyUI's history has it, with the folders of this stage."""
    error = json.loads(json.dumps(sample["error"]).replace("C:\\\\ComfyUI", json.dumps(str(root))[1:-1]))
    return {"p": {"prompt": [0, "p", sample["graph"], {}, []], "outputs": {}, "status": {"messages": [["execution_start", {"timestamp": 1}], ["execution_error", {**error, "timestamp": int(time.time() * 1000)}]]}}}
