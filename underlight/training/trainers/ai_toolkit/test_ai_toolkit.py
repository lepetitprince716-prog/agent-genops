import json
import os
import sqlite3
import struct
import threading
import time
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.training import recipes, trainers
from underlight.training.trainers import about, copies, handing, hearing, old_settings
from underlight.training.trainers.ai_toolkit import connect
from underlight.training.trainers.test_trainers import Place, plan_of, style_file

CAPTURED = Path(__file__).parent / "captured"
CLASSES = {
    "NetworkConfig": "type linear linear_alpha conv conv_alpha network_kwargs", "SaveConfig": "dtype save_every max_step_saves_to_keep", "LoggingConfig": "log_every use_ui_logger", "EMAConfig": "use_ema ema_decay",
    "DatasetConfig": "folder_path caption_ext resolution cache_latents_to_disk caption_dropout_rate", "ModelConfig": "arch name_or_path te_name_or_path vae_path quantize qtype quantize_te qtype_te low_vram model_kwargs",
    "TrainConfig": "steps batch_size gradient_accumulation optimizer dtype gradient_checkpointing train_text_encoder cache_text_embeddings disable_sampling lr lr_scheduler lr_scheduler_params noise_scheduler timestep_type min_snr_gamma noise_offset ema_config",
}


class AiToolkit(Place):
    def copy(self, without: str = "", stops: bool = True) -> str:
        """A copy in the form of theirs, with nothing in it but the words."""
        gone = without.split()
        classes = "".join(f"class {name}:\n    def __init__(self, **kwargs):\n" + "".join(f"        self.{word} = kwargs.get('{word}', None)\n" for word in words.split() if word not in gone) + "        pass\n" for name, words in CLASSES.items())
        said = {
            "toolkit/config_modules.py": classes, "toolkit/lora_special.py": "A = 'ignore_if_contains'", "toolkit/scheduler.py": "A = ['constant', 'constant_with_warmup', 'cosine', 'num_warmup_steps']",
            "toolkit/optimizer.py": "A = ['adamw8bit', 'adamw', 'prodigy']", "toolkit/samplers/custom_flowmatch_sampler.py": "A = ['sigmoid', 'linear', 'shift']", "jobs/process/BaseTrainProcess.py": "def f(self):\n    self.get_conf('training_seed', 1)\n",
            "jobs/process/BaseSDTrainProcess.py": "A = ''", "extensions_built_in/sd_trainer/__init__.py": "uid = 'diffusion_trainer'", "extensions_built_in/sd_trainer/DiffusionTrainer.py": "A = 'save_now'" if stops else "A = 'stop'",
            "extensions_built_in/diffusion_models/moss_image/moss_image.py": "def f(kwargs):\n    kwargs.get('uncond_skip_layers', [])\n", "extensions_built_in/diffusion_models/anima/anima.py": "A = ''", "toolkit/stable_diffusion_model.py": "A = ''",
        }
        for name, text in said.items():
            self.text(f"kit/{name}", text)
        return str(self.base / "kit")

    def plan(self, recipe: str = "moss-style", **more) -> trainers.Plan:
        plan = plan_of(self.place, recipes.recipes()[recipe], "ai-toolkit", 16, source=more.pop("source", None) or self.copy())
        return replace(plan, files={**plan.files, "folder": "/ours/extra"}, **{"environment": trainers.about.everyone()["ai-toolkit"].houses[-1].environment, **more})

    def handed(self, plan: trainers.Plan) -> tuple[handing.Handed, dict]:
        plan = trainers.begin(plan, self.place, 1)
        Path(plan.here).mkdir(parents=True, exist_ok=True)
        handed = handing.hand(plan)
        return handed, handed.files["config.yaml"]["config"]["process"][0]

    def test_it_is_found_inside_next_trainer_with_the_python_of_that_engine(self):
        engine = self.base / "Next-Trainer" / "extensions" / "ai_toolkit"
        engine.mkdir(parents=True)
        Path(self.copy()).rename(engine / "source")
        for file, text in (("VERSION", "3.5.0"), ("mikazuki/engines/x.py", ""), ("extensions/ai_toolkit/source/run.py", ""), ("extensions/ai_toolkit/source/toolkit/job.py", "")):
            self.text(f"Next-Trainer/{file}", text)
        python = self.text("Next-Trainer/extensions/ai_toolkit/.venv/" + ("Scripts/python.exe" if os.name == "nt" else "bin/python"), "")
        found, = copies.at(about.everyone(), self.base / "Next-Trainer")
        self.assertEqual((found.name, found.source, found.python, found.environment), ("Next Trainer (ai-toolkit) 3.5.0", engine / "source", python, about.everyone()["ai-toolkit"].houses[-1].environment))

    def test_moss_is_named_file_by_file_so_that_nothing_is_looked_for(self):
        plan = self.plan()
        handed, told = self.handed(plan)
        self.assertEqual({name: told["model"][name] for name in ("name_or_path", "te_name_or_path", "vae_path")}, {"name_or_path": plan.files["dit"], "te_name_or_path": plan.files["text_encoder"], "vae_path": plan.files["vae"]})
        self.assertEqual((told["model"]["arch"], told["network"]["linear"], told["train"]["steps"], told["type"], handed.lacks), ("moss_image", 32, plan.total, "diffusion_trainer", ()))
        self.assertEqual(told["network"]["network_kwargs"], {"ignore_if_contains": ["layers.22."]})

    def test_it_is_started_with_an_empty_folder_of_ours_for_models_and_our_cache(self):
        command, = trainers.commands(self.plan(), self.place, 1)
        self.assertEqual(command.environment["MODELS_PATH"], handing.slashed(self.place / "run" / "models"))
        self.assertEqual((command.environment["HF_HUB_CACHE"], command.environment["AITK_JOB_ID"]), ("/ours/extra/hub", "underlight"))
        self.assertEqual(command.words[1:], ["run.py", handing.slashed(self.place / "run" / "all" / "config.yaml")])

    def test_the_small_files_are_found_by_the_name_of_their_branch(self):
        for name in ("moss-words", "sdxl-words"):
            pin = trainers.wanted(name)
            named = trainers.branches(pin)
            self.assertEqual({file["to"].split("/snapshots/")[0] for file in pin["files"]}, {name.removesuffix("/refs/main") for name in named})
            self.assertTrue(all(any(f"/snapshots/{told}/" in file["to"] for file in pin["files"]) for told in named.values()))
        self.assertEqual(trainers.branches(trainers.wanted("anima-diffusers")), {})

    def test_the_other_two_bases_take_what_they_can_read(self):
        _, anima = self.handed(self.plan("anima-style"))
        self.assertEqual((anima["model"], anima["train"]["timestep_type"]), ({"arch": "anima", "name_or_path": "/ours/extra"}, "sigmoid"))
        plan = self.plan("illustrious-style")
        _, sdxl = self.handed(plan)
        self.assertEqual((sdxl["model"], sdxl["network"]["conv"], sdxl["train"]["min_snr_gamma"]), ({"arch": "sdxl", "name_or_path": plan.files["checkpoint"]}, plan.values["conv_rank"], plan.values["min_snr"]))

    def test_a_word_the_copy_would_swallow_in_silence_is_taken_out_and_told(self):
        plan = self.plan("illustrious-style", source=self.copy("noise_offset"))
        handed, told = self.handed(plan)
        self.assertNotIn("noise_offset", told["train"])
        self.assertIn("noise_offset", handed.left_out)
        self.assertEqual(self.handed(self.plan(source=self.copy("te_name_or_path")))[0].lacks, ("config.yaml:te_name_or_path",))

    def test_a_word_of_another_part_does_not_count(self):
        """`dtype` is known when saving, which says nothing about training."""
        self.copy()
        file = self.base / "kit" / "toolkit" / "config_modules.py"
        head, tail = file.read_text(encoding="utf-8").split("class TrainConfig")
        file.write_text(head + "class TrainConfig" + tail.replace("kwargs.get('dtype', None)", "1"), encoding="utf-8")
        with mock.patch.object(self, "copy", lambda *_: str(self.base / "kit")):
            _, told = self.handed(self.plan())
        self.assertNotIn("dtype", told["train"])
        self.assertEqual(told["save"]["dtype"], "bf16")

    def test_a_value_it_does_not_know_is_told_too(self):
        plan = self.plan()
        handed, told = self.handed(replace(plan, values={**plan.values, "optimizer": "lion"}))
        self.assertIn("optimizer", handed.left_out)
        self.assertNotIn("optimizer", told["train"])

    def test_lion_is_only_asked_for_where_its_package_lies(self):
        """Its list of packages does not name it, and it says so only when the model is loaded and every picture prepared."""
        source = Path(self.copy())
        (source / "toolkit" / "optimizer.py").write_text("A = ['adamw8bit', 'lion']", encoding="utf-8")
        plan = self.plan(source=str(source), python=str(self.base / "env" / "bin" / "python"))
        plan = replace(plan, values={**plan.values, "optimizer": "lion"})
        handed, told = self.handed(plan)
        self.assertEqual((handed.left_out, told["train"].get("optimizer")), (("optimizer",), None))
        self.text("env/lib/python3.12/site-packages/lion_pytorch/__init__.py", "")
        handed, told = self.handed(plan)
        self.assertEqual((handed.left_out, told["train"]["optimizer"]), ((), "lion"))
        self.text("embedded/Lib/site-packages/lion_pytorch/__init__.py", "")
        self.assertEqual(self.handed(replace(plan, python=str(self.base / "embedded" / "python.exe")))[0].left_out, ())

    def test_a_slow_start_is_counted_in_steps_and_never_given_to_a_cosine(self):
        plan = self.plan()
        for values, scheduler, asked in (({"warmup": 0.1}, "constant_with_warmup", {"num_warmup_steps": round(plan.total / 10)}), ({"warmup": 0.1, "scheduler": "cosine"}, "cosine", None)):
            handed, told = self.handed(replace(plan, values={**plan.values, **values}))
            self.assertEqual((told["train"]["lr_scheduler"], told["train"].get("lr_scheduler_params")), (scheduler, asked))
            self.assertEqual("warmup" in handed.left_out, asked is None)

    def test_a_slow_start_nobody_gave_a_length_is_none(self):
        """It would take a thousand steps by itself, and a short training would never reach its learning rate."""
        plan = self.plan()
        handed, told = self.handed(replace(plan, values={**plan.values, "scheduler": "constant_with_warmup"}))
        self.assertEqual((told["train"]["lr_scheduler"], told["train"].get("lr_scheduler_params"), handed.left_out), ("constant", None, ()))

    def old(self, network=(), **train) -> old_settings.Read:
        """A file as its window saves it, with everything the window shows."""
        process = {
            "type": "diffusion_trainer", "network": {"type": "lora", "linear": 24, "linear_alpha": 24, "lokr_factor": -1, **dict(network)}, "save": {"dtype": "bf16", "save_every": 250, "max_step_saves_to_keep": 4},
            "datasets": [{"folder_path": "D:/x", "caption_ext": "txt", "caption_dropout_rate": 0.05, "resolution": [512, 768, 1024], "num_repeats": 1}], "model": {"name_or_path": "one/other", "arch": "anima", "low_vram": False},
            "train": {"steps": 3000, "batch_size": 1, "gradient_accumulation": 1, "lr": 1e-4, "optimizer": "adamw8bit", "timestep_type": "sigmoid", "ema_config": {"use_ema": False, "ema_decay": 0.99}, **train},
        }
        file = self.text("old/.job_config.json", json.dumps({"job": "extension", "config": {"name": "mine", "process": [process]}}))
        return old_settings.read(file, trainers.about.everyone(), 30)

    def test_the_older_way_to_gather_counted_every_batch_as_a_step(self):
        older, newer = self.old(gradient_accumulation_steps=4), self.old(gradient_accumulation=4, steps=750)
        self.assertEqual((older.taken["gather"], older.taken["looks"], older.steps), (4, newer.taken["looks"], 750))
        self.assertNotIn("config.process.0.train.gradient_accumulation_steps", older.strange)
        for nothing in (1, -1, None):
            self.assertEqual((self.old(gradient_accumulation_steps=nothing).taken["gather"], self.old(gradient_accumulation_steps=nothing).steps), (1, 3000))

    def test_the_second_kind_of_network_of_its_window_is_not_read_as_a_plain_one(self):
        self.assertEqual([self.old({"type": kind}).taken["network"] for kind in ("lora", "lokr")], ["lora", "lokr"])
        plan = self.plan("anima-style")
        handed, told = self.handed(replace(plan, values={**plan.values, "network": "lokr"}))
        self.assertEqual((told["network"]["type"], handed.left_out.count("network")), ("lora", 1))

    def test_an_average_that_was_switched_off_is_not_taken_over(self):
        read = self.old()
        self.assertEqual((read.trainer, read.taken["rank"], read.taken["looks"], "average" in read.taken, read.idle), ("ai-toolkit", 24, 100, False, {"ema_decay": 0.99}))
        read = self.old(ema_config={"use_ema": True, "ema_decay": 0.99})
        self.assertEqual((read.taken["average"], read.idle, [name for name in read.strange if "ema" in name]), (0.99, {}, []))

    def heard(self, plan: trainers.Plan, log: str) -> trainers.Seen:
        place = hearing.log_of(self.place, 1)
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(log, encoding="utf-8", newline="")
        return trainers.seen(plan, self.place, 1)

    def test_what_a_real_run_wrote_is_heard(self):
        plan = self.plan(total=30, save_every=15)
        folder = self.place / "run" / "all" / "style"
        folder.mkdir(parents=True)
        for name in ("style_000000015", "style"):
            style_file(folder / f"{name}.safetensors")
        said = (CAPTURED / "moss-30.log").read_text(encoding="utf-8")
        seen = self.heard(plan, said)
        self.assertEqual((seen.step, seen.ended, [step for step, _ in seen.versions], seen.resume_step, seen.error), (30, "finished", [15, 30], 30, ""))
        self.assertAlmostEqual(seen.loss, 0.1335)
        self.assertEqual(seen.seconds_per_step, 4.0)
        early = self.heard(plan, said.split("Saved optimizer to")[0])
        self.assertEqual((early.ended, early.resume_step), ("", 15))

    def test_a_loss_that_is_no_number_ends_it_though_the_bar_says_zero(self):
        step = "\rstyle:  1%|x| {0}/900 [00:01<00:01,  1.00s/it, lr: 1.0e-04 loss: {1}]"
        good = "".join(step.format(n, "1.0e-01") for n in range(1, 9))
        self.assertEqual(self.heard(self.plan(), good + "\nloss is nan\n" + step.format(9, "0.000e+00") + step.format(10, "1.0e-01")).error, "")
        self.assertEqual(self.heard(self.plan(), good + "".join("\nloss is nan\n" + step.format(n, "0.000e+00") for n in range(9, 17))).error, "not a number")
        self.assertIn("out of memory", self.heard(self.plan(), good + "\nOOM during training step 3 times in a row, aborting training").error)

    def test_a_lost_loss_is_noticed_though_the_bar_is_drawn_twice_for_every_step(self):
        """Once with the new loss and once with the new number, as in the log that a card left."""
        def steps(numbers, said=""):
            bar = f"\rstyle:  1%|x| {{}}/900 [00:01<00:01,  1.00s/it, lr: 1.0e-04 loss: {'0.000e+00' if said else '1.0e-01'}]"
            return "".join(said + bar.format(n) + bar.format(n + 1) for n in numbers)

        good, lost = steps(range(8)), "loss is nan\nloss is nan\n"
        self.assertEqual(self.heard(self.plan(), good + steps(range(8, 14), lost)).error, "not a number")
        self.assertEqual(self.heard(self.plan(), good + "".join(steps([n], lost if n % 2 else "") for n in range(8, 20))).error, "")

    def test_a_file_that_was_cut_off_is_laid_aside_before_it_goes_on(self):
        folder = self.place / "run" / "all" / "style"
        folder.mkdir(parents=True)
        style_file(folder / "style_000000015.safetensors")
        (folder / "style_000000030.safetensors").write_bytes(struct.pack("<Q", 900) + b"{")
        trainers.commands(self.plan(), self.place, 2, str(folder / "style_000000015.safetensors"), 15)
        self.assertEqual([file.name for file in folder.glob("style*")], ["style_000000015.safetensors"])
        self.assertEqual(len(list(folder.glob("cut-*"))), 1)

    def asked(self) -> dict:
        with closing(sqlite3.connect(self.place / "run" / "asks.db")) as asks:
            return dict(zip(("save_now", "stop"), asks.execute("SELECT save_now, stop FROM Job WHERE id = 'underlight'").fetchone()))

    def test_it_is_told_to_end_only_after_it_has_saved(self):
        plan = self.plan()
        trainers.commands(plan, self.place, 1)
        self.assertEqual(self.asked(), {"save_now": 0, "stop": 0})
        log = "\rstyle:  1%|x| 3/900 [00:01<00:01,  1.00s/it, lr: 1.0e-04 loss: 1.0e-01]"
        self.heard(plan, log)
        waits = threading.Thread(target=trainers.ask_to_stop, args=(plan, self.place, 1))
        waits.start()
        for _ in range(100):
            if self.asked()["save_now"]:
                break
            time.sleep(0.05)
        self.assertEqual(self.asked(), {"save_now": 1, "stop": 0})
        self.heard(plan, log + "\nSaved optimizer to /x/optimizer.pt\n")
        waits.join(20)
        self.assertEqual(self.asked(), {"save_now": 1, "stop": 1})
        trainers.commands(plan, self.place, 2)
        self.assertEqual(self.asked(), {"save_now": 0, "stop": 0}, "an old wish does not end the next start")

    def test_a_copy_that_cannot_save_when_asked_is_simply_ended(self):
        plan = self.plan(source=self.copy(stops=False))
        trainers.commands(plan, self.place, 1)
        self.heard(plan, "\rstyle:  1%|x| 3/900 [00:01<00:01,  1.00s/it, lr: 1.0e-04 loss: 1.0e-01]")
        self.assertFalse(trainers.ask_to_stop(plan, self.place, 1))
        self.assertEqual(connect._kind_of_job(Path(plan.source)), "diffusion_trainer")
