import json
import unittest
from pathlib import Path

import numpy as np

from underlight.beyond import rings
from underlight.circle.area import GRID, Box

GRAPH = json.loads((Path(__file__).parents[1] / "cards" / "draw_beyond" / "graphs" / "anima.json").read_text(encoding="utf-8"))
RING = GRAPH["draw"]["inputs"]["ring"]
PAPERS = [
    (Box(0, 200, 512, 712), Box(0, 0, 512, 1024)), (Box(512, 512, 1024, 1024), Box(0, 0, 1536, 1536)), (Box(0, 0, 832, 1216), Box(0, 0, 2906, 1216)), (Box(700, 0, 1532, 1216), Box(0, 0, 2906, 1216)),
    (Box(800, 0, 3800, 4000), Box(0, 0, 4600, 4000)), (Box(0, 1, 640, 641), Box(0, 0, 640, 641)), (Box(0, 1500, 900, 2100), Box(0, 0, 900, 2100)),
]


def filled(box, whole):
    found = np.zeros((whole.height, whole.width), bool)
    found[box.rows] = True
    return found


class Rings(unittest.TestCase):
    def test_no_ring_is_wider_than_what_the_model_was_seen_to_draw_without_doubles(self):
        self.assertLessEqual(RING, rings.WIDEST)
        for old, whole in PAPERS:
            for ring in rings.grown(old, whole, RING):
                self.assertLessEqual(1 - old.width * old.height / (ring.width * ring.height), RING + 0.01, (whole, ring))
                old = ring

    def test_the_rings_go_from_the_picture_to_the_edge_of_the_paper(self):
        for old, whole in PAPERS:
            found = [old, *rings.grown(old, whole, RING)]
            self.assertEqual(found[-1], whole)
            for one, next_one in zip(found, found[1:]):
                self.assertTrue(next_one.left <= one.left and next_one.top <= one.top and next_one.right >= one.right and next_one.bottom >= one.bottom)
                self.assertNotEqual(one, next_one)

    def test_every_view_holds_all_that_is_new_and_some_of_what_is_there(self):
        for old, whole in PAPERS:
            for ring in rings.grown(old, whole, RING):
                view = rings.seen(old, ring, 2**20)
                self.assertFalse(view.across % GRID or view.down % GRID)
                room = Box(0, 0, whole.width + 64, whole.height + 64)
                new, there = filled(ring, room) & ~filled(old, room), filled(old, room)
                seen = filled(view.box, room)
                self.assertFalse((new & ~seen).any(), (whole, view))
                self.assertGreater((there & seen).sum() / seen.sum(), 1 - RING - 0.06, (whole, view))
                old = ring

    def test_a_long_picture_is_drawn_on_along_its_whole_side_and_past_its_end(self):
        for old, whole in (
            (Box(0, 200, 3000, 700), Box(0, 0, 3000, 700)), (Box(0, 200, 3000, 700), Box(0, 0, 3200, 700)), (Box(200, 0, 700, 3000), Box(0, 0, 700, 3000)), (Box(200, 0, 700, 3000), Box(0, 0, 700, 3200)),
            (Box(0, 0, 3000, 500), Box(0, 0, 4000, 500)), (Box(500, 0, 1500, 100), Box(0, 0, 1500, 100)), (Box(0, 0, 100, 1000), Box(0, 0, 100, 1600)),
        ):
            room = Box(0, 0, whole.width + 64, whole.height + 64)
            done = filled(old, room)
            for before, view in rings.plan(old, whole, RING).rings:
                seen, there = filled(view.box, room), filled(before, room)
                self.assertLessEqual((seen & ~there).sum() / seen.sum(), RING + 0.06, (whole, view))
                done |= seen & ~there
            self.assertTrue(done[whole.rows].all(), whole)

    def test_the_second_pass_leaves_nothing_soft(self):
        for old, whole in PAPERS:
            left = ~filled(old, whole)
            for tile in rings.tiles(old, whole, 1024):
                self.assertTrue(tile.width <= 1024 and tile.height <= 1024)
                left[tile.rows] = False
            self.assertFalse(left.any(), whole)


if __name__ == "__main__":
    unittest.main()
