from dataclasses import replace
from pathlib import Path

from underlight.training import recipes, trainers
from underlight.training.trainers import handing, hearing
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

    def test_a_slow_start_is_handed_in_whole_steps(self):
        plan = self.plan(WORDS + " lr_warmup_steps")
        Path(plan.here).mkdir(parents=True)
        for warmup, steps in ((0.05, round(plan.total * 0.05)), (100.0, 100)):
            told = handing.hand(replace(plan, values={**plan.values, "scheduler": "constant", "warmup": warmup})).files["config.json"]
            self.assertEqual((told["lr_scheduler"], str(told["lr_warmup_steps"])), ("constant_with_warmup", str(steps)))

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
