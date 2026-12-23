import unittest

import numpy as np

from underlight.keep import skin, skin_back

CHANCE = np.random.default_rng(5)
TONES = {"dark": (28, 9, 14), "brown": (45, 14, 22), "light": (76, 11, 15), "drawn": (94, 4, 8)}
FACE = (0.2, 0.15, 0.8, 0.85)


def portrait(tone, high=360, wide=300, half_in_shadow=False):
    """A round face with grain, eyes and shirt in front of a grey wall. Gives the picture and where its skin is."""
    y, x = (np.mgrid[:high, :wide] + 0.5) / np.array([high, wide]).reshape(2, 1, 1)
    face = ((x - 0.5) / 0.3) ** 2 + ((y - 0.5) / 0.35) ** 2 < 1
    colours = np.full((high, wide, 3), (55.0, 0, 0))
    colours[y > 0.8] = (35, -20, 10)
    colours[face] = tone
    colours[face & half_in_shadow & (x > 0.5)] -= (14, 3, 5)
    for across in (0.38, 0.62):
        colours[(x - across) ** 2 + (y - 0.42) ** 2 < 0.0012] = (12, 0, 0)
    colours[..., 0] += CHANCE.normal(0, 1.5, face.shape)
    return skin.rgb(colours.astype(np.float32)), face & (colours[..., 0] > 16) & (np.abs(y - 0.42) > 0.04)


def redrawn(picture, face, by, teeth=True):
    """As a model gives it back: another shade on the skin, and a laugh."""
    colours = skin.lab(picture)
    colours[face] += np.array(by, np.float32)
    high, wide = face.shape
    if teeth:
        colours[int(0.62 * high) : int(0.68 * high), int(0.4 * wide) : int(0.6 * wide)] = (88, 0, 4)
    new = skin.rgb(colours)
    return np.where((new == picture).all(2, keepdims=True), picture, new)


def far(one, other, where):
    return np.abs(np.median(skin.lab(one)[where], 0) - np.median(skin.lab(other)[where], 0))


class SkinComesBack(unittest.TestCase):
    def test_every_skin_gets_its_own_colour_back(self):
        for name, tone in TONES.items():
            for by in ((6, 2, 1), (-7, -1, -2), (5, 7, 10)):
                if name == "drawn" and by[0] > 0:
                    by = (3, *by[1:])
                with self.subTest(name, by=by):
                    old, face = portrait(tone)
                    new = redrawn(old, face, by)
                    self.assertGreater(far(new, old, face).max(), 2)
                    self.assertLess(far(skin_back(old, new, [("face", FACE)]).picture, old, face).max(), 1.5)

    def test_light_and_shadow_come_back_each_by_its_own_way(self):
        old, face = portrait(TONES["light"], half_in_shadow=True)
        right = np.arange(face.shape[1])[None] > face.shape[1] / 2
        colours = skin.lab(old)
        colours[..., 0] += np.where(face, np.where(right, 8, 3), 0)
        back = skin_back(old, skin.rgb(colours), [("face", FACE)]).picture
        for half in (face & right, face & ~right):
            self.assertLess(far(back, old, half)[0], 1.5)

    def test_flat_colours_that_only_change_places_stay_clean(self):
        """A drawn hand in another pose has more light and less shade, in the same two colours."""
        y, x = np.mgrid[:300, :300] / 300
        hand = (x - 0.5) ** 2 + (y - 0.5) ** 2 < 0.12
        drawn = lambda edge: skin.rgb(np.where(hand[..., None], np.where(x[..., None] < edge, (91, 6, 12), (80, 12, 17)), (40, 5, -45)).astype(np.float32))
        old, new = drawn(0.4), drawn(0.55)
        np.testing.assert_array_equal(skin_back(old, new, [("hand", (0.15, 0.15, 0.85, 0.85))]).picture, new)

    def test_two_people_side_by_side_come_back_each_to_their_own(self):
        (one, face), (other, its) = portrait(TONES["dark"]), portrait(TONES["light"])
        old, left, right = np.hstack([one, other]), np.hstack([face, its * False]), np.hstack([face * False, its])
        new = redrawn(redrawn(old, left, (7, 2, 2), False), right, (-5, 3, 1), False)
        halves = [("face", (FACE[0] / 2, FACE[1], FACE[2] / 2, FACE[3])), ("face", (0.5 + FACE[0] / 2, FACE[1], 0.5 + FACE[2] / 2, FACE[3]))]
        back = skin_back(old, new, halves).picture
        for face in (left, right):
            self.assertLess(far(back, old, face).max(), 1.5)

    def test_what_did_not_change_keeps_every_number_and_teeth_stay_white(self):
        old, face = portrait(TONES["brown"])
        new = redrawn(old, face, (6, 2, 1))
        back = skin_back(old, new, [("face", FACE)]).picture
        still = (new == old).all(2)
        self.assertTrue((back[still] == old[still]).all())
        teeth = np.zeros_like(face)
        teeth[226:242, 125:175] = True
        self.assertLess(far(back, new, teeth).max(), 1)

    def test_the_white_of_a_drawn_laugh_stays_white(self):
        """Teeth lie as near to a pale drawn skin as its own shade does."""
        y, x = np.mgrid[:300, :300] / 300
        face, teeth = (x - 0.5) ** 2 + (y - 0.5) ** 2 < 0.12, (np.abs(x - 0.5) < 0.12) & (np.abs(y - 0.62) < 0.04)
        for tone, by in (((95, 3.5, 8.8), (0, -1.5, 0)), ((91, 6, 12), (3, -2, -4))):
            with self.subTest(tone):
                colours = np.where(face[..., None], tone, (40, 5, -45)).astype(np.float32)
                old = skin.rgb(colours)
                mouth = face & (y > 0.5)
                colours[mouth] += by
                colours[teeth] = (99.5, 0, 1)
                new = np.where(mouth[..., None], skin.rgb(colours), old)
                back = skin_back(old, new, [("face", (0.15, 0.15, 0.85, 0.85))]).picture
                self.assertLess(far(back, old, face & ~teeth).max(), 1)
                self.assertLess(far(back, new, teeth).max(), 0.5)

    def test_what_was_asked_for_on_the_skin_stays_and_the_skin_beside_it_comes_back(self):
        old, face = portrait(TONES["light"])
        y, x = (np.mgrid[:360, :300] + 0.5) / np.array([360, 300]).reshape(2, 1, 1)
        cheeks = sum(np.exp(-(((x - across) / 0.07) ** 2) - ((y - 0.57) / 0.05) ** 2) for across in (0.35, 0.65))
        lips = np.exp(-(((x - 0.5) / 0.1) ** 4) - ((y - 0.66) / 0.03) ** 4)
        for name, where, by in (("blush", cheeks, (-3, 16, 4)), ("lipstick", lips, (-12, 26, 10))):
            for drift in ((0, 0, 0), (5, 1, 2)):
                with self.subTest(name, drift=drift):
                    colours = skin.lab(old)
                    colours[face] += drift
                    without = colours.copy()
                    colours += where[..., None] * np.array(by, np.float32)
                    new = np.where((face & (np.abs(colours - skin.lab(old)).max(2) > 0.5))[..., None], skin.rgb(colours), old)
                    back = skin_back(old, new, [("face", FACE)], beside=True).picture
                    its = face & (where > 0.6)
                    asked = np.median((colours - without)[its], 0)
                    self.assertGreater(np.median((skin.lab(back) - skin.lab(old))[its], 0)[1], 0.8 * asked[1])
                    self.assertLess(far(back, old, face & (where < 0.02)).max(), 1.5)

    def test_a_shift_too_large_for_a_mistake_stays(self):
        old, face = portrait(TONES["light"])
        for by, most in (((-25, 0, 0), 16), ((-10, 0, 0), 8), ((0, 9, 12), 8)):
            new = redrawn(old, face, by)
            np.testing.assert_array_equal(skin_back(old, new, [("face", FACE)], most).picture, new)

    def test_hair_that_got_another_colour_keeps_it(self):
        old, face = portrait(TONES["light"])
        colours = skin.lab(old)
        colours[:50] = (50, 22, 30)
        old = skin.rgb(colours)
        colours[:50] = (18, 3, 4)
        colours[face] += (5, 0, 0)
        new = skin.rgb(colours)
        hair = np.zeros_like(face)
        hair[:45] = True
        self.assertLess(far(skin_back(old, new, [("face", FACE)]).picture, new, hair).max(), 1)


if __name__ == "__main__":
    unittest.main()
