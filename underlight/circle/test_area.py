import importlib.util
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.circle import area, meeting, pixels, reach


def marked(height, width, box):
    mark = np.zeros((height, width), np.float32)
    left, top, right, bottom = box
    mark[top:bottom, left:right] = 1
    return mark


class Fading(unittest.TestCase):
    def test_it_fades_alike_towards_all_four_edges(self):
        fades = reach._inside((40, 40), (True, True, True, True), 8)
        for turned in (fades[::-1], fades[:, ::-1], fades.T):
            np.testing.assert_array_equal(turned, fades)
        self.assertEqual((fades[0].max(), fades[:, -1].max(), fades[20, 20]), (0, 0, 1))


def tiff(body, tags):
    """The picture begins at byte 8, and what describes it stands behind."""
    entries, longer, start = b"", b"", 8 + len(body)
    for tag, values in sorted(tags.items()):
        value = struct.pack(f"<{len(values)}H", *values)
        if len(value) > 4:
            value, longer = struct.pack("<I", start + 6 + 12 * len(tags) + len(longer)), longer + value
        entries += struct.pack("<HHI", tag, 3, len(values)) + value.ljust(4, b"\0")
    return struct.pack("<2sHI", b"II", 42, start) + body + struct.pack("<H", len(tags)) + entries + bytes(4) + longer


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_what_we_write_other_programs_read(self):
        for channels in (1, 3, 4):
            values = np.random.default_rng(4).integers(0, 256, (31, 53, channels), dtype=np.uint8)
            pixels.write(self.folder / "own.png", pixels.Pixels(values, texts={"prompt": '{"a": 1}'}))
            with Image.open(self.folder / "own.png") as image:
                np.testing.assert_array_equal(np.asarray(image).reshape(values.shape), values)
                self.assertEqual(image.text, {"prompt": '{"a": 1}'})

    def test_a_large_picture_is_packed_in_pieces_and_read_as_one(self):
        for rows in (256, 257, 700):
            values = np.random.default_rng(rows).integers(0, 256, (rows, 40, 3), dtype=np.uint8)
            pixels.write(self.folder / "own.png", pixels.Pixels(values))
            with Image.open(self.folder / "own.png") as image:
                np.testing.assert_array_equal(np.asarray(image), values)

    def test_a_tiff_with_sixteen_bits_shows_its_own_colours_however_it_is_built(self):
        kinds = {
            "tiles": ((60000, 30000, 90), {262: (2,), 322: (16,), 323: (16,), 324: (8, 1544), 325: (1536, 1536)}, (233, 116, 0)),
            "inks": ((0, 65535, 65535, 0), {262: (5,), 273: (8,), 279: (3072,)}, (255, 0, 0)),
            "multiplied with their transparency": ((20480, 0, 10240, 32896), {262: (2,), 273: (8,), 279: (3072,), 338: (1,)}, (159, 0, 79, 128)),
        }
        for name, (colour, tags, wanted) in kinds.items():
            values = np.zeros((16, 32 if 322 in tags else 24, len(colour)), "<u2")
            values[:, :24] = colour
            body = (values[:, :16].tobytes() + values[:, 16:].tobytes()) if 322 in tags else values.tobytes()
            path = self.folder / "own.tif"
            path.write_bytes(tiff(body, {256: (24,), 257: (16,), 258: (16,) * len(colour), 259: (1,), 277: (len(colour),), **tags}))
            found = pixels.read(path)
            np.testing.assert_allclose(found.values / found.most * 255, np.broadcast_to(wanted, (16, 24, len(wanted))), atol=1.5, err_msg=name)

    def test_a_smaller_piece_changes_only_where_it_lies(self):
        values = np.random.default_rng(1).integers(0, 65536, (30, 40, 4), dtype=np.uint16)
        changed = np.random.default_rng(2).random((6, 9)) > 0.5
        after = pixels.Pixels(values).with_change(changed, np.ones((6, 9, 3), np.float32), (11, 20)).values
        wanted = values.copy()
        wanted[20:26, 11:20, :3][changed] = 65535
        np.testing.assert_array_equal(after, wanted)

    @unittest.skipUnless(importlib.util.find_spec("av"), "PyAV reads 16 bits, and ComfyUI brings it")
    def test_sixteen_bits_of_every_kind_come_back_as_they_were(self):
        for channels in (1, 2, 3, 4):
            values = np.random.default_rng(channels).integers(0, 65536, (31, 53, channels), dtype=np.uint16)
            pixels.write(self.folder / "own.png", pixels.Pixels(values))
            read = pixels.read(self.folder / "own.png").values
            self.assertEqual((read.dtype, read.shape), (np.uint16, values.shape))
            np.testing.assert_array_equal(read, values)

    @unittest.skipUnless(importlib.util.find_spec("av"), "PyAV reads 16 bits, and ComfyUI brings it")
    def test_a_photograph_held_upright_lies_the_same_way_in_sixteen_bits_as_in_eight(self):
        values = np.random.default_rng(3).integers(0, 256, (6, 9, 3), dtype=np.uint8)
        for way in range(1, 9):
            held = Image.Exif()
            held[0x0112] = way
            chunk = b"eXIf" + held.tobytes().removeprefix(b"Exif\0\0")
            read = []
            for own in (values, values.astype(np.uint16) * 257):
                pixels.write(self.folder / "own.png", pixels.Pixels(own))
                whole = (self.folder / "own.png").read_bytes()
                (self.folder / "own.png").write_bytes(whole[:33] + struct.pack(">I", len(chunk) - 4) + chunk + struct.pack(">I", zlib.crc32(chunk)) + whole[33:])
                read.append(pixels.read(self.folder / "own.png").values)
            self.assertEqual(read[1].dtype, np.uint16)
            np.testing.assert_array_equal(read[1], read[0].astype(np.uint16) * 257, f"way {way}")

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
        shift = meeting.settled(old, new, area.soft(inside, 12))
        np.testing.assert_allclose((new + shift)[95, 95], 0.5, atol=0.002)
        np.testing.assert_allclose((new + shift)[130, 130], (0.88, 0.11, 0.085), atol=0.004)

    def test_a_shift_that_differs_from_side_to_side_is_exact_at_every_edge(self):
        across = np.linspace(-0.04, 0.05, 700, dtype=np.float32)[None, :, None]
        old = np.full((500, 700, 3), 0.5, np.float32)
        new = old - np.broadcast_to(across, old.shape)
        inside = np.zeros((500, 700), bool)
        inside[100:400, 120:560] = True
        new[250:, 540:600] = 0.95
        settled = new + meeting.settled(old, new, area.soft(inside, 12))
        self.assertLess(np.abs(settled - old)[102:240, 121:558].max(), 0.003)

    def test_a_shade_that_begins_at_the_edge_of_the_mark_does_not_show_as_a_step(self):
        old = np.full((400, 400, 3), 0.3, np.float32)
        inside = marked(400, 400, (100, 100, 300, 300)) > 0
        new = np.where(inside[..., None], old - 0.03, old)
        share = area.soft(inside, 12)
        result = old + (new + meeting.settled(old, new, share) - old) * share[..., None]
        self.assertLess(np.abs(np.diff(result, axis=0)).max(), 0.002)
        self.assertLess(np.abs(result - old).max(), 0.015)

    def test_a_change_that_crosses_the_edge_stains_nothing(self):
        old = np.full((300, 300, 3), 0.2, np.float32)
        new = old.copy()
        new[100:200, 60:240] = 0.9
        self.assertLess(np.abs(meeting.settled(old, new, area.soft(marked(300, 300, (80, 80, 220, 220)) > 0, 12))).max(), 0.001)

    def test_dark_ends_of_what_is_taken_away_leave_no_stain(self):
        """A red lock on a dark green coat: where it is nearly black it differs from the coat by less than the shade of a model, and yet it is no shade."""
        coat = np.array([0.11, 0.15, 0.10], np.float32)
        rows, columns = np.mgrid[:512, :512]
        lock, light = ((np.abs(columns - 256) < 60) & (rows > low) & (rows < high) for low, high in ((150, 340), (150, 290)))
        old = np.where(light[..., None], (0.45, 0.2, 0.08), np.where(lock[..., None], (0.12, 0.105, 0.06), coat)).astype(np.float32)
        new = np.broadcast_to(coat, old.shape)
        mark = marked(512, 512, (170, 130, 340, 360)) > 0
        share = reach.found(old, new, mark, np.zeros_like(mark), 12).share
        self.assertLess(np.abs(meeting.settled(old, new, share)[170:280, 210:302]).max(), 0.01)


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


def area_of(height, width, box):
    return marked(height, width, box) > 0


class Reaches(unittest.TestCase):
    """A person in a jumper beside another one. Only part of the jumper is marked."""

    def setUp(self):
        self.old = np.full((400, 500, 3), 0.7, np.float32)
        self.jumper, self.trousers, self.coat = area_of(400, 500, (150, 80, 330, 260)), area_of(400, 500, (150, 260, 330, 390)), area_of(400, 500, (400, 80, 480, 300))
        self.old[self.jumper], self.old[self.trousers], self.old[self.coat] = (0.2, 0.4, 0.2), (0.2, 0.2, 0.4), (0.9, 0.8, 0.1)
        self.new = self.old + np.random.default_rng(1).normal(0, 0.03, self.old.shape).astype(np.float32)
        self.new[self.jumper] = (0.5, 0.05, 0.15)
        self.mark, self.nothing = area_of(400, 500, (180, 110, 300, 275)), np.zeros((400, 500), bool)

    def found(self, **other):
        given = {"old": self.old, "new": self.new, "marked": self.mark, "kept": self.nothing, "edge": 12} | other
        return reach.found(**given)

    def test_the_jumper_changes_to_its_last_stitch_and_nothing_far_from_it(self):
        found = self.found()
        self.assertGreater(found.share[self.jumper].min(), 0.95)
        self.assertGreater(found.beyond, 0.4)
        self.assertEqual(found.share[:, 345:].max(), 0)
        self.assertFalse(found.everything)

    def test_what_the_model_changed_beside_it_stays_as_it_was(self):
        self.new[self.trousers], self.new[self.coat] = (0.8, 0.7, 0.5), (0.4, 0.1, 0.4)
        found = self.found()
        self.assertGreater(found.share[84:256, 154:326].min(), 0.95)
        self.assertLess(found.share[265:380, 155:325].max(), 0.05)
        self.assertEqual(found.share[self.coat].max(), 0)

    def test_a_small_mark_takes_the_folds_along_that_it_did_not_touch(self):
        fold = area_of(400, 500, (160, 200, 320, 225))
        self.old[fold], self.new[fold] = (0.1, 0.2, 0.1), (0.2, 0.02, 0.06)
        found = self.found(marked=area_of(400, 500, (200, 110, 280, 170)))
        self.assertGreater(found.share[84:225, 200:280].min(), 0.95)

    def test_a_new_thing_that_stands_half_outside_the_mark_comes_whole(self):
        old = np.zeros((400, 500, 3), np.float32)
        old[:200], old[200:] = (0.9, 0.8, 0.2), (0.3, 0.2, 0.1)
        apple = area_of(400, 500, (180, 130, 300, 300))
        new = np.where(apple[..., None], np.float32((0.8, 0.05, 0.1)), old)
        found = self.found(old=old, new=new, marked=area_of(400, 500, (230, 90, 330, 190)))
        self.assertGreater(found.share[134:296, 184:296].min(), 0.95)

    def test_what_was_marked_out_stays_wherever_the_change_goes(self):
        hand = area_of(400, 500, (260, 150, 320, 200))
        found = self.found(marked=self.mark & ~hand, kept=hand)
        self.assertEqual(found.share[hand].max(), 0)
        self.assertGreater(found.share[90:140, 160:320].min(), 0.95)

    def test_a_picture_drawn_all_anew_changes_only_the_mark(self):
        found = self.found(new=1 - self.old)
        self.assertTrue(found.everything)
        self.assertEqual(found.share[~self.mark].max(), 0)

    def test_a_change_that_runs_on_past_the_view_fades_out_there(self):
        wide = np.zeros((400, 500), bool)
        wide[80:260] = True
        new = self.old.copy()
        new[wide] = (0.5, 0.05, 0.15)
        across = area_of(400, 500, (60, 90, 440, 250))
        found = self.found(old=np.where(wide[..., None], np.float32((0.2, 0.4, 0.2)), self.old), new=new, marked=across, goes_on=(True, False, False, False))
        self.assertLess(found.share[100:240, 0].max(), 0.05)
        self.assertGreater(found.share[100:240, 499].min(), 0.95)

    def test_a_thing_that_reaches_farther_than_the_mark_allows_is_told(self):
        found = self.found(marked=area_of(400, 500, (200, 100, 215, 115)))
        self.assertTrue(found.goes_on)
        self.assertEqual(found.told()["text"], "circle.reach.goes_on")
        self.assertEqual(found.share[200:].max(), 0)
        self.assertFalse(self.found().goes_on)

    def test_what_is_told_holds_no_numpy_number_which_would_end_comfyui(self):
        cases = {"inside": {"marked": area_of(400, 500, (140, 70, 340, 275))}, "beyond": {}, "everything": {"new": 1 - self.old}, "goes_on": {"marked": area_of(400, 500, (200, 100, 215, 115))}}
        for case, given in cases.items():
            told = self.found(**given).told()
            self.assertEqual(told["text"], f"circle.reach.{case}")
            self.assertLessEqual({type(value) for value in told.values()}, {str, int})

    def test_a_large_picture_is_measured_small_and_changed_to_the_same_edge(self):
        large = {name: np.kron(value, np.ones((3, 3, 1) if value.ndim == 3 else (3, 3), value.dtype)) for name, value in (("old", self.old), ("new", self.new), ("marked", self.mark), ("kept", self.nothing))}
        share = self.found(**large, edge=36).share
        self.assertEqual(share.shape, (1200, 1500))
        self.assertGreater(share[250:770, 460:980].min(), 0.95)
        self.assertEqual(share[:, 1040:].max(), 0)


if __name__ == "__main__":
    unittest.main()
