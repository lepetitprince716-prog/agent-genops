import unittest

import numpy as np
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter

from underlight.keep import skin, skin_back

CHANCE = np.random.default_rng(5)
TONES = {"dark": (28, 9, 14), "brown": (45, 14, 22), "light": (76, 11, 15), "drawn": (94, 4, 8)}
FACE = (0.2, 0.15, 0.8, 0.85)


def portrait(tone, high=360, wide=300, half_in_shadow=False, shaded=False):
    """A round face with grain, eyes and shirt in front of a grey wall. Gives the picture and where its skin is."""
    y, x = (np.mgrid[:high, :wide] + 0.5) / np.array([high, wide]).reshape(2, 1, 1)
    face = ((x - 0.5) / 0.3) ** 2 + ((y - 0.5) / 0.35) ** 2 < 1
    colours = np.full((high, wide, 3), (55.0, 0, 0))
    colours[y > 0.8] = (35, -20, 10)
    colours[face] = tone
    colours[face & half_in_shadow & (x > 0.5)] -= (14, 3, 5)
    colours[..., 0] += face * shaded * 40 * (0.5 - x)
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


def unevenness(back, new, where, wide):
    """The largest change of the shift in lightness within a tenth of the width of the face."""
    shift = (skin.lab(back) - skin.lab(new))[..., 0]
    calm = gaussian_filter(np.where(where, shift, 0), 1) / np.maximum(gaussian_filter(where.astype(float), 1), 1e-6)
    size = round(wide / 10) | 1
    most, least = maximum_filter(np.where(where, calm, -99), size), minimum_filter(np.where(where, calm, 99), size)
    return (most - least)[where].max()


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

    def test_light_and_shadow_come_back_together(self):
        """A model that lightens a face moves its shadow less than its light."""
        old, face = portrait(TONES["light"], half_in_shadow=True)
        right = np.arange(face.shape[1])[None] > face.shape[1] / 2
        colours = skin.lab(old)
        colours[..., 0] += np.where(face, np.where(right, 5, 6), 0)
        back = skin_back(old, skin.rgb(colours), [("face", FACE)]).picture
        for half in (face & right, face & ~right):
            self.assertLess(far(back, old, half)[0], 1.5)

    def test_a_dark_face_that_opens_its_mouth_is_moved_evenly(self):
        """The chin of a closed mouth lies in shade, a laugh brings it into the light. That is no mistake of the model."""
        high, wide = 720, 600
        y, x = (np.mgrid[:high, :wide] + 0.5) / np.array([high, wide]).reshape(2, 1, 1)
        face = ((x - 0.5) / 0.3) ** 2 + ((y - 0.5) / 0.35) ** 2 < 1
        blot = lambda across, down, broad, tall: np.exp(-(((x - across) / broad) ** 2) - ((y - down) / tall) ** 2)
        chin, cheeks = blot(0.5, 0.75, 0.13, 0.07), blot(0.35, 0.52, 0.07, 0.05) + blot(0.65, 0.52, 0.07, 0.05)
        folds = blot(0.36, 0.64, 0.012, 0.06) + blot(0.64, 0.64, 0.012, 0.06)
        teeth = ((x - 0.5) / 0.11) ** 2 + ((y - 0.65) / 0.03) ** 2 < 1
        grain = CHANCE.normal(0, 0.6, face.shape)
        colours = np.full((high, wide, 3), (85.0, 0, 2))
        colours[face] = (15, 6, 7)
        colours[..., 0] += np.where(face, grain - 6 * chin, 0)
        old = skin.rgb(colours.astype(np.float32))
        colours[..., 0] += np.where(face, 8 * chin + 7 * cheeks - 8 * folds, 0)
        asked = np.maximum(colours, (2, -128, -128))
        asked[teeth] = (80, 0, 8)
        drawn = asked + np.where((face & ~teeth)[..., None], (4, 1, 1), 0)
        new = np.where(face[..., None], skin.rgb(drawn.astype(np.float32)), old)
        by_chance = CHANCE.random(face.shape) < 0.0004
        new[by_chance] = old[by_chance]
        back = skin_back(old, new, [("face", FACE)]).picture
        its = ((x - 0.5) / 0.26) ** 2 + ((y - 0.5) / 0.31) ** 2 < 1
        its &= ~((np.abs(x - 0.5) < 0.13) & (np.abs(y - 0.65) < 0.05))
        self.assertLess(unevenness(back, new, its & (folds < 0.02), 0.6 * wide), 0.1 * 15)
        self.assertLess(far(back, old, its)[0], 1.5)
        self.assertLess(far(back, skin.rgb(asked.astype(np.float32)), its & (chin > 0.6))[0], 1.5)
        self.assertLess(far(back, new, teeth).max(), 1)

    def test_the_lit_side_of_a_face_moves_with_the_rest(self):
        """Its light has little colour, and is no tooth."""
        old, face = portrait(TONES["brown"])
        x = (np.arange(face.shape[1]) + 0.5) / face.shape[1]
        colours = skin.lab(old)
        lit = np.clip((x - 0.55) / 0.12, 0, 1)[None, :, None]
        colours = np.where(face[..., None], colours + lit * np.array((28, -6, -8)), colours).astype(np.float32)
        old = skin.rgb(colours)
        new = redrawn(old, face, (8, 2, 2), False)
        back = skin_back(old, new, [("face", FACE)]).picture
        for side in (face & (x < 0.5), face & (x > 0.7)):
            self.assertLess(far(back, old, side)[0], 2)

    def test_a_neck_below_a_face_that_stayed_gets_no_edge(self):
        """A new collar throws light on the neck, most of it far from the face."""
        high, wide = 720, 600
        y, x = (np.mgrid[:high, :wide] + 0.5) / np.array([high, wide]).reshape(2, 1, 1)
        face = ((x - 0.5) / 0.2) ** 2 + ((y - 0.35) / 0.25) ** 2 < 1
        neck = (np.abs(x - 0.5) < 0.14) & (y > 0.35)
        colours = np.full((high, wide, 3), (85.0, 0, 2))
        colours[face | neck] = (50, 12, 16)
        colours[..., 0] += np.where(face | neck, CHANCE.normal(0, 0.6, face.shape), 0)
        old = skin.rgb(colours.astype(np.float32))
        colours[..., 0] += np.where(neck, 10 * np.clip((y - 0.61) / 0.12, 0, 1), 0)
        new = np.where((neck & ~face & (y > 0.61))[..., None], skin.rgb(colours.astype(np.float32)), old)
        back = skin_back(old, new, [("face", (0.3, 0.1, 0.7, 0.6))]).picture
        its = (np.abs(x - 0.5) < 0.12) & (y > 0.5)
        self.assertLess(unevenness(back, new, its, 0.4 * wide), 0.1 * 50)
        self.assertLess(unevenness(back, old, its, 0.4 * wide), 0.1 * 50)
        self.assertLess(far(back, old, its & (y > 0.61))[0], 1.5)

    def test_a_hand_in_the_light_is_not_measured_on_the_shade_behind_it(self):
        """A chin in a hand: more of the shaded neck than of the hand lies in its place, and a bright coat colours the shade most."""
        old, face = portrait((62, 14, 19), shaded=True)
        y, x = (np.mgrid[:360, :300] + 0.5) / np.array([360, 300]).reshape(2, 1, 1)
        shade, hand = (np.abs(x - 0.25) < 0.2) & (y > 0.75), (np.abs(x - 0.3) < 0.06) & (np.abs(y - 0.88) < 0.07)
        colours = skin.lab(old)
        colours[shade] = (36, 14, 16)
        colours[hand] = (74, 12, 17)
        colours[..., 0] += CHANCE.normal(0, 1.5, face.shape)
        old = skin.rgb(colours)
        colours[face & ~shade] += (5, 3, 10)
        colours[shade & ~hand] += (8, 6, 19)
        colours[hand] += (5, 3, 8)
        back = skin_back(old, skin.rgb(colours), [("hand", (0.15, 0.76, 0.45, 1)), ("face", FACE)]).picture
        self.assertLess(far(back, old, hand).max(), 2)

    def test_the_glow_of_a_bright_coat_gets_no_edge(self):
        """The glow is what the model drew. Skin beside it that alone came back would make a stripe of it."""
        old, face = portrait((62, 14, 19), shaded=True)
        y = (np.arange(face.shape[0]) + 0.5)[:, None] / face.shape[0]
        colours = skin.lab(old)
        colours += np.where(face[..., None], (5, 3, 11), 0) + (face * np.clip((y - 0.62) / 0.12, 0, 1))[..., None] * np.array((2, 3, 24), np.float32)
        new = skin.rgb(colours.astype(np.float32))
        by = skin.lab(skin_back(old, new, [("face", FACE)]).picture) - skin.lab(new)
        self.assertLess(np.median(by[face & (y < 0.6)], 0)[2], -9)
        self.assertLess(np.median(by[face & (y > 0.75)], 0)[2], -8)

    def test_a_blush_does_not_turn_the_brow_green(self):
        old, face = portrait(TONES["brown"], shaded=True)
        y, x = (np.mgrid[:360, :300] + 0.5) / np.array([360, 300]).reshape(2, 1, 1)
        cheeks = face & (np.abs(y - 0.57) < 0.1) & (np.abs(x - 0.5) > 0.03)
        colours = skin.lab(old)
        colours[face] += (4, 1, 0) + CHANCE.normal(0, 3, (face.sum(), 3)).astype(np.float32) * (0, 1, 1)
        colours[cheeks] += (0, 14, 3)
        back = skin_back(old, skin.rgb(colours.astype(np.float32)), [("face", FACE)]).picture
        self.assertLess(far(back, old, face & (y < 0.4)).max(), 1)

    def test_a_bright_spot_on_the_brow_is_no_tooth(self):
        old, face = portrait(TONES["brown"], shaded=True)
        y, x = (np.mgrid[:360, :300] + 0.5) / np.array([360, 300]).reshape(2, 1, 1)
        spot = np.exp(-(((x - 0.58) / 0.1) ** 2) - ((y - 0.27) / 0.05) ** 2)[..., None]
        colours = skin.lab(old) + np.where(face[..., None], spot * np.array((34, -8, -10)), 0)
        old = skin.rgb(colours.astype(np.float32))
        colours += np.where(face[..., None], (10, 6, 6) - spot * np.array((0, 7, 10)), 0)
        new = skin.rgb(colours.astype(np.float32))
        by = skin.lab(skin_back(old, new, [("face", FACE)]).picture) - skin.lab(new)
        self.assertLess(np.median(by[face & (spot[..., 0] > 0.8)], 0)[0], -8)

    def test_freckles_do_not_glow_when_a_pale_face_gets_its_colour_back(self):
        old, face = portrait((61, 15, 16), shaded=True)
        colours = skin.lab(old)
        colours[face] += (14, -7, -10)
        freckles = face & (gaussian_filter(CHANCE.normal(0, 1, face.shape), 1.5) > 0.3)
        colours[freckles] += (-10, 8, 12)
        new = skin.rgb(colours)
        back = skin_back(old, new, [("face", FACE)]).picture
        self.assertLess(far(back, old, face & ~maximum_filter(freckles, 3)).max(), 2)
        self.assertLess(far(back, new, minimum_filter(freckles, 3))[2], 6)

    def test_a_drawn_scarf_below_the_chin_keeps_its_colour(self):
        y, x = np.mgrid[:200, :200] / 200
        face = ((x - 0.5) / 0.13) ** 2 + ((y - 0.45) / 0.14) ** 2 < 1
        scarf = (y > 0.55) & (y < 0.7) & (np.abs(x - 0.5) < 0.25)
        colours = np.full((200, 200, 3), (30.0, 5, -40))
        colours[face], colours[scarf] = (96, 0, 13), (92, 1, 21)
        old = skin.rgb(colours.astype(np.float32))
        colours[face & ~scarf] += (-5, 4, 11)
        colours += np.where(np.hypot(x - 0.5, y - 0.45)[..., None] < 0.22, (0.4, 0, 0), 0)
        new = skin.rgb(colours.astype(np.float32))
        back = skin_back(old, new, [("face", (0.37, 0.31, 0.63, 0.59))]).picture
        self.assertLess(far(back, old, face & (y < 0.52)).max(), 1.5)
        self.assertLess(np.abs(skin.lab(back) - skin.lab(new))[scarf & (y > 0.57)].max(), 1.5)

    def test_a_drawn_laugh_on_a_face_that_stayed_is_left_alone(self):
        y, x = np.mgrid[:300, :300] / 300
        face, teeth = (x - 0.5) ** 2 + (y - 0.5) ** 2 < 0.12, (np.abs(x - 0.5) < 0.13) & (np.abs(y - 0.62) < 0.05)
        colours = np.where(face[..., None], (95, 3.5, 8.8), (40, 5, -45)).astype(np.float32)
        old = skin.rgb(colours)
        colours[teeth] = (98.5, 1, 2.5)
        new = np.where(teeth[..., None], skin.rgb(colours), old)
        np.testing.assert_array_equal(skin_back(old, new, [("face", (0.15, 0.15, 0.85, 0.85))]).picture, new)

    def test_the_shadow_of_a_new_hat_stays(self):
        old, face = portrait(TONES["light"])
        y = (np.arange(face.shape[0]) + 0.5)[:, None] / face.shape[0]
        colours = skin.lab(old)
        colours[..., 0] -= np.where(face, 24 * np.clip((0.36 - y) / 0.08, 0, 1), 0)
        colours[(y < 0.22)[:, 0]] = (30, -12, 8)
        new = np.where((y < 0.36)[..., None], skin.rgb(colours), old)
        np.testing.assert_array_equal(skin_back(old, new, [("face", FACE)]).picture, new)

    def test_flat_colours_that_only_change_places_stay_clean(self):
        """A drawn hand in another pose has more light and less shade, in the same two colours."""
        y, x = np.mgrid[:300, :300] / 300
        hand = (x - 0.5) ** 2 + (y - 0.5) ** 2 < 0.12
        drawn = lambda edge: skin.rgb(np.where(hand[..., None], np.where(x[..., None] < edge, (91, 6, 12), (80, 12, 17)), (40, 5, -45)).astype(np.float32))
        old, new = drawn(0.4), drawn(0.55)
        np.testing.assert_array_equal(skin_back(old, new, [("hand", (0.15, 0.15, 0.85, 0.85))]).picture, new)

    def test_a_drawn_hand_with_soft_edges_that_turns_stays_clean(self):
        y, x = np.mgrid[:300, :300] / 300
        hand = (x - 0.5) ** 2 + (y - 0.5) ** 2 < 0.12
        grain = CHANCE.normal(0, 0.6, hand.shape)

        def drawn(side):
            light = np.clip((side - x) / 0.2 + 0.5, 0, 1)[..., None]
            colours = np.where(hand[..., None], light * np.array((92, 5, 12)) + (1 - light) * np.array((80, 11, 17)), (40, 5, -45))
            colours[..., 0] += np.where(hand, grain, 0)
            return skin.rgb(colours.astype(np.float32))

        old, new = drawn(0.4), drawn(0.65)
        back = skin_back(old, new, [("hand", (0.15, 0.15, 0.85, 0.85))]).picture
        for part in (hand & (x < 0.5), hand & (x > 0.8)):
            self.assertLess(far(back, new, part).max(), 2)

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
