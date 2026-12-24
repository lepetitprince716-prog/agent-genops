import json
import os
import re
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.hub.call import Call
from underlight.hub.places import ForNow, Places
from underlight.hub.troubles import Trouble
from underlight.training import connecting, measured, recipes, running, trainers, values, ways
from underlight.training.layers import pairs
from underlight.training.practice.trainer import read_toml
from underlight.training.trainers import Plan, about, copies, finding, handing, hearing, knowing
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
        hold = ForNow()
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

    def test_every_trainer_is_handed_the_count_the_page_tells(self):
        def every(told):
            return [one for part in (told.values() if isinstance(told, dict) else told) for one in every(part)] if isinstance(told, (dict, list, tuple)) else [str(told)]

        counted = set()
        for recipe in recipes.recipes().values():
            for name, told in about.everyone().items():
                if recipe.base not in told.bases or told.why_not(recipe.base) or not told.runs:
                    continue
                for looks, apart in ((recipe.values["looks"], recipe.values["save_after_looks"]), (18, 4), (7, 4)):
                    now = {**recipe.shipped(16, name), "looks": looks, "save_after_looks": apart}
                    steps, save_every = recipe.steps(47, now)
                    plan = trainers.begin(plan_of(self.place, recipe, name, 16, 47, values=now, total=steps, save_every=save_every), self.place, 1)
                    Path(plan.here).mkdir(parents=True, exist_ok=True)
                    handed = handing.hand(plan)
                    said = trainers.whole_looks(told, steps, save_every, plan.look) or (steps, save_every)
                    with self.subTest(trainer=name, recipe=recipe.id, looks=looks):
                        self.assertLessEqual({str(number) for number in said}, set(every([handed.files, *(run["words"] for run in handed.runs)])))
                    counted.add(name)
        self.assertGreater(len(counted), 5)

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

    def test_a_slow_start_told_in_steps_is_handed_as_steps(self):
        plan = plan_of(self.place, recipes.recipes()["anima-style"], "sd-scripts", 16)
        for warmup, handed in ((100.0, 100), (1.0, 1), (0.05, 0.05)):
            now = trainers.begin(replace(plan, values={**plan.values, "warmup": warmup}), self.place, 1)
            Path(now.here).mkdir(parents=True, exist_ok=True)
            told = handing.hand(now).files["settings.toml"]
            self.assertEqual((told["lr_scheduler"], told["lr_warmup_steps"], type(told["lr_warmup_steps"])), ("constant_with_warmup", handed, type(handed)))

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

    def test_a_trainer_updated_while_comfyui_runs_is_read_again(self):
        self.text("sd/more/a.py", "class A:\n    one: int = 1\n")
        asked = self.copy(), [{"follows": "{program}"}, {"fields": ["more/*.py"]}], "anima_train_network.py"
        before = knowing.words(*asked)
        self.assertIs(knowing.words(*asked), before)
        self.copy("brand_new")
        self.text("sd/more/b.py", "class B:\n    two: int = 2\n")
        self.assertEqual({"brand_new", "two"} & set(before), set())
        self.assertTrue({"brand_new", "one", "two"} <= set(knowing.words(*asked)))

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
        self.text("k/sd-scripts/networks/lora.py", "")
        self.text("k/kohya_gui.py", "")
        self.text("k/pyproject.toml", '[build]\nversion = "9"\n[project]\nname = "x"\nversion = "25.2.1"\n')
        for folder in ("k", "k/sd-scripts"):
            found, = copies.at(about.everyone(), self.base / folder)
            self.assertEqual((found.name, found.folder, found.python), ("kohya_ss 25.2.1", self.base / "k", None), folder)
        self.assertEqual(copies.at(about.everyone(), self.base / "job"), [])

    def test_a_disk_that_a_linux_desktop_opened_is_one_of_the_usual_places(self):
        there = {"/mnt": ["/mnt/c"], "/media": ["/media/me"], "/media/me": ["/media/me/Big 盘"], "/run/media": ["/run/media/me"], "/run/media/me": ["/run/media/me/Data"]}
        with mock.patch.object(finding, "os", mock.Mock()) as system, mock.patch.object(finding, "_folders", lambda place: [Path(name) for name in there.get(place.as_posix(), ())]):
            system.name = "posix"
            self.assertEqual([place.as_posix() for place in finding.roots()][-3:], ["/mnt/c", "/media/me/Big 盘", "/run/media/me/Data"])


SDXL = "sdxl_train_network.py", "train_network.py"
OLDER = *SDXL, "anima_train_network.py"
HOUSES = {
    # Folder as people have it, what lies in it, where its Python is, how it is called, whether it can do Anima.
    "kohya_ss": (["kohya_gui.py", ".release=v28.2.0", *(f"sd-scripts/{name}" for name in OLDER)], ".venv", "kohya_ss 28.2.0", True),
    "kohya_ss-master": (["kohya_gui.py", ".release=v25.2.1", *(f"sd-scripts/{name}" for name in SDXL)], "venv", "kohya_ss 25.2.1", False),
    "AI/kohya_ss": (["kohya_gui.py", ".release=v22.6.2", "library/train_util.py", "networks/lora.py", *SDXL], "venv", "kohya_ss 22.6.2", False),
    "lora-scripts_windows_portable": (["run_gui.bat", "gui.py", "mikazuki/x.py", 'version.json={"version": "2.0.0"}', *(f"scripts/dev/{name}" for name in OLDER)], "python", "SD-Trainer 2.0.0", True),
    "lora-scripts": (["gui.py", "mikazuki/x.py", 'version.json={"version": "2.0.0-dev"}', *(f"scripts/dev/{name}" for name in OLDER)], "venv", "SD-Trainer 2.0.0-dev", True),
    "tools/lora-scripts": (["gui.py", "mikazuki/x.py", *(f"scripts/{name}" for name in SDXL)], "venv", "SD-Trainer", False),
    "lora-scripts-next": (["gui.py", "mikazuki/engines/x.py", "VERSION=3.4.0", "scripts/dev/train_network.py", *(f"vendor/sd-scripts/{name}" for name in OLDER)], "extensions/kohya/.venv", "Next Trainer 3.4.0", True),
    "训练/Next": (["gui.bat", "Next-Trainer/gui.py", "Next-Trainer/mikazuki/engines/x.py", "Next-Trainer/VERSION=3.3.1", *(f"Next-Trainer/vendor/sd-scripts/{name}" for name in OLDER)], "python_embeded", "Next Trainer 3.3.1", True),
    "fluxgym": (["app.py", "models.yaml", "sd-scripts/README.md=v0.9.1", *(f"sd-scripts/{name}" for name in OLDER)], "env", "fluxgym 0.9.1", True),
    "LoRA_Easy_Training_Scripts": (["main.py", "main_ui_files/x.py", "venv/pyvenv.cfg", *(f"backend/sd_scripts/{name}" for name in SDXL)], "backend/sd_scripts/venv", "LoRA Easy Training", False),
    "Anima-Standalone-Trainer": (["training-ui/server.js", "README.md=v2.0.0", "library/train_util.py", "networks/lora.py", *OLDER], "venv", "Anima-Standalone-Trainer 2.0.0", True),
    "Anima-TrainFlow": (["start_trainer.bat", "app.py", "README.md=Anima-TrainFlow-v1.1.0-Portable.7z", *(f"training/sd-scripts/{name}" for name in OLDER)], "python_embeded", "Anima-TrainFlow 1.1.0", True),
    "citron-anima-lora-trainer-ui": (["app.py", "app_configs/accelerate_gpu.yaml", "sd-scripts/README.md=Version 0.13.1", *(f"sd-scripts/{name}" for name in OLDER)], ".venv", "Citron Anima LoRA Trainer 0.13.1", True),
    "Anima-LoRA-Factory-v6.1": (["start.bat", "frontend/index.html=<p>v6.1</p>", "backend/setup_check.py", *(f"backend/sd-scripts/{name}" for name in OLDER)], "venv", "LoRA Factory 6.1", True),
    "wwy-lora-trainer": (["app/envsetup.py", 'version.json={"version": "0.1.11"}', *(f"engines/sd-scripts/{name}" for name in OLDER)], "env", "wwy-lora-trainer 0.1.11", True),
    "Kohya_lora_trainer": (["Kohya_lora_trainer.exe", "../sd-scripts/README.md=v0.12.3", "../sd-scripts/library/train_util.py", "../sd-scripts/networks/lora.py", *(f"../sd-scripts/{name}" for name in OLDER)], "../sd-scripts/venv", "Kohya_lora_param_gui 0.12.3", True),
}
STABILITY, PINOKIO = "StabilityMatrix/Data/Packages/my kohya", "pinokio/api/fluxgym.git"


class Found(Place):
    def setUp(self):
        super().setUp()
        self.disk = self.base / "disk"
        self.disk.mkdir()
        for patch in (mock.patch.object(finding, "roots", lambda: [self.disk]), mock.patch.object(finding, "programs", lambda: []), mock.patch.object(finding.Path, "home", lambda: self.base / "home"), mock.patch.dict(os.environ, {"APPDATA": str(self.base / "home"), "PINOKIO_HOME": ""})):
            patch.start()
            self.addCleanup(patch.stop)

    def house(self, place: str, like: str = "", python: str | None = "") -> Path:
        files, where, _, _ = HOUSES[like or place]
        for file in files:
            name, _, text = file.partition("=")
            self.text(f"disk/{place}/{name}", text)
        return self.python(f"disk/{place}/{where if python == '' else python}") if python is not None else self.disk / place

    def python(self, place: str) -> Path:
        name = "python.exe" if os.name == "nt" else "python"
        in_venv = "Scripts" if os.name == "nt" else "bin"
        file = self.text(f"{place}/{name}" if place.endswith(("python", "python_embeded")) else f"{place}/{in_venv}/{name}", "")
        return Path(os.path.normpath(file))

    def found(self) -> dict[Path, copies.Copy]:
        return {copy.folder: copy for copy in finding.everywhere(about.everyone(), 60)}

    def test_every_house_is_found_with_its_python_and_the_name_people_know(self):
        for place, (_, _, name, anima) in HOUSES.items():
            with self.subTest(place), ForNow() as hold:
                self.base = Path(hold).resolve()
                self.disk = self.base / "disk"
                python = self.house(place)
                found, = copies.at(about.everyone(), self.disk / place)
                self.assertEqual((found.name, found.python, found.can("anima"), found.can("illustrious")), (name, python, anima, True))
                self.assertIn(found.source, [copy.source for copy in self.found().values()])

    def test_a_copy_that_knew_anima_first_gets_the_files_under_its_own_names(self):
        self.house("Anima-Standalone-Trainer")
        copy, = copies.at(about.everyone(), self.disk / "Anima-Standalone-Trainer")
        names = "max_train_steps dataset_config network_module network_args output_dir pretrained_model_name_or_path vae"
        for more, wanted in (("dit_path vae_path qwen3_path", {"dit_path": "anima", "vae_path": "vae", "qwen3_path": "qwen", "network_args": ["mod_dim=0"]}), ("qwen3", {"pretrained_model_name_or_path": "anima", "vae": "vae", "qwen3": "qwen"})):
            self.text("disk/Anima-Standalone-Trainer/anima_train_network.py", "parser = setup_parser()\ndef setup_parser():\n" + "".join(f"    parser.add_argument('--{name}')\n" for name in f"{names} {more}".split()))
            handed = handing.hand(plan_of(self.place, recipes.recipes()["anima-style"], "sd-scripts", 16, source=str(copy.source), files={"dit": "anima", "text_encoder": "qwen", "vae": "vae"}, shows=[], ours=False))
            told = handed.files["settings.toml"]
            self.assertEqual({name: value for name, value in told.items() if value in ("anima", "qwen", "vae") or name == "network_args"}, wanted)
            self.assertEqual(handed.lacks, ())

    def test_the_desktop_program_of_a_window_keeps_its_folders_one_level_further_in(self):
        data = "disk/new folder/NextTrainerData"
        for name in ("gui.py", "mikazuki/engines/x.py", "scripts/dev/train_network.py", "scripts/dev/anima_train_network.py", *(f"vendor/sd-scripts/{name}" for name in OLDER)):
            self.text(f"{data}/{name}", "")
        self.text(f"{data}/mikazuki/VERSION", "3.5.0\n")
        python, source = self.python(f"{data}/extensions/kohya/.venv"), self.base / data / "vendor" / "sd-scripts"
        for named in ("disk/new folder", data, f"{data}/vendor/sd-scripts"):
            found, = copies.at(about.everyone(), self.base / named)
            self.assertEqual((found.name, found.source, found.python), ("Next Trainer 3.5.0", source, python), named)
        self.assertEqual([(copy.name, copy.source, copy.python) for copy in self.found().values()], [("Next Trainer 3.5.0", source, python)])

    def test_what_a_manager_put_away_is_found_whatever_it_is_called(self):
        self.house(STABILITY, "kohya_ss", "venv")
        self.house(PINOKIO, "fluxgym")
        self.text("home/StabilityMatrix/library.json", json.dumps({"LibraryPath": str(self.base / "far" / "library")}))
        self.house("../far/library/Packages/x", "lora-scripts")
        self.text("home/.pinokio/config.json", json.dumps({"home": str(self.base / "p")}))
        self.house("../p/api/k.pinokio/app", "kohya_ss-master")
        self.assertEqual({copy.name for copy in self.found().values()}, {"kohya_ss 28.2.0", "fluxgym 0.9.1", "SD-Trainer 2.0.0-dev", "kohya_ss 25.2.1"})

    def test_a_manager_that_keeps_its_folder_beside_itself_is_found_where_it_was_unpacked(self):
        for place in ("StabilityMatrix-win-x64", "AI/Matrix 新"):
            self.house(f"{place}/Data/Packages/my kohya", "kohya_ss", "venv")
        self.assertEqual(self.found(), {})
        for place in ("StabilityMatrix-win-x64", "AI/Matrix 新"):
            self.text(f"disk/{place}/Data/.sm-portable", "")
        self.assertEqual({folder.relative_to(self.disk).as_posix(): copy.name for folder, copy in self.found().items()}, dict.fromkeys(("StabilityMatrix-win-x64/Data/Packages/my kohya", "AI/Matrix 新/Data/Packages/my kohya"), "kohya_ss 28.2.0"))

    def test_a_start_file_tells_where_the_python_is(self):
        folder, venv = self.house("AI Training/kohya_ss", "kohya_ss", None), self.python("disk/AI Training/venvs/my kohya")
        self.assertIsNone(self.found()[folder].python)
        other = self.python("disk/AI Training/venvs/other")
        for text in (f'cd /d "{folder}"\ncall "{venv.parent / "activate.bat"}"\npython kohya_gui.py', "cd kohya_ss\nset VENV=%~dp0venvs/my kohya\n\"%VENV%/" + f'{venv.parent.name}/{venv.name}" x.py', "rem kohya_ss\n$V = \"$PSScriptRoot/venvs/my kohya\"\n& \"$V/" + f'{venv.parent.name}/Activate.ps1"'):
            self.text("disk/AI Training/start.cmd", "@echo off\n" + text)
            self.text("disk/AI Training/a.bat", f'cd another_kohya_ss\n"{other}" x.py')
            self.assertEqual(self.found()[folder].python, venv, text)
        self.text("disk/AI Training/kohya_ss/gui.ps1", 'Get-Content list.txt | Foreach-Object { $_ -split " " }')
        with mock.patch.dict(os.environ, {"_": str(other)}):
            self.assertEqual(self.found()[folder].python, venv)

    def test_a_program_that_runs_now_shows_its_folder_and_its_python(self):
        folder, python = self.house("../deep/er/and/deeper", "kohya_ss", None), self.python("elsewhere/venv")
        self.assertEqual(self.found(), {})
        with mock.patch.object(finding, "programs", lambda: [(python, ["-u", "sd-scripts/train_network.py", "--x"], str(folder))]):
            self.assertEqual(self.found()[Path(os.path.normpath(folder))].python, python)
            call = Call("en", "shell", Places(self.base, self.base, self.base / "user", self.base, self.base, {}), None)
            copies.look_everywhere(call, about.everyone())
        found, = copies.known(call, about.everyone())
        self.assertEqual(found.python, python, "it is remembered when the program is gone")

    def test_what_is_no_trainer_is_not_opened(self):
        self.house("Photos/2024/kohya_ss", "kohya_ss")
        self.text("disk/Private/letters/a.txt", "")
        self.text("disk/kohya_ss/notes.txt", "")
        opened, scan = [], os.scandir
        with mock.patch.object(finding.os, "scandir", lambda place: opened.append(Path(place)) or scan(place)):
            self.assertEqual(self.found(), {})
        self.assertEqual({place for place in opened if self.disk in (place, *place.parents)}, {self.disk, self.disk / "StabilityMatrix/Data/Packages", self.disk / "pinokio/api"})

    def test_a_slow_disk_does_not_hold_up_the_others(self):
        folder = self.house("kohya_ss").parents[2]
        slow, waits, through, began, ended = self.base / "slow", threading.Event(), threading.Event(), threading.Event(), []
        self.addCleanup(waits.set)
        folders, below = finding._folders, finding._below

        def searched(abouts, names, root):
            yield from below(abouts, names, root)
            if root == self.disk:
                through.set()

        def now():
            """The time is over once the good disk is read. Whoever waits for the slow one, which comes first, looks at the clock only then."""
            if began.is_set() and threading.current_thread() is threading.main_thread():
                through.wait(15)
            return 60.0 if through.is_set() else 0.0

        clock = mock.Mock(monotonic=now)
        with mock.patch.object(finding, "roots", lambda: began.set() or [slow, self.disk]), mock.patch.object(finding, "_folders", lambda place: ended.append(waits.wait(20)) or [] if place == slow else folders(place)), \
                mock.patch.object(finding, "_below", searched), mock.patch.object(finding, "time", clock):
            found = finding.everywhere(about.everyone(), 60)
        self.assertEqual(ended, [], "the slow disk is still being read")
        self.assertEqual([copy.folder for copy in found], [folder])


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

    def test_a_trainer_that_draws_no_bar_is_heard_by_its_own_words(self):
        said = "iteration 11 of 960, loss 0.2\niteration 12 of 960, loss 0.1\n"
        self.assertEqual((hearing._bar(said, "iteration {step} of"), hearing._bar("[7/960]", "[{step}/"), hearing._bar("ready", "iteration {step} of")), ((12, 0), (7, 0), (0, 0)))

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

        for kind in [*hearing._KINDS, "training_failed", "training_silent"]:
            repair = keeper._REPAIRS.get(kind, "train_run")
            self.assertTrue(texts.has(f"trouble.{kind}") and texts.has(f"trouble.{kind}.{repair}"), kind)
        for kind in ({*hearing._KINDS, "training_failed"} - set(keeper._REPAIRS)) | {"training_card_held", "training_out_of_memory_anyway", "training_silent", "training_silent_again", "training_failed_again"}:
            self.assertTrue(texts.has(f"trouble.{kind}.train_run") and texts.has(f"trouble.{kind}.train_try"), kind)

    def test_a_trainer_that_failed_and_never_goes_is_ended(self):
        import sys

        from underlight.training import keeper

        mine = keeper.Keeper.__new__(keeper.Keeper)
        mine.place, mine.plan, mine.ends_it, mine.comfy, mine._answered = self.place, None, False, None, 0.0
        waits = trainers.Command([sys.executable, "-c", "import time; time.sleep(20)"], str(self.base))
        with mock.patch.multiple(keeper, _TICK=0.05, _TO_GO=-1), mock.patch.object(keeper.state, "change_run"), mock.patch.object(keeper.card, "Watch"), \
                mock.patch.multiple(mine, _note=mock.Mock(), _drawing=lambda: True, _let_go=lambda tied, *_: tied.end()), \
                mock.patch.object(keeper.trainers, "seen", lambda *_: trainers.Seen("preparing", ended="failed")):
            code, why, _ = mine._run(waits, 1, 0, self.base / "log.txt")
        self.assertEqual((why, code != 0), ("broken", True))

    def test_trouble_comes_back_in_kinds(self):
        for said, kind in (
            ("torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 20 MiB", "training_out_of_memory"),
            ("RuntimeError: [enforce fail at alloc_cpu.cpp:116] data. DefaultCPUAllocator: not enough memory", "training_main_memory_full"),
            ("x.py: error: unrecognized arguments: --run_control", "training_word_unknown"),
            ("RuntimeError: Error(s) in loading state_dict for UNet:\n size mismatch for a.b: copying", "training_base_unreadable"),
            ("ModuleNotFoundError: No module named 'torch'", "training_python_broken"),
            ("FileNotFoundError: [Errno 2] No such file or directory: 'x'", "training_file_missing"),
            ("OSError: We couldn't connect to 'https://huggingface.co' to load the files", "training_file_missing"),
            ("ERROR No data found. Please verify arguments", "training_no_pictures_found"),
            ("avr_loss is nan", "training_not_a_number"),
            ("something else", "training_failed"),
        ):
            self.assertEqual(hearing.wrong(f"loading\n{said}\nsteps:  10%| | 3/30 [00:01<00:02]\n")[0], kind, said)
        self.assertEqual(hearing.wrong("\n\r\n")[0], "training_silent")
        self.assertEqual(hearing._loss("avr_loss=0.1]\ravr_loss=nan]", "avr_loss=([0-9.]+)"), (0.1, True))

    def test_a_trainer_that_has_nothing_to_train_with_misses_the_pictures(self):
        said = "RuntimeError: No training items - run the cache stages (families/cache.py) first."
        self.assertEqual(hearing.wrong(said)[0], "training_no_pictures_found")

    def test_a_loss_far_from_one_is_read_with_its_power_of_ten(self):
        for told in about.everyone().values():
            if pattern := told.reports.loss if told.reports else "":
                line = pattern.split("(")[0].replace("\\d+", "3")
                for shown, loss in (("0.0143", 0.0143), ("1.52e+3", 1520), ("9.54e-05", 0.0000954)):
                    self.assertEqual(hearing._loss(f"{line}{shown}]", pattern), (loss, False), told.name)

    def test_a_package_a_trainer_goes_on_without_is_not_the_trouble(self):
        warned = "No module named 'triton', continuing without triton"
        self.assertEqual(hearing.wrong(f"{warned}\nException: could not load model\n")[:2], ("training_failed", "Exception: could not load model"))
        self.assertEqual(hearing.wrong("ModuleNotFoundError: No module named 'triton'\n")[0], "training_python_broken")

    def test_a_warning_that_comes_with_the_processor_is_not_the_trouble(self):
        """bitsandbytes misses a package there that nobody needs, and goes on."""
        warned = "Failed to load CPU gemm_4bit_forward from kernels-community: No module named 'kernels'. Please make sure you already `pip install kernels`"
        self.assertEqual(hearing.wrong(f"{warned}\nValueError: something else\n")[:2], ("training_failed", "ValueError: something else"))
        self.assertEqual(hearing.wrong(f"{warned}\nModuleNotFoundError: No module named 'kernels'\n")[0], "training_python_broken")


def style_file(path: Path) -> None:
    import struct

    head = json.dumps({"a": {"dtype": "F32", "shape": [4], "data_offsets": [0, 16]}}).encode()
    path.write_bytes(struct.pack("<Q", len(head)) + head + bytes(16))


class Read(Place):
    def test_layers_are_counted_in_every_way_of_naming_and_the_untouched_ones_are_found(self):
        import struct

        names = {"lora_unet_a.lora_down.weight": 1, "lora_unet_a.lora_up.weight": 1, "lora_unet_a.alpha": 0, "diffusion_model.b.lora_A.weight": 1, "diffusion_model.b.lora_B.weight": 0, "c.d.hada_w1_a": 1, "c.d.diff_b": 1}
        head, body = {"__metadata__": {"a.alpha": "1"}}, b""
        for name, full in names.items():
            head[name] = {"dtype": "F32", "shape": [1], "data_offsets": [len(body), len(body) + 4]}
            body += bytes([full] * 4)
        packed = json.dumps(head).encode()
        file = self.base / "x.safetensors"
        file.write_bytes(struct.pack("<Q", len(packed)) + packed + body)
        self.assertEqual(pairs(file), (3, 1))


class Described(unittest.TestCase):
    def told(self, **more):
        return {**json.loads((HERE / "sd_scripts" / "about.json").read_text(encoding="utf-8")), **more}

    def test_ours_are_read_and_say_only_what_exists(self):
        every = about.everyone()
        self.assertTrue(every)
        for name, told in every.items():
            self.assertTrue(told.licence and told.home.startswith("https://"), name)
            for base, how in told.bases.items():
                self.assertTrue(how.program or told.apart, f"{name} {base}")
            self.assertEqual(connecting.unfit(told), "", name)

    def test_a_trainer_that_wants_another_form_of_the_base_says_so_and_is_not_offered(self):
        every = about.everyone()
        for name, base, why in (("DiffSynth-Studio", "anima", "training_base_names"), ("DiffSynth-Studio", "moss", "training_base_form"), ("diffusers scripts", "illustrious", "training_base_form")):
            self.assertEqual(ways._cannot(mock.Mock(recipe={"base": base}, id="x"), every[name], None, name).code, why)
        self.assertTrue(all(not told.fetch and not told.tried for name, told in every.items() if any(base.cannot for base in told.bases.values())))

    @unittest.skipIf(os.name == "nt", "a link needs special rights there")
    def test_a_pack_behind_a_link_still_knows_its_own(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "pack").symlink_to(HERE, target_is_directory=True)
            self.assertTrue(about.read(str(Path(folder) / "pack" / "sd_scripts")).ours)
        self.assertFalse(about.parse(self.told()).ours)

    def test_what_nobody_understands_is_refused_with_its_place(self):
        for more, says in (({"colour": 1}, "colour"), ({"runs": [{"does": "train", "words": ["rm", "-r"]}]}, "runs 1"), ({"writes": {"../a.toml": {}}}, "writes"), ({"folder": "both"}, "folder"), ({"systems": "windows"}, "systems"),
                           ({"houses": [{"name": "x"}]}, "houses 1"), ({"place": "C:/"}, "place"), ({"stops": {"touch": "C:/x"}}, "stops")):
            with self.assertRaisesRegex(about.Unfit, re.escape(says)):
                about.parse(self.told(**more))

    def test_one_that_is_not_driven_says_why_and_nothing_about_how(self):
        apart = [told for told in about.everyone().values() if told.apart]
        self.assertTrue(apart)
        for told in apart:
            self.assertEqual((told.runs, told.writes, told.fetch), ([], {}, None), told.name)
        with self.assertRaisesRegex(about.Unfit, "not with apart"):
            about.parse(self.told(apart="holds_queue"))
        with self.assertRaisesRegex(about.Unfit, "missing: words"):
            about.parse({name: value for name, value in self.told().items() if name != "words"})

    def test_a_place_that_leads_out_of_the_folder_is_seen_on_every_system(self):
        for path, inside in (("src/a.py", True), ("../a.py", False), ("..\\a.py", False), ("/x/a.py", False), ("\\x\\a.py", False), ("C:/a.py", False), ("{here}/a.py", False)):
            self.assertEqual(about.is_inside(path), inside, path)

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

    def test_prodigy_is_told_a_learning_rate_of_one_until_somebody_sets_another(self):
        """On a small problem prodigyopt 1.1.2 learned nothing in 3000 steps with 5e-05, and all of it in 100 with 1."""
        shipped = recipes.recipes()["anima-style"].shipped(16)
        self.assertEqual(values.together(shipped, {"optimizer": "prodigy"})["learning_rate"], 1)
        self.assertEqual(values.together(shipped, {"optimizer": "prodigy", "learning_rate": 0.5})["learning_rate"], 0.5)
        self.assertEqual(values.together(shipped, {"optimizer": "adafactor"})["learning_rate"], shipped["learning_rate"])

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
