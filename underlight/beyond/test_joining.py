import unittest

import numpy as np

try:
    from underlight.beyond import joining
except ImportError as error:
    raise unittest.SkipTest(f"needs scipy: {error}") from None

HEIGHT, WIDTH, OLD = 256, 384, 160


def sky(shift=0.0):
    """Lighter towards the right, the way the old picture goes on."""
    return np.repeat(np.linspace(0.3, 0.6, WIDTH, dtype=np.float32)[None, :, None], HEIGHT, 0).repeat(3, 2) + np.float32(shift)


NEW = np.zeros((HEIGHT, WIDTH), bool)
NEW[:, OLD:] = True


def mirrored(picture):
    known = picture.copy()
    known[:, OLD:] = np.pad(picture[:, :OLD], ((0, 0), (0, WIDTH - OLD), (0, 0)), mode="symmetric")[:, OLD:]
    return known


class Ring(unittest.TestCase):
    def test_a_shade_of_the_model_leaves_no_step_in_a_flat_sky(self):
        known, drawn = mirrored(sky()), sky(0.03)
        joined = drawn + joining.ring(known, drawn, NEW)
        self.assertGreater(abs(drawn[128, OLD] - sky()[128, OLD]).max(), 0.02)
        self.assertLess(abs(joined - sky())[NEW].max(), 1.5 / 255)

    def test_a_thing_that_begins_at_the_edge_keeps_its_colour(self):
        known, drawn = mirrored(sky()), sky()
        drawn[100:140, OLD:] = (0.9, 0.1, 0.1)
        joined = drawn + joining.ring(known, drawn, NEW)
        self.assertLess(abs(joined - drawn)[110:130, OLD + 20 :].max(), 0.03)

    def test_a_thing_at_the_edge_of_the_old_picture_is_not_mirrored_into_the_new(self):
        old = sky()
        old[:, OLD - 10 : OLD - 6] = 0
        joined = sky() + joining.ring(mirrored(old), sky(), NEW)
        self.assertLess(np.ptp(joined[128, OLD : OLD + 20].mean(1)), 0.12)


class Tile(unittest.TestCase):
    def test_the_second_pass_keeps_the_light_and_brings_its_own_lines(self):
        rough, drawn = sky(), sky(0.05)
        drawn[:, 200] = 0
        kept = drawn + joining.tile(rough, drawn)
        self.assertLess(abs(kept - rough)[:, 240:].max(), 1.5 / 255)
        self.assertLess(kept[128, 200].max(), 0.1)


if __name__ == "__main__":
    unittest.main()
