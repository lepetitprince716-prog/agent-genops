"""The folder keeps one page for old links. `./check changed` runs the tests of this folder when it changes."""

import re
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1]


class RetiredTests(unittest.TestCase):
    def test_the_page_says_so_and_its_links_lead_somewhere(self) -> None:
        page = (FOLDER / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"# {FOLDER.name} is retired", page)
        for link in re.findall(r"\]\(([^)]+)\)", page):
            self.assertTrue((FOLDER / link).exists(), link)

    def test_nothing_of_the_old_code_is_left(self) -> None:
        left = {path.name for path in FOLDER.rglob("*") if path.is_file() and "__pycache__" not in path.parts}
        self.assertEqual(left, {"README.md", "test_retired.py"})


if __name__ == "__main__":
    unittest.main()
