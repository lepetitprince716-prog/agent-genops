import json
import os
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.models import catalogue
from underlight.training import recipes, trainers
from underlight.training.practice.trainer import read_toml
from underlight.training.trainers import copies, about, handing
from underlight.training.trainers.musubi_tuner import connect
from underlight.training.trainers.test_trainers import Place, plan_of, style_file

HERE = Path(__file__).parent
COMMON = """dataset_config max_train_steps output_dir output_name save_every_n_steps save_state save_last_n_steps_state gradient_accumulation_steps sdpa mixed_precision save_precision
max_data_loader_n_workers persistent_data_loader_workers no_metadata metadata_title network_module network_dim network_alpha learning_rate seed gradient_checkpointing optimizer_type optimizer_args
lr_scheduler lr_warmup_steps timestep_sampling discrete_flow_shift sigmoid_scale weighting_scheme fp8_base blocks_to_swap resume dit vae"""
DATA = "resolution caption_extension batch_size enable_bucket bucket_no_upscale image_directory cache_directory num_repeats"


class MusubiTuner(Place):
    def copy(self, own: str = "fp8_scaled convrot_int8 text_encoder", common: str = COMMON) -> Path:
        def parser(names):
            return "def add(parser):\n" + "".join(f'    parser.add_argument(\n        "--{name}",\n        type=str,\n    )\n' for name in names.split())

        self.text("m/src/musubi_tuner/training/parser_common.py", parser(common))
        self.text("m/src/musubi_tuner/krea2_train_network.py", parser(own))
        self.text("m/src/musubi_tuner/dataset/config_utils.py", "class A:\n" + "".join(f"    {name}: str = ''\n" for name in DATA.split()))
        self.text("m/pyproject.toml", '[project]\nname = "musubi-tuner"\nversion = "0.3.6"\n')
        return self.base / "m"

    def plan(self, size: int = 16, **more):
        return plan_of(self.place, recipes.recipes()["krea2-style"], "musubi-tuner", size, **{"ours": False, **more})

    def settings(self, plan, part: int = 1, *going_on):
        commands = trainers.commands(plan, self.place, part, *going_on)
        return commands, read_toml(Path(commands[-1].words[-1]))

    def test_a_16_gb_card_gets_what_ran_on_one(self):
        commands, told = self.settings(self.plan(source=str(self.copy())))
        self.assertEqual([command.does for command in commands], ["prepare", "prepare", "train"])
        self.assertIn("/models/qwen-image-vae", commands[0].words)
        self.assertIn("/models/qwen3vl-4b", commands[1].words)
        ran = {"network_module": "networks.lora_krea2", "network_dim": 32, "network_alpha": 32, "sdpa": True, "mixed_precision": "bf16", "save_precision": "bf16", "fp8_base": True, "fp8_scaled": True, "blocks_to_swap": 16,
               "gradient_checkpointing": True, "optimizer_type": "adamw8bit", "learning_rate": 1e-4, "timestep_sampling": "shift", "discrete_flow_shift": 2.5, "weighting_scheme": "none", "save_state": True, "seed": 42}
        self.assertEqual({name: told.get(name) for name in ran}, ran)
        self.assertEqual((told["max_train_steps"], told["save_every_n_steps"]), (640, 160))
        self.assertIn("[general]", (self.place / "run" / "part1" / "data.toml").read_text(encoding="utf-8"))
        data = handing.hand(trainers.begin(self.plan(source=str(self.base / "m")), self.place, 1)).files["data.toml"]
        self.assertEqual((data["general"]["resolution"], data["datasets"][0]["cache_directory"]), ([768, 768], handing.slashed(self.place / "run" / "prepared")))
        self.assertTrue(data["datasets"][0]["image_directory"].startswith(handing.slashed(self.place)))

    def test_a_24_gb_card_keeps_all_blocks(self):
        _, told = self.settings(self.plan(24))
        self.assertNotIn("blocks_to_swap", told)

    def test_no_more_blocks_wait_outside_than_the_trainer_allows(self):
        for asked, handed in ((16, 16), (26, 26), (40, 26)):
            plan = self.plan(source=str(self.copy()))
            _, told = self.settings(replace(plan, values={**plan.values, "blocks_out": asked}))
            self.assertEqual(told["blocks_to_swap"], handed)

    def test_after_a_pause_nothing_is_prepared_again(self):
        commands, told = self.settings(self.plan(), 2, str(self.base / "state"), 320)
        self.assertEqual([command.does for command in commands], ["train"])
        self.assertEqual((told["resume"], told["max_train_steps"]), (handing.slashed(self.base / "state"), 640))

    def test_a_copy_that_lacks_a_word_says_so(self):
        plan = self.plan(source=str(self.copy(own="text_encoder")))
        handed = handing.hand(replace(plan, values={**plan.values, "noise_offset": 0.05, "squeeze": "int8"}))
        self.assertEqual((set(handed.left_out), handed.lacks), ({"noise_offset", "squeeze"}, ()))
        plan = self.plan(source=str(self.copy(common=COMMON.replace("max_train_steps", ""))))
        self.assertEqual(handing.hand(plan).lacks, ("train.toml:max_train_steps",))

    def test_warming_up_goes_with_a_pace_that_stays(self):
        for given, handed in ((100.0, 100), (0.05, 0.05)):
            plan = self.plan()
            told = handing.hand(replace(plan, values={**plan.values, "warmup": given})).files["train.toml"]
            self.assertEqual((told["lr_scheduler"], told["lr_warmup_steps"], type(told["lr_warmup_steps"])), ("constant_with_warmup", handed, type(handed)))

    def test_adafactor_keeps_to_the_learning_rate_of_the_plan(self):
        ours, theirs = ["relative_step=False", "scale_parameter=False"], ["relative_step=True"]
        for given, handed in (([], ours), (["weight_decay=0.01"], [*ours, "weight_decay=0.01"]), (theirs, theirs)):
            plan = self.plan(source=str(self.copy()))
            _, told = self.settings(replace(plan, values={**plan.values, "optimizer": "adafactor", "optimizer_args": given}))
            self.assertEqual((told["optimizer_type"], told["optimizer_args"], told["learning_rate"]), ("adafactor", handed, 1e-4))
        self.assertNotIn("optimizer_args", self.settings(self.plan())[1])

    def test_what_counts_only_with_another_way_to_choose_timesteps_is_said_to_be_left_out(self):
        for values, left_out in (
            ({}, ()), ({"timestep_scale": 1.4}, ()), ({"weighting": "cosmap"}, ()), ({"timesteps": "sigma", "shift": 1.0, "weighting": "logit_normal"}, ()),
            ({"timesteps": "krea2_shift"}, ("shift",)), ({"timesteps": "sigma"}, ("shift",)), ({"timesteps": "uniform", "shift": 1.0, "timestep_scale": 1.4}, ("timestep_scale",)), ({"weighting": "mode"}, ("weighting",)),
        ):
            plan = self.plan(source=str(self.copy()))
            self.assertEqual(handing.hand(replace(plan, values={**plan.values, **values})).left_out, left_out, values)

    def test_a_schedule_that_comes_out_as_a_plainer_one_is_said_to_be_left_out(self):
        for scheduler, left_out in (("cosine", ()), ("linear", ()), ("rex", ()), ("cosine_with_restarts", ("scheduler",)), ("polynomial", ("scheduler",))):
            plan = self.plan(source=str(self.copy()))
            self.assertEqual(handing.hand(replace(plan, values={**plan.values, "scheduler": scheduler})).left_out, left_out, scheduler)

    def test_the_style_says_the_resolution_it_was_trained_at(self):
        plan = self.plan(source=str(self.copy(common=f"{COMMON} metadata_reso")))
        for resolution in (768, 512):
            _, told = self.settings(replace(plan, values={**plan.values, "resolution": resolution}))
            self.assertEqual(told["metadata_reso"], f"{resolution},{resolution}")

    def test_the_word_list_of_comfyui_is_laid_where_the_trainer_looks(self):
        for name in connect._FROM_COMFY:
            self.text(f"comfy_here/comfy/text_encoders/qwen25_tokenizer/{name}", name)
        with mock.patch.object(connect.places, "last_start", lambda: SimpleNamespace(places=SimpleNamespace(comfy=self.base / "comfy_here"))):
            commands, _ = self.settings(replace(self.plan(), environment={"HF_HUB_CACHE": "{run}/hub"}))
        hub = Path(commands[0].environment["HF_HUB_CACHE"])
        self.assertEqual(hub, self.place / "run" / "hub")
        there = hub / "models--Qwen--Qwen3-VL-4B-Instruct"
        self.assertEqual({file.name for file in (there / "snapshots" / (there / "refs" / "main").read_text()).iterdir()}, {*connect._FROM_COMFY, "config.json"})

    def test_what_the_real_trainer_wrote(self):
        """Captured from musubi-tuner 0.3.6, thirty steps on a real card."""
        here = self.place / "run" / "part1"
        for step in (15, 30):
            state = here / f"style-step{step:08}-state"
            state.mkdir(parents=True)
            (state / "random_states_0.pkl").write_text("")
            style_file(here / f"style-step{step:08}.safetensors")
        style_file(here / "style.safetensors")
        log = (HERE / "captured" / "krea2.txt").read_bytes()
        (here / "log.txt").write_bytes(log)
        plan = self.plan(total=30, save_every=15)
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step, seen.loss, seen.ended, seen.resume_step, [step for step, _ in seen.versions]), ("training", 30, 4.29, 0.0143, "finished", 30, [15, 30]))
        (here / "start.json").write_text(json.dumps({"begins": 30, "resume": "x"}))
        self.assertEqual(trainers.seen(replace(plan, total=60), self.place, 1).step, 60)
        (here / "start.json").unlink()
        (here / "log.txt").write_bytes(log[: log.index(b"12/30")])
        for file in here.glob("*.safetensors"):
            file.unlink()
        self.assertEqual((trainers.seen(replace(plan, total=60), self.place, 1).ended), "")
        self.assertFalse(trainers.ask_to_stop(plan, self.place, 1))

    def test_a_loss_that_ran_away_is_not_taken_for_an_ordinary_one(self):
        here = self.place / "run" / "part1"
        here.mkdir(parents=True)
        for shown, loss in (("0.0143", 0.0143), ("1.52e+3", 1520), ("9.54e-5", 0.0000954)):
            (here / "log.txt").write_text(f"steps:  40%|####      | 12/30 [00:51<01:17,  4.29s/it, avr_loss={shown}]", encoding="utf-8")
            self.assertEqual(trainers.seen(self.plan(total=30), self.place, 1).loss, loss)

    def test_it_is_found_alone_and_inside_its_windows(self):
        found, = copies.at(about.everyone(), self.copy())
        self.assertEqual((found.name, found.can("krea2")), ("musubi-tuner 0.3.6", True))
        (self.base / "gui").mkdir()
        (self.base / "m").rename(self.base / "gui" / "musubi-tuner")
        (self.base / "gui" / "musubi_tuner_gui").mkdir()
        self.text("gui/pyproject.toml", '[project]\nversion = "0.5.0"\n')
        found, = copies.at(about.everyone(), self.base / "gui")
        self.assertEqual((found.name, found.source, found.can("krea2")), ("musubi-tuner-gui 0.5.0", self.base / "gui" / "musubi-tuner", True))

    def test_it_is_found_in_a_pack_of_several_trainers_with_the_python_of_that_pack(self):
        there = "Scripts/python.exe" if os.name == "nt" else "bin/python"
        for pack, inside, python, files, name in (
            ("wwy-lora-trainer", "engines/musubi-tuner", "env", {"app/envsetup.py": "", "version.json": '{"version": "0.1.11"}'}, "wwy-lora-trainer (musubi-tuner) 0.1.11"),
            ("Next-Trainer", "extensions/musubi_tuner/source", "extensions/musubi_tuner/.venv", {"mikazuki/engines/x.py": "", "VERSION": "3.5.0"}, "Next Trainer (musubi-tuner) 3.5.0"),
        ):
            source = self.base / pack / inside
            source.parent.mkdir(parents=True)
            self.copy().rename(source)
            python = self.text(f"{pack}/{python}/{there}", "")
            for file, text in files.items():
                self.text(f"{pack}/{file}", text)
            for folder in (source, self.base / pack):
                found, = copies.at(about.everyone(), folder)
                self.assertEqual((found.source, found.python, found.can("krea2")), (source, python, True))
            self.assertEqual(found.name, name)

    def test_the_raw_base_trains_and_the_quick_one_draws(self):
        recipe = recipes.recipes()["krea2-style"]
        bundle = catalogue()["bundles"][recipe.bundle]
        self.assertEqual(set(bundle["files"]), set(recipe.files.values()))
        self.assertEqual(catalogue()["files"][recipe.files["dit"]]["name"], "krea2_raw_bf16.safetensors")
        self.assertEqual((recipe.state, recipe.card(12 * 1024), recipe.card(16 * 1024)), ("trial", 0, 16))


if __name__ == "__main__":
    unittest.main()
