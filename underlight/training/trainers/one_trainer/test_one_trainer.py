import contextlib
import io
import json
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from underlight.training import recipes, trainers
from underlight.training.trainers import about, copies, handing, hearing
from underlight.training.trainers.one_trainer import run_onetrainer
from underlight.training.trainers.test_trainers import Place, plan_of, style_file

ENUMS = {
    "ModelType": "ANIMA STABLE_DIFFUSION_XL_10_BASE", "Optimizer": "ADAMW ADAMW_8BIT PRODIGY", "LearningRateScheduler": "CONSTANT COSINE", "TimestepDistribution": "UNIFORM LOGIT_NORMAL",
    "LossWeight": "CONSTANT MIN_SNR_GAMMA", "ModelFormat": "SAFETENSORS KOHYA_LORA", "DataType": "FLOAT_16 BFLOAT_16 FLOAT_32",
}
WORDS = """training_method model_type workspace_dir cache_dir huggingface_cache_dir offline_mode tensorboard_mode run_name run_name_mode final_output_dir output_model_format output_dtype train_dtype epochs batch_size
gradient_accumulation_steps resolution learning_rate learning_rate_warmup_steps learning_rate_scheduler optimizer train train_embedding weight_dtype gradient_checkpointing dropout_probability save_every_unit backup_after_unit
rolling_backup rolling_backup_count sample_after_unit samples concepts base_model_name layer_filter lora_rank lora_alpha timestep_distribution noising_weight timestep_shift loss_weight_fn loss_weight_strength
offset_noise_weight ema ema_decay ema_update_step_interval continue_last_backup clear_cache_before_training"""


class OneTrainer(Place):
    def copy(self, without: str = "", values: dict | None = None, folder: str = "one") -> str:
        """A copy in the form of theirs, with nothing in it but the words."""
        def said(words: str) -> str:
            return "def default_values():\n    data = []\n" + "".join(f'    data.append(("{word}", None, str, True))\n' for word in words.split() if word not in without.split())

        self.text(f"{folder}/modules/util/config/TrainConfig.py", said(WORDS))
        self.text(f"{folder}/modules/util/config/ConceptConfig.py", said("name path seed text prompt_source"))
        self.text(f"{folder}/modules/util/config/BaseConfig.py", "A = '__version'")
        for name, words in {**ENUMS, **(values or {})}.items():
            self.text(f"{folder}/modules/util/enum/{name}.py", f"class {name}:\n" + "".join(f"    {word} = '{word}'\n" for word in words.split()))
        return str(self.base / folder)

    def plan(self, recipe: str = "anima-style", **more) -> trainers.Plan:
        plan = plan_of(self.place, recipes.recipes()[recipe], "OneTrainer", 16, source=more.pop("source", None) or self.copy())
        return replace(plan, files={**plan.files, "folder": "/ours/extra"}, **more)

    def handed(self, plan: trainers.Plan) -> tuple[handing.Handed, dict]:
        plan = trainers.begin(plan, self.place, 1)
        Path(plan.here).mkdir(parents=True, exist_ok=True)
        handed = handing.hand(plan)
        return handed, handed.files["config.json"]

    def test_both_bases_are_handed_over_and_nothing_can_be_fetched(self):
        """OneTrainer sets the offline switch from its own settings, over what the environment says."""
        plan = self.plan()
        handed, anima = self.handed(plan)
        self.assertEqual((handed.left_out, handed.lacks, anima["offline_mode"], anima["__version"]), ((), (), True, 14))
        self.assertEqual((anima["model_type"], anima["base_model_name"], anima["timestep_distribution"], anima["noising_weight"], anima["concepts"][0]["seed"]), ("ANIMA", "/ours/extra", "LOGIT_NORMAL", 0.3, 42))
        plan = self.plan("illustrious-style")
        handed, sdxl = self.handed(plan)
        self.assertEqual(handed.left_out, ("conv_rank", "conv_alpha"))
        self.assertEqual((sdxl["base_model_name"], sdxl["huggingface_cache_dir"], sdxl["loss_weight_fn"], sdxl["loss_weight_strength"], sdxl["offset_noise_weight"]), (plan.files["checkpoint"], "/ours/extra/hub", "MIN_SNR_GAMMA", 5, 0.0357))
        self.assertEqual(handed.runs[0]["words"][2:], [handing.slashed(self.place / "run" / "all" / "config.json"), handing.slashed(self.place / "run" / "stop"), str(plan.total), str(plan.save_every)])

    def test_what_an_older_copy_would_swallow_is_taken_out_and_told(self):
        source = self.copy("offset_noise_weight", {"ModelFormat": "SAFETENSORS", "LearningRateScheduler": "CONSTANT"})
        handed, told = self.handed(self.plan("illustrious-style", source=source))
        self.assertTrue({"noise_offset", "scheduler"} <= set(handed.left_out))
        self.assertEqual({"offset_noise_weight", "output_model_format", "learning_rate_scheduler"} & set(told), set())
        source = self.copy(values={"ModelType": "STABLE_DIFFUSION_XL_10_BASE"}, folder="other")
        self.assertEqual(self.handed(self.plan(source=source))[0].lacks, ("config.json:model_type",), "it would train another model without a word")

    def test_no_picture_is_left_out_because_it_is_alone_in_its_shape(self):
        """It drops what does not fill a batch in each shape of picture, in every round the same one when it is alone. Every picture as often as a batch is large fills them all."""
        words = Path(self.copy(folder="theirs")) / "modules" / "util" / "config" / "ConceptConfig.py"
        words.write_text(words.read_text(encoding="utf-8") + '    data.append(("balancing", None, float, False))\n', encoding="utf-8")
        for recipe, often in (("anima-style", 1), ("illustrious-style", 2)):
            told = self.handed(self.plan(recipe, source=str(self.base / "theirs")))[1]
            self.assertEqual((told["batch_size"], told["concepts"][0]["balancing"]), (often, often))

    def whole(self) -> Path:
        """The copy with all that tells whose it is."""
        for mark in ("scripts/train.py", "modules/trainer/GenericTrainer.py"):
            self.text(f"one/{mark}", "")
        return Path(self.copy())

    def test_its_python_is_where_its_installer_put_it_last(self):
        """It went from conda to a venv and from there to pixi, and an update leaves the older folder where it is."""
        folder, name = self.whole(), "python.exe" if os.name == "nt" else "bin/python"
        for place in ("conda_env", "venv", ".pixi/envs/cuda12", ".pixi/envs/cuda13"):
            python = self.text(f"one/{place}/{name}", "")
            found, = copies.at(about.everyone(), folder)
            self.assertEqual(found.python, python, place)

    def test_its_version_is_the_commit_it_stands_at(self):
        """It has no releases. Git packs its branches away now and then, and forgets old steps."""
        folder, first, second, third = self.whole(), "a" * 40, "b" * 40, "c" * 40
        self.text("one/pyproject.toml", '[project]\nname = "OneTrainer"\nversion = "0.1.0"\n')
        self.text("one/.git/HEAD", "ref: refs/heads/master\n")
        for file, text, version in (
            ("packed-refs", f"# pack-refs with: peeled fully-peeled sorted\n{first} refs/heads/master\n{second} refs/remotes/origin/master\n", "aaaaaaaa"), ("refs/heads/master", f"{second}\n", "bbbbbbbb"),
            ("logs/HEAD", "", "bbbbbbbb"), ("logs/HEAD", f"{'0' * 40} {second} x <x> 1 +0000\tclone\n{second} {third} x <x> 2 +0000\tcheckout: moving from master to {first}\n", "cccccccc"),
        ):
            self.text(f"one/.git/{file}", text)
            found, = copies.at(about.everyone(), folder)
            self.assertEqual(found.name, f"OneTrainer {version}", file)

    def test_a_slow_start_is_counted_in_batches(self):
        plan = self.plan("illustrious-style")
        for given, asked in ((0.1, 0.1), (50, 100)):
            self.assertEqual(self.handed(replace(plan, values={**plan.values, "warmup": given}))[1]["learning_rate_warmup_steps"], asked)

    def test_files_it_dated_are_heard_in_our_steps(self):
        plan = self.plan("illustrious-style", total=20, save_every=10)
        work = self.place / "run" / "all" / "work"
        (work / "save").mkdir(parents=True)
        style_file(work / "save" / "style-2026-01-02_03-04-05-save-20-1-0.safetensors")
        for batches, whole in ((20, True), (30, False)):
            state = work / "backup" / f"style-2026-01-02_03-04-0{batches // 10}-backup-{batches}-1-0"
            (state / "onetrainer_config").mkdir(parents=True)
            if whole:
                (state / "onetrainer_config" / "args.json").write_text("{}")
        log = hearing.log_of(self.place, 1)
        log.parent.mkdir(parents=True)
        log.write_text("\nstyle: 60%| | 12/20 [03:04:05, 2.50s/it]\nstep:  5%|x| 1/20 [00:01<00:20, loss=0.2, smooth loss=0.125]\n", encoding="utf-8")
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step, seen.loss, seen.resume_step, [step for step, _ in seen.versions]), ("training", 12, 2.5, 0.125, 10, [10]))
        self.assertTrue(trainers.ask_to_stop(plan, self.place, 1))
        self.assertTrue((self.place / "run" / "stop").is_file())
        command, = trainers.commands(plan, self.place, 2, seen.resume, 10)
        told = json.loads(Path(command.words[2]).read_text(encoding="utf-8"))
        self.assertEqual((told["continue_last_backup"], len(list((work / "backup").iterdir())), (self.place / "run" / "stop").exists()), (True, 1, False))

    def test_a_copy_from_before_december_2026_trains_too(self):
        """It has other words for the last file and the names, starts TensorBoard unasked, and writes no name before the date of a state."""
        source = self.copy("tensorboard_mode run_name run_name_mode final_output_dir huggingface_cache_dir")
        words = Path(source) / "modules" / "util" / "config" / "TrainConfig.py"
        words.write_text(words.read_text(encoding="utf-8") + "".join(f'    data.append(("{word}", None, str, True))\n' for word in ("output_model_destination", "save_filename_prefix", "tensorboard")), encoding="utf-8")
        for recipe in ("anima-style", "illustrious-style"):
            handed, told = self.handed(self.plan(recipe, source=source))
            self.assertEqual((handed.lacks, told["output_model_destination"], told["save_filename_prefix"], told["tensorboard"]), ((), handing.slashed(self.place / "run" / "all" / "out" / "style.safetensors"), "style-", False))
        house, = about.everyone()["OneTrainer"].houses
        self.assertEqual(house.environment["HF_HUB_CACHE"], "{folder}/hub", "it has no word of its own for the small files")
        plan = self.plan("illustrious-style", source=source, total=20, save_every=10)
        backup = self.place / "run" / "all" / "work" / "backup"
        for batches, whole in ((20, True), (30, False)):
            (backup / f"2026-01-02_03-04-0{batches // 10}-backup-{batches}-1-0" / "onetrainer_config").mkdir(parents=True)
            if whole:
                (backup / "2026-01-02_03-04-02-backup-20-1-0" / "onetrainer_config" / "args.json").write_text("{}")
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.resume_step, Path(seen.resume).name), (10, "2026-01-02_03-04-02-backup-20-1-0"))
        trainers.commands(plan, self.place, 2, seen.resume, 10)
        self.assertEqual([state.name for state in backup.iterdir()], ["2026-01-02_03-04-02-backup-20-1-0"], "it would go on from the one that was cut off")

    def paced(self, batches: range, stop_at: int = 0) -> tuple[list, str]:
        asked, stop, said = [], self.base / "stop", io.StringIO()
        commands = SimpleNamespace(**{name: lambda name=name: asked.append((now.global_step, name)) for name in ("stop", "save", "backup")})
        pace = run_onetrainer.Pace(6, 2, 2, stop, commands)
        now = SimpleNamespace(global_step=0)
        with contextlib.redirect_stdout(said):
            for now.global_step in batches:
                if now.global_step == stop_at:
                    stop.write_text("")
                pace.progress(now, 1, 1)
        return asked, said.getvalue()

    def test_the_runner_saves_at_steps_and_ends_at_the_last_one(self):
        asked, said = self.paced(range(1, 13))
        self.assertEqual(asked, [(4, "backup"), (4, "save"), (8, "backup"), (8, "save"), (12, "stop")])
        self.assertEqual(hearing._bar(said, "style:")[0], 6)
        self.assertEqual(self.paced(range(9, 13))[0], [(12, "stop")], "going on after a pause")
        self.assertEqual(self.paced(range(1, 6), stop_at=2)[0][0], (2, "stop"))

    def test_a_pause_waits_for_the_last_batch_of_a_step(self):
        """It speaks before every batch. What it gathered so far would be lost, and the first step after the pause would be made of the rest alone."""
        for appears, ends in ((0, 0), (5, 8), (8, 8)):
            asked, stop, now = [], self.base / f"stop{appears}", SimpleNamespace(global_step=0)
            pace = run_onetrainer.Pace(6, 2, 4, stop, SimpleNamespace(stop=lambda asked=asked, now=now: asked.append(now.global_step), save=lambda: None, backup=lambda: None))
            with contextlib.redirect_stdout(io.StringIO()):
                for batches in range(9):
                    now.global_step = batches
                    if batches == appears:
                        stop.write_text("")
                    if batches:
                        pace.progress(now, 1, 1)
                    pace.status("Training ...")
            self.assertEqual(asked[0], ends, appears)

    def test_the_slope_follows_the_steps_that_will_be_made(self):
        def make(*, num_epochs, approximate_epoch_length, warmup_steps):
            return num_epochs * approximate_epoch_length, warmup_steps

        self.assertEqual(run_onetrainer.exact(make, 40)(num_epochs=100000, approximate_epoch_length=7, warmup_steps=3), (40, 3))
        self.assertEqual(run_onetrainer.exact(lambda length: length, 40)(7), 7, "a copy that builds it otherwise is left alone")
