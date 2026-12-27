import struct
import sys
import tempfile
import unittest
import zlib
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
    import nodes as core
    import torch

    from underlight.circle import area, cutting, pixels, ring
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.circle.test_area import marked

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
        piece, place, cut = cut_out.execute(picture, torch.from_numpy(mark)[None], settings.get("around", 2.0), settings.get("megapixels", 0.3), settings.get("outline", False)).args
        self.assertEqual(piece.shape[1:3], place.shape[1:])
        self.assertFalse(any(side % area.GRID for side in place.shape[1:]))
        self.back = settings["back"](draw(piece), cut) if "back" in settings else cutting.PutBack.execute(draw(piece), cut, 12, settings.get("same_colours", True))
        result = self.back.args[0]
        keep = type("KeepTheRest", (cutting.KeepTheRest,), {"hidden": SimpleNamespace(prompt=prompt, extra_pnginfo=None)})
        saved = keep.execute(result, cut, "after").ui.results[0]
        return self.folder / saved["filename"]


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

    def test_the_colours_a_model_shifts_everywhere_are_put_right(self):
        Image.new("RGB", (512, 512), (240, 225, 190)).save(self.folder / "before.png")
        after = np.asarray(Image.open(self.changed("before.png", marked(512, 512, (150, 150, 350, 350)), lambda piece: piece - 0.03))).astype(int)
        self.assertLessEqual(np.abs(after - (240, 225, 190)).max(), 1)


class ReachesFurther(Bench):
    def test_an_edited_thing_changes_whole_and_every_other_byte_stays(self):
        values = np.random.default_rng(3).integers(90, 110, (301, 403, 4), np.uint8)
        thing = np.zeros((301, 403), bool)
        thing[60:240, 90:310] = True
        values[thing, :3] = (40, 90, 40)
        Image.fromarray(values).save(self.folder / "before.png")
        green = lambda piece: (piece[..., 1:2] > piece[..., :1] + 0.1) & (piece[..., 1:2] > piece[..., 2:3] + 0.1)
        file = self.changed("before.png", marked(301, 403, (130, 90, 270, 210)), lambda piece: torch.where(green(piece), torch.tensor([0.6, 0.1, 0.1]), piece), around=3.0,
                            back=lambda piece, cut: cutting.PutBackWhatChanged.execute(piece, cut, 12))
        after = np.asarray(Image.open(file))
        self.assertTrue((after[63:237, 93:307, 0] > 120).all())
        around = np.zeros_like(thing)
        around[40:260, 70:330] = True
        np.testing.assert_array_equal(after[~around], values[~around])
        np.testing.assert_array_equal(after[..., 3], values[..., 3])
        fact = self.back.ui["underlight_facts"][0]["reach"]
        self.assertEqual(fact["text"], "circle.reach.beyond")
        self.assertAlmostEqual(fact["percent"], 100 * (180 * 220 / (120 * 140) - 1), delta=15)


class IsShownThePlace(Bench):
    """A line round the mark tells an edit model where. Nobody else ever sees it."""

    MARK = marked(512, 512, (150, 150, 350, 350))

    def drawn_by(self, model, mark=MARK):
        values = np.random.default_rng(5).integers(110, 130, (512, 512, 3), np.uint8)
        Image.fromarray(values).save(self.folder / "before.png")
        file = self.changed("before.png", mark, model, outline=True, back=lambda piece, cut: cutting.PutBackWhatChanged.execute(piece, cut, 12))
        return values, np.asarray(Image.open(file))

    def test_the_model_sees_the_line_and_what_it_leaves_of_it_does_not_come_into_the_picture(self):
        seen = []
        for left in (1.0, 0.5, 0.2):
            def model(piece):
                seen.append(piece)
                plain = torch.full_like(piece, 120 / 255)
                return plain + (piece - plain) * left

            before, after = self.drawn_by(model)
            self.assertLess(np.abs(after.astype(int) - before).max(), 13, left)
            self.assertEqual(self.back.ui["underlight_facts"][0]["reach"], {"text": "circle.reach.nothing"})
        height, width = seen[0].shape[1:3]
        line = (seen[0][0].numpy() == ring.COLOUR).all(2)
        self.assertTrue(line.any())
        self.assertFalse(line[height // 2, width // 2] or line[2, 2])

    def test_a_thing_that_is_magenta_itself_stays_whole_across_the_line(self):
        def model(piece):
            height, width = piece.shape[1:3]
            down, across = torch.meshgrid(torch.arange(height), torch.arange(width), indexing="ij")
            ball = (down - height * 0.5) ** 2 + (across - width * 0.72) ** 2 < (width * 0.1) ** 2
            return torch.where(ball[None, ..., None], torch.tensor([0.9, 0.1, 0.6]), torch.where((piece == torch.from_numpy(ring.COLOUR)).all(-1, keepdim=True), 0.47, piece))

        _, after = self.drawn_by(model)
        pink = after[..., 0].astype(int) - after[..., 1] > 100
        rows, columns = np.nonzero(pink)
        self.assertGreater(pink.sum(), 0.9 * np.pi / 4 * np.ptp(rows) * np.ptp(columns))
        self.assertGreater(columns.max(), 352)

    def test_white_legs_across_the_line_on_brown_silk_stay_whole(self):
        silk = np.empty((400, 400, 3), np.float32)
        silk[:] = 0.67, 0.6, 0.48
        place = np.zeros((400, 400), bool)
        place[100:300, 100:300] = True
        for left in (0.0, 0.25):
            fox = silk.copy()
            for column in (140, 180, 240):
                fox[200:360, column:column + 10] = 0.9
            given = fox + (ring.drawn(fox, place) - fox) * left
            self.assertLess(np.abs(ring.gone(silk, given, place) - fox).max(), 0.06, left)

    def test_a_line_the_model_draws_anew_elsewhere_goes_and_a_thin_red_one_stays(self):
        def model(piece):
            height, width = piece.shape[1:3]
            down, across = torch.meshgrid(torch.arange(height), torch.arange(width), indexing="ij")
            far = ((down - height * 0.5) ** 2 + (across - width * 0.5) ** 2) ** 0.5 / width
            plain = torch.where((piece == torch.from_numpy(ring.COLOUR)).all(-1, keepdim=True), 0.47, piece)
            for radius, colour in ((0.12, [0.9, 0.0, 0.62]), (0.06, [0.8, 0.1, 0.1])):
                plain = torch.where(((far - radius).abs() < 0.004)[None, ..., None], torch.tensor(colour), plain)
            return plain

        before, after = self.drawn_by(model)
        self.assertLess((np.minimum(after[..., 0], after[..., 2]).astype(int) - after[..., 1]).max(), 25)
        self.assertGreater((after[..., 0].astype(int) - after[..., 1] > 100).sum(), 200)

    def test_strokes_of_a_brush_get_one_smooth_line_and_a_mark_at_the_edge_a_whole_one(self):
        strokes = np.zeros((400, 400), bool)
        for number, top in enumerate(range(120, 260, 28)):
            strokes[top:top + 20, 40 + number % 2 * 12:240] = True
        line = ring.drawn(np.zeros((400, 400, 3), np.float32), strokes).any(2)
        self.assertFalse(line[122:250, 54:238].any())
        self.assertFalse(line[:, :24].any())
        for row in range(130, 250):
            self.assertTrue(line[row, 240:248].all() and line[row, 40:44].any() | line[row, 32:40].any(), row)
        corner = np.zeros((400, 400), bool)
        corner[250:, 300:] = True
        line = ring.drawn(np.zeros((400, 400, 3), np.float32), corner).any(2)
        self.assertTrue(line[300, 292:300].all() and line[300, -8:].all() and line[-8:, 350].all())
        self.assertFalse(line[300, 200] or line[-8:, 200].any())


class Redraw(unittest.TestCase):
    PLACE = torch.from_numpy(marked(200, 200, (50, 0, 150, 100)))[None]

    def hidden(self, denoise):
        return cutting.Redraw.execute(self.PLACE, denoise).args[2][0].numpy() > 0

    def test_below_one_the_old_picture_is_seen(self):
        for denoise in (0.65, 0.95):
            self.assertFalse(self.hidden(denoise).any())

    def test_what_shall_go_is_hidden_up_to_the_rim(self):
        hidden = self.hidden(1.0)
        self.assertTrue(hidden[0:93, 57:143].all())
        self.assertFalse((hidden & ~(self.PLACE[0].numpy() > 0)).any())
        self.assertFalse(hidden[:, 50:53].any())


if __name__ == "__main__":
    unittest.main()
