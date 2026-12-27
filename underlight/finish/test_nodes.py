import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    import folder_paths
    import nodes as core
    import torch

    from underlight.circle import cutting, pixels
    from underlight.finish import skin
    from underlight.finish.nodes import FindParts, KeepLarger, PutAllBack, ToSize
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.circle.test_cutting import deep_png

CHANCE = np.random.default_rng(3)
PLACES = '[{"part": "face", "box": [0.1, 0.1, 0.35, 0.4]}, {"part": "hand", "box": [0.3, 0.3, 0.5, 0.5]}, {"part": "face", "box": [0.7, 0.5, 0.9, 0.9], "words": "smiling"}]'


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        folder_paths.set_output_directory(str(self.folder))

    def with_file(self, kind, port, name):
        prompt = {"load": {"class_type": "LoadImage", "inputs": {"image": f"{name} [output]"}}, "it": {"inputs": {port: ["load", 0]}}}
        return type(kind.__name__, (kind,), {"hidden": SimpleNamespace(prompt=prompt, unique_id="it", extra_pnginfo=None)})

    def test_three_places_change_and_nothing_else_does_by_a_single_byte(self):
        values = CHANCE.integers(0, 65536, (300, 420, 4), np.uint16)
        deep_png(self.folder / "in.png", values)
        picture, _ = core.LoadImage().load_image("in.png [output]")
        whole, each, words, boxes = FindParts.execute(picture, "faces", PLACES, "a face", "a hand").args
        self.assertEqual((len(each), words, len(boxes[0])), (3, ["a face", "a hand", "a face, smiling"], 3))
        cut_out = self.with_file(cutting.CutOutPlace, "picture", "in.png")
        pieces, cuts = [], []
        for place in each:
            piece, _, cut = cut_out.execute(picture, place, 2.0, 0.3).args
            pieces.append(1 - piece)
            cuts.append(cut)
        result, cut = PutAllBack.execute(pieces, cuts, [12]).args
        saved = self.with_file(cutting.KeepTheRest, "picture", "in.png").execute(result, cut, "after").ui.results[0]
        after = pixels.read(self.folder / saved["filename"]).values
        self.assertEqual(after.dtype, np.uint16)
        differs, meant = (after != values).any(-1), whole[0].numpy() > 0.5
        self.assertFalse((differs & ~meant).any())
        for place in each:
            self.assertGreater((differs & (place[0].numpy() > 0.5)).sum(), 0.5 * (place > 0.5).sum())

    def back(self, old, new, side, keep):
        """A square place of a picture after `new` was put into it."""
        height, width = old.shape[:2]
        mark = torch.zeros(1, height, width)
        mark[:, (height - side) // 2 : (height + side) // 2, (width - side) // 2 : (width + side) // 2] = 1
        cut_out = type("CutOutPlace", (cutting.CutOutPlace,), {"hidden": SimpleNamespace(prompt=None, unique_id="it")})
        _, _, cut = cut_out.execute(torch.from_numpy(old)[None], mark, 1.5, 1.0).args
        rows, columns = cut.box.rows
        result, _ = PutAllBack.execute([torch.from_numpy(new[rows, columns])[None]], [cut], [0], [keep]).args
        middle = slice(height // 2 - side // 4, height // 2 + side // 4)
        return tuple(one[middle, middle].mean(-1) for one in (result[0].numpy(), old, new))

    def test_paper_stays_in_a_large_place_that_was_clear_already(self):
        smooth = np.full((400, 400, 3), 0.6, np.float32)
        paper = np.clip(smooth + CHANCE.normal(0, 4 / 255, (400, 400, 1)).astype(np.float32), 0, 1)
        after, before, _ = self.back(paper, smooth, 240, True)
        self.assertGreater(after.std(), 0.9 * before.std())
        after, before, _ = self.back(paper, smooth, 240, False)
        self.assertLess(after.std(), 0.1 * before.std())

    def test_what_was_blurred_and_what_is_small_becomes_clear_all_the_same(self):
        lines = np.zeros((400, 400, 3), np.float32)
        lines[:, ::8] = lines[:, 1::8] = lines[:, 2::8] = lines[:, 3::8] = 0.8
        blurred = cutting.sized(cutting.sized(torch.from_numpy(lines)[None], 100, 100), 400, 400)[0].numpy()
        after, _, new = self.back(blurred, lines, 240, True)
        np.testing.assert_allclose(after, new, atol=0.02)
        jagged, calm = np.clip(0.5 + CHANCE.normal(0, 0.1, (400, 400, 1)), 0, 1).astype(np.float32).repeat(3, 2), np.full((400, 400, 3), 0.5, np.float32)
        after, _, new = self.back(jagged, calm, 40, True)
        np.testing.assert_allclose(after, new, atol=0.02)

    def test_an_enlarged_picture_keeps_its_transparency_and_its_sixteen_bits(self):
        values = np.zeros((40, 60, 4), np.uint16)
        values[..., :3], values[:, 30:, 3] = 21845, 65535
        deep_png(self.folder / "in.png", values, b"a profile")
        picture, _ = core.LoadImage().load_image("in.png [output]")
        large = ToSize.execute(picture, picture, 2.5).args[0]
        saved = self.with_file(KeepLarger, "original", "in.png").execute(large, picture, "large").ui.results[0]
        after = pixels.read(self.folder / saved["filename"])
        self.assertEqual((after.values.shape, after.values.dtype, after.profile), ((100, 150, 4), np.uint16, b"a profile"))
        self.assertTrue((abs(after.values[..., :3].astype(int) - 21845) < 3).all())
        self.assertEqual((after.values[:, :60, 3].max(), after.values[:, 90:, 3].min()), (0, 65535))

    def test_a_picture_without_a_file_is_saved_all_the_same(self):
        Image.new("RGB", (30, 20), (200, 100, 50)).save(self.folder / "in.png")
        keep = type("KeepLarger", (KeepLarger,), {"hidden": SimpleNamespace(prompt=None, unique_id="it", extra_pnginfo=None)})
        saved = keep.execute(torch.full((1, 40, 60, 3), 0.5), torch.zeros(1, 20, 30, 3), "large").ui.results[0]
        self.assertEqual(pixels.read(self.folder / saved["filename"]).values.shape, (40, 60, 3))

    def test_an_old_photo_that_got_its_colours_keeps_the_new_skin(self):
        light = np.clip(CHANCE.normal(0.5, 0.2, (90, 120, 1)), 0, 1)
        toned = (light * (0.94, 0.88, 0.75)).astype(np.float32)
        coloured = np.clip(toned + CHANCE.normal(0, 0.1, (90, 120, 3)), 0, 1).astype(np.float32)
        for before, after, asked in ((toned, coloured, 0), (toned, toned * 0.9, 1), (coloured, coloured * 0.9, 1)):
            with mock.patch.object(skin.finish, "people_in", return_value=[]) as people:
                result = skin.SkinBack.execute([torch.from_numpy(after)[None]], [torch.from_numpy(before)[None]], ["Give it colour."]).args[0]
            self.assertEqual(people.call_count, asked)
            np.testing.assert_array_equal(result[0].numpy(), after)


if __name__ == "__main__":
    unittest.main()
