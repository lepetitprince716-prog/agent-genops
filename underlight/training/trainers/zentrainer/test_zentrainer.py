import os
from unittest import mock

from underlight.training import layers, ways
from underlight.training.test_outside import anima, lora
from underlight.training.trainers import about, copies, finding
from underlight.training.trainers.test_trainers import Place


class ZenTrainer(Place):
    def copy(self, folder: str = "ZenTrainer", version: str = "0.5.0") -> copies.Copy:
        for mark in ("engine/zentrainer/spec.py", "engine/zentrainer/harness/trainer.py"):
            self.text(f"{folder}/{mark}", "")
        self.text(f"{folder}/pyproject.toml", f'[project]\nname = "comfyui-zentrainer"\nversion = "{version}"\n')
        found, = copies.at(about.everyone(), self.base / folder)
        return found

    def test_a_copy_is_found_where_the_manager_of_comfyui_puts_it(self):
        for number, place in enumerate(("ComfyUI/custom_nodes/comfyui-zentrainer", "ComfyUI_windows_portable/ComfyUI/custom_nodes/comfyui-zentrainer", "AI/ComfyUI/custom_nodes/ZenTrainer")):
            disk = f"disk{number}"
            copy = self.copy(f"{disk}/{place}")
            with self.subTest(place), mock.patch.object(finding, "roots", lambda: [self.base / disk]), mock.patch.object(finding, "programs", lambda: []), mock.patch.object(finding.Path, "home", lambda: self.base / "home"), mock.patch.dict(os.environ, {"APPDATA": "", "PINOKIO_HOME": ""}):
                self.assertEqual([found.folder for found in finding.everywhere(about.everyone(), 60)], [copy.folder])

    def test_whoever_has_it_hears_for_every_base_why_it_is_not_started_and_never_that_it_lacks_one(self):
        copy = self.copy()
        self.assertEqual(copy.name, "ZenTrainer 0.5.0")
        for base in ("anima", "illustrious", "krea2", "moss"):
            self.assertEqual((copy.can(base), ways._cannot(mock.Mock(recipe={"base": base}, id="x"), copy.about, copy, copy.name).code), (True, "training_trainer_holds_queue"), base)

    def test_a_finished_file_tells_its_step_itself_and_a_number_in_its_name_is_no_step(self):
        for name, step in (("ink_20261213-104905-a1b2c3", 1200), ("ink_20261213-104905-482913", 1200), ("ink-step2_20261213-104905-a1b2c3", 1200), ("ink_s2_20261213-104905-a1b2c3_step000800", 800)):
            found = layers.read(lora(self.base / f"{name}.safetensors", anima("diffusion_model.", True), {"zentrainer.step": str(step)}))
            self.assertEqual((found.base, found.step), ("anima", step), name)
