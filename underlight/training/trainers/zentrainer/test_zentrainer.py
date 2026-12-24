from unittest import mock

from underlight.training import ways
from underlight.training.trainers import about, copies
from underlight.training.trainers.test_trainers import Place


class ZenTrainer(Place):
    def copy(self, folder: str = "ZenTrainer", version: str = "0.5.0") -> copies.Copy:
        for mark in ("engine/zentrainer/spec.py", "engine/zentrainer/harness/trainer.py"):
            self.text(f"{folder}/{mark}", "")
        self.text(f"{folder}/pyproject.toml", f'[project]\nname = "comfyui-zentrainer"\nversion = "{version}"\n')
        found, = copies.at(about.everyone(), self.base / folder)
        return found

    def test_whoever_has_it_hears_for_every_base_why_it_is_not_started_and_never_that_it_lacks_one(self):
        copy = self.copy()
        self.assertEqual(copy.name, "ZenTrainer 0.5.0")
        for base in ("anima", "illustrious", "krea2", "moss"):
            self.assertEqual((copy.can(base), ways._cannot(mock.Mock(recipe={"base": base}, id="x"), copy.about, copy, copy.name).code), (True, "training_trainer_holds_queue"), base)
