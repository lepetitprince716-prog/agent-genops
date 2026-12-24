from __future__ import annotations

import io
import unittest

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import affine_transform, gaussian_filter

from underlight.keep import align, carry_light, centreline, drift, keep_lines, moved, settle

INK = (0.14, 0.1, 0.16)
SKIN, HAIR, COAT, WALL = (0.98, 0.86, 0.78), (0.9, 0.55, 0.3), (0.25, 0.3, 0.42), (0.75, 0.85, 0.9)


def scene(size: int = 640, line: float = 3.0, without: str = "", extra: bool = False, bend: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """A small character on a wall: flat colours and ink coverage."""
    over = 3
    unit = size * over / 640
    colour = Image.new("RGB", (size * over, size * over), tuple(round(255 * c) for c in WALL))
    ink = Image.new("L", colour.size, 0)
    paint, pen = ImageDraw.Draw(colour), ImageDraw.Draw(ink)
    width = round(line * unit)

    def shape(points: np.ndarray, fill: tuple[float, float, float] | None) -> None:
        path = [tuple(p) for p in points * unit]
        if fill is not None:
            paint.polygon(path, fill=tuple(round(255 * c) for c in fill))
            path.append(path[0])
        pen.line(path, fill=255, width=width, joint="curve")

    def oval(x: float, y: float, rx: float, ry: float) -> np.ndarray:
        t = np.linspace(0, 2 * np.pi, 90, endpoint=False)
        return np.stack([x + rx * np.cos(t), y + ry * np.sin(t)], axis=1)

    shape(np.array([[180, 610], [220, 400], [420, 400], [470, 610]], float), COAT)
    shape(oval(320, 250, 140, 150), HAIR)
    shape(oval(320 + bend, 280, 95 - bend, 100), SKIN)
    for x in (285, 355):
        shape(oval(x + bend, 270 - bend, 16, 10 + bend / 3), (1.0, 1.0, 1.0))
    shape(np.array([[295 + bend, 335], [320, 342 + bend], [345, 335]], float), None)
    if without != "hand":
        shape(oval(520, 430, 38, 30), SKIN)
        for x in (505, 520, 535):
            shape(np.array([[x, 410], [x + 3, 440]], float), None)
    for x in (60, 110, 560):
        shape(np.array([[x, 40], [x + 12, 330]], float), None)
    if extra:
        shape(np.array([[60, 420], [90, 470], [140, 430], [120, 520]], float), None)
    small = (size, size)
    flat = np.asarray(colour.resize(small, Image.Resampling.BOX), np.float32) / 255
    return flat, np.asarray(ink.resize(small, Image.Resampling.BOX), np.float32) / 255


def inked(flat: np.ndarray, ink: np.ndarray) -> np.ndarray:
    return flat * (1 - ink[..., None]) + np.array(INK, np.float32) * ink[..., None]


def rgba(ink: np.ndarray) -> np.ndarray:
    return np.dstack([np.broadcast_to(np.array(INK, np.float32), (*ink.shape, 3)), ink])


def shifted(picture: np.ndarray, dx: float, dy: float, scale: float = 1.0) -> np.ndarray:
    centre = (np.array(picture.shape[:2]) - 1) / 2
    start = centre - (centre + np.array([dy, dx])) / scale
    layers = [affine_transform(picture[..., c], (1 / scale, 1 / scale), start, order=3, mode="nearest") for c in range(3)]
    return np.clip(np.stack(layers, axis=-1), 0, 1).astype(np.float32)


def squeezed(picture: np.ndarray, quality: int = 85) -> np.ndarray:
    store = io.BytesIO()
    Image.fromarray(np.uint8(np.clip(picture, 0, 1) * 255 + 0.5)).save(store, "JPEG", quality=quality)
    return np.asarray(Image.open(store).convert("RGB"), np.float32) / 255


def relit(picture: np.ndarray) -> np.ndarray:
    across = np.linspace(0, 1, picture.shape[1])[None, :]
    light = np.stack([1.0 - 0.5 * across, 0.8 - 0.35 * across, 0.55 + 0.2 * across], axis=-1)
    return np.clip(picture * light, 0, 1).astype(np.float32)


def detail(picture: np.ndarray) -> np.ndarray:
    return picture - gaussian_filter(picture, (3, 3, 0))


class AlignTest(unittest.TestCase):
    def test_recovers_shift_and_scale_under_new_light(self) -> None:
        for size in (512, 1024):
            picture = inked(*scene(size))
            fit = align(picture, squeezed(shifted(relit(picture), 1.7, -2.3, 1.004)))
            self.assertAlmostEqual(fit.dx, 1.7, delta=0.15)
            self.assertAlmostEqual(fit.dy, -2.3, delta=0.15)
            self.assertAlmostEqual(fit.scale, 1.004, delta=0.0005)
            self.assertTrue(fit.trusted)

    def test_settle_brings_the_picture_back(self) -> None:
        picture = inked(*scene())
        moved = shifted(picture, 1.7, -2.3, 1.004)
        back = settle(moved, align(picture, moved), picture.shape[:2])
        inner = np.s_[12:-12, 12:-12]
        before = np.abs(moved - picture)[inner].mean()
        self.assertLess(np.abs(back - picture)[inner].mean(), before / 5)

    def test_accepts_another_resolution(self) -> None:
        picture = inked(*scene(800))
        fit = align(picture, inked(*scene(640)))
        self.assertLess(max(abs(fit.dx), abs(fit.dy)), 0.15)
        self.assertEqual(settle(inked(*scene(640)), fit, (800, 800)).shape, picture.shape)

    def test_finds_the_shift_of_a_long_narrow_strip(self) -> None:
        strip = gaussian_filter(np.random.default_rng(2).random((1600, 64, 3)), (3, 3, 0)).astype(np.float32)
        strip = (strip - strip.min()) / np.ptp(strip)
        for picture in (strip, strip.transpose(1, 0, 2)):
            fit = align(picture, shifted(picture, 1.7, -2.3, 1.002))
            self.assertAlmostEqual(fit.dx, 1.7, delta=0.15)
            self.assertAlmostEqual(fit.dy, -2.3, delta=0.15)
            self.assertTrue(fit.trusted)

    def test_does_not_trust_strangers_or_blanks(self) -> None:
        picture = inked(*scene())
        noise = gaussian_filter(np.random.default_rng(1).random((640, 640, 3)), (4, 4, 0)).astype(np.float32)
        self.assertFalse(align(picture, noise).trusted)
        self.assertEqual(align(picture, np.full_like(picture, 0.5)).score, 0.0)


class LightTest(unittest.TestCase):
    def setUp(self) -> None:
        self.flat, self.ink = scene()
        self.picture = inked(self.flat, self.ink)

    def test_strength_zero_is_exact(self) -> None:
        self.assertTrue(np.array_equal(carry_light(self.picture, relit(self.picture), strength=0.0), self.picture))

    def test_takes_the_light_and_keeps_the_detail(self) -> None:
        target = relit(self.picture)
        thicker = relit(inked(self.flat, np.clip(gaussian_filter(self.ink, 1.2) * 2, 0, 1)))
        result = carry_light(self.picture, squeezed(thicker))
        clear = gaussian_filter(self.ink, 4) < 0.01
        self.assertLess(np.abs(result - target)[clear].mean(), 0.15 * np.abs(self.picture - target)[clear].mean())
        self.assertGreater(np.corrcoef(detail(result).ravel(), detail(self.picture).ravel())[0, 1], 0.98)

    def test_ignores_details_the_model_invented(self) -> None:
        marked = self.picture.copy()
        marked[500:503, 40:150] = 0.0
        self.assertLess(np.abs(carry_light(self.picture, marked) - self.picture)[480:520, 40:150].max(), 0.03)

    def test_no_halo_across_a_silhouette(self) -> None:
        original = np.full((400, 400, 3), 0.3, np.float32)
        original[:, 200:] = 0.7
        lamp = original.copy()
        lamp[:, 200:] *= 0.5
        matte = np.zeros((400, 400), np.float32)
        matte[:, 200:] = 1.0
        for cover in (None, matte):
            result = carry_light(original, lamp, matte=cover)
            self.assertLess(np.abs(result[:, :197] - 0.3).max(), 4 / 255)
            self.assertLess(np.abs(result[:, 203:] - 0.35).max(), 6 / 255)

    def test_matte_separates_equal_tones(self) -> None:
        original = np.full((400, 400, 3), 0.4, np.float32)
        lamp = original.copy()
        lamp[:, 200:] = 0.7
        matte = np.zeros((400, 400), np.float32)
        matte[:, 200:] = 1.0
        result = carry_light(original, lamp, matte=matte)
        self.assertLess(np.abs(result[:, :199] - 0.4).max(), 4 / 255)
        self.assertGreater(result[:, 201:].min(), 0.65)

    def test_black_stays_black_and_white_is_not_burnt(self) -> None:
        ramp = np.repeat(np.linspace(0, 1, 512, dtype=np.float32)[None, :, None], 64, axis=0).repeat(3, axis=2)
        result = carry_light(ramp, np.clip(ramp * 1.5, 0, 1), softness=0.05)
        self.assertEqual(float(result[:, 0].max()), 0.0)
        self.assertGreater(float(result[:, 256].mean()), 0.6)
        self.assertGreater(float(np.diff(result[32, :, 0]).min()), 0.0)


class KeepLinesTest(unittest.TestCase):
    def two_colours(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        left, right = np.array([0.95, 0.7, 0.5], np.float32), np.array([0.4, 0.6, 0.9], np.float32)
        x = np.arange(600)
        coloured = np.where((x < 303)[None, :, None], left, right).repeat(400, axis=0)
        coloured[:, 300:306] = 0.1
        ink = np.zeros((400, 600), np.float32)
        ink[:, 298:301] = 1.0
        return left, right, squeezed(coloured, 92), ink

    def test_no_ridge_and_no_smear_between_two_colours(self) -> None:
        left, right, coloured, ink = self.two_colours()
        kept = keep_lines(rgba(ink), coloured)
        self.assertLess(np.abs(kept.under[20:-20, :299] - left).max(), 0.04)
        self.assertLess(np.abs(kept.under[20:-20, 300:] - right).max(), 0.04)

    def test_original_lines_are_on_top_unchanged(self) -> None:
        _, _, coloured, ink = self.two_colours()
        merged = keep_lines(rgba(ink), coloured).merged
        np.testing.assert_allclose(merged[:, 298:301], np.broadcast_to(INK, (400, 3, 3)), atol=1e-6)

    def test_far_colours_are_untouched(self) -> None:
        _, _, coloured, ink = self.two_colours()
        under = keep_lines(rgba(ink), coloured).under
        self.assertTrue(np.array_equal(under[:, :270], coloured[:, :270]))
        self.assertTrue(np.array_equal(under[:, 330:], coloured[:, 330:]))

    def test_small_enclosed_colours_survive(self) -> None:
        flat, ink = scene(900)
        _, thick = scene(900, line=4.5)
        under = keep_lines(rgba(ink), squeezed(shifted(inked(flat, thick), 1.4, -1.0))).under
        clear = gaussian_filter(ink, 2) < 0.01
        self.assertLess(np.abs(under - flat)[clear].mean(), 0.01)
        eye = under[375:384, 395:407]
        self.assertGreater(float(eye.min()), 0.9)

    def test_empty_lines_change_nothing(self) -> None:
        _, _, coloured, ink = self.two_colours()
        self.assertTrue(np.array_equal(keep_lines(rgba(ink * 0), coloured).merged, coloured))


class CentrelineTest(unittest.TestCase):
    def test_a_bar_becomes_a_line_whichever_way_its_mask_lies_in_memory(self) -> None:
        bar = np.zeros((40, 60), bool)
        bar[10:21, 5:55] = True
        for mask in (bar, bar.T, np.asfortranarray(bar), bar[::-1, ::-1]):
            middle = centreline(mask)
            self.assertFalse((middle & ~mask).any())
            self.assertGreater(middle.sum(), 35)
            self.assertEqual(min(middle.sum(0).max(), middle.sum(1).max()), 1)


class DriftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.flat, cls.ink = scene(800)
        cls.clean = inked(cls.flat, cls.ink)

    def score(self, picture: np.ndarray) -> float:
        return drift(self.ink, picture).score

    def test_ranks_clean_shifted_redrawn(self) -> None:
        clean = self.score(squeezed(relit(self.clean)))
        nudged = self.score(shifted(self.clean, 1.7, -1.3))
        pushed = self.score(shifted(self.clean, 3.0, -2.5))
        redrawn = self.score(self.clean[:, ::-1])
        self.assertLess(clean, 0.15)
        self.assertLess(clean + 0.1, nudged)
        self.assertLess(nudged + 0.1, pushed)
        self.assertLess(pushed, redrawn)
        self.assertGreater(redrawn, 0.8)

    def covers(self, box: tuple[int, int, int, int], x: float, y: float) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def test_names_a_missing_hand(self) -> None:
        found = drift(rgba(self.ink), inked(*scene(800, without="hand")))
        self.assertFalse(found.acceptable)
        self.assertEqual(found.worst[0].reason, "line missing")
        self.assertTrue(self.covers(found.worst[0].box, 650, 537))

    def test_names_a_new_line(self) -> None:
        found = drift(self.ink, inked(*scene(800, extra=True)))
        self.assertFalse(found.acceptable)
        self.assertEqual({spot.reason for spot in found.worst}, {"new line"})
        self.assertTrue(all(spot.box[2] < 230 and spot.box[1] > 480 for spot in found.worst))

    def test_rejects_a_bent_face(self) -> None:
        found = drift(self.ink, inked(*scene(800, bend=9)))
        self.assertFalse(found.acceptable)
        self.assertIn(found.worst[0].reason, ("moved", "redrawn"))
        self.assertEqual(found.map.shape, self.ink.shape)

    def test_kept_lines_pass(self) -> None:
        repaint = squeezed(shifted(self.clean, 2.5, 2.0))
        self.assertLess(self.score(keep_lines(rgba(self.ink), repaint).merged), 0.1)


    def test_sees_as_well_at_night_as_by_day(self) -> None:
        def at_night(picture: np.ndarray) -> np.ndarray:
            return np.round(np.clip(picture * 0.12 * np.array([0.5, 0.7, 1.2]), 0, 1) * 255).astype(np.float32) / 255

        self.assertLess(self.score(at_night(self.clean)), 0.1)
        found = drift(self.ink, at_night(inked(*scene(800, without="hand"))))
        self.assertFalse(found.acceptable)
        self.assertTrue(self.covers(found.worst[0].box, 650, 537))
        self.assertFalse(drift(self.ink, at_night(inked(*scene(800, extra=True)))).acceptable)
        self.assertFalse(drift(self.ink, np.zeros_like(self.clean)).acceptable, "nothing can be seen any more")


class MovedTest(unittest.TestCase):
    HAND, FACE, COAT = (0.73, 0.6, 0.9, 0.73), (0.35, 0.28, 0.65, 0.6), (0.36, 0.72, 0.68, 0.94)

    @classmethod
    def setUpClass(cls) -> None:
        cls.flat, cls.ink = scene(800)
        cls.clean = inked(cls.flat, cls.ink)

    def test_the_same_picture_a_little_off_has_not_moved(self) -> None:
        for name, after in {"itself": self.clean, "saved again": squeezed(self.clean), "nudged": shifted(self.clean, 1.7, -1.3)}.items():
            found = moved(self.clean, after)
            self.assertEqual(found.places, (), name)
            self.assertLess((found.recoloured > 0.5).mean(), 0.01, name)

    def test_night_is_another_light_and_not_another_drawing(self) -> None:
        night = np.clip(self.clean * np.array([0.08, 0.1, 0.2], np.float32), 0, 1)
        found = moved(self.clean, night)
        self.assertLess((found.redrawn > 0.5).mean(), 0.02)
        self.assertGreater((found.recoloured > 0.5).mean(), 0.9)
        back = moved(night, self.clean)
        self.assertLess((back.redrawn > 0.5).mean(), 0.02)

    def test_says_where_a_hand_went_missing_by_day_and_at_night(self) -> None:
        without = inked(*scene(800, without="hand"))
        for light in (1.0, 0.1):
            found = moved(self.clean, without * light)
            self.assertGreater(found.within(self.HAND)[0], 0.5)
            self.assertLess(found.within(self.FACE)[0], 0.05)
            left, top, right, bottom = found.places[0].box
            self.assertTrue(left < 0.81 < right and top < 0.67 < bottom)

    def test_another_coat_is_a_colour_and_no_drawing(self) -> None:
        red = self.flat.copy()
        red[np.abs(self.flat - np.array((0.25, 0.3, 0.42))).max(2) < 0.02] = (0.7, 0.15, 0.2)
        found = moved(self.clean, inked(red, self.ink))
        redrawn, recoloured = found.within(self.COAT)
        self.assertLess(redrawn, 0.05)
        self.assertGreater(recoloured, 0.95)
        self.assertEqual(found.within(self.FACE), (0, 0))


class InputTest(unittest.TestCase):
    def test_rejects_wrong_inputs(self) -> None:
        picture = np.zeros((32, 32, 3), np.float32)
        with self.assertRaises(TypeError):
            align(picture.astype(np.uint8), picture)
        with self.assertRaises(ValueError):
            carry_light(picture, np.zeros((40, 32, 3), np.float32))
        with self.assertRaises(ValueError):
            keep_lines(picture, picture)
        with self.assertRaises(ValueError):
            drift(np.full((32, 32), np.nan, np.float32), picture)


if __name__ == "__main__":
    unittest.main()
