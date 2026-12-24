import unittest
from dataclasses import replace
from pathlib import Path

from underlight.training import recipes, trainers
from underlight.training.trainers import about, copies, handing
from underlight.training.trainers.test_trainers import Place, plan_of, style_file


def line(step: int, loss: float = 2.279316) -> str:
    return f"2026-12-24 11:32:21.701 INFO  training.progress: epoch=2/2 step={step} loss={loss} denoise={loss} lr=5.00e-05 speed=0.16 it/s\n"


SKIPPED = "2026-12-24 11:40:00.000 WARNING  training.loop: Loss is NaN/Inf at step 21 micro-batch 0: loss=nan — backward skipped for this micro-batch; further NaN steps are only counted\n"
NOTHING = "2026-12-24 11:41:00.000 ERROR  training.loop: No effective update for 50 consecutive steps: every optimizer step since step 21 was skipped on NaN/Inf — the run is burning time without learning\n"


class AnimaLoraStudio(Place):
    def plan(self, recipe: str = "anima-style", **more):
        return plan_of(self.place, recipes.recipes()[recipe], "AnimaLoraStudio", 16, **{"ours": False, "source": str(self.base / "studio"), **more})

    def handed(self, plan):
        handed = handing.hand(trainers.begin(plan, self.place, 1))
        return handed, handed.files["settings.yaml"]

    def test_settings_for_three_bases(self):
        for recipe, model, vae, sampling, left_out in (
            ("anima-style", "anima-base", "qwen-image-vae", ("logit_normal", 1), {"optimizer", "timestep_scale"}),
            ("krea2-style", "krea2-raw", "qwen-image-vae", ("logit_normal", 2.5), {"optimizer", "squeeze"}),
            ("moss-style", "moss-base-bf16", "flux2-vae", (None, None), set()),
        ):
            with self.subTest(recipe):
                plan = self.plan(recipe)
                handed, told = self.handed(plan)
                self.assertEqual((told["model_family"], told["transformer_path"], told["vae_path"]), (plan.base, f"/models/{model}", f"/models/{vae}"))
                self.assertEqual((told.get("timestep_sampling"), told.get("timestep_shift")), sampling)
                self.assertEqual((told["max_steps"], told["save_every_steps"], told["save_state_every_steps"]), (plan.total, plan.save_every, plan.save_every))
                self.assertEqual((set(handed.left_out), handed.lacks), (left_out, ()))

    def test_its_own_habits_that_change_the_pictures_are_off(self):
        _, told = self.handed(self.plan())
        self.assertEqual((told["flip_augment"], told["shuffle_caption"], told["sample_every"], told["save_every_epochs"]), (False, False, 0, 0))

    def test_the_steps_end_it_also_when_a_look_leaves_pictures_out(self):
        plan = self.plan()
        self.assertEqual(self.handed(replace(plan, values={**plan.values, "batch": 2}, look=20.0, total=480))[1]["epochs"], 480)

    def test_the_text_encoder_is_the_folder_its_own_window_fetched(self):
        for recipe, first, other in (
            ("anima-style", "text_encoders", "text_encoders"),
            ("krea2-style", "text_encoders/Qwen_Qwen3-VL-4B-Instruct", "text_encoders/qwen3vl-4b-fp8"),
            ("moss-style", "text_encoders/moss-qwen3.5-9b-int8", "text_encoders/OpenMOSS-Team_MOSS-Image-Base-text_encoder"),
        ):
            with self.subTest(recipe):
                models = self.base / recipe / "models"
                plan = self.plan(recipe, source=str(models.parent))
                self.assertEqual(self.handed(plan)[1]["text_encoder_path"], handing.slashed(models / first))
                self.text(f"{recipe}/models/{other}/config.json", "{}")
                self.assertEqual(self.handed(plan)[1]["text_encoder_path"], handing.slashed(models / other))

    def test_a_copy_is_found_and_asked_for_its_words(self):
        needs = "model_family transformer_path vae_path text_encoder_path data_dir resolution output_dir output_name max_steps save_every_steps epochs lora_rank"
        self.text("studio/studio/domain/training.py", "class TrainingConfig(BaseModel):\n" + "".join(f"    {name}: str = Field('')\n" for name in needs.split()))
        self.text("studio/studio/__init__.py", '__version__ = "0.30.0"\n')
        for name in ("runtime/anima_train.py", "studio.bat", "runtime/training/families/anima/loader.py"):
            self.text(f"studio/{name}", "")
        found, = copies.at(about.everyone(), self.base / "studio")
        self.assertEqual((found.name, found.can("anima"), found.can("krea2")), ("AnimaLoraStudio 0.30.0", True, False))
        handed, told = self.handed(self.plan())
        self.assertEqual((handed.lacks, told["lora_rank"], "learning_rate" in told), ((), 32, False))
        self.assertIn("learning_rate", handed.left_out)
        self.text("studio/studio/domain/training.py", "class TrainingConfig(BaseModel):\n    transformer_path: str = Field('')\n")
        self.assertIn("settings.yaml:max_steps", self.handed(self.plan())[0].lacks)

    def test_its_steps_versions_and_state_are_heard(self):
        plan = self.plan(total=40, save_every=20)
        command, = trainers.commands(plan, self.place, 1)
        self.assertEqual(command.words[1:3], ["runtime/anima_train.py", "--config"])
        here, log = self.place / "run" / "all", self.place / "run" / "part1" / "log.txt"
        log.write_text("INFO  training.phases.models: Loading Transformer\n", encoding="utf-8")
        self.assertEqual(trainers.seen(plan, self.place, 1).phase, "starting")
        style_file(here / "style_step20.safetensors")
        (here / "state" / "task_unknown").mkdir(parents=True)
        for name in ("training_state_step20.pt", "auto_epoch_state.pt", "training_state_step40.pt.tmp"):
            (here / "state" / "task_unknown" / name).write_bytes(b"x")
        log.write_text(line(20) + line(21, 2.067591), encoding="utf-8")
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.loss, [step for step, _ in seen.versions], Path(seen.resume).name, seen.resume_step), ("training", 21, 2.067591, [20], "training_state_step20.pt", 20))

        trainers.commands(plan, self.place, 2, seen.resume, seen.resume_step)
        self.assertEqual(handing.hand(trainers.begin(plan, self.place, 2, seen.resume, seen.resume_step)).files["settings.yaml"]["resume_state"], handing.slashed(seen.resume))
        style_file(here / "style.safetensors")
        (self.place / "run" / "part2" / "log.txt").write_text(line(40) + "INFO  training.phases.finalize: Training finished, final LoRA: style.safetensors\n", encoding="utf-8")
        seen = trainers.seen(plan, self.place, 2)
        self.assertEqual((seen.ended, seen.step, [step for step, _ in seen.versions]), ("finished", 40, [20, 40]))

    def test_one_step_without_a_number_is_passed_over_and_many_are_said(self):
        plan = self.plan(total=40, save_every=20)
        trainers.commands(plan, self.place, 1)
        log = self.place / "run" / "part1" / "log.txt"
        for said, error in ((line(20) + SKIPPED, ""), (line(20) + SKIPPED + NOTHING, "not a number"), (line(20) + SKIPPED + NOTHING + line(80), "")):
            log.write_text(said, encoding="utf-8")
            self.assertEqual(trainers.seen(plan, self.place, 1).error, error)


if __name__ == "__main__":
    unittest.main()
