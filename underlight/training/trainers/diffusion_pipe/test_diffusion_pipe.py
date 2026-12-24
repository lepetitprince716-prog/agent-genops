import json
import os
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.training import recipes, trainers, ways
from underlight.training.practice.trainer import read_toml
from underlight.training.trainers import about, copies, handing
from underlight.training.trainers.test_trainers import Place, plan_of, style_file


def line(step: int, loss: str = "0.1234", pace: float = 1.5) -> str:
    return f"steps: {step} loss: {loss} iter time (s): {pace:0.3f} samples/sec: 0.667\n[2026-12-01 10:00:00,000] [INFO] [logging.py:107:log_dist] [Rank 0] step={step}, skipped=0, lr=[0.0001], mom=[(0.9, 0.99)]\n"


class DiffusionPipe(Place):
    def plan(self, recipe: str = "krea2-style", **more):
        return plan_of(self.place, recipes.recipes()[recipe], "diffusion-pipe", 16, **{"ours": False, **more})

    def begin(self, part: int = 1, *going_on, plan=None):
        command, = trainers.commands(plan or self.plan(), self.place, part, *going_on)
        return command, read_toml(Path(command.words[-1]))

    def folder(self, name: str = "20261201_10-00-00") -> Path:
        folder = self.place / "run" / "all" / name
        folder.mkdir(parents=True)
        return folder

    def log(self, text: str, part: int = 1) -> None:
        (self.place / "run" / f"part{part}" / "log.txt").write_text(text, encoding="utf-8")

    def test_settings_for_two_bases(self):
        files = handing.hand(trainers.begin(self.plan(), self.place, 1)).files
        told = files["settings.toml"]
        self.assertEqual(told["model"], {"dtype": "bfloat16", "type": "krea2", "diffusion_model": "/models/krea2-raw", "vae": "/models/qwen-image-vae", "text_encoders": [{"type": "krea2", "path": "/models/qwen3vl-4b"}],
                                         "timestep_sample_method": "logit_normal", "shift": 2.5, "diffusion_model_dtype": "float8"})
        self.assertEqual((told["max_steps"], told["save_every_n_steps"], told["blocks_to_swap"], told["adapter"]), (640, 160, 16, {"type": "lora", "dtype": "bfloat16", "rank": 32}))
        self.assertTrue(files["data.toml"]["directory"][0]["path"].startswith(handing.slashed(self.place)), "it writes into the folder of the pictures, so that is never the person's")
        model = handing.hand(trainers.begin(self.plan("anima-style"), self.place, 1)).files["settings.toml"]["model"]
        self.assertEqual((model["type"], model["transformer_path"], model["llm_adapter_lr"], model["sigmoid_scale"]), ("anima", "/models/anima-base", 0, 1.3))

    def test_moss_is_moved_as_its_own_example_says(self):
        told = handing.hand(self.plan("moss-style")).files["settings.toml"]
        self.assertEqual([told["model"][name] for name in ("type", "timestep_sample_method", "shift")], ["moss_image", "logit_normal", 3])
        self.assertEqual([one["type"] for one in told["model"]["text_encoders"]], ["moss_image"])
        self.assertTrue(told["activation_checkpointing"], "the recipe says nothing of it")

    def test_the_steps_end_it_and_no_picture_is_dropped(self):
        plan = self.plan()
        plan = replace(plan, values={**plan.values, "batch": 2, "gather": 2}, look=10.0, total=160)
        files = handing.hand(plan).files
        self.assertEqual(files["data.toml"]["directory"][0]["num_repeats"], 4)
        self.assertGreater(files["settings.toml"]["epochs"] * 40, 160)
        self.assertGreater(handing.hand(self.plan()).files["settings.toml"]["epochs"] * 40, 640)

    def test_what_it_cannot_is_told(self):
        plan = self.plan()
        self.assertEqual(set(handing.hand(replace(plan, values={**plan.values, "alpha": 16})).left_out), {"alpha", "seed"})

    def test_how_far_moments_stray_counts_only_where_they_have_a_middle(self):
        plan = self.plan("anima-style")
        for timesteps, told in (("sigmoid", False), ("shift", False), ("uniform", True)):
            self.assertEqual("timestep_scale" in handing.hand(replace(plan, values={**plan.values, "timesteps": timesteps})).left_out, told, timesteps)

    def test_the_optimizer_always_has_a_name(self):
        plan = self.plan()
        for chosen, named in (("adamw8bit", "adamw8bit"), ("prodigy", "Prodigy"), ("muon", "adamw")):
            handed = handing.hand(replace(plan, values={**plan.values, "optimizer": chosen}))
            self.assertEqual((handed.files["settings.toml"]["optimizer"]["type"], "optimizer" in handed.left_out), (named, chosen == "muon"), "it ends with KeyError: 'type' where there is none")

    def test_a_copy_that_knows_no_lokr_trains_a_lora_and_says_so(self):
        plan = self.plan("anima-style", source=str(self.base / "d"))
        plan = replace(plan, values={**plan.values, "network": "lokr"})
        for kinds, trained in (("'lora'", "lora"), ("'lora', 'lokr'", "lokr")):
            self.text("d/models/base.py", f"KINDS = [{kinds}]\n")
            handed = handing.hand(plan)
            self.assertEqual((handed.files["settings.toml"]["adapter"]["type"], "network" in handed.left_out), (trained, trained == "lora"))

    def test_a_copy_is_asked_for_words_between_brackets_too(self):
        words = "output_dir dataset max_steps save_every_n_steps epochs micro_batch_size_per_gpu"
        self.text("d/train.py", "".join(f"config['{name}']\n" for name in words.split()) + "if 'type' in config: pass\nconfig.get('rank', 1)\n")
        self.text("d/utils/dataset.py", "".join(f"told['{name}']\n" for name in "resolutions path num_repeats enable_ar_bucket min_ar max_ar num_ar_buckets".split()))
        for name in ("utils/saver.py", "models/base.py", "models/krea2.py", "submodules/ComfyUI/x"):
            self.text(f"d/{name}", "")
        handed = handing.hand(self.plan(source=str(self.base / "d")))
        self.assertEqual(handed.lacks, ())
        self.assertIn("blocks_out", handed.left_out)
        self.assertNotIn("rank", handed.left_out)
        self.assertEqual(handed.files["settings.toml"]["adapter"], {"type": "lora", "rank": 32})
        found, = copies.at(about.everyone(), self.base / "d")
        self.assertEqual((found.name, found.can("krea2"), found.can("anima")), ("diffusion-pipe", True, False))

    def test_its_version_is_the_commit_that_lies_there(self):
        main, older, mine = (one * 40 for one in "abc")
        for name in ("train.py", "utils/saver.py", "models/base.py", "submodules/ComfyUI/x"):
            self.text(f"d/{name}", "")

        def version() -> str:
            found, = copies.at(about.everyone(), self.base / "d")
            return found.version

        self.text("d/.git/refs/heads/main", main + "\n")
        self.text("d/.git/HEAD", "ref: refs/heads/main\n")
        self.assertEqual(version(), main[:7])
        moved = f"{'0' * 40} {main} A <a@example.com> 1767000000 +0000\tclone: from there\n{main} {mine} A <a@example.com> 1767000100 +0000\tcheckout: moving from main to mine\n"
        self.text("d/.git/logs/HEAD", moved)
        self.text("d/.git/HEAD", "ref: refs/heads/mine\n")
        self.assertEqual(version(), mine[:7], "a branch of its own")
        self.text("d/.git/HEAD", older + "\n")
        self.assertEqual(version(), older[:7], "an older one, taken out by itself")

    def test_a_copy_from_before_anima_is_not_offered_for_it(self):
        for name in ("train.py", "utils/saver.py", "models/base.py", "models/cosmos_predict2.py", "submodules/ComfyUI/x"):
            self.text(f"d/{name}", "")
        found, = copies.at(about.everyone(), self.base / "d")
        self.assertFalse(found.can("anima"))
        self.text("d/models/llm_adapter.py", "")
        self.assertTrue(found.can("anima"))

    def test_its_steps_versions_and_state_are_heard(self):
        plan = self.plan(total=40, save_every=20)
        old = self.folder("20261130_10-00-00")
        (old / "step20").mkdir()
        style_file(old / "step20" / "adapter_model.safetensors")
        for path in (old, old / "step20"):
            os.utime(path, (time.time() - 900,) * 2)
        self.begin(plan=plan)
        self.assertEqual(trainers.seen(plan, self.place, 1).versions, (), "what an earlier start left is not this one's")
        self.log("caching latents: (1.0, 1)\n")
        self.assertEqual(trainers.seen(plan, self.place, 1).phase, "preparing")
        self.assertFalse(trainers.ask_to_stop(plan, self.place, 1))
        here = self.folder()
        (here / "step20" / "tmp").mkdir(parents=True)
        style_file(here / "step20" / "adapter_model.safetensors")
        self.log(line(19, pace=9) + line(20) + line(21))
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step, seen.loss, seen.resume, [step for step, _ in seen.versions]), ("training", 21, 1.5, 0.1234, "", [20]))
        self.assertTrue(trainers.ask_to_stop(plan, self.place, 1))
        self.assertTrue((here / "save_quit").is_file())
        (here / "global_step22").mkdir()
        (here / "latest").write_text("global_step22")
        self.log(line(22) + "Manually quitting\n")
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.ended, Path(seen.resume), seen.resume_step), ("stopped", here, 22))

        command, told = self.begin(2, seen.resume, seen.resume_step, plan=plan)
        self.assertEqual((told["resume_from_checkpoint"], told["max_steps"]), (handing.slashed(here), 40))
        self.assertFalse((here / "step20" / "tmp").exists())
        style_file((here / "step40").mkdir() or here / "step40" / "adapter_model.safetensors")
        self.log(line(40) + "TRAINING COMPLETE!\n", 2)
        seen = trainers.seen(plan, self.place, 2)
        self.assertEqual((seen.ended, seen.step, [step for step, _ in seen.versions]), ("finished", 40, [20, 40]))

    def test_an_order_to_stop_that_was_never_read_does_not_end_the_next_start(self):
        here = self.folder()
        (here / "save_quit").write_text("")
        self.begin(2, str(here), 22)
        self.assertFalse((here / "save_quit").exists())

    def test_a_loss_that_is_no_number_is_said(self):
        self.begin()
        self.log(line(3) + line(4, "nan"))
        self.assertEqual(trainers.seen(self.plan(), self.place, 1).error, "not a number")

    def test_a_failure_while_the_pictures_are_read_is_heard(self):
        self.begin()
        for said, ended in (("", ""), ("Process Process-2:\nTraceback (most recent call last):\nOSError: image file is truncated\n", "failed"),
                            ("  0%|          | 0/1 [00:00<?, ?it/s][rank0]: Traceback (most recent call last):\n[rank0]: torch.OutOfMemoryError: CUDA out of memory.\n", "failed")):
            self.log("caching latents: (1.0, 1)\n" + said)
            self.assertEqual(trainers.seen(self.plan(), self.place, 1).ended, ended, "one process waits for the other and never ends by itself")

    def test_windows_hears_why_not(self):
        told, job = about.everyone()["diffusion-pipe"], SimpleNamespace(id="x", recipe={"base": "krea2"})
        for system, code in (("windows", "training_trainer_linux_only"), ("linux", "training_trainer_not_here")):
            with mock.patch.object(ways, "_SYSTEM", system):
                self.assertEqual(ways._cannot(job, told, None, told.name).code, code)


if __name__ == "__main__":
    unittest.main()
