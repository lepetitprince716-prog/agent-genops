import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from underlight.trace import are_lines, ink, lift, method_for, trace

OVER = 4


def shrink(image: Image.Image, size: tuple[int, int]) -> np.ndarray:
    return np.asarray(image.resize(size, Image.Resampling.BOX), np.float32) / 255


def curve(points: list[tuple[float, float]], count: int = 200) -> list[tuple[float, float]]:
    t = np.linspace(0, 1, count)[:, None]
    p = [np.array(q, float) for q in points]
    line = (1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1] + 3 * (1 - t) * t ** 2 * p[2] + t ** 3 * p[3]
    return [tuple(q) for q in line]


STROKES = [
    ([(40, 60), (200, 10), (300, 200), (470, 90)], 3.0),
    ([(60, 460), (90, 200), (250, 480), (300, 250)], 2.0),
    ([(330, 470), (350, 300), (480, 420), (490, 230)], 4.0),
    ([(120, 150), (160, 250), (120, 330), (200, 420)], 1.6),
    ([(255, 60), (300, 120), (250, 200), (310, 330)], 2.4),
]


def drawing(scale: int = 1, noise: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    side = 512 * scale
    k = OVER * scale
    colour = Image.new("RGB", (512 * k, 512 * k), (250, 246, 240))
    pen = ImageDraw.Draw(colour)
    pen.ellipse([40 * k, 90 * k, 260 * k, 330 * k], fill=(235, 160, 110))
    pen.rectangle([230 * k, 220 * k, 500 * k, 480 * k], fill=(90, 120, 190))
    pen.polygon([(300 * k, 30 * k), (480 * k, 60 * k), (420 * k, 200 * k)], fill=(120, 180, 120))
    truth = Image.new("L", colour.size, 0)
    mark = ImageDraw.Draw(truth)
    for points, width in STROKES:
        for x, y in curve(points, 900):
            r = width * k / 2
            mark.ellipse([x * k - r, y * k - r, x * k + r, y * k + r], fill=255)
    cover = shrink(truth, (side, side))
    picture = shrink(colour, (side, side)) * (1 - cover[..., None]) + cover[..., None] * np.array([0.13, 0.1, 0.12])
    picture += np.random.default_rng(1).normal(0, noise, picture.shape) if noise else 0
    return picture.clip(0, 1).astype(np.float32), cover


def f1(found: np.ndarray, truth: np.ndarray, tolerance: int = 1) -> float:
    a, b = found > 0.5, truth > 0.5
    around = np.ones((2 * tolerance + 1,) * 2)
    precision = (a & ndi.binary_dilation(b, around)).sum() / max(a.sum(), 1)
    recall = (b & ndi.binary_dilation(a, around)).sum() / max(b.sum(), 1)
    return 2 * precision * recall / max(precision + recall, 1e-9)


class Drawn(unittest.TestCase):
    def test_strokes_are_recovered_over_colour(self):
        for noise in (0.0, 0.015):
            picture, truth = drawing(noise=noise)
            with self.subTest(noise=noise):
                self.assertGreaterEqual(f1(trace(picture, "drawn"), truth), 0.9)

    def test_stroke_width_follows_the_original(self):
        picture, truth = drawing()
        found = trace(picture, "drawn")
        self.assertAlmostEqual(found.sum() / truth.sum(), 1, delta=0.25)

    def test_colour_borders_without_a_line_stay_empty(self):
        picture = np.full((512, 512, 3), 0.95, np.float32)
        y, x = np.mgrid[:512, :512]
        picture[(y - 250) ** 2 + (x - 250) ** 2 < 150 ** 2] = (0.9, 0.55, 0.35)
        picture[300:460, 200:480] = (0.3, 0.4, 0.7)
        self.assertLess((trace(picture, "drawn") > 0.2).mean(), 0.0005)

    def test_black_shape_becomes_one_outline(self):
        picture = np.full((512, 512, 3), 0.95, np.float32)
        picture[100:400, 120:380] = 0.04
        found = trace(picture, "drawn") > 0.5
        self.assertFalse(found[115:385, 135:365].any())
        self.assertEqual(ndi.label(found[250])[1], 2)
        self.assertLess(found[250].sum(), 10)

    def test_grain_makes_no_dirt(self):
        grain = np.random.default_rng(2).normal(0.6, 0.03, (512, 512, 1)).repeat(3, 2).clip(0, 1).astype(np.float32)
        self.assertLess((trace(grain, "drawn") > 0.2).mean(), 0.001)

    def test_twice_the_size_gives_the_same_lines(self):
        small, large = trace(drawing(1)[0], "drawn"), trace(drawing(2)[0], "drawn")
        halved = large.reshape(512, 2, 512, 2).mean((1, 3))
        self.assertGreaterEqual(f1(halved, small), 0.95)

    def test_detail_and_weight_are_monotonic(self):
        picture, _ = drawing()
        y = np.arange(512) % 40 == 0
        picture[y] = picture[y] * 0.93
        ink_by_detail = [trace(picture, "drawn", detail=d).sum() for d in (0, 0.5, 1)]
        ink_by_weight = [trace(picture, "drawn", weight=w).sum() for w in (0, 0.5, 1)]
        self.assertLess(ink_by_detail[0], ink_by_detail[2])
        self.assertLess(ink_by_weight[0], ink_by_weight[1])
        self.assertLess(ink_by_weight[1], ink_by_weight[2])


class Photo(unittest.TestCase):
    def scene(self, scale: int = 1) -> np.ndarray:
        n = 512 * scale
        y, x = (np.mgrid[:n, :n] + 0.5) / scale
        disc = 1 / (1 + np.exp((np.hypot(y - 250, x - 260) - 140) / 1.2))
        shade = 0.75 - 0.3 * disc + 0.05 * np.sin(x / 90)
        return np.stack([shade] * 3, -1).astype(np.float32)

    def test_edge_becomes_one_connected_contour(self):
        found = trace(self.scene(), "photo") > 0.4
        y, x = np.nonzero(found)
        away = np.abs(np.hypot(y - 250, x - 260) - 140)
        self.assertGreater((away < 5).mean(), 0.98)
        angles = np.unique(np.degrees(np.arctan2(y - 250, x - 260)).astype(int) // 4)
        self.assertGreater(len(angles), 85)
        self.assertEqual(ndi.label(found, np.ones((3, 3)))[1], 1)

    def test_twice_the_size_gives_the_same_lines(self):
        small, large = trace(self.scene(1), "photo"), trace(self.scene(2), "photo")
        self.assertGreaterEqual(f1(large.reshape(512, 2, 512, 2).mean((1, 3)), small), 0.95)

    def haze(self) -> tuple[np.ndarray, np.ndarray]:
        """A sandy animal before a grey sea of the same lightness, with two dark eyes, and how far each point lies from its outline."""
        y, x = np.mgrid[:832, :1216].astype(np.float32)
        away = np.hypot(y - 400, x - 600) - 150
        grey, sand = np.array([0.66, 0.67, 0.68], np.float32), np.array([0.78, 0.65, 0.48], np.float32)
        picture = np.where((away < 0)[..., None], sand, grey)
        for eye in (550, 650):
            picture[np.hypot((y - 370) * 2.4, x - eye) < 12] = 0.25
        noise = np.random.default_rng(3).normal(0, 0.008, picture.shape)
        return (ndi.gaussian_filter(picture, (1.2, 1.2, 0)) + noise).clip(0, 1).astype(np.float32), away

    def test_what_differs_only_in_colour_has_one_outline(self):
        picture, away = self.haze()
        found = trace(picture, "photo") > 0.4
        y, x = np.nonzero(found & (np.abs(away) < 14))
        self.assertGreater(len(np.unique(np.degrees(np.arctan2(y - 400, x - 600)).astype(int) // 4)), 85)
        self.assertEqual(ndi.label(found[275:340, 600])[1], 0)
        self.assertEqual(ndi.label(found[230:275, 600])[1], 1)

    def test_a_face_has_its_eyes(self):
        picture, _ = self.haze()
        found = trace(picture, "photo") > 0.4
        for eye in (550, 650):
            self.assertGreater(found[358:382, eye - 16:eye + 16].sum(), 20)

    def test_a_drawing_in_lines_is_told_from_a_thing_before_a_white_wall(self):
        self.assertTrue(are_lines(ink(drawing()[1])))
        thing = np.ones((300, 400, 4), np.float32)
        thing[..., 3] = 0
        for at, colour in enumerate(((0.8, 0.5, 0.2), (0.2, 0.4, 0.8), (0.7, 0.1, 0.2))):
            thing[80 + 50 * at:130 + 50 * at, 100:300] = (*colour, 1)
        self.assertFalse(are_lines(thing))
        black = np.zeros((300, 400, 4), np.float32)
        black[100:200, 100:300, 3] = 1
        self.assertTrue(are_lines(black), "a black shape is ink")


class Manga(unittest.TestCase):
    def page(self, pitch: float, radius: float, scale: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        k = OVER * scale
        _, truth = drawing(scale)
        y, x = (np.mgrid[: 512 * k, : 512 * k] + 0.5) / k
        u, v = (x + y) / np.sqrt(2), (x - y) / np.sqrt(2)
        dots = np.hypot(u % pitch - pitch / 2, v % pitch - pitch / 2) < radius
        dots &= (y > 100) & (y < 420) & (x > 60) & (x < 450)
        tone = dots.reshape(512 * scale, OVER, 512 * scale, OVER).mean((1, 3))
        darkness = np.maximum(tone, truth)
        return np.repeat(1 - darkness[..., None], 3, 2).astype(np.float32), truth, tone

    def test_dots_go_and_lines_stay(self):
        for pitch, radius in ((6, 1.6), (8, 2.6), (7, 3.0)):
            page, truth, tone = self.page(pitch, radius)
            found = trace(page, "manga")
            clear = ndi.distance_transform_edt(truth == 0) > 4
            with self.subTest(pitch=pitch, radius=radius):
                self.assertLess(found[clear].sum(), 0.01 * tone[clear].sum())
                self.assertGreaterEqual(f1(found, truth), 0.9)
                kept = ndi.binary_dilation(found > 0.5, np.ones((3, 3)))[truth > 0.5].mean()
                self.assertGreater(kept, 0.98)

    def test_page_without_tone_is_kept(self):
        _, truth = drawing()
        page = np.repeat(1 - truth[..., None], 3, 2)
        self.assertGreater(f1(trace(page, "manga"), truth, 0), 0.97)

    def test_twice_the_size_gives_the_same_lines(self):
        small, large = trace(self.page(8, 2.6)[0], "manga"), trace(self.page(8, 2.6, 2)[0], "manga")
        self.assertGreaterEqual(f1(large.reshape(512, 2, 512, 2).mean((1, 3)), small), 0.95)


class Lift(unittest.TestCase):
    def sheet(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        _, cover = drawing()
        y, x = np.mgrid[:512, :512] / 512
        light = 0.95 - 0.35 * x - 0.15 * y
        light = light * (1 - 0.35 / (1 + np.exp((np.hypot(y - 0.9, x - 0.8) - 0.4) / 0.03)))
        mark = np.where(x[..., None] < 0.5, np.array([0.2, 0.2, 0.22]), np.array([0.85, 0.15, 0.1]))
        sheet = 1 - cover[..., None] * (1 - mark)
        return (sheet * np.array([1, 0.97, 0.9]) * light[..., None]).astype(np.float32), cover, mark

    def test_uneven_light_is_removed(self):
        scan, cover, _ = self.sheet()
        alpha = lift(scan)[..., 3]
        self.assertLess(alpha[cover == 0].mean(), 0.003)
        self.assertGreater((alpha[cover == 0] == 0).mean(), 0.99)
        self.assertGreaterEqual(f1(alpha, cover), 0.95)

    def test_red_pencil_keeps_its_colour(self):
        scan, cover, mark = self.sheet()
        out = lift(scan)
        edge = (cover > 0.3) & (cover < 0.7) & (mark[..., 0] > 0.5)
        red, green, blue = out[edge][:, :3].mean(0)
        self.assertGreater(red, 0.75)
        self.assertLess(max(green, blue), 0.2)

    def test_yellow_fill_is_not_taken_for_paper(self):
        scan = np.full((512, 512, 3), 0.93, np.float32)
        scan[120:400, 100:420] = (0.93, 0.83, 0.15)
        out = lift(scan)[250, 250]
        self.assertGreater(out[3], 0.8)
        self.assertLess(out[2], 0.2)


class Landscape(unittest.TestCase):
    def test_dark_trees_before_an_evening_sky_get_an_outline(self):
        rng = np.random.default_rng(2)
        across = np.arange(900)
        top = 250 + (np.abs(across % 60 - 30) * 1.6).astype(int) - (across % 180 // 60) * 14
        picture = np.full((600, 900, 3), (0.62, 0.6, 0.68), np.float32)
        wood = np.arange(600)[:, None] >= top
        picture[wood] = np.array([0.1, 0.14, 0.12], np.float32) + rng.normal(0, 0.02, (int(wood.sum()), 1)).astype(np.float32)
        found = ndi.binary_dilation(trace(picture, "photo") > 0.5, np.ones((13, 1)))
        self.assertGreater(found[top, across][20:-20].mean(), 0.8)


class Interface(unittest.TestCase):
    def test_ink_is_one_colour_with_coverage_as_alpha(self):
        cover = np.linspace(0, 1, 64, dtype=np.float32).reshape(8, 8)
        out = ink(cover, (0.2, 0.3, 0.4))
        np.testing.assert_allclose(out[..., 3], cover)
        np.testing.assert_allclose(out[..., :3], np.broadcast_to(np.float32([0.2, 0.3, 0.4]), (8, 8, 3)))

    def test_missing_weights_fall_back_to_the_classic_method(self):
        picture, _ = drawing()
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(method_for("drawn", empty), "classic")
            np.testing.assert_array_equal(trace(picture, "drawn", weights=empty), trace(picture, "drawn"))

    def test_input_is_not_changed_and_bad_input_is_refused(self):
        picture, _ = drawing()
        before = picture.copy()
        for kind in ("drawn", "photo", "manga"):
            out = trace(picture, kind)
            self.assertEqual((out.shape, out.dtype), ((512, 512), np.float32))
            self.assertTrue(0 <= out.min() and out.max() <= 1)
        lift(picture)
        np.testing.assert_array_equal(picture, before)
        for call in (lambda: trace(picture[..., 0], "drawn"), lambda: trace(picture, "sketch"),
                     lambda: trace(picture, "drawn", detail=2), lambda: lift(picture, 0.9, 0.1),
                     lambda: trace((picture * 255).astype(np.uint8), "drawn"), lambda: ink(picture)):
            with self.assertRaises(ValueError):
                call()


class Network(unittest.TestCase):
    def setUp(self):
        try:
            import torch
        except ImportError:
            self.skipTest("torch is not installed")
        from underlight.trace import net

        self.torch, self.net = torch, net

    def test_random_weights_load_and_keep_the_picture_size(self):
        picture = np.random.default_rng(0).random((130, 97, 3), np.float32)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sk_model.pth"
            self.torch.save(self.net.ContourNet().state_dict(), path)
            self.assertEqual(method_for("photo", folder), "network")
            self.assertEqual(self.net.contour_darkness(picture, path).shape, (130, 97))
            self.assertEqual(trace(picture, "drawn", weights=folder).shape, (130, 97))


class Pencil(unittest.TestCase):
    """Strokes on rough paper: only the top of the grain takes the pencil."""

    def setUp(self):
        size = 900
        down, across = np.mgrid[:size, :size]
        grain = np.random.default_rng(3).random((size, size)) * 0.5 + 0.5 * (across % 5 > 1)
        away = np.abs(np.hypot(down - 450, across - 450) - 260)
        self.stroke = away < 3
        drawn = np.clip(1 - away / 6, 0, 1) * (grain > 0.45)
        dent = (np.abs(down - 300) < 3) & (across > size - 60)
        self.picture = np.repeat((1 - 0.8 * np.maximum(drawn, dent))[..., None], 3, 2).astype(np.float32)

    def test_a_stroke_that_the_paper_breaks_is_one_line_again(self):
        lines = trace(self.picture, "drawn") > 0.3
        _, pieces = ndi.label(lines[150:750, 150:750], np.ones((3, 3)))
        self.assertLess(pieces, 12)
        self.assertGreater((lines & self.stroke).sum() / self.stroke.sum(), 0.5)

    def test_the_wavy_edge_of_the_sheet_is_no_line(self):
        self.assertFalse((trace(self.picture, "drawn")[280:320, 850:] > 0.3).any())


if __name__ == "__main__":
    unittest.main()
