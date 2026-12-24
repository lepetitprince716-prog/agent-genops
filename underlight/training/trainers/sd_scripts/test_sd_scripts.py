import unittest
from dataclasses import replace
from pathlib import Path

from underlight.training import recipes, trainers
from underlight.training.trainers import about, handing
from underlight.training.trainers.test_trainers import Place, plan_of

DATA = "resolution caption_extension batch_size enable_bucket bucket_reso_steps min_bucket_reso max_bucket_reso image_dir num_repeats"


class SdScripts(Place):
    def plan(self, recipe: str = "anima-style", size: int = 16, source: str = "/trainer/source", **values):
        plan = plan_of(self.place, recipes.recipes()[recipe], "sd-scripts", size, source=source)
        return trainers.begin(replace(plan, shows=[], values={**plan.values, **values}), self.place, 1)

    def left_out(self, **values):
        return set(handing.hand(self.plan(**values)).left_out)

    def copy(self, **choices) -> str:
        """A copy that knows every word we write for Anima. `choices`: the values it takes for some of them."""
        words = "".join(f'    parser.add_argument("--{name}", choices={choices.get(name)})\n' for name in {**handing.hand(self.plan()).files["settings.toml"], **choices})
        self.text("s/anima_train_network.py", f"def setup_parser():\n    parser = argparse.ArgumentParser()\n{words}    return parser\n\nsetup_parser()\n")
        self.text("s/library/config_util.py", "class A:\n" + "".join(f"    {name}: int = 0\n" for name in DATA.split()))
        return str(self.base / "s")

    def test_a_word_that_does_not_count_beside_this_way_to_draw_a_step_is_told(self):
        """Its log: discrete_flow_shift=3.0 (IGNORED for timestep_sampling='sigmoid'; only 'sigma', 'shift' and 'truncated_logit_normal' use it)."""
        self.assertEqual(self.left_out(shift=3), {"shift"})
        self.assertEqual(self.left_out(shift=3, timesteps="flux_shift"), {"shift"})
        self.assertEqual(self.left_out(shift=3, timesteps="shift"), set())
        self.assertEqual(self.left_out(shift=3, timesteps="sigma"), {"timestep_scale"})
        self.assertEqual(self.left_out(shift=1, timestep_scale=1, timesteps="uniform"), set())
        for weighting in ("logit_normal", "mode"):
            self.assertEqual(self.left_out(weighting=weighting), {"weighting"})
            self.assertEqual(self.left_out(weighting=weighting, timesteps="sigma", timestep_scale=1), set())
        for weighting in ("sigma_sqrt", "cosmap", "none"):
            self.assertEqual(self.left_out(weighting=weighting), set())

    def test_a_way_to_draw_a_step_that_came_after_this_copy_is_told_and_not_handed_to_it(self):
        """0.11.1 reads any name out of its settings, and draws a truncated_logit_normal as if it said sigma."""
        for knows, left_out, handed in ((["sigma", "uniform", "sigmoid", "shift", "flux_shift"], {"timesteps", "shift"}, "sigmoid"), (["sigmoid", "truncated_logit_normal"], {"timestep_scale"}, "truncated_logit_normal")):
            told = handing.hand(self.plan(source=self.copy(timestep_sampling=knows, discrete_flow_shift=None), timesteps="truncated_logit_normal", shift=3))
            self.assertEqual((set(told.left_out), told.lacks, told.files["settings.toml"]["timestep_sampling"]), (left_out, (), handed))

    def test_adafactor_keeps_to_the_learning_rate_and_the_schedule_of_the_plan(self):
        """Left to itself its log says: learning rate is used as initial_lr, use adafactor_scheduler. With a slow start it ends in "does not require `num_warmup_steps`"."""
        ours, theirs = ["relative_step=False", "scale_parameter=False"], ["relative_step=True"]
        for given, handed in (([], ours), (["weight_decay=0.01"], [*ours, "weight_decay=0.01"]), (theirs, theirs)):
            settings = handing.hand(self.plan(optimizer="adafactor", optimizer_args=given)).files["settings.toml"]
            self.assertEqual((settings["optimizer_type"], settings["optimizer_args"], settings["learning_rate"]), ("AdaFactor", handed, 5e-05))
        self.assertNotIn("optimizer_args", handing.hand(self.plan()).files["settings.toml"])

    def test_a_slow_start_is_as_many_steps_as_the_plan_says(self):
        """`100.0` would be a hundred times the whole training: the learning rate would not come up before its end."""
        for given, handed in ((100, 100), (100.0, 100), (0.05, 0.05)):
            settings = handing.hand(self.plan(warmup=given)).files["settings.toml"]
            self.assertEqual((settings["lr_scheduler"], settings["lr_warmup_steps"], type(settings["lr_warmup_steps"])), ("constant_with_warmup", handed, type(handed)))
        self.assertEqual(handing.hand(self.plan(warmup=100.0, scheduler="cosine")).files["settings.toml"]["lr_scheduler"], "cosine")

    def test_an_optimizer_that_needs_no_schedule_is_not_said_to_have_one(self):
        """It gets a schedule that does nothing: the learning rate stays the same from the first step to the last."""
        self.assertEqual(self.left_out(optimizer="adamw_schedulefree", scheduler="cosine", warmup=100), {"scheduler", "warmup"})
        self.assertEqual(self.left_out(optimizer="adamw_schedulefree"), set())
        self.assertEqual(self.left_out(optimizer="adamw", scheduler="cosine", warmup=100), set())

    def test_a_kind_of_style_that_comfyui_passes_over_is_not_trained(self):
        """networks.oft calls its layers oft_unet_..., and ComfyUI looks for lora_unet_...: hours of training, and a file that changes no picture."""
        for kind, left_out, module in (("oft", ("network",), "networks.lora"), ("loha", (), "networks.loha"), ("lokr", (), "networks.lokr")):
            handed = handing.hand(self.plan("illustrious-style", network=kind))
            self.assertEqual((handed.left_out, handed.files["settings.toml"]["network_module"]), (left_out, module))

    def test_somebodys_own_copy_is_given_the_tokenizers_of_sdxl(self):
        """Without them v0.13.1 cuts every caption into nothing and trains on, and v0.11.1 ends: TypeError: expected str, bytes or os.PathLike object, not NoneType."""
        for name in ("tokenizer", "tokenizer_2", "unet"):
            self.text(f"words/hub/models--some--model/snapshots/123/{name}/vocab.json", name)
        small, large = "openai_clip-vit-large-patch14", "laion_CLIP-ViT-bigG-14-laion2B-39B-b160k"
        plan = self.plan("illustrious-style")
        plan = replace(plan, ours=False, files={**plan.files, "folder": str(self.base / "words")})
        for _ in ("the first start", "one after a pause"):
            there = Path(handing.hand(plan).files["settings.toml"]["tokenizer_cache_dir"])
            self.assertEqual({file.parent.name: file.read_text(encoding="utf-8") for file in there.glob("*/*")}, {small: "tokenizer", large: "tokenizer_2"})
        self.assertIn("folder", about.everyone()["sd-scripts"].bases["illustrious"].files)
        self.assertNotIn("tokenizer_cache_dir", handing.hand(replace(plan, files={}, run=str(self.base / "elsewhere"))).files["settings.toml"])

    def test_moss_image_is_handed_the_files_of_comfyui_and_what_its_size_needs(self):
        """Its log: timestep_sampling=shift, discrete_flow_shift=3.0 (applied). Without gradient_checkpointing it wants 55 GB."""
        self.text("words/hub/models--some--model/snapshots/123/tokenizer/tokenizer_config.json", "{}")
        plan = self.plan("moss-style")
        plan = replace(plan, files={**plan.files, "folder": str(self.base / "words")})
        handed = handing.hand(plan)
        told = handed.files["settings.toml"]
        self.assertEqual((handed.left_out, handed.lacks, handed.runs[0]["words"][1]), ((), (), "moss_image_train_network.py"))
        self.assertEqual({name: told[name] for name in ("pretrained_model_name_or_path", "text_encoder", "vae")}, {"pretrained_model_name_or_path": plan.files["dit"], "text_encoder": plan.files["text_encoder"], "vae": plan.files["vae"]})
        self.assertTrue((Path(told["tokenizer_cache_dir"]) / "tokenizer_config.json").is_file())
        self.assertEqual((told["network_module"], told["gradient_checkpointing"], told["text_encoder_blocks_to_swap"], told["timestep_sampling"], told["discrete_flow_shift"]), ("networks.lora_generic", True, 28, "shift", 3))
        for way, given, shift in (("sigma", {}, None), ("sigma", {"shift": 2}, 2), ("shift", {"shift": 2}, 2)):
            told = handing.hand(self.plan("moss-style", timesteps=way, **given)).files["settings.toml"]
            self.assertEqual((told["timestep_sampling"], told.get("discrete_flow_shift")), (way, shift))


if __name__ == "__main__":
    unittest.main()
