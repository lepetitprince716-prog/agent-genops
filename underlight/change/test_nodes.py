import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

sys.argv = [sys.argv[0], "--cpu"]
COMFY = Path(sys.executable).resolve().parent.parent / "ComfyUI"
sys.path.insert(0, str(COMFY))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    import folder_paths
    import torch

    from underlight.change.nodes import Example, LookAtExample, TakeOver
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.change.test_taking_over import OLD, as_a_model_would
from underlight.circle.cutting import CutOutPlace


class Nodes(unittest.TestCase):
    def test_the_picture_comes_back_in_the_size_that_went_in_and_says_what_moved(self):
        old = torch.from_numpy(OLD[:-13, :-7].astype(np.float32))[None]
        cut_out = type("CutOutPlace", (CutOutPlace,), {"hidden": SimpleNamespace(prompt={}, unique_id="cut")})
        piece, _, cut = cut_out.execute(old, torch.ones(1, 64, 64), 1.0, 0.4).args
        self.assertFalse(any(side % 16 for side in piece.shape[1:3]))
        darker = torch.from_numpy(as_a_model_would(np.clip(piece[0].numpy() * [0.25, 0.3, 0.5], 0, 1).astype(np.float32)))[None]
        done = TakeOver.execute(darker, cut, "what changed")
        self.assertEqual(done.args[0].shape, old.shape)
        said = done.ui["underlight_facts"][0]["moved"]
        self.assertEqual(said.get("said", said), {"text": "change.shade_of_all"})
        self.assertTrue(torch.equal(TakeOver.execute(piece, cut, "what changed").args[0], old))

    def test_a_second_picture_may_be_missing(self):
        self.assertIsNone(Example.execute("", 1.0).args[0])
        self.assertTrue(Example.validate_inputs(""))
        words = [["words", {}]]
        self.assertIs(LookAtExample.execute(words, None).args[0], words)

    def test_a_second_picture_comes_in_a_size_the_model_can_look_at(self):
        with tempfile.TemporaryDirectory() as folder:
            before = folder_paths.get_input_directory()
            folder_paths.set_input_directory(folder)
            self.addCleanup(folder_paths.set_input_directory, before)
            Image.new("RGB", (3000, 1000), "red").save(Path(folder) / "wide.png")
            picture = Example.execute("wide.png", 1.0).args[0]
            self.assertIsInstance(Example.validate_inputs("gone.png"), str)
        self.assertFalse(any(side % 16 for side in picture.shape[1:3]))
        self.assertAlmostEqual(picture.shape[2] / picture.shape[1], 3, delta=0.1)
        self.assertLess(picture.shape[1] * picture.shape[2], 1.1 * 1024 * 1024)
        looked = LookAtExample.execute([["words", {"reference_latents": ["first"]}]], SimpleNamespace(encode=lambda pixels: "second"), picture).args[0]
        self.assertEqual(looked[0][1]["reference_latents"], ["first", "second"])

    def test_a_second_picture_in_sixteen_bits_of_grey_is_as_grey_as_it_is(self):
        with tempfile.TemporaryDirectory() as folder:
            before = folder_paths.get_input_directory()
            folder_paths.set_input_directory(folder)
            self.addCleanup(folder_paths.set_input_directory, before)
            Image.fromarray(np.full((64, 64), 90 * 257, np.uint16)).save(Path(folder) / "deep.png")
            picture = Example.execute("deep.png", 1.0).args[0]
        self.assertAlmostEqual(float(picture.mean()) * 255, 90, delta=0.1)


if __name__ == "__main__":
    unittest.main()
