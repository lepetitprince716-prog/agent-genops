import json
import os
import re
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.hub.call import Call
from underlight.hub.places import Places
from underlight.hub.troubles import Trouble
from underlight.training import measured, recipes, running, state, trainers, values, ways
from underlight.training.practice.trainer import read_toml
from underlight.training.trainers import Plan, about, copies, handing, hearing, knowing
from underlight.training.trainers.sd_scripts import connect as sd_scripts

HERE = Path(__file__).parent
CAPTURED = HERE / "sd_scripts" / "captured"


def plan_of(place: Path, recipe: recipes.Recipe, trainer: str, size: int, pictures: int = 40, source: str = "/trainer/source", **more) -> Plan:
    now = recipe.shipped(size, trainer)
    total, apart = recipe.steps(pictures, now)
    return Plan(**{**dict(
        about=str(next(told.place for told in about.everyone().values() if told.name == trainer)), trainer=trainer, version="1", house=trainer, base=recipe.base, python="python", source=source,
        files={role: f"/models/{file}" for role, file in recipe.files.items()}, title="@dots7", values=now, total=total, save_every=apart, look=recipes.look(pictures, now), pictures=str(place / "run" / "pictures"),
        keys=recipe.keys(trainer), shows=running._shows(recipe, recipe.aim, size, "@dots7"), ours=True), **more})


class Place(unittest.TestCase):
    def setUp(self):
        hold = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(hold.cleanup)
        self.base = Path(hold.name).resolve() / "我的 base"
        self.place = self.base / "job"
        self.place.mkdir(parents=True)

    def text(self, name: str, text: str) -> Path:
        file = self.base / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file


class Handed(Place):
    def test_sd_scripts_is_handed_exactly_what_it_was_handed_before_anybody_could_choose(self):
        """`handed.json` was written by the code that knew only this trainer, for three recipes, every card size and both systems."""
        for case in json.loads((CAPTURED / "handed.json").read_text(encoding="utf-8")):
            with self.subTest(recipe=case["recipe"], card=case["card"], system=case["system"]):
                plan = trainers.begin(plan_of(self.place, recipes.recipes()[case["recipe"]], "sd-scripts", case["card"]), self.place, 1)
                Path(plan.here).mkdir(parents=True, exist_ok=True)
                with mock.patch.object(sd_scripts, "os", mock.Mock()) as system:
                    system.name = case["system"]
                    handed = handing.hand(plan)
                said = json.dumps({**handed.files, "words": handed.runs[0]["words"][1:]}, ensure_ascii=False).replace(handing.slashed(self.place), "{place}").replace("/trainer/source/../", "/trainer/").replace(os.path.normpath("/trainer").replace("\\", "/"), "{trainer}")
                now = json.loads(said)
                self.assertEqual(now["settings.toml"], {**case["settings"], **({"sample_prompts": now["settings.toml"].get("sample_prompts")} if case["shows"] else {})})
                self.assertEqual((now["data.toml"], now["words"]), (case["data"], case["words"]))
                self.assertEqual(case["shows"] and json.loads((Path(plan.here) / "shows.json").read_text(encoding="utf-8")), case["shows"])
                self.assertEqual((handed.left_out, handed.lacks), ((), ()))

    def test_what_is_written_reads_back_as_the_same_values(self):
        told = {"a": 5e-05, "b": True, "path": "C:/模型 \"a\"", "general": {"c": [1, 2]}, "datasets": [{"n": 1, "subsets": [{"dir": "x"}]}, {"n": 2}]}
        try:
            import tomllib
        except ModuleNotFoundError:
            self.skipTest("this Python has no reader for TOML")
        self.assertEqual(tomllib.loads(handing.written("a.toml", told)), told)
        self.assertEqual(json.loads(handing.written("a.json", told)), told)
        self.assertIn('"a": 5.0e-05', handing.written("a.yaml", told))
        self.assertIn('"dir": "x"', handing.written("a.yaml", told))
        self.assertEqual(handing.written("a.csv", [{"file": "a, b.png", "words": "x"}]), 'file,words\n"a, b.png",x\n')

    def test_going_on_hands_over_the_state_and_the_whole_length_and_skips_nothing(self):
        plan = plan_of(self.place, recipes.recipes()["anima-style"], "sd-scripts", 16)
        first, = trainers.commands(plan, self.place, 1)
        again, = trainers.commands(plan, self.place, 2, str(self.base / "a b" / "state"), 480)
        told = [read_toml(Path(command.words[-1])) for command in (first, again)]
        self.assertNotIn("resume", told[0])
        self.assertEqual((told[1]["resume"], told[1]["max_train_steps"], told[1]["sample_at_first"]), (handing.slashed(self.base / "a b" / "state"), plan.total, False))
        self.assertNotIn("skip_until_initial_step", told[1])
        self.assertEqual(hearing.begun(self.place, 2), 480)

    def test_moss_gets_its_two_sizes_and_keeps_its_one_folder(self):
        plan = plan_of(self.place, recipes.recipes()["moss-style"], "moss-thin-core", 16)
        for part in (1, 2):
            command, = trainers.commands(plan, self.place, part)
        order = json.loads(Path(command.words[-1]).read_text(encoding="utf-8"))
        self.assertEqual((order["prepare"]["resolutions"], order["train"]["preset"], order["train"]["steps"], order["train"]["out"]), ("768,1024", "lora_r32_fast", plan.total, handing.slashed(self.place / "run" / "all")))
        self.assertEqual(command.environment["PYTHONPATH"] if command.environment.get("PYTHONPATH") else "", "")

    def test_words_that_are_ours_alone_or_unknown_are_told(self):
        plan = plan_of(self.place, recipes.recipes()["anima-style"], "sd-scripts", 16)
        plan = trainers.begin(replace(plan, values={**plan.values, "average": True, "noise_offset": 0.05, "blocks_out": 10, "network": "loha"}), self.place, 1)
        Path(plan.here).mkdir(parents=True)
        handed = handing.hand(plan)
        self.assertEqual(set(handed.left_out), {"average", "noise_offset"})
        self.assertEqual((handed.files["settings.toml"]["blocks_to_swap"], handed.files["settings.toml"]["network_module"]), (10, "networks.loha"))


OLD = '''
import argparse
from library import train_util as tu
from library.sampling import add_sampling_arguments
def setup_parser():
    parser = argparse.ArgumentParser()
    tu.add_training_arguments(parser, True)
    add_sampling_arguments(parser)
    parser.add_argument("--network_module", type=str, default=None)
    parser.add_argument("--qwen3", "-q", type=str, choices=["a", "b"])
    return parser
if __name__ == "__main__":
    args = setup_parser().parse_args()
'''


class Asked(Place):
    def copy(self, more: str = "") -> Path:
        self.text("sd/anima_train_network.py", OLD)
        names = "max_train_steps output_dir dataset_config pretrained_model_name_or_path vae network_dim network_alpha learning_rate lr_scheduler optimizer_type mixed_precision seed resume save_every_n_steps " + more
        self.text("sd/library/train_util.py", "def add_training_arguments(parser, new):\n" + "".join(f'    parser.add_argument("--{name}", type=int, default=3)\n' for name in names.split()) + "def add_masked(parser):\n    parser.add_argument('--other')\n")
        self.text("sd/library/sampling.py", "def add_sampling_arguments(parser):\n    parser.add_argument('--sample_prompts', action='store_true')\n")
        self.text("sd/library/config_util.py", "class A:\n    resolution: int = 1\n    batch_size: int = 1\n    image_dir: str = ''\n    caption_extension: str = ''\n    num_repeats: int = 1\n")
        return self.base / "sd"

    def test_only_words_this_program_takes_are_found(self):
        found = knowing.words(self.copy(), [{"follows": ["{program}"][0]}], "anima_train_network.py")
        self.assertTrue({"network_module", "qwen3", "max_train_steps", "sample_prompts"} <= set(found))
        self.assertNotIn("other", found)
        self.assertEqual((found["qwen3"].choices, found["max_train_steps"].default, found["sample_prompts"].kind), (("a", "b"), 3, "bool"))

    def test_other_ways_to_say_a_word_are_read_too(self):
        self.text("sd/a.py", 'class C:\n    lr: float = 1e-4\ndata = [("epochs", 100, "x", int)]\ndef f(**kwargs):\n    kwargs.get("conv_dim", None)\n')
        self.text("sd/s.json", json.dumps({"properties": {"rank": {"type": "integer", "default": 4}}, "$defs": {"X": {"properties": {"deep": {"enum": ["a"]}}}}}))
        found = knowing.words(self.base / "sd", [{"fields": ["a.py"], "defaults": ["a.py"], "asks": ["a.py"], "schema": ["s.json"]}], "a.py")
        self.assertEqual((found["lr"].default, found["epochs"].default, "conv_dim" in found, found["rank"].default, found["deep"].choices), (1e-4, 100, True, 4, ("a",)))

    def test_an_old_copy_is_handed_only_what_it_knows_and_the_loss_is_told(self):
        plan = plan_of(self.place, recipes.recipes()["anima-style"], "sd-scripts", 16, source=str(self.copy()), ours=False)
        plan = trainers.begin(replace(plan, values={**plan.values, "blocks_out": 10}), self.place, 1)
        Path(plan.here).mkdir(parents=True)
        handed = handing.hand(plan)
        self.assertNotIn("run_control", handed.files["settings.toml"])
        self.assertNotIn("tokenizer_cache_dir", handed.files["settings.toml"])
        self.assertEqual(handed.files["settings.toml"]["network_dim"], 32)
        self.assertTrue({"timesteps", "blocks_out"} <= set(handed.left_out))
        self.assertNotIn("seed", handed.left_out)
        self.assertEqual(handed.lacks, ())
        self.assertFalse(handing.takes(plan, "blocks_out", 20))

    def test_a_copy_without_a_word_it_must_know_is_refused(self):
        self.text("sd/anima_train_network.py", "parser = setup_parser()\ndef setup_parser():\n    parser.add_argument('--seed')\n")
        plan = trainers.begin(plan_of(self.place, recipes.recipes()["anima-style"], "sd-scripts", 16, source=str(self.base / "sd"), ours=False), self.place, 1)
        Path(plan.here).mkdir(parents=True)
        self.assertIn("settings.toml:max_train_steps", handing.hand(plan).lacks)

    def test_a_copy_is_found_by_its_house_with_its_python_and_version(self):
        self.copy()
        self.text("sd/train_network.py", "")
        self.text("sd/networks/lora.py", "")
        self.text("sd/README.md", "# x\nVersion 0.13.0 of today\n")
        python = self.text("sd/venv/Scripts/python.exe" if os.name == "nt" else "sd/venv/bin/python", "")
        found, = copies.at(about.everyone(), self.base / "sd")
        self.assertEqual((found.name, found.python, found.can("anima"), found.can("illustrious"), found.ours), ("sd-scripts 0.13.0", python, True, False, False))

    def test_the_house_around_it_is_found_from_inside(self):
        (self.base / "k").mkdir()
        self.copy()
        self.text("sd/train_network.py", "")
        (self.base / "sd").rename(self.base / "k" / "sd-scripts")
        self.text("k/kohya_gui.py", "")
        self.text("k/pyproject.toml", '[build]\nversion = "9"\n[project]\nname = "x"\nversion = "25.2.1"\n')
        for folder in ("k", "k/sd-scripts"):
            found, = copies.at(about.everyone(), self.base / folder)
            self.assertEqual((found.name, found.folder, found.python), ("kohya_ss 25.2.1", self.base / "k", None), folder)
        self.assertEqual(copies.at(about.everyone(), self.base / "job"), [])


class Heard(Place):
    def real(self, name: str):
        here = self.place / "run" / "part1"
        (here / "style_run").mkdir(parents=True)
        for file, text in json.loads((CAPTURED / f"{name}.json").read_text(encoding="utf-8")).items():
            # Captured on Windows; elsewhere the trainer writes this system's own separator.
            text = text.replace("\\\\", json.dumps(os.sep)[1:-1]).replace("{here}", json.dumps(str(here), ensure_ascii=False)[1:-1])
            (here / "style_run" / file).write_text(text, encoding="utf-8")
        for file in ("style-step00000005.safetensors", "style.safetensors", "style-step00000005-state/train_state.json", "style-step00000005-state/random_states_0.pkl"):
            (here / file).parent.mkdir(exist_ok=True)
            style_file(here / file) if file.endswith("tensors") else (here / file).write_text("{}")
        return here

    def plan(self, total=8, save_every=5) -> Plan:
        return replace(plan_of(self.place, recipes.recipes()["anima-style"], "sd-scripts", 16), total=total, save_every=save_every)

    def seen(self, **more):
        return trainers.seen(self.plan(**more), self.place, 1)

    def test_what_the_real_trainer_wrote_when_it_was_stopped(self):
        here = self.real("stopped")
        seen = self.seen()
        self.assertEqual((seen.step, seen.ended, seen.resume_step, seen.error), (5, "stopped", 5, ""))
        self.assertEqual(Path(seen.resume), here / "style-step00000005-state")
        self.assertEqual([step for step, _ in seen.versions], [5])
        self.assertAlmostEqual(seen.seconds_per_step, 5.389, 2)

    def test_steps_after_a_pause_are_added_to_what_was_there(self):
        here = self.real("stopped")
        (here / "start.json").write_text('{"begins": 480, "resume": "x"}')
        seen = self.seen(total=960, save_every=5)
        self.assertEqual((seen.step, seen.resume_step, [step for step, _ in seen.versions]), (485, 485, [485]))

    def test_the_last_file_stands_for_the_last_step(self):
        self.real("finished")
        (self.place / "run" / "part1" / "log.txt").write_text("steps: 100%| | 8/8 [00:10<00:00,  1.25s/it, avr_loss=0.05]\nmodel saved.\n")
        seen = self.seen()
        self.assertEqual((seen.ended, seen.step, [step for step, _ in seen.versions]), ("finished", 8, [5, 8]))

    def test_a_state_that_was_not_finished_is_not_gone_on_from(self):
        here = self.real("stopped")
        (here / "style-step00000005-state" / "train_state.json").replace(here / "gone.json")
        self.assertEqual(self.seen().resume, "")

    def test_a_stop_is_only_sent_when_the_trainer_listens(self):
        here = self.real("stopped")
        self.assertFalse(trainers.ask_to_stop(self.plan(), self.place, 1))
        status = here / "style_run" / "status.json"
        status.write_text(status.read_text(encoding="utf-8").replace('"state": "stopped"', '"state": "running"'), encoding="utf-8")
        self.assertTrue(trainers.ask_to_stop(self.plan(), self.place, 1))
        order, = (here / "style_run" / "commands").glob("*_stop.json")
        self.assertEqual(json.loads(order.read_text())["command"], "stop")

    def test_copies_from_before_the_status_files_are_heard_by_their_log(self):
        """Captured from sd-scripts of July 2026 and from the one in kohya_ss 25.2.1, both on a real card."""
        for name, pace, loss in (("older-anima", 1.6, 0.00566), ("older-sdxl", 2.13, 0.00525)):
            here = self.place / "run" / "part1"
            state_ = here / "style-step00000030-state"
            state_.mkdir(parents=True, exist_ok=True)
            (state_ / "random_states_0.pkl").write_text("")
            for file in ("style-step00000015.safetensors", "style-step00000030.safetensors", "style.safetensors"):
                style_file(here / file)
            log = (CAPTURED / f"{name}.txt").read_bytes()
            (here / "log.txt").write_bytes(log)
            seen = self.seen(total=30, save_every=15)
            self.assertEqual((seen.phase, seen.step, seen.seconds_per_step, seen.loss, seen.ended, seen.resume_step), ("training", 30, pace, loss, "finished", 30), name)
            self.assertEqual([step for step, _ in seen.versions], [15, 30])
            (here / "log.txt").write_bytes(log[: log.index(b"/30 [00:") - 20])
            self.assertEqual(self.seen(total=60, save_every=15).ended, "")

    def test_a_file_that_is_still_being_written_is_no_version_yet(self):
        here = self.real("stopped")
        whole = (here / "style-step00000005.safetensors").read_bytes()
        (here / "style-step00000005.safetensors").write_bytes(whole[:-1])
        self.assertEqual(self.seen().versions, ())

    def test_looks_are_turned_into_steps(self):
        here = self.place / "run"
        for name in ("x_e4.bin", "x_e12.bin", "x_e4.txt"):
            (here / name).write_text("") if here.mkdir(exist_ok=True) is None else None
        self.assertEqual([number for number, _ in hearing._numbered(here, "x_e{epoch}.bin", 7.5)], [30, 90])

    def test_every_kind_of_trouble_has_words_and_a_way_out(self):
        from underlight.hub import texts
        from underlight.training import keeper

        for kind in [*hearing._KINDS, "training_failed"]:
            repair = keeper._REPAIRS.get(kind, "train_run")
            self.assertTrue(texts.has(f"trouble.{kind}") and texts.has(f"trouble.{kind}.{repair}"), kind)

    def test_trouble_comes_back_in_kinds(self):
        for said, kind in (
            ("torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 20 MiB", "training_out_of_memory"),
            ("RuntimeError: [enforce fail at alloc_cpu.cpp:116] data. DefaultCPUAllocator: not enough memory", "training_main_memory_full"),
            ("x.py: error: unrecognized arguments: --run_control", "training_word_unknown"),
            ("RuntimeError: Error(s) in loading state_dict for UNet:\n size mismatch for a.b: copying", "training_base_unreadable"),
            ("ModuleNotFoundError: No module named 'torch'", "training_python_broken"),
            ("FileNotFoundError: [Errno 2] No such file or directory: 'x'", "training_file_missing"),
            ("ERROR No data found. Please verify arguments", "training_no_pictures_found"),
            ("avr_loss is nan", "training_not_a_number"),
            ("something else", "training_failed"),
        ):
            self.assertEqual(hearing.wrong(f"loading\n{said}\nsteps:  10%| | 3/30 [00:01<00:02]\n")[0], kind, said)
        self.assertEqual(hearing._loss("avr_loss=0.1]\ravr_loss=nan]", "avr_loss=([0-9.]+)"), (0.1, True))


def style_file(path: Path) -> None:
    import struct

    head = json.dumps({"a": {"dtype": "F32", "shape": [4], "data_offsets": [0, 16]}}).encode()
    path.write_bytes(struct.pack("<Q", len(head)) + head + bytes(16))


class Described(unittest.TestCase):
    def told(self, **more):
        return {**json.loads((HERE / "sd_scripts" / "about.json").read_text(encoding="utf-8")), **more}

    def test_ours_are_read_and_say_only_what_exists(self):
        every = about.everyone()
        self.assertTrue(every)
        for name, told in every.items():
            self.assertTrue(told.licence and told.home.startswith("https://"), name)
            for base, how in told.bases.items():
                self.assertIn(base, recipes.bases(), name)
                self.assertLessEqual(set(how.files), set(recipes.bases()[base]["files"]), name)
            for word in {**told.words, **{word: 1 for base in told.bases.values() for word in base.words}}:
                self.assertIn(word, values.WORDS, name)
            for word, rule in told.words.items():
                named = rule.get("as") if isinstance(rule, dict) else None
                if values.WORDS[word].kind == "choice" and isinstance(named, dict):
                    self.assertLessEqual(set(named), set(values.WORDS[word].choices) | {"*"}, f"{name} {word}")

    def test_what_nobody_understands_is_refused_with_its_place(self):
        for more, says in (({"colour": 1}, "colour"), ({"runs": [{"does": "train", "words": ["rm", "-r"]}]}, "runs 1"), ({"writes": {"../a.toml": {}}}, "writes"), ({"folder": "both"}, "folder"), ({"systems": "windows"}, "systems"),
                           ({"houses": [{"name": "x"}]}, "houses 1"), ({"place": "C:/"}, "place"), ({"stops": {"touch": "C:/x"}}, "stops")):
            with self.assertRaisesRegex(about.Unfit, re.escape(says)):
                about.parse(self.told(**more))

    def test_nobody_outside_its_folder_knows_a_trainer_by_name(self):
        names = [name for name in about.everyone()] + ["sd_scripts", "moss_thin", "kohya", "musubi", "OneTrainer", "ai-toolkit"]
        folder = HERE.parent
        for file in [*folder.glob("*.py"), *HERE.glob("*.py"), *(folder.parent / "desk" / "page" / "training").glob("*.js")]:
            if not file.name.startswith("test_"):
                text = file.read_text(encoding="utf-8").lower()
                self.assertEqual([name for name in names if name.lower() in text], [], file.name)


class Values(unittest.TestCase):
    def test_a_value_is_checked_and_rounded_and_given_back(self):
        shipped = {"resolution": 1024, "rank": 32, "alpha": 16, "optimizer": "adamw8bit"}
        mine = values.with_changes(shipped, {}, {"resolution": 700, "rank": 16})
        self.assertEqual(mine, {"resolution": 704, "rank": 16})
        self.assertEqual(values.together(shipped, mine)["alpha"], 8, "alpha moves with rank")
        self.assertEqual(values.with_changes(shipped, mine, {"resolution": 1024, "rank": None}), {})
        self.assertEqual(values.together(shipped, {}, {"resolution": 768}, {"resolution": 640})["resolution"], 640)
        for wrong in ({"learning_rate": 0.5}, {"rank": 3000}, {"optimizer": "SGD"}, {"checkpointing": 1}, {"colour": 1}, {"optimizer_args": ["x"]}):
            with self.assertRaises(Trouble, msg=str(wrong)):
                values.with_changes(shipped, {}, wrong)
        self.assertEqual(values.with_changes(shipped, {}, {"optimizer": "prodigy", "learning_rate": 1}), {"optimizer": "prodigy", "learning_rate": 1})

    def test_only_words_of_ours_stand_in_recipes(self):
        for name, recipe in recipes.recipes().items():
            told = [recipe.values, *recipe.ladder, *(own.get("values", {}) for own in recipe.own.values()), *({n: v for n, v in card.items() if n != "shows"} for card in recipe.cards.values())]
            for one in told:
                for word, value in one.items():
                    self.assertEqual(values.checked(word, value), value, f"{name} {word}")
            self.assertLessEqual(set(recipe.own), set(about.everyone()), name)


class Measured(Place):
    def test_the_newest_measure_counts_and_a_try_never_covers_a_whole_training(self):
        line = {"trainer": "a", "version": "1", "house": "a", "base": "b", "card": "c", "gb": 16, "resolution": 1024, "batch": 1, "gather": 1, "blocks_out": 0, "squeeze": "none", "steps": 900, "seconds": 2.0, "mib": 1, "whole": True, "date": "2026-01-01"}
        measured.remember(self.base, line)
        measured.remember(self.base, {**line, "seconds": 9.0, "whole": False, "date": "2026-02-01"})
        measured.remember(self.base, {**line, "resolution": 640, "seconds": 1.0})
        self.assertEqual(measured.closest(measured.lines(self.base), trainer="a", resolution=1024)["seconds"], 2.0)
        measured.remember(self.base, {**line, "seconds": 3.0, "date": "2026-03-01"})
        self.assertEqual([one["seconds"] for one in measured.lines(self.base)], [1.0, 3.0])


if __name__ == "__main__":
    unittest.main()
