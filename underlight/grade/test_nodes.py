"""The nodes with what ComfyUI hands them: clips without a file of their own, or with less than their file holds."""
from __future__ import annotations

import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    import av
    import folder_paths
    import torch
    from comfy_api.latest import InputImpl, Types

    from underlight.grade.nodes import GradeClip
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.grade import numbers
from underlight.grade.work import Grade

COLDER = {**numbers.REST, "warmth": -0.7, "exposure": -0.4}


class Bench(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for kind in ("output", "input"):
            (self.folder / kind).mkdir()
        folder_paths.set_output_directory(str(self.folder / "output"))
        folder_paths.set_input_directory(str(self.folder / "input"))

    def alone(self, kind: type) -> type:
        """The node as it runs in a graph of which it knows nothing."""
        return type(kind.__name__, (kind,), {"hidden": SimpleNamespace(prompt=None, extra_pnginfo=None, unique_id="it")})


class ClipsOfComfyUI(Bench):
    def setUp(self) -> None:
        super().setUp()
        # every picture is a grey of its own, with a red corner, so a missing one is noticed
        self.frames = torch.linspace(0.2, 0.8, 12)[:, None, None, None].expand(12, 64, 96, 3).clone()
        self.frames[:, 32:, 48:] = torch.tensor((0.7, 0.3, 0.25))
        self.laid = InputImpl.VideoFromComponents(Types.VideoComponents(images=self.frames, audio=None, frame_rate=Fraction(24)))

    def graded(self, video: object) -> tuple[list[np.ndarray], dict]:
        out = self.alone(GradeClip).execute(video, "", 1.0, "clip", **COLDER)
        with av.open(str(self.folder / "output" / out.ui["images"][0]["filename"])) as opened:
            return [frame.to_ndarray(format="rgb24").astype(np.float32) / 255 for frame in opened.decode(video=0)], out.ui["underlight_facts"][0]

    def alike(self, made: list[np.ndarray], frames: torch.Tensor) -> None:
        self.assertEqual([one.shape for one in made], [tuple(one.shape) for one in frames])
        for ours, frame in zip(made, frames):
            self.assertLess(np.abs(ours - Grade(COLDER).on(frame.numpy())).mean() * 255, 4)

    def test_pictures_laid_into_a_clip_are_graded(self) -> None:
        made, facts = self.graded(self.laid)
        self.assertEqual((facts["frames"], facts["rate"]), (12, 24))
        self.alike(made, self.frames)

    def test_a_clip_that_only_lies_in_memory_is_graded(self) -> None:
        self.alike(self.graded(InputImpl.VideoFromFile(self.laid.get_stream_source()))[0], self.frames)

    def test_what_was_cut_away_does_not_come_back(self) -> None:
        self.laid.save_to(str(self.folder / "whole.mp4"))
        whole = InputImpl.VideoFromFile(str(self.folder / "whole.mp4"))
        for video, frames in ((whole.as_trimmed(0.25, 0.125), self.frames[6:9]), (whole.as_cropped(40, 24, 32, 20), self.frames[:, 24:44, 40:72])):
            made, facts = self.graded(video)
            self.assertEqual(facts["frames"], len(frames))
            self.alike(made, frames)


if __name__ == "__main__":
    unittest.main()
