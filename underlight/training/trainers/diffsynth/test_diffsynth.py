from underlight.training.trainers import about, copies
from underlight.training.trainers.test_trainers import Place


class DiffSynth(Place):
    def copy(self, project: str = 'dynamic = ["version"]', version: str = "2.2.5") -> copies.Copy:
        self.text("d/pyproject.toml", f'[build-system]\nrequires = ["wheel"]\n[project]\nname = "diffsynth"\n{project}\n[tool.setuptools.dynamic]\nversion = {{attr = "diffsynth.version.__version__"}}\n')
        self.text("d/diffsynth/version.py", f"# To be changed for a release.\n__version__ = '{version}'\n")
        self.text("d/examples/anima/model_training/train.py", "")
        found, = copies.at(about.everyone(), self.base / "d")
        return found

    def test_a_copy_is_called_by_the_version_it_came_out_as(self):
        """From 2.0.4 to 2.1.2 the number in version.py stayed at 2.0.0."""
        self.assertEqual(self.copy().name, "DiffSynth-Studio 2.2.5")
        self.assertEqual(self.copy('version = "2.0.14"', "2.0.0").name, "DiffSynth-Studio 2.0.14")
