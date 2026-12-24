import unittest

from underlight.hub.troubles import Trouble
from underlight.training.trainers import about, old_settings
from underlight.training.trainers.test_trainers import Place


class WindowOfKohya(Place):
    """What kohya_ss saves is read as its training would have been."""

    def read(self, name: str, text: str) -> old_settings.Read:
        read = old_settings.read(self.text(name, text), about.everyone(), 40)
        self.assertEqual((read.trainer, read.refused), ("sd-scripts", {}))
        return read

    def test_the_newer_window_saves_only_what_was_moved_and_the_rest_stood_where_it_stands_at_first(self):
        read = self.read("ink.toml", 'LoRA_type = "Kohya LoCon"\narchitecture = "sdxl"\nconv_dim = 16\nlr_warmup_steps = 0.0\nnetwork_args = [ "conv_dim=16", "conv_alpha=1",]\nnetwork_module = "networks.lora"\nresolution = "1024,1024"\n')
        self.assertEqual({name: value for name, value in read.taken.items() if name != "looks"}, {
            "rank": 8, "alpha": 1, "learning_rate": 1e-4, "optimizer": "adamw8bit", "scheduler": "cosine", "warmup": 0, "network": "lora", "conv_rank": 16, "conv_alpha": 1, "resolution": 1024, "batch": 1, "gather": 1, "precision": "fp16", "save_after_looks": 1})
        self.assertEqual((read.steps, read.idle), (1600, {}))
        read = self.read("ink.toml", 'LoRA_type = "Anima"\narchitecture = "anima"\nlearning_rate = 5e-5\nmax_train_epochs = 24\nnetwork_dim = 32\nnetwork_module = "networks.lora_anima"\nresolution = "1024,1024"\nsave_every_n_steps = 80\nsigmoid_scale = 1.3\n')
        self.assertEqual([read.taken[name] for name in ("rank", "timesteps", "shift", "timestep_scale", "weighting", "looks", "save_after_looks")], [32, "sigma", 3.0, 1.3, "logit_normal", 24, 2])
        self.assertEqual((read.taken["learning_rate"], read.idle), (1e-4, {"learning_rate": 5e-5}), "the pace of the drawing part has a field of its own there")

    def test_what_only_a_lost_list_of_pictures_knew_is_not_taken_from_the_newer_window(self):
        read = self.read("ink.toml", 'architecture = "sdxl"\ndataset_config = "D:/x/gone.toml"\nnetwork_module = "networks.lora"\n')
        self.assertEqual((read.not_there, read.taken["rank"]), (["gone.toml"], 8))
        self.assertFalse({"batch", "resolution"} & read.taken.keys())
        self.assertLessEqual({"batch", "resolution"}, read.unknown)

    def test_a_whole_model_trained_in_the_newer_window_is_no_small_file(self):
        with self.assertRaises(Trouble) as caught:
            self.read("whole.toml", 'architecture = "sdxl"\nlearning_rate = 1e-6\ntrain_batch_size = 4\n')
        self.assertEqual(caught.exception.code, "training_settings_unknown")


if __name__ == "__main__":
    unittest.main()
