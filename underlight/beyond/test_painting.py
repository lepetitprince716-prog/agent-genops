import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.argv = [sys.argv[0], "--cpu"]
COMFY = Path(sys.executable).resolve().parent.parent / "ComfyUI"
sys.path.insert(0, str(COMFY))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    import folder_paths
    import nodes as core
    import torch

    from underlight.beyond import painting
    from underlight.circle import cutting, pixels
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.circle.test_cutting import deep_png

CHANCE = np.random.default_rng(5)
SIDES = (150, 90, 0, 41)


class OldBytes(unittest.TestCase):
    """The graph from the loader to the saver, with a painter that paints over everything it is given."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        folder_paths.set_output_directory(str(self.folder))
        self.shown = []

    def drawn(self, sides=SIDES, **settings):
        def paint(painter, piece, place, across, down, seed, denoise, look, show):
            for _ in range(painter.steps):
                show(None)
            return CHANCE.random(piece.shape, np.float32)

        prompt = {"load": {"class_type": "LoadImage", "inputs": {"image": "before.png [output]"}}, "paper": {"class_type": "UnderlightMorePaper", "inputs": {"picture": ["load", 0]}}}
        picture, _ = core.LoadImage().load_image("before.png [output]")
        paper, cut = type("MorePaper", (painting.MorePaper,), {"hidden": SimpleNamespace(prompt=prompt, unique_id="paper")}).execute(picture, *sides).args
        given = {"seed": 1, "steps": 2, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "ring": 0.5, "megapixels": 0.25, "sharpen": 0.4, "look": 0.5, "edge": 6, "same_grain": True, **settings}
        bar = mock.Mock()
        bar.update_absolute.side_effect = lambda done, preview: self.shown.append((done, preview[1].size))
        with mock.patch.object(painting._Painter, "__call__", paint), mock.patch.object(painting.comfy.utils, "ProgressBar", return_value=bar) as made:
            result = painting.RingByRing.execute(paper, cut, None, None, None, None, None, **given).args[0]
        self.assertEqual(self.shown[-1][0], made.call_args.args[0], "the bar arrives")
        keep = type("KeepTheRest", (cutting.KeepTheRest,), {"hidden": SimpleNamespace(prompt=prompt, extra_pnginfo=None)})
        return pixels.read(self.folder / keep.execute(result, cut, "after").ui.results[0]["filename"])

    def check(self, values, profile=b""):
        deep_png(self.folder / "before.png", values, profile)
        after = self.drawn()
        (left, top, right, bottom), (height, width, channels) = SIDES, values.shape
        self.assertEqual(after.values.shape[:2], (top + height + bottom, left + width + right))
        inside = after.values[top : top + height, left : left + width]
        self.assertEqual(after.values.dtype, values.dtype)
        if channels == 1:
            self.assertTrue((inside == inside[..., :1]).all())
            inside = inside[..., :1]
        np.testing.assert_array_equal(inside, pixels.read(self.folder / "before.png").values)
        self.assertEqual(after.profile, profile)
        new = np.ones(after.values.shape[:2], bool)
        new[top : top + height, left : left + width] = False
        self.assertGreater(after.values[new][:, :3].std(), after.most * 0.2, "all of the new paper is drawn on")
        if channels == 4:
            self.assertTrue((after.values[new][:, 3] == after.most).all())

    def test_eight_bits_and_an_odd_size(self):
        self.check(CHANCE.integers(0, 256, (333, 417, 3), np.uint8))

    def test_transparency_and_a_colour_profile(self):
        self.check(CHANCE.integers(0, 256, (333, 417, 4), np.uint8), b"profile bytes" * 20)

    def test_sixteen_bits(self):
        self.check(CHANCE.integers(0, 65536, (333, 417, 3), np.uint16))

    def test_sixteen_bits_with_transparency(self):
        self.check(CHANCE.integers(0, 65536, (333, 418, 4), np.uint16))

    def test_sixteen_bits_of_grey(self):
        self.check(CHANCE.integers(0, 65536, (333, 417, 1), np.uint16))

    def test_a_large_picture_is_gone_over_in_full_size_and_shown_whole_all_the_time(self):
        values = CHANCE.integers(0, 256, (900, 1300, 3), np.uint8)
        deep_png(self.folder / "before.png", values)
        self.drawn((300, 0, 300, 0))
        self.assertGreater(len(self.shown), 4)
        self.assertEqual({size for _, size in self.shown}, {(768, round(768 * 900 / 1900))})


if __name__ == "__main__":
    unittest.main()
