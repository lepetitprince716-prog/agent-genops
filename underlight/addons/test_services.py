"""Runs the tests that lie with the add-ons themselves, where these are at hand."""
import importlib.util
import sys
import unittest
from pathlib import Path

HOME = Path(__file__).resolve().parents[2] / "addons"


def load_tests(loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None) -> unittest.TestSuite:
    for path in sorted(HOME.glob("*/tests/test_*.py")):
        name = f"{path.parents[1].name}_{path.stem}"
        spec = importlib.util.spec_from_file_location(name, path)
        module = sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tests.addTests(loader.loadTestsFromModule(module))
    return tests


class Here(unittest.TestCase):
    @unittest.skipUnless(HOME.is_dir(), "only the pack is here")
    def test_there_are_tests_with_every_add_on(self):
        for about in HOME.glob("*/addon.json"):
            self.assertTrue([*about.parent.glob("tests/test_*.py")], about.parent.name)
