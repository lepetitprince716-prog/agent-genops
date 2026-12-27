import hashlib
import json
import sys
import unittest
from pathlib import Path

ACCEL = Path(__file__).with_name("accel")
sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))


class Copy(unittest.TestCase):
    def test_the_copy_is_the_named_commit(self):
        source = json.loads((ACCEL / "source.json").read_text("utf-8"))
        here = {path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for path in ACCEL.glob("*.py") if path.name != "__init__.py"}
        self.assertEqual(here, source["files"])

    def test_one_number_of_steps_gives_everything_that_belongs_to_it(self):
        try:
            import comfy.options

            comfy.options.enable_args_parsing()
            from underlight.moss import steps
        except ImportError as error:
            self.skipTest(f"needs ComfyUI: {error}")
        for number in range(steps.FEWEST, steps.MOST + 1):
            sigmas, _, pattern = steps.Steps.execute(number).args
            self.assertEqual((len(sigmas), len(pattern), float(sigmas[0]), float(sigmas[-1])), (number + 1, number, 1.0, 0.0))
            self.assertTrue((sigmas[1:] < sigmas[:-1]).all(), number)
        self.assertEqual({number: steps.rule(number).guided for number in (10, 15, 20, 30)}, {10: 7, 15: 9, 20: 13, 30: 19})

    def test_the_fast_model_gets_the_levels_it_was_made_with(self):
        try:
            import comfy.options

            comfy.options.enable_args_parsing()
            from underlight.moss import steps
        except ImportError as error:
            self.skipTest(f"needs ComfyUI: {error}")
        published = (1.0, 0.969227, 0.931772, 0.885356, 0.827131, 0.75318, 0.657021, 0.531609, 0.369718, 0.172414, 0.0)
        for its, wanted in zip(steps.FastSteps.execute(10).args[0].tolist(), published, strict=True):
            self.assertAlmostEqual(its, wanted, delta=1e-6)
        for number in range(1, 51):
            self.assertEqual(len(steps.FastSteps.execute(number).args[0]), number + 1)


if __name__ == "__main__":
    unittest.main()
