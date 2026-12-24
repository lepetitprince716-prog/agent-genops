import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.training import recipes, trainers
from underlight.training.trainers import about, copies, handing, old_settings
from underlight.training.trainers.diffsynth import connect
from underlight.training.trainers.test_trainers import Place, plan_of, style_file

COMMON = """model_paths dataset_base_path dataset_metadata_path output_path save_steps gradient_accumulation_steps lora_base_model lora_target_modules remove_prefix_in_ckpt warm_up_steps enable_csv_log
lora_rank learning_rate use_gradient_checkpointing lora_checkpoint max_pixels"""
OWN = "tokenizer_path tokenizer_2_path align_to_opensource_format"


class DiffSynth(Place):
    def copy(self, project: str = 'dynamic = ["version"]', version: str = "2.2.5", common: str = COMMON, own: str = OWN) -> copies.Copy:
        def parser(names):
            return "import argparse\n\n\ndef add(parser: argparse.ArgumentParser):\n" + "".join(f'    parser.add_argument("--{name}", default=None)\n' for name in names.split()) + "    return parser\n"

        self.text("d/pyproject.toml", f'[build-system]\nrequires = ["wheel"]\n[project]\nname = "diffsynth"\n{project}\n[tool.setuptools.dynamic]\nversion = {{attr = "diffsynth.version.__version__"}}\n')
        self.text("d/diffsynth/version.py", f"# To be changed for a release.\n__version__ = '{version}'\n")
        self.text("d/diffsynth/diffusion/parsers.py", parser(common))
        self.text("d/examples/anima/model_training/train.py", "")
        self.text("d/examples/stable_diffusion_xl/model_training/train.py", parser(own))
        found, = copies.at(about.everyone(), self.base / "d")
        return found

    def plan(self, copy: copies.Copy, pictures: int = 5, values=None, **more) -> trainers.Plan:
        for number in range(pictures):
            self.text(f"job/run/pictures/{number:03}.png", "")
            self.text(f"job/run/pictures/{number:03}.txt", f"@dots7, a drawing of a 猫, picture {number}\n")
        recipe = recipes.recipes()["illustrious-style"]
        return plan_of(self.place, recipe, copy.about.name, 16, pictures, str(copy.source), **{"ours": False, "environment": copy.environment, "total": 6, "save_every": 2, "values": {**recipe.shipped(16, copy.about.name), **(values or {})}, **more})

    def words(self, plan: trainers.Plan, part: int = 1, *going_on) -> dict[str, str]:
        command, = trainers.commands(plan, self.place, part, *going_on)
        words = command.words[2:]
        return {word: words[at + 1] if words[at + 1:] and not words[at + 1].startswith("--") else "" for at, word in enumerate(words) if word.startswith("--")}

    def test_a_copy_is_called_by_the_version_it_came_out_as(self):
        """From 2.0.4 to 2.1.2 the number in version.py stayed at 2.0.0."""
        self.assertEqual(self.copy().name, "DiffSynth-Studio 2.2.5")
        self.assertEqual(self.copy('version = "2.0.14"', "2.0.0").name, "DiffSynth-Studio 2.0.14")

    def test_illustrious_is_trained_from_the_one_file_that_comfyui_uses(self):
        copy = self.copy()
        self.assertEqual((copy.about.why_not("illustrious"), copy.can("illustrious")), ("", True))
        words = self.words(self.plan(copy))
        self.assertEqual(json.loads(words["--model_paths"]), ["/models/illustrious-v2"])
        self.assertIn("--align_to_opensource_format", words)
        self.assertEqual((words["--lora_base_model"], words["--remove_prefix_in_ckpt"], words["--lora_rank"], words["--max_pixels"]), ("unet", "pipe.unet.", "32", "1048576"))

    def test_steps_are_told_in_pictures_and_every_picture_has_its_turn_as_often(self):
        words = self.words(self.plan(self.copy()))
        self.assertEqual((words["--save_steps"], words["--gradient_accumulation_steps"]), ("8", "4"))
        rows = [json.loads(line) for line in Path(words["--dataset_metadata_path"]).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sorted(Counter(row["image"] for row in rows).values()), [4, 5, 5, 5, 5])
        self.assertEqual(rows[0], {"image": "000.png", "prompt": "@dots7, a drawing of a 猫, picture 0"})
        self.assertTrue((Path(words["--dataset_base_path"]) / rows[0]["image"]).is_file())

    def test_what_a_copy_does_not_know_is_not_handed_to_it(self):
        handed = handing.hand(self.plan(self.copy(), values={"warmup": 0.5}))
        self.assertEqual((handed.lacks, "warmup" in handed.left_out), ((), False))
        self.assertEqual(handed.runs[-1]["words"][handed.runs[-1]["words"].index("--warm_up_steps") + 1], "3")
        older = self.plan(self.copy(common=COMMON.replace("warm_up_steps", "")), values={"warmup": 0.5})
        self.assertNotIn("--warm_up_steps", self.words(older))
        self.assertIn("warmup", handing.hand(older).left_out)
        # Without this word ComfyUI would not know most of the layers.
        self.assertEqual(handing.hand(self.plan(self.copy(own="tokenizer_path"))).lacks, ("--align_to_opensource_format",))

    def test_after_a_pause_it_goes_on_from_the_last_version_with_what_is_left(self):
        style = self.place / "run" / "part1" / "style" / "step-16.safetensors"
        words = self.words(self.plan(self.copy(), values={"warmup": 5}), 2, str(style), 4)
        self.assertEqual((words["--lora_checkpoint"], words["--warm_up_steps"], words["--save_steps"]), (handing.slashed(style), "1", "8"))
        self.assertEqual(len(Path(words["--dataset_metadata_path"]).read_text(encoding="utf-8").splitlines()), 8)

    def test_the_word_lists_of_comfyui_are_laid_where_the_trainer_looks(self):
        for name in connect._FROM_COMFY:
            self.text(f"comfy_here/comfy/sd1_tokenizer/{name}", name)
        with mock.patch.object(connect.places, "last_start", lambda: SimpleNamespace(places=SimpleNamespace(comfy=self.base / "comfy_here"))):
            command, = trainers.commands(self.plan(self.copy()), self.place, 1)
        self.assertEqual(command.environment["DIFFSYNTH_SKIP_DOWNLOAD"], "True")
        there = Path(command.environment["DIFFSYNTH_MODEL_BASE_PATH"]) / "stabilityai" / "stable-diffusion-xl-base-1.0"
        for folder, filling in (("tokenizer", "<|endoftext|>"), ("tokenizer_2", "!")):
            self.assertEqual({file.name for file in (there / folder).iterdir()}, {*connect._FROM_COMFY, "tokenizer_config.json"})
            self.assertEqual(json.loads((there / folder / "tokenizer_config.json").read_text(encoding="utf-8"))["pad_token"], filling)

    def test_the_settings_of_an_earlier_training_are_read_from_the_file_it_keeps(self):
        there = self.text("training_args.json", json.dumps({"max_pixels": 589824, "lora_rank": 16, "learning_rate": 1e-4, "gradient_accumulation_steps": 4, "use_gradient_checkpointing": True, "save_steps": 500, "output_path": "./models/train"}))
        read = old_settings.read(there, about.everyone(), 47)
        self.assertEqual((read.trainer, read.taken), ("DiffSynth-Studio", {"resolution": 768, "rank": 16, "learning_rate": 1e-4, "gather": 4, "checkpointing": True}))

    def test_what_the_real_trainer_wrote(self):
        """Captured from DiffSynth-Studio 2.2.5, six steps with a small stand-in for the model, without a graphics card."""
        plan = self.plan(self.copy())
        trainers.commands(plan, self.place, 1)
        self.assertEqual(trainers.seen(plan, self.place, 1), trainers.Seen())
        for number in (8, 16):
            self.text(f"job/run/part1/style/step-{number}.safetensors", "")
            style_file(self.place / "run" / "part1" / "style" / f"step-{number}.safetensors")
        self.text("job/run/part1/style/step-24.safetensors", "half")
        log = self.text("job/run/part1/log.txt", "Training arguments saved to `training_args.json`.\n\r  0%|          | 0/24 [00:00<?, ?it/s]")
        self.assertEqual(trainers.seen(plan, self.place, 1).step, 4)
        log.write_text(log.read_text(encoding="utf-8") + "\r 92%|█████████▏| 22/24 [01:25<00:06,  3.36s/it]", encoding="utf-8")
        self.text("job/run/part1/style/loss.csv", "step,key,value\n21,loss,1.0683059692382812\n22,loss,1.0134860277175903\n23,loss,1.1")
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.seconds_per_step, round(seen.loss, 3), [step for step, _ in seen.versions], seen.resume_step, Path(seen.resume).name), ("training", 5, 13.44, 1.041, [2, 4], 4, "step-16.safetensors"))
        trainers.commands(plan, self.place, 2, seen.resume, seen.resume_step)
        self.text("job/run/part2/log.txt", "\r100%|██████████| 8/8 [00:20<00:00,  2.59it/s]")
        self.text("job/run/part2/style/loss.csv", "step,key,value\n8,loss,nan\n")
        style_file(self.place / "run" / "part2" / "style" / "step-8.safetensors")
        seen = trainers.seen(plan, self.place, 2)
        self.assertEqual((seen.step, round(seen.seconds_per_step, 2), [step for step, _ in seen.versions], seen.error), (6, 1.54, [6], "not a number"))

    def test_a_loss_that_was_lost_for_one_picture_does_not_spoil_the_average(self):
        """The page is told the number as it is, and cannot read one that is none."""
        plan = self.plan(self.copy())
        self.text("job/run/part1/steps.json", json.dumps({"steps": 8, "save_every": 2, "pictures_a_step": 4}))
        for lost in ("nan", "inf", "-inf"):
            self.text("job/run/part1/style/loss.csv", f"step,key,value\n1,loss,{lost}\n2,loss,0.5\n")
            seen = trainers.seen(plan, self.place, 1)
            self.assertEqual((seen.loss, seen.error), (0.5, ""))
