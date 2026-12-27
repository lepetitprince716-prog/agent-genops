import json
import unittest

from underlight.hub.troubles import Trouble
from underlight.training.trainers import about, old_settings
from underlight.training.trainers.test_trainers import Place


class WindowOfKohya(Place):
    """What kohya_ss saves is read as its training would have been."""

    FAMILIES = ("flux1_checkbox", "sd3_checkbox", "hunyuan_image_checkbox", "anima_checkbox", "lumina_checkbox", "sdxl")
    EVERYTHING = {
        "LoRA_type": "Standard", "network_dim": 32, "network_alpha": 16, "learning_rate": 1e-4, "unet_lr": 1e-4, "max_resolution": "1024,1024", "epoch": 10, "max_train_epochs": 0, "max_train_steps": 0, "noise_offset_type": "Original", "noise_offset": 0.05, "blocks_to_swap": 9,
        "timestep_sampling": "sigma", "discrete_flow_shift": 3.1, "guidance_scale": 3.5, "weighting_scheme": "logit_normal", "mode_scale": 1.29, "anima_timestep_sampling": "shift", "anima_discrete_flow_shift": 5.0, "anima_sigmoid_scale": 1.3, "lumina_discrete_flow_shift": 6.0,
    }

    def read(self, name: str, text: str) -> old_settings.Read:
        read = old_settings.read(self.text(name, text), about.everyone(), 40)
        self.assertEqual((read.trainer, read.refused), ("sd-scripts", {}))
        return read

    def window(self, ticked: str, **more) -> old_settings.Read:
        return self.read("ink.json", json.dumps({**self.EVERYTHING, **{name: name == ticked for name in self.FAMILIES}, **more}))

    def test_of_all_the_fields_it_saves_only_those_of_the_ticked_family_count(self):
        for ticked, noise in (
            ("sdxl", {}),
            ("", {}),
            ("anima_checkbox", {"timesteps": "shift", "shift": 5.0, "timestep_scale": 1.3, "blocks_out": 9}),
            ("lumina_checkbox", {"shift": 6.0, "blocks_out": 9}),
            ("flux1_checkbox", {"timesteps": "sigma", "shift": 3.1, "blocks_out": 9}),
            ("sd3_checkbox", {"weighting": "logit_normal", "blocks_out": 9}),
        ):
            read = self.window(ticked)
            self.assertEqual({name: value for name, value in read.taken.items() if name in ("timesteps", "shift", "timestep_scale", "weighting", "blocks_out")}, noise, ticked)
            self.assertEqual((read.taken["rank"], read.taken["noise_offset"], read.taken["looks"]), (32, 0.05, 10), ticked)
        self.assertFalse({"timestep_sampling", "discrete_flow_shift", "guidance_scale", "mode_scale", "lumina_discrete_flow_shift", "anima_checkbox", "sdxl"} & self.window("sdxl").strange.keys())

    def test_an_offset_left_standing_beside_the_other_kind_of_noise_did_not_count(self):
        read = self.window("sdxl", noise_offset_type="Multires")
        self.assertEqual((read.taken.get("noise_offset", 0), read.idle["noise_offset"]), (0, 0.05))

    def test_the_newer_window_saves_only_what_was_moved_and_the_rest_stood_where_it_stands_at_first(self):
        read = self.read("ink.toml", 'LoRA_type = "Kohya LoCon"\narchitecture = "sdxl"\nconv_dim = 16\nlr_warmup_steps = 0.0\nnetwork_args = [ "conv_dim=16", "conv_alpha=1",]\nnetwork_module = "networks.lora"\nresolution = "1024,1024"\n')
        self.assertEqual({name: value for name, value in read.taken.items() if name != "looks"}, {
            "rank": 8, "alpha": 1, "learning_rate": 1e-4, "optimizer": "adamw8bit", "scheduler": "cosine", "warmup": 0, "network": "lora", "conv_rank": 16, "conv_alpha": 1, "resolution": 1024, "batch": 1, "gather": 1, "precision": "fp16", "save_after_looks": 1})
        self.assertEqual((read.steps, read.idle), (1600, {}))
        read = self.read("ink.toml", 'LoRA_type = "Anima"\narchitecture = "anima"\nlearning_rate = 5e-5\nmax_train_epochs = 24\nnetwork_dim = 32\nnetwork_module = "networks.lora_anima"\nresolution = "1024,1024"\nsave_every_n_steps = 80\nsigmoid_scale = 1.3\n')
        self.assertEqual([read.taken[name] for name in ("rank", "timesteps", "shift", "timestep_scale", "weighting", "looks", "save_after_looks")], [32, "sigma", 3.0, 1.3, "logit_normal", 24, 2])
        self.assertEqual((read.taken["learning_rate"], read.idle), (1e-4, {"learning_rate": 5e-5}), "the pace of the drawing part has a field of its own there")

    def test_what_was_moved_for_another_family_or_overruled_there_does_not_count_in_the_newer_window(self):
        noise = 'timestep_sampling = "shift"\ndiscrete_flow_shift = 5.0\nsigmoid_scale = 1.3\nweighting_scheme = "mode"\nblocks_to_swap = 9\n'
        for first in ('architecture = "sdxl"\n', ""):
            read = self.read("ink.toml", f'{first}lr_decay_steps = 0.0\nnetwork_module = "networks.lora"\nunet_lr = 0.0\n{noise}')
            self.assertFalse({"timesteps", "shift", "timestep_scale", "weighting", "blocks_out"} & read.taken.keys(), first)
            self.assertEqual((read.taken["rank"], read.taken["learning_rate"]), (8, 1e-4), first)
        self.assertEqual(self.read("ink.toml", f'architecture = "anima"\nnetwork_module = "networks.lora_anima"\n{noise}').taken["blocks_out"], 9)

    def test_uniform_noise_is_no_weighting(self):
        self.assertEqual(self.read("ink.toml", 'network_module = "networks.lora_anima"\nnetwork_dim = 8\nqwen3 = "q.safetensors"\nweighting_scheme = "uniform"\n').taken["weighting"], "none")

    def test_what_only_a_lost_list_of_pictures_knew_is_not_taken_from_the_newer_window(self):
        read = self.read("ink.toml", 'architecture = "sdxl"\ndataset_config = "D:/x/gone.toml"\nnetwork_module = "networks.lora"\n')
        self.assertEqual((read.not_there, read.taken["rank"]), (["gone.toml"], 8))
        self.assertFalse({"batch", "resolution"} & read.taken.keys())
        self.assertLessEqual({"batch", "resolution"}, read.unknown)

    def test_a_whole_model_trained_in_the_newer_window_is_no_small_file(self):
        with self.assertRaises(Trouble) as caught:
            self.read("whole.toml", 'architecture = "sdxl"\nlearning_rate = 1e-6\ntrain_batch_size = 4\n')
        self.assertEqual(caught.exception.code, "training_settings_unknown")

    def test_words_for_the_optimizer_lose_the_quotes_a_person_typed_around_them(self):
        self.assertEqual(self.window("sdxl", optimizer_args='"weight_decay=0.01" betas=0.9,0.99').taken["optimizer_args"], ["weight_decay=0.01", "betas=0.9,0.99"])

    def test_small_filters_count_only_for_the_kinds_that_are_told_of_them(self):
        for kind, network, counts in (("Flux1", "lora", False), ("Kohya LoCon", "lora", True), ("LoCon", "lora", True), ("LyCORIS/GLoRA", None, True), ("LoRA-FA", None, False), ("LyCORIS/iA3", None, False), ("LyCORIS/Native Fine-Tuning", None, False)):
            read = old_settings.read(self.text("ink.json", json.dumps({**self.EVERYTHING, "LoRA_type": kind, "conv_dim": 6, "conv_alpha": 3})), about.everyone(), 40)
            self.assertEqual((read.taken.get("network"), read.taken.get("conv_rank"), "conv_dim" in read.idle), (network, 6 if counts else None, not counts), kind)

    def test_what_kohya_hands_to_its_trainer_for_lycoris_is_not_taken_for_another_trainers(self):
        told = ["preset=full", "conv_dim=4", "conv_alpha=2", "use_tucker=False", "rank_dropout=0", "bypass_mode=False", "dora_wd=False", "module_dropout=0", "factor=-1", "use_cp=False", "use_scalar=False", "decompose_both=False", "rank_dropout_scale=False", "algo=lokr", "train_norm=False"]
        read = self.read("config_lora-20260101-120000.toml", f"""
bucket_reso_steps = 64\ncache_latents = true\ncaption_extension = ".txt"\nenable_bucket = true\ngradient_accumulation_steps = 2\nlearning_rate = 0.0001\nlr_scheduler = "cosine"\nlr_warmup_steps = 0.1\nmax_bucket_reso = 2048\nmax_data_loader_n_workers = 0\nmax_train_epochs = 12
min_bucket_reso = 256\nmixed_precision = "fp16"\nnetwork_alpha = 4\nnetwork_args = {json.dumps(told)}\nnetwork_dim = 64\nnetwork_module = "lycoris.kohya"\noptimizer_type = "Lion"\npretrained_model_name_or_path = "D:/m/x.safetensors"\nresolution = "1024,1024"\nsave_every_n_epochs = 1
save_model_as = "safetensors"\nsave_precision = "fp16"\nseed = 42\ntrain_batch_size = 2\nunet_lr = 0.0002\n""")
        self.assertEqual([read.taken[name] for name in ("network", "conv_rank", "conv_alpha", "batch", "learning_rate", "resolution")], ["lokr", 4, 2, 2, 2e-4, 1024])
        self.assertIn("rank_dropout_scale=False", read.strange)

    def test_a_field_that_was_left_empty_said_nothing(self):
        self.assertFalse({"seed", "noise_offset", "looks"} & self.window("sdxl", seed="", noise_offset="", epoch="").taken.keys())

    def test_no_version_in_between_is_not_one_after_every_look(self):
        read = self.read("ink.toml", "network_module = 'networks.lora'\nnetwork_dim = 8\ncache_latents = true\nmax_train_steps = 800\nsave_every_n_epochs = 0\n")
        self.assertEqual((read.steps, read.taken["looks"]), (800, 20))
        self.assertNotIn("save_after_looks", read.taken)

    def test_a_length_that_is_no_number_is_refused_and_the_rest_is_read(self):
        for steps, every in (('"many"', '"often"'), ("inf", "nan")):
            read = old_settings.read(self.text("ink.toml", f"network_module = 'networks.lora'\nnetwork_dim = 8\ncache_latents = true\nmax_train_steps = {steps}\nsave_every_n_steps = {every}\n"), about.everyone(), 40)
            self.assertEqual((read.refused, read.taken["rank"], read.steps), ({"looks": steps.strip('"'), "save_after_looks": every.strip('"')}, 8, 0))

    def test_how_often_a_version_was_kept_says_nothing_of_the_length(self):
        read = self.read("ink.toml", "network_module = 'networks.lora'\nnetwork_dim = 8\ncache_latents = true\nsave_every_n_epochs = 2\n")
        self.assertEqual((read.steps, read.taken["save_after_looks"]), (0, 2))
        self.assertNotIn("looks", read.taken)

    def test_a_switch_that_was_off_is_told_only_where_ours_is_on(self):
        read = self.read("ink.toml", "network_dim = 8\nnetwork_module = 'networks.lora'\ncache_latents = true\nsave_model_as = 'safetensors'\nenable_bucket = false\nno_half_vae = false\ncolor_aug = false\nv_pred_like_loss = 0.0\nkeep_tokens = 0\nclip_skip = 2\nrandom_crop = true\n")
        self.assertEqual(read.strange, {"enable_bucket": False, "no_half_vae": False, "clip_skip": 2, "random_crop": True})


class OtherWindows(Place):
    def test_easy_training_keeps_words_for_the_network_in_a_table_and_names_no_network(self):
        text = """subsets = [{num_repeats = 5, image_dir = "D:/ink", name = "subset 1"}]
[general_args]
args = {max_train_epochs = 10, mixed_precision = "bf16", sdxl = true, seed = 7}
dataset_args = {resolution = 1024, batch_size = 2}
[network_args.args]
network_dim = 16
network_alpha = 8.0
%s
[optimizer_args.args]
optimizer_type = "AdamW8bit"
lr_scheduler = "cosine"
learning_rate = 0.0002
warmup_ratio = 0.1
optimizer_args = {weight_decay = "0.1", betas = "0.9,0.99"}
"""
        for words, network, filters in (("", "lora", None), ("network_args = {conv_dim = 4, conv_alpha = 2.0}", "lora", 4), ('network_args = {conv_dim = 4, algo = "lokr", factor = 8}', "lokr", 4), ('network_args = {algo = "loha"}', "loha", None), ('network_args = {algo = "ia3"}', None, None), ("network_args = {unit = 4}", None, None), ("fa = true", None, None)):
            read = old_settings.read(self.text("ink.toml", text % words), about.everyone(), 40)
            self.assertEqual((read.trainer, read.taken.get("network"), read.taken.get("conv_rank"), "network" in read.refused), ("sd-scripts", network, filters, network is None), words)
            self.assertEqual([read.taken[name] for name in ("rank", "alpha", "learning_rate", "warmup", "optimizer_args", "looks", "batch")], [16, 8, 2e-4, 0.1, ["weight_decay=0.1", "betas=0.9,0.99"], 50, 2], words)


if __name__ == "__main__":
    unittest.main()
