import base64
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

from underlight.cards import takes
from underlight.circle import area, desk, marks
from underlight.hub import places, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble


class Marks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.call = Call("en", "chat", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), mock.Mock())
        self.call.comfy.get.return_value = {"devices": [{"name": "none"}]}
        given = mock.patch.dict(sys.modules, {"folder_paths": SimpleNamespace(get_temp_directory=lambda: str(root / "temp"))})
        given.start()
        self.addCleanup(given.stop)
        (root / "output").mkdir()
        self.root = root
        self.sheet = sheets.new(self.call, "a test").id
        self.version("one.png", (400, 300))

    def version(self, file, size, **known):
        if file:
            Image.new("RGB", size, (90, 120, 150)).save(self.root / "output" / file)
        added = sheets.add(self.call, self.sheet, card="blank", choice="blank")
        return sheets.change(self.call, self.sheet, added.id, state="done", picture=file, **known)

    def mark(self, **given):
        return desk.mark_place(self.call, **{"change": [[0.25, 0.5, 0.5, 1]], **given}).result

    def test_boxes_become_the_same_place_in_the_picture(self):
        told = self.mark(keep=[[0.25, 0.5, 0.3, 0.6]])
        marked = marks.read(self.call, told["mark"])
        self.assertEqual(marked.shape, (300, 400))
        self.assertTrue(marked[299, 100] and marked[200, 199] and not marked[200, 200] and not marked[149, 150])
        self.assertFalse(marked[150:180, 100:120].any())
        self.assertAlmostEqual(told["share_of_picture"], (100 * 150 - 20 * 30) / 120000, 3)

    def test_the_tinted_picture_shows_exactly_that_place(self):
        told = self.mark()
        with Image.open(self.root / "temp" / (Path(told["mark"]).stem + ".jpg")) as image:
            shown = np.asarray(image.convert("RGB")).astype(int)
        self.assertGreater(shown[225, 150, 0], 130)
        self.assertLess(abs(shown[100, 300] - (90, 120, 150)).max(), 6)

    def test_a_grey_picture_of_sixteen_bits_is_shown_as_grey_as_it_is(self):
        grey = np.linspace(0, 65535, 400).astype(np.uint16)
        self.version("deep.png", (400, 300))
        Image.fromarray(np.tile(grey, (300, 1))).save(self.root / "output" / "deep.png")
        told = self.mark()
        for file in (self.root / "temp" / (Path(told["mark"]).stem + ".jpg"), self.root / "input" / told["mark"]):
            with Image.open(file) as image:
                shown = np.asarray(image.convert("RGB")).astype(int)
            self.assertLess(abs(shown[20] - grey[:, None] / 257).max(), 6, file.name)

    def test_a_mark_opens_in_comfyuis_mask_editor(self):
        with Image.open(self.root / "input" / self.mark()["mark"]) as image:
            self.assertEqual(image.mode, "RGBA")
            self.assertEqual(image.getpixel((150, 200)), (90, 120, 150, 0))
            self.assertEqual(image.getpixel((10, 10)), (90, 120, 150, 255))

    def test_a_drawing_and_a_box_around_the_same_place_are_the_same_mark(self):
        drawn = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
        drawn.paste((255, 0, 0, 255), (100, 150, 200, 300))
        out = io.BytesIO()
        drawn.save(out, "PNG")
        told = desk.mark_drawn(self.call, "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()).result
        self.assertEqual(told["mark"], self.mark()["mark"])

    def test_what_was_marked_out_is_told_from_what_was_never_marked(self):
        name = self.mark(change=[[0.2, 0.2, 0.8, 0.8]], keep=[[0.1, 0.4, 0.4, 0.6]])["mark"]
        with Image.open(marks.file(self.call, name)) as image:
            loaded = 1 - np.asarray(image.getchannel("A"), np.float32) / 255
        self.assertFalse(area.of(loaded, 400, 300)[120:180, 40:160].any())
        kept = area.kept(loaded, 400, 300)
        self.assertTrue(kept[122:178, 42:158].all())
        self.assertFalse(kept[:115].any() or kept[185:].any() or kept[:, 165:].any())
        self.assertTrue(area.kept(loaded, 1000, 750)[310:440, 110:390].all())

    def test_a_hole_in_a_drawn_mark_is_marked_out(self):
        ring = np.zeros((300, 400), np.float32)
        ring[50:250, 100:300] = 1
        ring[120:180, 160:240] = 0
        self.assertEqual(area.kept(ring, 400, 300).sum(), 60 * 80)

    def test_a_smaller_drawing_covers_the_same_shares_of_a_large_picture(self):
        self.version("large.png", (3000, 2400))
        name = self.mark()["mark"]
        kept = marks.read(self.call, name)
        self.assertEqual(max(kept.shape), marks.LONGEST_SIDE)
        full = area.of(kept.astype(np.float32), 3000, 2400)
        self.assertAlmostEqual(full.mean(), 0.125, 3)

    def test_a_mark_brings_the_version_it_was_made_on(self):
        name = self.mark()["mark"]
        self.version("two.png", (400, 300))
        thing = takes.take(self.call, {"mark": "mark"}, sheets.read(self.call, self.sheet), {"mark": name})
        self.assertEqual((thing.source, thing.values), ("v1", {"mark": name, "picture": "one.png [output]"}))

    def test_a_mark_that_was_made_and_not_handed_on_is_taken(self):
        made = [self.mark(change=[box])["mark"] for box in ([0.1, 0.1, 0.4, 0.4], [0.5, 0.5, 0.9, 0.9])]
        for age, name in enumerate(reversed(made)):
            at = 1_000_000 - age
            os.utime(self.call.places.input / name, (at, at))
        thing = takes.take(self.call, {"mark": "mark"}, sheets.read(self.call, self.sheet), {})
        self.assertEqual((thing.kept["mark"], thing.tells), (made[1], {"mark": made[1]}))
        self.version("two.png", (400, 300))
        with self.assertRaises(Trouble) as raised:
            takes.take(self.call, {"mark": "mark"}, sheets.read(self.call, self.sheet), {})
        self.assertEqual(raised.exception.code, "mark_missing", "another picture, another place")

    def test_what_is_wrong_is_said_with_a_way_out(self):
        for code, act in {
            "wrong_box": lambda: self.mark(change=[[10, 20, 200, 300]]),
            "nothing_marked": lambda: self.mark(keep=[[0, 0, 1, 1]]),
            "unknown_mark": lambda: takes.take(self.call, {"mark": "mark"}, sheets.read(self.call, self.sheet), {"mark": "../user/x.png"}),
            "mark_missing": lambda: takes.take(self.call, {"mark": "mark"}, sheets.read(self.call, self.sheet), {}),
        }.items():
            with self.assertRaises(Trouble) as raised:
                act()
            self.assertEqual(raised.exception.code, code)

    def test_a_failed_try_does_not_become_the_picture_to_work_on(self):
        failed = sheets.add(self.call, self.sheet, card="x", choice="x", source="v1")
        sheets.change(self.call, self.sheet, failed.id, state="failed")
        thing = takes.take(self.call, {"picture": "picture"}, sheets.read(self.call, self.sheet), {})
        self.assertEqual((thing.source, thing.values), ("v1", {"picture": "one.png [output]"}))


if __name__ == "__main__":
    unittest.main()
