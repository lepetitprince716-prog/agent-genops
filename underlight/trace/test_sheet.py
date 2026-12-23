import unittest

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from underlight.trace import from_paper
from underlight.trace.sheet import _homography, find_sheet, rim

BLUE = (40, 90, 200)


def drawing(width: int = 700, height: int = 900) -> np.ndarray:
    page = Image.new("RGB", (width, height), (244, 238, 224))
    pen = ImageDraw.Draw(page)
    pen.ellipse((180, 120, 520, 460), outline=(30, 30, 34), width=5)
    pen.line((350, 460, 340, 780), fill=(30, 30, 34), width=5)
    pen.arc((120, 480, 580, 860), 200, 340, fill=BLUE, width=9)
    pen.rectangle((60, 60, 640, 840), outline=(60, 60, 64), width=3)
    return np.asarray(page, np.float32) / 255


def photo(corners: list[tuple[float, float]], table: float, shadow: bool = True, size: tuple[int, int] = (1200, 1000)) -> np.ndarray:
    page = drawing()
    height, width = size
    turn = np.linalg.inv(_homography(np.array([[0, 0], [700, 0], [700, 900], [0, 900]], float), np.array(corners, float)))
    y, x = np.mgrid[0:height, 0:width].astype(np.float32)
    at = np.stack([x, y, np.ones_like(x)], -1) @ turn.T
    u, v = at[..., 0] / at[..., 2], at[..., 1] / at[..., 2]
    on = ((u > 0) & (v > 0) & (u < 700) & (v < 900)).astype(np.float32)[..., None]
    paper = np.stack([ndi.map_coordinates(page[..., c], [v, u], order=1, mode="nearest") for c in range(3)], -1)
    noise = np.random.default_rng(1).normal(size=(height, width, 1)) * 0.012
    seen = paper * on + table * np.array([1.0, 0.95, 0.9]) * (1 - on)
    if shadow:
        dark = ndi.gaussian_filter((x + 0.7 * y > 1100).astype(np.float32), 45)
        seen = seen * (1 - 0.45 * dark[..., None])
    return np.clip(seen + noise, 0, 1).astype(np.float32)


class SheetTest(unittest.TestCase):
    def test_a_sheet_on_a_table_is_found_through_a_shadow(self) -> None:
        corners = [(180, 150), (830, 90), (900, 1050), (120, 1110)]
        for table in (0.2, 0.62):
            with self.subTest(table=table):
                found = find_sheet(photo(corners, table))
                self.assertIsNotNone(found)
                self.assertLess(np.abs(found.corners - corners).max(), 9)

    def test_the_marks_keep_their_colour_and_the_table_is_gone(self) -> None:
        taken = from_paper(photo([(180, 150), (830, 90), (900, 1050), (120, 1110)], 0.2))
        self.assertTrue(taken.cut_out)
        cover = taken.marks[..., 3]
        self.assertLess(cover[:12].max(), 0.3)
        self.assertLess(cover[:, -12:].max(), 0.3)
        self.assertLess((cover > 0.5).mean(), 0.08)
        solid = taken.marks[cover > 0.6][:, :3]
        blue = solid[(solid[:, 2] - solid[:, 0]) > 0.3]
        self.assertGreater(len(blue), 1500)
        self.assertLess(np.abs(np.median(blue, 0) - np.array(BLUE) / 255).max(), 0.12)
        self.assertAlmostEqual(taken.marks.shape[1] / taken.marks.shape[0], 700 / 900, delta=0.06)

    def test_a_drawing_without_a_table_is_not_cut(self) -> None:
        page = drawing()
        page[500:800, 200:500] = 0.05
        self.assertIsNone(find_sheet(page))
        self.assertEqual(from_paper(page).marks.shape[:2], page.shape[:2])

    def test_a_painting_is_no_drawing(self) -> None:
        rough = np.random.default_rng(3).random((600, 500, 3))
        painting = np.stack([ndi.gaussian_filter(rough[..., c], 25) for c in range(3)], -1)
        painting = (painting - painting.min()) / np.ptp(painting)
        self.assertIsNone(from_paper(painting.astype(np.float32)))

    def test_a_photograph_with_a_pale_sky_is_no_drawing(self) -> None:
        photo = np.full((600, 900, 3), 0.93, np.float32)
        grain = ndi.gaussian_filter(np.random.default_rng(5).random((250, 900)), 8)
        grain = (grain - grain.min()) / np.ptp(grain)
        photo[350:] = np.clip(1.6 * grain - 0.4, 0.03, 0.93)[..., None]
        self.assertIsNone(from_paper(photo))

    def test_a_narrow_rim_of_the_scanner_is_seen(self) -> None:
        page = drawing()
        page[:, -9:] = 0.8
        left, top, right, bottom = rim(page)
        self.assertEqual((left, top, bottom), (0, 0, 0))
        self.assertGreaterEqual(right, 9)
        self.assertLess(right, 16)


if __name__ == "__main__":
    unittest.main()
