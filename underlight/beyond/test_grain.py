import unittest

import numpy as np

from underlight.beyond import grain
from underlight.circle.area import Box

CHANCE = np.random.default_rng(2)
OLD = Box(0, 0, 320, 320)
NEW = np.ones((320, 640), bool)
NEW[OLD.rows] = False


def paper(strength, coarse=0):
    """A slow change of colour, with grain on its left half only."""
    picture = np.linspace(0.4, 0.6, 640, dtype=np.float32)[None, :, None] * np.ones((320, 1, 3), np.float32)
    noise = CHANCE.standard_normal((320, 640, 1)).astype(np.float32)
    noise = grain._smooth(noise, coarse) if coarse else noise
    return picture + np.where(NEW[..., None], 0, noise / noise.std() * strength)


def fine(part):
    return part - grain._smooth(part, 1)


class Grain(unittest.TestCase):
    def test_the_new_part_gets_as_much_as_the_old_one_has_and_as_coarse(self):
        for coarse in (0, 1):
            before = paper(0.03, coarse)
            after = grain.carried_on(before, NEW, OLD)
            old, new = after[8:-8, 8:312], after[8:-8, 328:632]
            np.testing.assert_array_equal(after[~NEW], before[~NEW])
            self.assertAlmostEqual(fine(new).std() / fine(old).std(), 1, delta=0.15)
            along = [np.mean(fine(part)[:, 1:] * fine(part)[:, :-1]) / np.var(fine(part)) for part in (old, new)]
            self.assertAlmostEqual(*along, delta=0.12)

    def test_a_clean_picture_stays_clean(self):
        before = paper(0.001)
        self.assertIs(grain.carried_on(before, NEW, OLD), before)

    def test_what_has_its_grain_already_gets_no_more(self):
        before = paper(0.0) + CHANCE.standard_normal((320, 640, 1)).astype(np.float32) * 0.03
        self.assertIs(grain.carried_on(before, NEW, OLD), before)


if __name__ == "__main__":
    unittest.main()
