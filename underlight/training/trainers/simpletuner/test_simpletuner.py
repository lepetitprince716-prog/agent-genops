import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from underlight.training import recipes, trainers
from underlight.training.trainers import copies, handing, hearing, old_settings
from underlight.training.trainers.test_trainers import Place, plan_of, style_file

FIELDS = "simpletuner/simpletuner_sdk/server/services/field_registry/sections/all.py"
WORDS = """model_family model_type lora_type lora_format lora_rank lora_alpha data_backend_config output_dir tracker_run_name max_train_steps num_train_epochs checkpoint_step_interval
checkpoints_total_limit resume_from_checkpoint resolution train_batch_size pretrained_model_name_or_path learning_rate optimizer lr_scheduler mixed_precision seed gradient_checkpointing"""


class SimpleTuner(Place):
    def plan(self, words: str = WORDS):
        self.text(FIELDS, "def register(registry):\n" + "".join(f'    registry._add_field(ConfigField(name="{word}", arg_name="--{word}", default_value=None, choices=[make(x) for x in y]))\n' for word in words.split()))
        plan = plan_of(self.place, recipes.recipes()["illustrious-style"], "SimpleTuner", 16, source=str(self.base), ours=False)
        return trainers.begin(plan, self.place, 1)

    def test_it_is_handed_what_its_text_names_and_nothing_else(self):
        plan = self.plan()
        Path(plan.here).mkdir(parents=True)
        handed = handing.hand(plan)
        told = handed.files["config.json"]
        self.assertEqual((told["model_family"], told["lora_rank"], told["max_train_steps"], told["pretrained_model_name_or_path"]), ("sdxl", plan.values["rank"], plan.total, plan.files["checkpoint"]))
        self.assertNotIn("offset_noise", told)
        self.assertEqual(handed.files["pictures.json"][0]["instance_data_dir"], handing.slashed(plan.pictures))
        self.assertEqual(handed.lacks, ())
        self.assertIn("config.json:max_train_steps", handing.hand(self.plan(WORDS.replace("max_train_steps", ""))).lacks)

    def test_a_setting_without_a_default_is_known_and_one_without_a_flag_is_not(self):
        """The family and the file of the model have to be told, so its text gives them no default."""
        plan = self.plan(WORDS.replace("model_family", "").replace("pretrained_model_name_or_path", "").replace("seed", ""))
        self.text(FIELDS.replace("all.py", "model.py"), "".join(f'registry._add_field(ConfigField(name="{name}", arg_name={flag}, choices=[]))\n' for name, flag in (("model_family", '"--model_family"'), ("path", '"--pretrained_model_name_or_path"'), ("seed", None))))
        Path(plan.here).mkdir(parents=True)
        handed = handing.hand(plan)
        told = handed.files["config.json"]
        self.assertEqual((told["model_family"], told["pretrained_model_name_or_path"]), ("sdxl", plan.files["checkpoint"]))
        self.assertNotIn("seed", told)
        self.assertIn("seed", handed.left_out)

    def test_it_finds_what_a_checkpoint_lacks_in_our_folder_and_takes_the_picture_part_that_is_inside(self):
        """Without a word it would fetch another picture part, and it is started without the network."""
        plan = replace(self.plan(f"{WORDS} pretrained_vae_model_name_or_path"), environment=trainers.about.everyone()["SimpleTuner"].houses[0].environment)
        plan = replace(plan, files={**plan.files, "folder": "/ours/extra"})
        command, = trainers.commands(plan, self.place, 1)
        self.assertEqual(command.environment["HF_HUB_CACHE"], "/ours/extra/hub")
        self.assertEqual(handing.hand(plan).files["config.json"]["pretrained_vae_model_name_or_path"], plan.files["checkpoint"])
        self.assertIn("folder", trainers.about.everyone()["SimpleTuner"].bases["illustrious"].files)

    def test_a_picture_whose_shape_no_other_has_does_not_end_the_training(self):
        """It wants a whole batch of every shape, and pads one only when it may and nobody named a number of repeats."""
        plan = self.plan(f"{WORDS} allow_dataset_oversubscription")
        Path(plan.here).mkdir(parents=True)
        files = handing.hand(plan).files
        self.assertIs(files["config.json"]["allow_dataset_oversubscription"], True)
        self.assertNotIn("repeats", files["pictures.json"][0])

    def test_what_it_does_without_being_asked_is_switched_off(self):
        """By itself it leaves out every tenth description and a tenth of the network, puts the offset on every fourth step only, and cuts gradients value by value instead of holding their length."""
        plan = self.plan(f"{WORDS} lora_dropout caption_dropout_probability offset_noise noise_offset noise_offset_probability grad_clip_method max_grad_norm")
        Path(plan.here).mkdir(parents=True)
        told = handing.hand(plan).files["config.json"]
        self.assertEqual({name: told[name] for name in ("lora_dropout", "caption_dropout_probability", "grad_clip_method", "max_grad_norm")}, {"lora_dropout": 0, "caption_dropout_probability": 0, "grad_clip_method": "norm", "max_grad_norm": 1})
        self.assertEqual((told["offset_noise"], told["noise_offset_probability"], told["noise_offset"]), (True, 1, plan.values["noise_offset"]))
        without = handing.hand(replace(plan, values={name: value for name, value in plan.values.items() if name != "noise_offset"} | {"leave_out_words": 0.1})).files["config.json"]
        self.assertEqual((without["noise_offset"], without["caption_dropout_probability"]), (0, 0.1))

    def test_it_trains_all_layers_of_a_block_and_not_only_those_that_look_around(self):
        """By itself it takes the attention alone, and the numbers of the recipe count on the layers between as well."""
        plan = self.plan(f"{WORDS} peft_lora_target_modules")
        Path(plan.here).mkdir(parents=True)
        self.assertLessEqual({"to_q", "to_k", "to_v", "to_out.0", "ff.net.0.proj", "ff.net.2", "proj_in", "proj_out"}, {*handing.hand(plan).files["config.json"].get("peft_lora_target_modules", ())})

    def test_a_cosine_comes_down_once_and_ends_with_the_training(self):
        """It takes the steps of the warm-up for the length of one swing, so nothing can warm up before it. Its cosine with restarts stands still or ends the training."""
        plan = self.plan(f"{WORDS} lr_warmup_steps")
        Path(plan.here).mkdir(parents=True)

        def handed(**values):
            now = handing.hand(replace(plan, values={**plan.values, **values}))
            return *(now.files["config.json"].get(name) for name in ("lr_scheduler", "lr_warmup_steps")), {*now.left_out} & {"scheduler", "warmup"}

        self.assertEqual(handed(scheduler="cosine"), ("cosine", plan.total, set()))
        self.assertEqual(handed(scheduler="cosine", warmup=20), ("cosine", plan.total, {"warmup"}))
        self.assertEqual(handed(scheduler="constant", warmup=20), ("constant_with_warmup", 20, set()))
        for name in ("linear", "polynomial", "constant_with_warmup"):
            self.assertEqual(handed(scheduler=name, warmup=20), (name, 20, set()))
        self.assertEqual(handed(scheduler="cosine_with_restarts"), (None, None, {"scheduler"}))

    def test_an_optimizer_that_takes_no_scheduler_is_not_said_to_have_one(self):
        plan = self.plan(f"{WORDS} lr_warmup_steps")
        Path(plan.here).mkdir(parents=True)
        for scheduler, left_out in (("cosine", True), ("constant", False)):
            handed = handing.hand(replace(plan, values={**plan.values, "optimizer": "adamw_schedulefree", "scheduler": scheduler, "warmup": 20}))
            self.assertEqual(("scheduler" in handed.left_out, "warmup" in handed.left_out, handed.files["config.json"]["lr_warmup_steps"]), (left_out, False, 20))

    def test_what_it_would_not_take_is_put_the_way_it_takes_it(self):
        """A fraction where it wants a whole number ends it before it begins, and so does an optimizer nobody names. For it a seed of 0 is the time of day."""
        plan = self.plan(f"{WORDS} lr_warmup_steps snr_gamma")
        Path(plan.here).mkdir(parents=True)
        handed = handing.hand(replace(plan, values={**plan.values, "optimizer": "came", "scheduler": "linear", "warmup": 0.1, "min_snr": 5.5, "seed": 0}))
        told = handed.files["config.json"]
        self.assertEqual((told["optimizer"], told["lr_warmup_steps"], told["snr_gamma"]), ("torch-adamw", round(plan.total / 10), 6))
        self.assertLessEqual({"optimizer", "seed"}, {*handed.left_out})
        self.assertNotIn("seed", handing.hand(plan).left_out)

    def test_what_pip_installed_is_found_by_its_environment_and_by_the_folder_around_it(self):
        """Its own guide tells most people to install it that way, and then there is no folder of the trainer."""
        for number, environment, named in (("3.12", "st", "st"), ("3.13", "envs/any", "envs/any"), ("3.13", "work/.venv", "work"), ("3.12", "other/.venv", "other/.venv")):
            with self.subTest(named):
                python = self.text(f"{environment}/Scripts/python.exe" if os.name == "nt" else f"{environment}/bin/python", "")
                inside = f"{environment}/lib/python{number}/site-packages"
                self.text(f"{inside}/simpletuner/train.py", "")
                self.text(f"{inside}/simpletuner/__init__.py", '__version__ = "5.3.0"\n')
                found, = copies.at(trainers.about.everyone(), self.base / named)
                self.assertEqual((found.name, found.python, found.source, found.can("illustrious")), ("SimpleTuner 5.3.0", python, self.base / inside, True))
                self.assertNotIn("PYTHONPATH", found.environment)

    def test_a_version_in_a_folder_of_its_own_is_found(self):
        plan = self.plan()
        style = Path(plan.here) / "style"
        for name in ("checkpoint-40", "checkpoint-80", "other-9", "."):
            (style / name).mkdir(parents=True, exist_ok=True)
        style_file(style / "checkpoint-40" / "pytorch_lora_weights.safetensors")
        self.text("job/run/part1/log.txt", "Epoch 1/2, Steps:  9%|# | 85/960 [02:00<19:00, 1.30s/it, step_loss=0.091, lr=1e-4]\r")
        seen = hearing.hear(plan, self.place, 1)
        self.assertEqual(seen.versions, ((40, str(style / "checkpoint-40" / "pytorch_lora_weights.safetensors")),))
        self.assertEqual((seen.step, seen.seconds_per_step, seen.loss, seen.resume_step), (85, 1.3, 0.091, 40))

    def test_a_state_that_was_cut_off_while_it_was_written_is_no_state(self):
        """It writes the network long before the rest, and goes on from the newest folder by name. Written aside first, a state has its name only when it is whole."""
        plan = self.plan(f"{WORDS} checkpointing_use_tempdir")
        style = Path(plan.here) / "style"
        for name in ("checkpoint-40", "checkpoint-80-tmp"):
            (style / name).mkdir(parents=True)
            style_file(style / name / "pytorch_lora_weights.safetensors")
        self.assertIs(handing.hand(plan).files["config.json"]["checkpointing_use_tempdir"], True)
        seen = hearing.hear(plan, self.place, 1)
        self.assertEqual(([step for step, _ in seen.versions], seen.resume_step), ([40], 40))

    def test_it_writes_without_colours_so_that_the_reason_of_an_end_is_read(self):
        """In colour every error ends with a line of its own that only switches the colour off, and that line would be shown as the reason."""
        plan = replace(self.plan(), environment=trainers.about.everyone()["SimpleTuner"].houses[0].environment)
        command, = trainers.commands(plan, self.place, 1)
        off = "" if command.environment.get("SIMPLETUNER_DISABLE_COLORS") else "\x1b[0m"
        self.text("job/run/part1/log.txt", f"RuntimeError: Cannot access accelerator device when none is available.{off}\n{off}")
        self.assertEqual(hearing.wrong((Path(plan.run) / "part1" / "log.txt").read_text(encoding="utf-8"))[1], "RuntimeError: Cannot access accelerator device when none is available.")

    def test_it_works_in_a_folder_of_ours_and_its_own_stays_as_it_was(self):
        """Where it is started it empties `debug.log`, and what a person keeps in `config/config.env` goes before what we hand over."""
        plan = self.plan()
        theirs = self.text("debug.log", "of another training")
        self.text("config/config.env", "CONFIG_BACKEND=env")
        self.text("simpletuner/train.py", "import sys\nfrom pathlib import Path\nPath('debug.log').write_text(f\"{Path(sys.argv[0]).name} {Path(sys.path[0]).name} {Path('config').exists()}\")\nsys.exit(3)\n")
        command, = trainers.commands(plan, self.place, 1)
        done = subprocess.run([sys.executable, "-B", *command.words[1:]], cwd=command.folder)
        self.assertEqual((done.returncode, theirs.read_text(encoding="utf-8")), (3, "of another training"))
        self.assertEqual((Path(plan.here) / "debug.log").read_text(encoding="utf-8"), "train.py simpletuner False")

    def old(self, pictures: list, **told) -> old_settings.Read:
        """As its own example writes it: every name with two dashes, and the pictures in a file of their own that is a list."""
        self.text("theirs/multidatabackend.json", json.dumps(pictures))
        told = {"model_type": "lora", "lora_rank": 24, "data_backend_config": "config/multidatabackend.json", "tracker_run_name": "x", "vae_batch_size": 4, "learning_rate": "1e-4", **told}
        return old_settings.read(self.text("theirs/config.json", json.dumps({f"--{name}": value for name, value in told.items()})), trainers.about.everyone(), 10)

    def test_an_old_file_of_its_own_is_read_with_the_list_of_pictures_it_names(self):
        caches = [{"id": f"words{number}", "type": "local", "dataset_type": "text_embeds", "cache_dir": "x", "write_batch_size": 1, "max_workers": 2, "read_batch_size": number, "disabled": False} for number in range(1, 6)]
        read = self.old([{"id": "p", "type": "local", "instance_data_dir": "/x", "resolution": 768, "caption_strategy": "textfile"}, *caches], max_train_steps=100, train_batch_size=2)
        self.assertEqual((read.trainer, read.steps, read.not_there, read.refused), ("SimpleTuner", 100, [], {}))
        self.assertEqual({name: read.taken[name] for name in ("rank", "learning_rate", "resolution", "batch", "looks")}, {"rank": 24, "learning_rate": 1e-4, "resolution": 768, "batch": 2, "looks": 20})
        self.assertEqual({name for name in read.strange if "." not in name}, {"vae_batch_size"})

    def test_what_an_old_file_counts_or_measures_otherwise_is_translated(self):
        """It does not count the first look at a picture, can say sizes in millions of dots, calls one optimizer by several names, and reads some settings only beside another one."""
        pictures = [{"id": "p", "type": "local", "instance_data_dir": "/x", "resolution": 0.262144, "resolution_type": "area", "repeats": 4}]
        read = self.old(pictures, num_train_epochs=3, max_train_steps=0, checkpointing_steps=50, optimizer="adamw_bf16", lr_scheduler="cosine", lr_warmup_steps=100, noise_offset=0.1)
        self.assertEqual({name: read.taken.get(name) for name in ("looks", "save_after_looks", "resolution", "optimizer", "scheduler", "warmup", "noise_offset")},
                         {"looks": 15, "save_after_looks": 5, "resolution": 512, "optimizer": "adamw", "scheduler": "cosine", "warmup": None, "noise_offset": None})
        self.assertEqual((read.idle, read.refused), ({"lr_warmup_steps": 100, "noise_offset": 0.1}, {}))
        read = self.old(pictures, max_train_steps=60, lr_scheduler="linear", lr_warmup_steps=10, noise_offset=0.1, offset_noise="true")
        self.assertEqual({name: read.taken.get(name) for name in ("looks", "warmup", "noise_offset")}, {"looks": 6, "warmup": 10, "noise_offset": 0.1})
