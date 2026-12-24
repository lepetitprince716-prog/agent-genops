import sys
import unittest
from pathlib import Path

import numpy as np

sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    import torch

    from underlight.ink.node import Ink
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.ink.test_ink import drawn


class OnlyTheInk(unittest.TestCase):
    def setUp(self) -> None:
        self.picture = torch.from_numpy(drawn(320))[None]

    def test_a_drawing_with_nothing_behind_it_lies_on_white(self) -> None:
        on_white = 1 - self.picture.mean(-1, keepdim=True)
        see_through = torch.cat([torch.zeros_like(self.picture), on_white], -1)
        lines = [Ink.execute(picture, "pen", 0.5).args[0].marks[..., 3] for picture in (see_through, (1 - on_white).expand(-1, -1, -1, 3))]
        self.assertGreater(float(lines[1].mean()), 0.01)
        np.testing.assert_allclose(*lines, atol=1e-4)

    def test_a_grey_picture_with_one_channel_is_read_like_the_same_in_three(self) -> None:
        grey = self.picture.mean(-1, keepdim=True)
        one, three = (Ink.execute(picture, "pen", 0.5).args[0].marks for picture in (grey, grey.expand(-1, -1, -1, 3)))
        np.testing.assert_array_equal(one, three)
