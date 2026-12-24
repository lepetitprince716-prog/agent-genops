from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.apart import parting, pile, stack, store, things
from underlight.apart.things import Found, Thing
from underlight.cards import drawing, pretend
from underlight.hub import jobs, operations, sheets
from underlight.hub.call import Call
from underlight.hub.places import Places
from underlight.hub.texts import LANGUAGES
from underlight.layers import Layer, flatten, read_psd, write_psd

WALL, CUP, LAMP = (0.75, 0.7, 0.6), (0.7, 0.15, 0.1), (0.1, 0.2, 0.55)


def disc(size: int, x: float, y: float, radius: float) -> np.ndarray:
    """How much of every pixel a disc covers, with a soft edge of one pixel."""
    down, across = np.mgrid[0:size, 0:size]
    return np.clip(radius - np.hypot(across - x, down - y) + 0.5, 0, 1).astype(np.float32)


def over(below: np.ndarray, colour: tuple[float, ...] | np.ndarray, cover: np.ndarray) -> np.ndarray:
    return below + (np.asarray(colour, np.float32) - below) * cover[..., None]


def wall(size: int) -> np.ndarray:
    grain = np.random.default_rng(3).normal(0, 0.012, (size, size, 1))
    return np.clip(np.asarray(WALL) + grain, 0, 1).astype(np.float32)


def rounded(picture: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(picture, 0, 1) * 255).astype(np.uint8)


class StackTest(unittest.TestCase):
    def test_whatever_the_layers_are_they_give_the_picture_back(self) -> None:
        chance = np.random.default_rng(1)
        picture = chance.integers(0, 256, (200, 300, 3), np.uint8)
        layers = [(chance.random((200, 300, 3)), chance.random((200, 300)) ** 3 * (chance.random((200, 300)) > 0.3)) for _ in range(4)]
        ground, made = stack.exact(picture, chance.random((200, 300, 3)), layers)
        self.assertTrue(np.array_equal(stack.together(ground, made), picture))

    def test_a_psd_of_them_read_back_is_the_picture_too(self) -> None:
        chance = np.random.default_rng(2)
        picture = chance.integers(0, 256, (90, 120, 3), np.uint8)
        ground, made = stack.exact(picture, chance.random((90, 120, 3)), [(chance.random((90, 120, 3)), chance.random((90, 120))) for _ in range(3)])
        whole = [np.dstack([ground, np.full((90, 120), 255, np.uint8)]), *made]
        with tempfile.TemporaryDirectory() as folder:
            write_psd(Path(folder) / "a.psd", (120, 90), [Layer(str(number), pixels) for number, pixels in enumerate(whole)])
            back = read_psd(Path(folder) / "a.psd")
        self.assertTrue(np.array_equal(rounded(flatten(back)[..., :3]), picture))


class PartingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.behind = wall(320)
        cls.cover = disc(320, 150, 160, 60)
        cls.picture = rounded(over(cls.behind, CUP, cls.cover)).astype(np.float32) / 255
        blurred = np.clip(cls.cover * 1.2 - 0.1, 0, 1)
        cls.painted = wall(320)[::-1]
        cls.hole = parting.hole(blurred)
        cls.colours, cls.share, cls.rest = parting.parted(cls.picture, np.where(cls.hole[..., None], cls.painted, cls.picture), blurred, cls.hole)

    def test_nothing_of_it_is_left_behind(self) -> None:
        self.assertLess(np.abs(self.rest - np.asarray(WALL)).max(), 0.09)

    def test_the_ground_under_it_is_as_light_as_it_was_painted(self) -> None:
        under = disc(320, 150, 160, 50) > 0.5
        self.assertLess(np.abs((self.rest - self.painted)[under].mean(0)).max(), 1 / 255)

    def test_its_edge_brings_no_old_wall_along(self) -> None:
        edge = (self.share > 0.2) & (self.share < 0.95)
        self.assertGreater(edge.sum(), 50)
        self.assertLess(np.abs(self.colours[edge] - np.asarray(CUP)).mean(), 0.09)

    def test_far_from_it_the_picture_keeps_its_bytes(self) -> None:
        self.assertTrue(np.array_equal(self.rest[~self.hole], self.picture[~self.hole]))

    def test_ground_painted_in_another_colour_is_no_shadow(self) -> None:
        cup = disc(200, 100, 100, 40)
        hole, grey = parting.hole(cup), np.full((200, 200, 3), 0.5, np.float32)
        painted = np.where(hole[..., None], np.float32([0.5, 0.5, 0.75]), grey)
        self.assertEqual(parting.shadow(grey, painted, cup, hole, 1).max(), 0)
        self.assertGreater(parting.shadow(grey, np.where(hole[..., None], 0.75, grey), cup, hole, 1).max(), 0.1)

    def test_its_shadow_goes_with_it(self) -> None:
        dark = disc(320, 175, 215, 40) * (1 - self.cover) * 0.4
        picture = np.clip(over(self.behind, (0, 0, 0), dark), 0, 1)
        picture = over(picture, CUP, self.cover)
        hole = parting.hole(self.cover) | (dark > 0) | (disc(320, 175, 215, 70) > 0)
        _, share, rest = parting.parted(picture, np.where(hole[..., None], self.behind, picture), self.cover, hole)
        below = (dark > 0.38) & (self.cover == 0) & (disc(320, 150, 160, 72) == 0)
        self.assertLess(abs(rest[below].mean() - np.mean(WALL)), 0.06)
        self.assertGreater(share[below].mean(), 0.25)


class PileTest(unittest.TestCase):
    def setUp(self) -> None:
        chance = np.random.default_rng(5)
        self.picture = chance.integers(0, 256, (80, 100, 3), np.uint8)
        cover = np.zeros((80, 100))
        cover[20:60, 30:70] = chance.random((40, 40))
        ground, sheets = stack.exact(self.picture, chance.random((80, 100, 3)), [(chance.random((80, 100, 3)), cover)])
        self.layers = [("wall", pile.whole(ground)), ("cat", sheets[0])]

    def together(self, nodes: list) -> np.ndarray:
        with tempfile.TemporaryDirectory() as folder:
            write_psd(Path(folder) / "a.psd", (100, 80), nodes)
            return rounded(flatten(read_psd(Path(folder) / "a.psd")))

    def test_the_light_of_a_lamp_lies_above_as_two_layers_and_gives_the_lit_picture(self) -> None:
        lit = np.random.default_rng(6).integers(0, 256, (80, 100, 3), np.uint8)
        nodes = pile.piled(self.picture, self.layers, None, lit)
        self.assertEqual([node.name for node in nodes], ["wall", "cat", "Shade", "Light"])
        self.assertTrue(np.array_equal(self.together(nodes)[..., :3], lit))

    def test_a_coloured_drawing_has_its_lines_apart_from_its_colour_in_every_thing(self) -> None:
        colours, lines = np.full((80, 100, 3), 0.8, np.float32), np.zeros((80, 100, 4), np.float32)
        lines[:, ::7, 3] = np.linspace(0.2, 1, 80)[:, None]
        picture = rounded(colours * (1 - lines[..., 3:]))
        cover = np.zeros((80, 100))
        cover[20:60, 30:70] = 1
        cover[20:60, 60:70] = np.linspace(1, 0.1, 10)
        ground, sheets = stack.exact(picture, colours * [1, 0.95, 0.9], [(picture / 255, cover)])
        nodes = pile.piled(picture, [("wall", pile.whole(ground)), ("cat", sheets[0])], pile.Drawn(colours, lines), None)
        self.assertEqual([child.name for child in nodes[1].children], ["Colour", "Lines"])
        colour = nodes[1].children[0].pixels
        self.assertGreater((colour[colour[..., 3] == 255][:, :3] == 204).mean(), 0.99, "no line is left in the colour")
        self.assertTrue(np.array_equal(self.together(nodes)[..., :3], picture))

    def test_a_see_through_picture_stays_as_see_through_as_it_was(self) -> None:
        clear = np.full((80, 100), 255, np.uint8)
        clear[:, :50] = np.arange(50) * 5
        layers = stack.see_through(self.picture, clear, [values for _, values in self.layers])
        seen = self.together(pile.piled(self.picture, [*zip(("wall", "cat"), layers)], None, None))
        self.assertTrue(np.array_equal(seen[..., 3], clear))
        self.assertTrue(np.array_equal(seen[..., :3][clear > 0], self.picture[clear > 0]))


class LaidTest(unittest.TestCase):
    def test_two_things_of_which_one_hides_the_other_come_back_as_the_picture(self) -> None:
        cup, lamp, behind = disc(240, 90, 130, 40), disc(240, 140, 110, 50), wall(240)
        no_cup = over(behind, LAMP, lamp)
        picture = rounded(over(no_cup, CUP, cup))
        found = [Found(Thing("cup", (0, 0, 1, 1)), cup), Found(Thing("lamp", (0, 0, 1, 1)), np.clip(lamp - cup, 0, 1))]
        network = lambda piece: np.clip((np.abs(piece - np.asarray(WALL)).max(-1) - 0.1) / 0.2, 0, 1).astype(np.float32)
        ground, sheets = parting.laid(picture.astype(np.float32) / 255, found, things.holes(found, parting.hole), [no_cup, behind], network)
        self.assertTrue(np.array_equal(stack.together(ground, sheets[::-1]), picture))
        _, otherwise = parting.laid(picture.astype(np.float32) / 255, found, things.holes(found, parting.hole), [no_cup, np.where((cup > 0)[..., None], np.clip(behind * 1.3, 0, 1), behind)], network)
        self.assertLess(otherwise[1][(cup > 0) & ~parting.hole(lamp)][:, 3].max(), 4, "what was painted where the cup stood is no shadow of the lamp")
        hidden = (cup > 0.9) & (lamp > 0.9)
        self.assertGreater(sheets[1][hidden][:, 3].mean(), 240, "the lamp goes on where the cup hid it")
        self.assertLess(np.abs(sheets[1][hidden][:, :3] / 255 - np.asarray(LAMP)).mean(), 0.05)
        self.assertLess(np.abs(ground / 255 - np.asarray(WALL)).max(), 0.12)

    def test_colours_a_little_past_black_and_white_become_black_and_white(self) -> None:
        """A node that makes a picture larger may leave such ones at every hard edge."""
        cup, behind = disc(160, 80, 80, 30), wall(160)
        behind[:20], behind[-20:] = -0.02, 1.02
        found = [Found(Thing("cup", (0, 0, 1, 1)), cup)]
        ground, sheets = parting.laid(over(behind, CUP, cup), found, things.holes(found, parting.hole), [behind], lambda piece: np.zeros(piece.shape[:2], np.float32))
        self.assertTrue(np.array_equal(stack.together(ground, sheets), rounded(over(behind, CUP, cup))))


class ThingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.front, self.back = disc(300, 110, 170, 45), disc(300, 170, 140, 60)
        self.picture = over(over(wall(300), LAMP, self.back), CUP, self.front)

    def network(self, piece: np.ndarray) -> np.ndarray:
        """Takes everything that is not wall, as the real one does with things that touch."""
        return np.clip((np.abs(piece - np.asarray(WALL)).max(-1) - 0.1) / 0.2, 0, 1).astype(np.float32)

    def test_things_that_do_not_touch_come_one_by_one(self) -> None:
        picture = over(over(wall(300), LAMP, disc(300, 60, 60, 30)), CUP, disc(300, 220, 220, 40))
        found = things.find(picture, [], self.network, None)
        self.assertEqual(len(found), 2)
        self.assertTrue(all(one.thing.by_itself for one in found))
        self.assertGreater(found[0].thing.box[1], found[1].thing.box[1], "without depth, the lower one stands in front")
        again = things.find(picture, [(one.thing, None) for one in found], self.network, None)
        self.assertTrue(np.array_equal(again[0].cover, found[0].cover), "what was shown is what is taken")

    def test_what_is_nearer_lies_in_front(self) -> None:
        depth = np.where(self.back > 0.5, 1.0, np.where(self.front > 0.5, 2.0, 5.0))
        order = things.in_order([Found(Thing("cup", (0, 0, 1, 1)), self.front), Found(Thing("lamp", (0, 0, 1, 1)), self.back)], depth)
        self.assertEqual([one.thing.name for one in order], ["lamp", "cup"])

    def test_a_thing_seen_whole_inside_another_lies_in_front_whatever_depth_says(self) -> None:
        inner = disc(300, 170, 140, 20)
        depth = np.where(inner > 0.5, 3.0, 1.0)
        order = things.in_order([Found(Thing("shirt", (0, 0, 1, 1)), self.back), Found(Thing("badge", (0, 0, 1, 1)), inner)], depth)
        self.assertEqual([one.thing.name for one in order], ["badge", "shirt"])

    def test_a_box_takes_what_lies_in_it_and_not_the_neighbour(self) -> None:
        picture = over(over(wall(300), LAMP, disc(300, 60, 150, 40)), CUP, disc(300, 200, 150, 40))
        cover = things.around(picture, disc(300, 60, 150, 52) > 0.5, self.network)
        self.assertGreater(cover[150, 60], 0.9)
        self.assertEqual(cover[:, 150:].max(), 0)

    def test_an_empty_box_holds_nothing_and_a_drawn_shape_is_taken_as_it_is(self) -> None:
        empty = np.zeros((300, 300), bool)
        empty[200:280, 200:280] = True
        blank = wall(300)
        self.assertEqual(things.around(blank, empty, self.network).max(), 0)
        self.assertTrue(np.array_equal(things.around(blank, empty, self.network, drawn=True) > 0.5, empty))

    def test_the_hole_of_a_thing_holds_what_stood_before_it(self) -> None:
        far = Found(Thing("far", (0, 0, 1, 1)), disc(300, 270, 270, 12))
        holes = things.holes([Found(Thing("cup", (0, 0, 1, 1)), self.front), far, Found(Thing("lamp", (0, 0, 1, 1)), self.back)], parting.hole)
        self.assertFalse(holes[0][100, 200])
        self.assertTrue(holes[2][190, 100] and holes[2][100, 200])
        self.assertFalse(holes[2][270, 270], "one that touches neither is left out")

    def test_what_is_kept_comes_back(self) -> None:
        found = [Found(Thing("猫", (0.1, 0.2, 0.5, 0.6)), self.front)]
        with tempfile.TemporaryDirectory() as folder:
            store.write(Path(folder), "ab", found)
            back = store.read(Path(folder), "ab")
            self.assertIsNone(store.read(Path(folder), "cd"))
        self.assertEqual(back[0].thing, found[0].thing)
        self.assertLess(np.abs(back[0].cover - self.front).max(), 1 / 255)

    def test_what_cannot_be_read_says_why(self) -> None:
        for wrong in ({"name": "a"}, [{"name": "a"}], [{"box": [0.5, 0, 0.2, 1]}], [{"box": [0, 0, 2, 1]}]):
            with self.assertRaises(ValueError):
                things.read(wrong)


class DeskTest(unittest.TestCase):
    def test_what_fills_the_ground_behind_is_never_told_the_names_of_the_things(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            Image.new("RGB", (64, 64)).save(Path(folder) / "one.png")
            things = [{"name": "jug", "box": [0.1, 0.1, 0.5, 0.5]}]
            for door, idea in (("chat", ""), ("page", "IMG_2034"), ("page", "\u6c34\u58f6")):
                call = Call("en", door, Places(*[Path(folder)] * 5, {}), pretend.comfy("cuda:0 NVIDIA GeForce RTX 5080 : native"))
                paper = sheets.new(call, "one")
                sheets.add(call, paper.id, card="", choice="", picture="one.png", state="done", width=64, height=64)
                with mock.patch.object(jobs, "start"), mock.patch.object(drawing.laying, "lay") as lay, mock.patch.object(drawing, "missing", return_value=[]):
                    drawing.draw(call, {"card": "into_layers", "sheet": paper.id, "idea": idea, "settings": {"things": things}})
                words = lay.call_args.args[3]
                self.assertIn("no humans", words, (door, idea))
                self.assertNotIn("jug", words)

    def test_a_wrong_box_is_told_in_every_language_with_its_repair(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            Image.new("RGB", (64, 64)).save(Path(folder) / "one.png")
            for language in LANGUAGES:
                call = Call(language, "chat", Places(*[Path(folder)] * 5, {}), mock.Mock())
                paper = sheets.new(call, "one")
                sheets.add(call, paper.id, card="", choice="", picture="one.png", state="done", width=64, height=64)
                answer = operations.run("find_layers", {"sheet": paper.id, "things": [{"name": "cat"}]}, call)
                self.assertEqual(answer["trouble"]["code"], "wrong_things", answer)
                self.assertEqual(answer["trouble"]["repairs"][0]["do"], "find_layers")


if __name__ == "__main__":
    unittest.main()
