import unittest
from math import ceil

import numpy as np

from underlight.change.taking_over import MAY, take_over, told
from underlight.hub import texts
from underlight.keep.test_keep import inked, scene, shifted

FLAT, INK = scene(800)
OLD = inked(FLAT, INK)
COAT = np.abs(FLAT - np.array((0.25, 0.3, 0.42))).max(2) < 0.02


def as_a_model_would(picture: np.ndarray) -> np.ndarray:
    """Never quite where it was, and with a shade of its own."""
    grain = np.random.default_rng(2).normal(0, 0.006, picture.shape)
    return np.clip(shifted(picture, 1.4, -1.1) * 0.985 + 0.008 + grain, 0, 1).astype(np.float32)


class TakingOver(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        red = FLAT.copy()
        red[COAT] = (0.7, 0.15, 0.2)
        cls.red = inked(red, INK)
        cls.night = np.clip(OLD * np.array([0.25, 0.3, 0.5], np.float32), 0, 1)

    def test_what_did_not_change_keeps_its_very_numbers(self) -> None:
        taken = take_over(OLD, as_a_model_would(self.red), "what changed")
        same = (taken.picture == OLD).all(2)
        self.assertGreater(same[~COAT].mean(), 0.75)
        self.assertGreater(same[:, 650:].mean(), 0.99)
        self.assertLess(np.abs(taken.picture - self.red)[COAT].mean(), 0.02, "the coat is red to its hem")
        self.assertLess(np.abs(taken.picture - self.red)[~COAT].mean(), 0.01, "and no edge shows around it")

    def test_another_coat_is_told_as_a_colour(self) -> None:
        self.assertEqual(told(take_over(OLD, as_a_model_would(self.red), "what changed").moved), {"text": "change.shade", "where": {"text": "change.where.bottom_middle"}})

    def test_a_picture_that_came_back_as_it_was_is_the_old_one(self) -> None:
        taken = take_over(OLD, as_a_model_would(OLD), "what changed")
        np.testing.assert_array_equal(taken.picture, OLD)
        self.assertEqual(told(taken.moved), {"text": "change.nothing"})

    def test_another_hour_is_taken_over_whole(self) -> None:
        taken = take_over(OLD, as_a_model_would(self.night), "what changed")
        self.assertLess(np.abs(taken.picture - self.night).mean(), 0.02)
        self.assertEqual(told(taken.moved), {"text": "change.shade_of_all"})

    def test_light_and_colour_leave_every_line_where_it_was(self) -> None:
        moved = as_a_model_would(self.night)
        moved[60:200, 560:760] = as_a_model_would(self.night)[60:200, 560:760][::-1]
        taken = take_over(OLD, moved, "light and colour")
        self.assertEqual(taken.moved.places, ())
        self.assertLess(taken.picture.mean(), OLD.mean() * 0.6)

    def test_a_picture_of_a_few_pixels_and_a_long_strip_come_back_too(self) -> None:
        for size in ((1, 1), (1, 300), (300, 1), (8, 8), (15, 400), (16, 1000), (64, 1536), (3000, 40)):
            old = np.random.default_rng(1).uniform(0.4, 0.6, (*size, 3)).astype(np.float32)
            shade = old + np.float32(0.01)
            new = shade.copy()
            new[: ceil(size[0] / 4) if size[0] > size[1] else None, : None if size[0] > size[1] else ceil(size[1] / 4)] = (0.9, 0.1, 0.1)
            for may in MAY:
                taken = take_over(old, new, may)
                self.assertEqual((taken.picture.shape, taken.moved.redrawn.shape), (old.shape, size))
            taken = take_over(old, new, "what changed")
            self.assertNotEqual(told(taken.moved), {"text": "change.nothing"}, size)
            np.testing.assert_allclose(taken.picture[0, 0], new[0, 0], atol=0.03)
            np.testing.assert_array_equal(taken.picture[-1, -1], old[-1, -1] if max(size) > 1 else new[0, 0])
            np.testing.assert_array_equal(take_over(old, shade, "what changed").picture, old)

    def test_a_long_strip_is_moved_back_as_well(self) -> None:
        old = np.tile(OLD[300:360], (1, 3, 1))
        red = old.copy()
        red[:, 1500:1700] = red[:, 1500:1700, ::-1] * 0.5
        taken = take_over(old, as_a_model_would(red), "what changed")
        self.assertLess(np.abs(taken.picture - red)[:, 1520:1680].mean(), 0.012)
        np.testing.assert_array_equal(taken.picture[:, :1300], old[:, :1300])

    def test_it_tells_of_a_face_first(self) -> None:
        face, other = (0.35, 0.28, 0.65, 0.6), (0.73, 0.6, 0.9, 0.73)
        without = take_over(OLD, inked(*scene(800, without="hand")), "what changed").moved
        self.assertEqual(told(without, [face])["face"], {"text": "change.face.stayed"})
        self.assertEqual(told(without, [face, other])["face"], {"text": "change.faces.some", "count": 1, "all": 2})
        self.assertEqual(told(take_over(OLD, inked(*scene(800, bend=9)), "everything").moved, [face])["face"], {"text": "change.face.in_part"})
        self.assertEqual(told(take_over(OLD, OLD[::-1], "everything").moved, [face])["face"], {"text": "change.face.drawn_anew"})
        self.assertEqual(told(take_over(OLD, self.night, "everything").moved, [face])["face"], {"text": "change.face.in_another_light"})
        for language in texts.LANGUAGES:
            self.assertNotIn("{", texts.worded(language, told(without, [face, other])))

    def test_it_says_where(self) -> None:
        without = inked(*scene(800, without="hand"))
        fact = told(take_over(OLD, as_a_model_would(without), "what changed").moved)
        self.assertEqual(fact, {"text": "change.here", "where": {"text": "change.where.bottom_right"}})
        for language in texts.LANGUAGES:
            said = texts.worded(language, fact)
            self.assertIn(texts.say(language, "change.where.bottom_right"), said)
            self.assertNotIn("{", said)


if __name__ == "__main__":
    unittest.main()
