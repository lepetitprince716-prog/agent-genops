import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

sys.argv = [sys.argv[0], "--cpu"]
COMFY = Path(sys.executable).resolve().parent.parent / "ComfyUI"
sys.path.insert(0, str(COMFY))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    import folder_paths
    import nodes as core
    import torch

    from underlight.circle import area, cutting, meeting, pixels
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

CHANCE = np.random.default_rng(4)


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        folder_paths.set_output_directory(str(self.folder))

    def changed(self, name, mark, draw=lambda piece: 1 - piece, **settings):
        """Load, cut out, let a stand-in for a model redraw the whole piece, put back, save: the way the graph does it."""
        prompt = {"load": {"class_type": "LoadImage", "inputs": {"image": f"{name} [output]"}}, "cut": {"class_type": "UnderlightCutOut", "inputs": {"picture": ["load", 0]}}}
        picture, _ = core.LoadImage().load_image(f"{name} [output]")
        cut_out = type("CutOutPlace", (cutting.CutOutPlace,), {"hidden": SimpleNamespace(prompt=prompt, unique_id="cut")})
        piece, place, cut = cut_out.execute(picture, torch.from_numpy(mark)[None], settings.get("around", 2.0), settings.get("megapixels", 0.3)).args
        self.assertEqual(piece.shape[1:3], place.shape[1:])
        self.assertFalse(any(side % area.GRID for side in place.shape[1:]))
        result = cutting.PutBack.execute(draw(piece), cut, 12, settings.get("same_colours", True)).args[0]
        keep = type("KeepTheRest", (cutting.KeepTheRest,), {"hidden": SimpleNamespace(prompt=prompt, extra_pnginfo=None)})
        saved = keep.execute(result, cut, "after").ui.results[0]
        return self.folder / saved["filename"]


def marked(height, width, box):
    mark = np.zeros((height, width), np.float32)
    left, top, right, bottom = box
    mark[top:bottom, left:right] = 1
    return mark


def deep_png(path, values, profile=b""):
    """Written by hand, so that the test does not trust the writer it checks."""
    height, width, channels = values.shape
    raw = b"".join(b"\0" + row.astype(values.dtype.newbyteorder(">")).tobytes() for row in values)
    parts = [(b"IHDR", struct.pack(">IIBBBBB", width, height, values.dtype.itemsize * 8, {1: 0, 3: 2, 4: 6}[channels], 0, 0, 0))]
    parts += [(b"iCCP", b"x\0\0" + zlib.compress(profile))] if profile else []
    parts += [(b"IDAT", zlib.compress(raw)), (b"IEND", b"")]
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"".join(struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d)) for k, d in parts))


class NothingElseChanges(Bench):
    def check(self, values, profile=b""):
        height, width = values.shape[:2]
        deep_png(self.folder / "before.png", values, profile)
        for box in ((40, 60, 171, 190), (0, 0, 77, 53), (width - 90, height - 41, width, height), (5, 5, 9, 8)):
            mark = marked(height, width, box)
            after = pixels.read(self.changed("before.png", mark))
            self.assertEqual(after.values.dtype, values.dtype)
            old = pixels.read(self.folder / "before.png").values
            colours = np.repeat(old, 3, 2) if old.shape[2] == 1 else old
            different = (after.values != colours).any(2)
            self.assertEqual(int((different & (mark == 0)).sum()), 0, box)
            self.assertGreater((different & (mark > 0)).sum(), (mark > 0).sum() * 0.3, box)
            if values.shape[2] == 4:
                np.testing.assert_array_equal(after.values[..., 3], values[..., 3])
            self.assertEqual(after.profile, profile)

    def test_eight_bits_and_an_odd_size(self):
        self.check(CHANCE.integers(0, 256, (333, 417, 3), dtype=np.uint8))

    def test_eight_bits_with_transparency_and_a_colour_profile(self):
        self.check(CHANCE.integers(0, 256, (401, 299, 4), dtype=np.uint8), b"profile bytes" * 20)

    def test_sixteen_bits(self):
        self.check(CHANCE.integers(0, 65536, (333, 417, 3), dtype=np.uint16))

    def test_sixteen_bits_with_transparency(self):
        self.check(CHANCE.integers(0, 65536, (333, 418, 4), dtype=np.uint16))

    def test_sixteen_bits_of_grey(self):
        self.check(CHANCE.integers(0, 65536, (333, 417, 1), dtype=np.uint16))

    def test_a_ragged_mark_and_a_model_that_changes_everything(self):
        values = CHANCE.integers(0, 256, (512, 512, 3), dtype=np.uint8)
        Image.fromarray(values).save(self.folder / "before.png")
        mark = (CHANCE.random((512, 512)) > 0.4).astype(np.float32)
        mark[:, 300:] = 0
        after = np.asarray(Image.open(self.changed("before.png", mark, same_colours=False)))
        self.assertEqual(int(((after != values).any(2) & (mark == 0)).sum()), 0)

    def test_what_we_write_other_programs_read(self):
        for channels in (1, 3, 4):
            values = CHANCE.integers(0, 256, (31, 53, channels), dtype=np.uint8)
            pixels.write(self.folder / "own.png", pixels.Pixels(values, texts={"prompt": '{"a": 1}'}))
            with Image.open(self.folder / "own.png") as image:
                np.testing.assert_array_equal(np.asarray(image).reshape(values.shape), values)
                self.assertEqual(image.text, {"prompt": '{"a": 1}'})

    def test_a_file_that_a_scanner_holds_for_a_moment_is_still_written(self):
        really, refused = Path.replace, []

        def held(draft, path):
            if len(refused) < 3:
                refused.append(path)
                raise PermissionError(path)
            return really(draft, path)

        with mock.patch.object(Path, "replace", held):
            pixels.write(self.folder / "own.png", pixels.Pixels(np.zeros((4, 4, 3), np.uint8)))
        self.assertTrue((self.folder / "own.png").is_file())
        self.assertEqual(len(refused), 3)


class Edges(unittest.TestCase):
    def test_the_soft_edge_lies_inside_and_the_middle_is_new(self):
        inside = marked(300, 300, (50, 60, 200, 220)) > 0
        share = area.soft(inside, 12)
        self.assertEqual(float(share[~inside].max()), 0)
        self.assertEqual(float(share[140, 125]), 1)
        self.assertLess(float(share[140, 50]), 0.1)

    def test_a_mark_at_the_border_of_the_picture_does_not_fade_there(self):
        share = area.soft(marked(300, 300, (0, 0, 100, 100)) > 0, 12)
        self.assertEqual(float(share[0, 0]), 1)

    def test_a_thin_mark_still_changes_in_its_middle(self):
        share = area.soft(marked(300, 300, (50, 100, 250, 104)) > 0, 12)
        self.assertGreater(float(share[101, 150]), 0.8)

    def test_a_colour_shift_is_taken_out_without_touching_what_was_drawn(self):
        old = np.full((256, 256, 3), 0.5, np.float32)
        inside = marked(256, 256, (90, 90, 170, 170)) > 0
        new = old + np.array([0.02, -0.01, 0.015], np.float32)
        new[100:160, 100:160] = (0.9, 0.1, 0.1)
        shift = meeting.settled(old, new, inside)
        np.testing.assert_allclose((new + shift)[95, 95], 0.5, atol=0.002)
        np.testing.assert_allclose((new + shift)[130, 130], (0.88, 0.11, 0.085), atol=0.004)

    def test_a_shift_that_differs_from_side_to_side_is_exact_at_every_edge(self):
        across = np.linspace(-0.04, 0.05, 700, dtype=np.float32)[None, :, None]
        old = np.full((500, 700, 3), 0.5, np.float32)
        new = old - np.broadcast_to(across, old.shape)
        inside = np.zeros((500, 700), bool)
        inside[100:400, 120:560] = True
        new[250:, 540:600] = 0.95
        settled = new + meeting.settled(old, new, inside)
        self.assertLess(np.abs(settled - old)[102:240, 121:558].max(), 0.003)

    def test_a_change_that_crosses_the_edge_stains_nothing(self):
        old = np.full((300, 300, 3), 0.2, np.float32)
        new = old.copy()
        new[100:200, 60:240] = 0.9
        self.assertLess(np.abs(meeting.settled(old, new, marked(300, 300, (80, 80, 220, 220)) > 0)).max(), 0.001)


class Views(unittest.TestCase):
    def test_the_view_holds_the_mark_and_stays_in_the_picture(self):
        for width, height in ((1216, 832), (417, 333), (8000, 6000), (300, 2000), (90, 70)):
            for box in ((0, 0, 10, 10), (width - 40, height - 30, width, height), (width // 4, height // 4, width // 2, height // 2), (0, 0, width, height)):
                marked_box = area.Box(*box)
                seen, across, down = area.view(marked_box, width, height, 2.0, 1024 * 1024)
                self.assertTrue(0 <= seen.left <= box[0] and 0 <= seen.top <= box[1] and box[2] <= seen.right <= width and box[3] <= seen.bottom <= height, (width, height, box, seen))
                self.assertFalse(across % 16 or down % 16)
                self.assertLess(abs(across / down / (seen.width / seen.height) - 1), 0.05)

    def test_the_model_sees_more_around_a_small_mark_only_while_that_costs_no_sharpness(self):
        small, _, _ = area.view(area.Box(4000, 3000, 4300, 3300), 8000, 6000, 2.0, 1024 * 1024)
        large, _, _ = area.view(area.Box(3000, 2000, 5000, 4000), 8000, 6000, 2.0, 1024 * 1024)
        self.assertAlmostEqual(small.width / 300, 3, delta=0.1)
        self.assertAlmostEqual(large.width / 2000, 2, delta=0.1)

    def test_a_view_of_about_the_right_size_is_not_resized(self):
        seen, across, down = area.view(area.Box(300, 200, 900, 700), 1216, 832, 2.0, 1024 * 1024)
        self.assertEqual((seen.width, seen.height), (across, down))


if __name__ == "__main__":
    unittest.main()
