import json
import os
from dataclasses import asdict, replace
from pathlib import Path

from underlight.training import keeper, recipes, trainers
from underlight.training.files import write_json
from underlight.training.trainers import about, copies, handing, hearing, old_settings
from underlight.training.trainers.moss_thin_core import run_moss
from underlight.training.trainers.test_trainers import Place, plan_of


class MossThinCore(Place):
    def plan(self, **more) -> trainers.Plan:
        return plan_of(self.place, recipes.recipes()["moss-style"], "moss-thin-core", 16, **more)

    def told(self, **values) -> dict:
        """What it is told about the training itself when these are chosen besides."""
        plan = self.plan()
        return handing.hand(replace(plan, values={**plan.values, **values})).files["moss.json"]["train"]

    def rows(self, steps, **more) -> None:
        """What it writes down of every step."""
        with open(self.place / "run" / "all" / "progress.jsonl", "a", encoding="utf-8") as file:
            file.writelines(json.dumps({"step": step, "loss": 0.1, "grad_norm": 0.2, "elapsed_s": 1.5 * step, **more}) + "\n" for step in steps)

    def test_a_second_start_is_loading_until_its_own_first_step(self):
        plan = self.plan()
        trainers.commands(plan, self.place, 1)
        self.assertFalse(trainers.ask_to_stop(plan, self.place, 1))
        self.rows(range(1, 31))
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step), ("training", 30, 1.5))
        trainers.commands(plan, self.place, 2, "auto", 24)
        self.assertEqual((trainers.seen(plan, self.place, 2).phase, trainers.seen(plan, self.place, 2).step), ("starting", 0))
        self.assertFalse(trainers.ask_to_stop(plan, self.place, 2), "it has nothing to save yet, so nobody waits for it")
        self.rows(range(25, 27))
        seen = trainers.seen(plan, self.place, 2)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step), ("training", 26, 1.5))
        self.assertTrue(trainers.ask_to_stop(plan, self.place, 2))

    def test_the_loss_is_told_and_a_training_that_throws_every_step_away_has_lost_its_numbers(self):
        plan = self.plan()
        trainers.commands(plan, self.place, 1)
        self.rows(range(1, 5), loss=0.2)
        self.rows(range(5, 14), loss=None, grad_norm=None)
        self.rows(range(14, 16), loss=0.5)
        seen = trainers.seen(plan, self.place, 1)
        self.assertAlmostEqual(seen.loss, 0.3)
        self.assertEqual(seen.error, "", "it came back")
        self.rows(range(16, 26), loss=None, grad_norm=None)
        self.assertEqual(trainers.seen(plan, self.place, 1).error, "not a number")

    def test_calculating_twice_is_said_in_both_of_its_words_because_it_refuses_two_ways_at_once(self):
        for chosen, said in ((True, "--grad_checkpointing"), (False, "--no-grad_checkpointing")):
            words = run_moss.words(self.told(checkpointing=chosen))
            self.assertIn(said, words)
            self.assertIn("--no-selective_olse", words, "its profile for this card turns that one on by itself")
        self.assertFalse({"grad_checkpointing", "selective_olse"} & set(self.told()), "without a wish the profile decides")

    def test_full_precision_is_what_it_calculates_with_and_not_only_what_it_saves(self):
        full, short = self.told(precision="full"), self.told()
        self.assertEqual((full["stream"], full["save_dtype"]), ("fp32", "fp32"))
        self.assertEqual((short.get("stream"), short["save_dtype"]), (None, "bf16"))

    def test_lokr_has_no_rank_to_choose_and_that_is_told(self):
        plan = self.plan()
        for values, left_out in (({}, ()), ({"network": "lokr"}, ("rank",)), ({"network": "lokr", "alpha": 16}, ("rank", "alpha"))):
            self.assertEqual(handing.hand(replace(plan, values={**plan.values, **values})).left_out, left_out)

    def test_no_block_out_is_a_number_like_any_other_because_its_profile_moves_many(self):
        self.assertEqual((self.told(blocks_out=0)["blocks_to_swap"], self.told(blocks_out=16)["blocks_to_swap"]), (0, 16))
        self.assertNotIn("blocks_to_swap", self.told())

    def test_the_blocks_it_moves_out_by_itself_are_not_taken_for_a_card_that_runs_over(self):
        """The trainer pins 216 MB for each, and Windows may show that in the same figure as what no longer fits."""
        plan = self.plan()
        for values, there in (({}, 6912), ({"network": "lokr"}, 8208), ({"blocks_out": 16}, 3456), ({"blocks_out": 0}, 0), ({"squeeze": "fp8"}, 3456)):
            write_json(self.place / "run" / "plan.json", asdict(replace(plan, values={**plan.values, **values})))
            self.assertEqual(keeper.Keeper(self.place, "", self.base)._put_there(), there, values)

    def test_a_folder_without_pictures_is_called_that(self):
        self.assertEqual(hearing.wrong("usage: run_moss.py [-h] --src SRC\nrun_moss.py: error: Expected images with unique stems\n")[:2], ("training_no_pictures_found", "Expected images with unique stems"))

    def test_a_file_that_could_not_be_written_is_not_a_model_that_cannot_be_read(self):
        for line, kind in (("SafetensorError: Error while serializing: I/O error: No space left on device (os error 28)", "training_failed"), ("SafetensorError: Error while deserializing header: incomplete metadata, file not fully covered", "training_base_unreadable")):
            self.assertEqual(hearing.wrong(f"Traceback (most recent call last):\nsafetensors._safetensors_rust.{line}")[0], kind)

    def old(self, name: str, text: str) -> old_settings.Read:
        return old_settings.read(self.text(name, text), about.everyone(), 10)

    def test_a_recipe_of_its_own_is_read_with_what_it_does_when_nothing_is_said(self):
        read = self.old("mine.toml", 'adapter = "lora"\nrank = 16\nlr = 5e-5\nsteps = 400\nsave_every = 100\nsigma_lineage = "core"\nsigma_mode = "tln"\nweight_decay = 0.1\ngrad_checkpointing = false\nselective_olse = true\n')
        self.assertEqual(read.taken, {"looks": 40, "save_after_looks": 10, "rank": 16, "alpha": 32, "learning_rate": 5e-5, "network": "lora", "timesteps": "truncated_logit_normal"})
        self.assertEqual((read.trainer, read.strange, read.refused, read.idle), ("moss-thin-core", {"train.weight_decay": 0.1}, {}, {"selective_olse": True}))
        self.assertEqual(self.old("short.toml", "factor = 4\nsigma_mode = \"shift5\"\n").taken, {"rank": 32, "alpha": 32, "learning_rate": 3.8e-5, "network": "lokr"})

    def test_its_note_on_a_run_is_read_without_what_belongs_to_that_computer(self):
        recipe = {"adapter": "lora", "rank": 8, "alpha": 8.0, "lr": 1e-4, "seed": 7, "steps": 300, "save_every": 100, "save_state_every": 0, "optimizer": "adamw", "lr_schedule": "constant", "sigma_mode": "shift5", "sigma_lineage": "foundry", "save_dtype": "bf16",
                  "grad_accum": 1, "grad_checkpointing": False, "selective_olse": True, "blocks_to_swap": 32, "hw": "swap16", "device": "cuda", "eps": 1e-6, "dit": "/models/moss", "cache": "/cache", "out": "/out"}
        read = self.old("run_manifest.json", json.dumps({"schema": "moss.run_manifest.v1", "recipe": recipe, "step": 300, "status": "complete"}))
        self.assertEqual(read.taken, {"looks": 30, "save_after_looks": 10, "rank": 8, "alpha": 8, "learning_rate": 1e-4, "gather": 1, "network": "lora", "optimizer": "adamw", "scheduler": "constant", "seed": 7, "precision": "bf16"})
        self.assertEqual((read.trainer, read.strange, read.idle, read.steps), ("moss-thin-core", {"train.sigma_lineage": "foundry"}, {}, 300))

    def test_a_plain_file_of_another_trainer_stays_that_ones(self):
        self.assertNotEqual(self.old("theirs.toml", 'network_module = "networks.lora_krea2"\nnetwork_dim = 16\nlearning_rate = 1e-4\nseed = 3\ndit = "a.safetensors"\n').trainer, "moss-thin-core")

    def test_a_copy_from_before_its_present_command_is_found_and_called_too_old(self):
        for name in ("pyproject.toml", "moss_core/cache.py", "moss_core/lora.py", "moss_core/train.py"):
            self.text(f"older/{name}", '[project]\nversion = "0.2.0"\n')
        found, = copies.at(about.everyone(), self.base / "older")
        self.assertEqual((found.name, found.can("moss")), ("moss-thin-core 0.2.0", False))

    def test_a_try_knows_how_many_layers_moss_has_to_learn_in(self):
        self.assertEqual(about.everyone()["moss-thin-core"].bases["moss"].pairs, {"lora": 42 * 6, "lokr": 42 * 6})

    def test_the_prepared_pictures_keep_their_name_in_a_folder_with_a_comma_and_after_a_move(self):
        self.addCleanup(os.chdir, os.getcwd())
        named = []
        for home in ("Doe, Jo", "elsewhere"):
            run = self.base / home / "one" / "run"
            run.mkdir(parents=True)
            order = {"prepare": {"cache": str(run / "prepared")}, "train": {"cache": str(run / "prepared"), "out": str(run / "all"), "dit": str(self.base / home / "model" / "transformer")}, "stop": str(run / "stop")}
            told = run_moss.from_here(order)
            self.assertEqual(told["prepare"]["cache"], "prepared")
            self.assertEqual(Path(told["train"]["dit"]).resolve(), (self.base / home / "model" / "transformer").resolve())
            named.append(told["train"])
        self.assertEqual(named[0], named[1])

    def test_a_training_whose_state_was_saved_under_full_names_goes_on_with_them(self):
        self.addCleanup(os.chdir, os.getcwd())
        run = self.base / "one" / "run"
        order = {"prepare": {"cache": str(run / "prepared")}, "train": {"cache": str(run / "prepared"), "out": str(run / "all"), "dit": str(self.base / "model")}, "stop": str(run / "stop")}
        self.text("one/run/all/run_manifest.json", json.dumps({"recipe": {"cache": str(run / "prepared")}}))
        self.assertEqual(run_moss.from_here(order), order)
        self.text("one/run/all/run_manifest.json", json.dumps({"recipe": {"cache": "prepared"}}))
        self.assertEqual(run_moss.from_here(order)["train"]["cache"], "prepared")
