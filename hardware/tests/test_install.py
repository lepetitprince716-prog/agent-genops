# SPDX-License-Identifier: Apache-2.0
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMFYUI_SKILL = ROOT.parent / "comfyui" / "skills" / "comfyui"
MODEL_LIST = ROOT.parent / "underlight" / "models" / "models.json"
IGNORE = shutil.ignore_patterns("__pycache__")


class InstallLayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve() / "a" / "kit"
        self.dir.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def copy_skill(self, into: Path) -> Path:
        skill = Path(shutil.copytree(ROOT / "skills" / "model-picker", into / "model-picker", ignore=IGNORE))
        shutil.copy(MODEL_LIST, skill / "data")
        return skill

    def start(self, skill: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(skill / "scripts" / "pick.py"), "--help"],
                              capture_output=True, text=True, timeout=60)

    def test_skill_folder_beside_the_skill_is_found(self):
        shutil.copytree(COMFYUI_SKILL, self.dir / "comfyui", ignore=IGNORE)
        done = self.start(self.copy_skill(self.dir))
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_copy_without_the_model_list_says_where_to_get_it(self):
        shutil.copytree(COMFYUI_SKILL, self.dir / "comfyui", ignore=IGNORE)
        skill = self.copy_skill(self.dir)
        (skill / "data" / "models.json").rename(self.dir / "elsewhere.json")
        done = self.start(skill)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("copy underlight/models/models.json of the repository to " + str(skill / "data" / "models.json"), done.stderr)

    def test_a_copy_of_the_module_folder_names_the_folders_it_checked(self):
        shutil.copytree(COMFYUI_SKILL, self.dir / "comfyui" / "skills" / "comfyui", ignore=IGNORE)
        skill = self.copy_skill(self.dir)
        done = self.start(skill)
        self.assertNotEqual(done.returncode, 0)
        message = done.stderr.strip()
        self.assertNotIn("\n", message)
        self.assertIn(str(self.dir / "comfyui"), message)
        self.assertIn(str(skill.parents[2] / "comfyui" / "skills" / "comfyui"), message)
        self.assertIn("SKILL.md and scripts/", message)
        self.assertIn(f"to {self.dir / 'comfyui'},", message)

    def test_skill_linked_into_place_looks_beside_the_link(self):
        shutil.copytree(COMFYUI_SKILL, self.dir / "comfyui", ignore=IGNORE)
        store = self.dir.parent / "store"
        store.mkdir()
        real = self.copy_skill(store)
        try:
            (self.dir / "model-picker").symlink_to(real, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("cannot create symbolic links here")
        done = self.start(self.dir / "model-picker")
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
