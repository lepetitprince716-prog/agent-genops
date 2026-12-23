from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.hub import Trouble
from underlight.hub.call import Call
from underlight.hub.places import Places
from underlight.light import lamps, shade, store
from underlight.light.forms import forms
from underlight.light.lamps import Lamp

ROUND, WALL, SKY = (0.8, 0.55, 0.4), (0.5, 0.5, 0.5), (0.6, 0.7, 0.9)


def ball_before_the_sky(size: int = 240) -> tuple[np.ndarray, np.ndarray]:
    """A ball on a floor near the viewer, and nothing behind it for a long way."""
    down, across = np.mgrid[0:size, 0:size] / size
    away = np.hypot(across - 0.5, down - 0.5) / 0.28
    ball, floor = away < 1, down > 0.85
    picture = np.where(ball[..., None], ROUND, np.where(floor[..., None], WALL, SKY)).astype(np.float32)
    depth = np.where(ball, 1.0 - 0.28 * np.sqrt(np.clip(1 - away**2, 0, 1)), np.where(floor, 1.3 - down * 0.4, 6.0)).astype(np.float32)
    return picture, depth


def luma(picture: np.ndarray) -> np.ndarray:
    return picture.mean(-1)


class LightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.picture, cls.depth = ball_before_the_sky()
        cls.forms = forms(cls.picture, cls.depth)

    def change(self, *lit: Lamp, background: bool = False) -> np.ndarray:
        return luma(shade.lit(self.picture, self.forms, lit, background)) - luma(self.picture)

    def test_the_side_to_the_lamp_is_light_and_the_other_dark(self) -> None:
        for x, towards, away in ((-0.1, np.s_[110:130, 65:80], np.s_[110:130, 160:175]), (1.1, np.s_[110:130, 160:175], np.s_[110:130, 65:80])):
            change = self.change(Lamp(x=x, y=0.5, front=0.1, strength=0.8, warm=0))
            self.assertGreater(change[towards].mean(), 0.05)
            self.assertLess(change[away].mean(), -0.1)

    def test_a_lamp_behind_draws_a_rim_and_leaves_the_middle_dark(self) -> None:
        change = self.change(Lamp(x=0.9, y=0.1, front=-0.6, strength=0.9, warm=0, hard=0.8))
        diagonal = [change[120 - n, 120 + n] for n in range(48)]
        self.assertGreater(max(diagonal[42:]), 0.05)
        self.assertLess(max(diagonal[:25]), -0.05)

    def test_what_lies_far_away_keeps_its_bytes_unless_asked_for(self) -> None:
        far = np.s_[:30, :]
        self.assertEqual(np.abs(shade.gain(self.forms, (Lamp(),), False, self.picture.shape[:2])[far] - 1).max(), 0)
        self.assertGreater(np.abs(self.change(Lamp(), background=True)[far]).mean(), 0.02)

    def test_no_glow_beside_the_outline(self) -> None:
        change = self.change(Lamp(x=0.9, y=0.1, front=-0.6, strength=1, warm=0))
        ring = np.hypot(*(np.mgrid[0:240, 0:240] / 240 - 0.5)) / 0.28
        sky = (ring > 1.04) & (np.mgrid[0:240, 0:240][0] < 190)
        self.assertLess(np.abs(change[sky]).max(), 2 / 255)

    def test_a_room_is_lit_to_its_back_wall(self) -> None:
        depth = np.linspace(3, 1, 240, dtype=np.float32)[:, None].repeat(240, 1)
        self.assertGreater(forms(self.picture, depth).near.min(), 0.99)

    def test_no_lamp_changes_nothing(self) -> None:
        self.assertTrue(np.array_equal(shade.gain(self.forms, (Lamp(strength=0),), False, (240, 240)), np.ones((240, 240, 3), np.float32)))

    def test_a_larger_picture_is_lit_alike(self) -> None:
        small = shade.gain(self.forms, (Lamp(),), False, (240, 240))
        large = shade.gain(self.forms, (Lamp(),), False, (720, 720))[1::3, 1::3]
        self.assertLess(np.abs(large - small).max(), 0.02)

    def test_forms_come_back_from_the_store(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store.write(Path(folder), "ab12", self.forms)
            back = store.read(Path(folder), "ab12")
            self.assertLess(max(np.abs(getattr(back, name) - getattr(self.forms, name)).max() for name in ("lean", "height", "near", "rim")), 1e-3)
            store.path_of(Path(folder), "ab12").write_bytes(b"cut off")
            self.assertIsNone(store.read(Path(folder), "ab12"))


class LampsTest(unittest.TestCase):
    def test_what_an_ai_sends_is_kept_within_the_limits(self) -> None:
        self.assertEqual(lamps.read({"x": 9, "warm": -4}), (Lamp(x=1.3, warm=-1),))
        for wrong in ([], [{}, {}, {}], [{"left": 1}], [{"x": "left"}], "left", [{"x": True}]):
            with self.assertRaises(Trouble):
                lamps.read(wrong)

    def test_lamps_survive_the_way_through_the_node(self) -> None:
        for given in ((Lamp(x=0.3),), (Lamp(), Lamp(x=0.9, front=-0.4))):
            self.assertEqual(lamps.from_node(lamps.to_node(given)), given)

    def test_lamps_are_named_in_words(self) -> None:
        call = Call("en", "page", Places(Path(), Path(), Path(), Path(), Path(), {}), None)
        self.assertEqual(lamps.in_words(call, (Lamp(x=0.05, y=0.9, front=0.2, warm=0.8),)), "from the left, low, warm, soft")
        self.assertIn("from behind on the right", lamps.in_words(call, (Lamp(), Lamp(x=0.95, front=-0.6))))


if __name__ == "__main__":
    unittest.main()
