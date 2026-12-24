import io
import re
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageCms

from underlight.export import crop_to, load_targets, print_sheet, proof, save, save_cmyk

TARGETS = load_targets()


def gradient(width: int, height: int) -> np.ndarray:
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :].repeat(height, 0)
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None].repeat(width, 1)
    return np.stack([x, y, 0.5 * np.ones_like(x)], axis=2)


def disc(width: int, height: int, cx: float, cy: float, radius: float) -> np.ndarray:
    picture = np.ones((height, width, 3), np.float32)
    ys, xs = np.mgrid[0:height, 0:width]
    picture[(xs + 0.5 - cx) ** 2 + (ys + 0.5 - cy) ** 2 <= radius**2] = 0.0
    return picture


def extent(picture: np.ndarray) -> tuple[int, int]:
    ys, xs = np.nonzero(picture[..., 0] < 0.5)
    return int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


def linear_to_lab(rgb: np.ndarray) -> np.ndarray:
    matrix = np.array([[0.4361, 0.3851, 0.1431], [0.2225, 0.7169, 0.0606], [0.0139, 0.0971, 0.7142]])
    xyz = rgb @ matrix.T / np.array([0.9642, 1.0, 0.8249])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_linear(lab: np.ndarray) -> np.ndarray:
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f**3 > 0.008856, f**3, (f - 16 / 116) / 7.787) * np.array([0.9642, 1.0, 0.8249])
    matrix = np.array([[0.4361, 0.3851, 0.1431], [0.2225, 0.7169, 0.0606], [0.0139, 0.0971, 0.7142]])
    return xyz @ np.linalg.inv(matrix).T


def grid(points: int, channels: int) -> np.ndarray:
    axis = np.linspace(0, 1, points)
    return np.stack(np.meshgrid(*[axis] * channels, indexing="ij"), -1).reshape(-1, channels)


def cmyk_profile() -> bytes:
    """A small ink set whose cyan, magenta and yellow each leave 15% of their primary, so pure screen colours are out of reach."""

    def lab_bytes(lab):
        return np.clip(np.round(np.column_stack([lab[:, 0] * 2.55, lab[:, 1] + 128, lab[:, 2] + 128])), 0, 255).astype(np.uint8)

    def lut(inputs, outputs, points, clut):
        identity = struct.pack(">9i", 65536, 0, 0, 0, 65536, 0, 0, 0, 65536)
        ramp = bytes(range(256))
        return b"mft1" + bytes(4) + bytes([inputs, outputs, points, 0]) + identity + ramp * inputs + clut.tobytes() + ramp * outputs

    inks = grid(9, 4)
    to_lab = lut(4, 3, 9, lab_bytes(linear_to_lab((1 - 0.85 * inks[:, :3]) * (1 - 0.95 * inks[:, 3:]))))
    nodes = grid(33, 3) * 255
    rgb = np.clip(lab_to_linear(np.column_stack([nodes[:, 0] / 2.55, nodes[:, 1] - 128, nodes[:, 2] - 128])), 0, 1)
    black = np.clip((0.4 - rgb.max(1)) / 0.4, 0, 1)
    colour = np.clip((1 - rgb / (1 - 0.95 * black[:, None])) / 0.85, 0, 1)
    to_inks = lut(3, 4, 33, np.round(np.column_stack([colour, black]) * 255).astype(np.uint8))

    text = b"test ink\0"
    description = b"desc" + bytes(4) + struct.pack(">I", len(text)) + text + bytes(4 + 4 + 2 + 1 + 67)
    white = b"XYZ " + bytes(4) + struct.pack(">3i", 63190, 65536, 54061)
    tags = [(b"desc", description), (b"cprt", b"text" + bytes(4) + b"none\0"), (b"wtpt", white), (b"A2B0", to_lab), (b"B2A0", to_inks)]
    table, body, offset = struct.pack(">I", len(tags)), b"", 128 + 4 + 12 * len(tags)
    for name, data in tags:
        table += name + struct.pack(">II", offset + len(body), len(data))
        body += data + bytes(-len(data) % 4)
    header = bytearray(128)
    header[0:4] = struct.pack(">I", 128 + len(table) + len(body))
    header[8:12] = struct.pack(">I", 0x02100000)
    header[12:24] = b"prtrCMYKLab "
    header[36:40] = b"acsp"
    header[68:80] = struct.pack(">3i", 63190, 65536, 54061)
    return bytes(header) + table + body


def screen_profile(name: str, rise: float, grey: bool = False) -> bytes:
    """The colours of sRGB, or grey alone, with light that grows as the number to the power of `rise`."""

    def place(*sides):
        return b"XYZ " + bytes(4) + struct.pack(">3i", *(round(side * 65536) for side in sides))

    curve, text = b"curv" + bytes(4) + struct.pack(">IH", 1, round(rise * 256)), name.encode("ascii") + b"\0"
    tags = {b"desc": b"desc" + bytes(4) + struct.pack(">I", len(text)) + text + bytes(4 + 4 + 2 + 1 + 67), b"cprt": b"text" + bytes(4) + b"none\0", b"wtpt": place(0.9642, 1, 0.8249)}
    if grey:
        tags[b"kTRC"] = curve
    else:
        tags |= {b"rXYZ": place(0.4361, 0.2225, 0.0139), b"gXYZ": place(0.3851, 0.7169, 0.0971), b"bXYZ": place(0.1431, 0.0606, 0.7141), b"rTRC": curve, b"gTRC": curve, b"bTRC": curve}
    table, body = struct.pack(">I", len(tags)), b""
    for tag, data in tags.items():
        table += tag + struct.pack(">II", 128 + 4 + 12 * len(tags) + len(body), len(data))
        body += data + bytes(-len(data) % 4)
    header = bytearray(128)
    header[0:4], header[8:12], header[36:40] = struct.pack(">I", 128 + len(table) + len(body)), struct.pack(">I", 0x02100000), b"acsp"
    header[12:24] = b"mntrGRAYXYZ " if grey else b"mntrRGB XYZ "
    header[68:80] = tags[b"wtpt"][8:]
    return bytes(header) + table + body


def pdf_objects(data: bytes) -> dict[int, bytes]:
    xref = int(re.search(rb"startxref\n(\d+)\n%%EOF", data).group(1))
    offsets = [int(o) for o in re.findall(rb"(\d{10}) 00000 n ", data[xref:])]
    objects = {}
    for number, offset in enumerate(offsets, 1):
        head = f"{number} 0 obj\n".encode()
        assert data[offset : offset + len(head)] == head, f"xref entry {number} points elsewhere"
        start = offset + len(head)
        if b"stream\n" in data[start : start + 400].split(b"endobj")[0]:
            at = data.index(b"stream\n", start) + 7
            length = int(re.search(rb"/Length (\d+) >>", data[start:at]).group(1))
            objects[number] = data[start : at + length]
        else:
            objects[number] = data[start : data.index(b"\nendobj", start)]
    return objects


def pdf_box(data: bytes, name: str) -> list[float]:
    return [float(v) for v in re.search(rf"/{name} \[([^\]]+)\]".encode(), data).group(1).split()]


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class SizeTests(unittest.TestCase):
    def test_every_entry_is_complete(self):
        wanted = {"a3", "a4", "a5", "b5_iso", "b5_jis", "postcard", "shikishi", "badge_58", "badge_75", "clear_poster_a3", "bookmark",
                  "xiaohongshu", "douyin_cover", "bilibili_cover", "instagram_portrait", "x_landscape", "pixiv", "wechat_cover", "phone_wallpaper"}
        self.assertLessEqual(wanted, set(TARGETS))
        for target in TARGETS.values():
            self.assertTrue(target.source.startswith("http"), target.id)
            self.assertRegex(target.checked, r"^\d{4}-\d\d-\d\d$")
            self.assertTrue(target.zh and target.en)

    def test_jis_and_iso_b5_differ(self):
        self.assertEqual((TARGETS["b5_iso"].width, TARGETS["b5_iso"].height), (176, 250))
        self.assertEqual((TARGETS["b5_jis"].width, TARGETS["b5_jis"].height), (182, 257))


class CropTests(unittest.TestCase):
    def test_screen_sizes_are_exact(self):
        picture = gradient(900, 700)
        for target in TARGETS.values():
            if target.unit == "px":
                self.assertEqual(crop_to(picture, target).shape, (target.height, target.width, 3), target.id)

    def test_a_circle_stays_a_circle(self):
        picture = disc(1000, 800, 500, 400, 150)
        for name in ("xiaohongshu", "bilibili_cover", "wechat_cover", "phone_wallpaper"):
            w, h = extent(crop_to(picture, name, focus=(0.5, 0.5)))
            self.assertLessEqual(abs(w - h), 3, name)

    def test_focus_at_the_edges_keeps_that_edge(self):
        picture = gradient(1200, 600)
        left = crop_to(picture, "xiaohongshu", focus=(0.0, 0.5))
        right = crop_to(picture, "xiaohongshu", focus=(1.0, 0.5))
        self.assertLess(left[:, 0, 0].max(), 0.002)
        self.assertGreater(right[:, -1, 0].min(), 0.998)
        self.assertGreater(crop_to(picture, "xiaohongshu", focus=(0.8, 0.5))[:, 540, 0].mean(), 0.75)

    def test_focus_is_respected_with_zoom(self):
        picture = gradient(1000, 1000)
        out = crop_to(picture, "a4", focus=(1.0, 1.0), zoom=2)
        np.testing.assert_allclose(out[-1, -1, :2], (1.0, 1.0), atol=2e-3)
        self.assertEqual(out.shape[0], 500)

    def test_paper_crop_returns_the_painters_pixels_untouched(self):
        picture = np.random.default_rng(1).random((800, 700, 3)).astype(np.float32)
        out = crop_to(picture, "a4", focus=(0.0, 0.0))
        np.testing.assert_array_equal(out, picture[:800, : out.shape[1]])

    def test_paper_turns_with_the_picture_and_screens_do_not(self):
        wide = gradient(1500, 800)
        h, w = crop_to(wide, "a4").shape[:2]
        self.assertAlmostEqual(w / h, 297 / 210, delta=0.003)
        self.assertEqual(crop_to(wide, "xiaohongshu").shape[:2], (1440, 1080))
        h, w = crop_to(wide, "a4", orientation="portrait").shape[:2]
        self.assertAlmostEqual(w / h, 210 / 297, delta=0.003)

    def test_transparency_survives_without_dark_fringes(self):
        picture = np.zeros((400, 400, 4), np.float32)
        picture[100:300, 100:300] = (1.0, 1.0, 1.0, 1.0)
        out = crop_to(picture, "xiaohongshu")
        self.assertEqual(out.shape[2], 4)
        self.assertGreater(out[..., :3][out[..., 3] > 0.1].min(), 0.95)

    def test_bad_input_is_refused(self):
        for bad in (np.zeros((10, 10)), np.zeros((10, 10, 2)), np.full((10, 10, 3), np.nan)):
            with self.assertRaises(ValueError):
                crop_to(bad, "a4")
        with self.assertRaises(ValueError):
            crop_to(gradient(10, 10), "a4", zoom=0.5)
        with self.assertRaises(ValueError):
            crop_to(gradient(10, 10), "a9")
        with self.assertRaises(ValueError):
            crop_to(gradient(10, 10), "a4", focus=(1.5, 0.5))


class SheetTests(unittest.TestCase):
    def size(self, box):
        return box[2] - box[0], box[3] - box[1]

    def test_a4_pixel_sizes_from_millimetres(self):
        sheet = print_sheet(gradient(600, 850), "a4")
        self.assertEqual(self.size(sheet.trim_box), (2480, 3508))
        self.assertEqual(self.size(sheet.bleed_box), (2551, 3579))
        inset = [sheet.trim_box[i] - sheet.bleed_box[i] for i in (0, 1)]
        self.assertTrue(all(35 <= v <= 36 for v in inset), inset)
        self.assertEqual(sheet.pixels.dtype, np.float32)

    def test_other_dpi_and_badge_wrap(self):
        sheet = print_sheet(gradient(900, 900), "badge_58", dpi=600, marks=False)
        self.assertEqual(self.size(sheet.trim_box), (1370, 1370))
        self.assertEqual(self.size(sheet.bleed_box), (1654, 1654))
        self.assertEqual(sheet.pixels.shape, (1654, 1654, 3))

    def test_bleed_comes_from_the_picture_where_it_can_and_is_mirrored_elsewhere(self):
        sheet = print_sheet(gradient(2000, 1480), "postcard", marks=False, orientation="portrait")
        (l, t, r, b), art = sheet.trim_box, sheet.pixels
        self.assertLess(art[t + 50, l - 1, 0], art[t + 50, l, 0])
        self.assertLess(art[t + 50, 0, 0], art[t + 50, l, 0] - 0.01)
        np.testing.assert_allclose(art[:t], art[t : 2 * t][::-1], atol=1e-6)
        note = " ".join(sheet.notes)
        self.assertIn("top, bottom edge", note)
        self.assertIn("mirror", note)

    def test_zooming_in_gives_real_bleed_on_all_sides(self):
        sheet = print_sheet(gradient(2000, 3000), "postcard", zoom=1.1, focus=(0.5, 0.5), marks=False)
        self.assertNotIn("mirror", " ".join(sheet.notes))
        t = sheet.trim_box[1]
        self.assertLess(sheet.pixels[0, 100, 1], sheet.pixels[t, 100, 1] - 0.005)

    def test_the_suggested_zoom_really_fills_the_bleed(self):
        picture = gradient(1100, 800)
        note = " ".join(print_sheet(picture, "badge_58", marks=False).notes)
        zoom = float(re.search(r"set zoom to ([\d.]+)", note).group(1))
        self.assertNotIn("mirror", " ".join(print_sheet(picture, "badge_58", marks=False, zoom=zoom, focus=(0.5, 0.5)).notes))
        self.assertIn("mirror", " ".join(print_sheet(picture, "badge_58", marks=False, zoom=zoom - 0.03, focus=(0.5, 0.5)).notes))

    def test_low_resolution_is_said_in_plain_words(self):
        sheet = print_sheet(gradient(832, 1216), "a3")
        self.assertAlmostEqual(sheet.effective_dpi, 832 / (297 / 25.4), delta=0.6)
        note = " ".join(sheet.notes)
        self.assertIn("Not enough pixels for 297 x 420 mm", note)
        self.assertIn("about 70 x 100 mm", note)
        self.assertIn("about 141 x 199 mm", note)
        self.assertIn("4.2 times", note)
        self.assertNotIn("Not enough", " ".join(print_sheet(gradient(2480, 3508), "a4", marks=False).notes))

    def test_crop_marks_line_up_with_the_trim_and_stay_out_of_the_bleed(self):
        white = np.ones((900, 620, 3), np.float32)
        sheet = print_sheet(white, "postcard")
        (l, t, r, b), bleed, art = sheet.trim_box, sheet.bleed_box, sheet.pixels
        for x in (l, r - 1):
            self.assertEqual(art[bleed[1] - 5, x, 0], 0.0)
            self.assertEqual(art[bleed[3] + 5, x, 0], 0.0)
        for y in (t, b - 1):
            self.assertEqual(art[y, bleed[0] - 5, 0], 0.0)
            self.assertEqual(art[y, bleed[2] + 5, 0], 0.0)
        self.assertEqual(art[bleed[1] : bleed[3], bleed[0] : bleed[2]].min(), 1.0)
        self.assertLess(print_sheet(white, "postcard", marks=False).pixels.shape[0], art.shape[0])

    def test_badge_marks_cut_a_disc(self):
        sheet = print_sheet(np.zeros((900, 900, 3), np.float32), "badge_58")
        l, t, r, b = sheet.bleed_box
        self.assertEqual(sheet.pixels[t + 3, l + 3, 0], 1.0)
        self.assertEqual(sheet.pixels[(t + b) // 2, l + 3, 0], 0.0)

    def test_guides_are_drawn_only_on_request(self):
        white = np.ones((900, 620, 3), np.float32)
        sheet = print_sheet(white, "postcard", guides=True, marks=False)
        l, t = sheet.trim_box[:2]
        self.assertLess(sheet.pixels[t + 1, l + 200, 0], 0.5)
        self.assertIn("preview", " ".join(sheet.notes))
        self.assertEqual(print_sheet(white, "postcard", marks=False).pixels.min(), 1.0)

    def test_screen_sizes_have_no_print_sheet(self):
        with self.assertRaises(ValueError):
            print_sheet(gradient(100, 100), "xiaohongshu")


class SaveTests(Base):
    def test_dpi_and_profile_read_back(self):
        picture = gradient(64, 48)
        for suffix in ("png", "jpg", "tif", "webp"):
            path = save(picture, self.folder / f"a.{suffix}", dpi=300)
            with Image.open(path) as image:
                image.load()
                self.assertEqual(image.size, (64, 48))
                profile = ImageCms.ImageCmsProfile(io.BytesIO(image.info["icc_profile"]))
                self.assertIn("sRGB", ImageCms.getProfileDescription(profile))
                if suffix == "webp":
                    exif = image.getexif()
                    self.assertEqual((float(exif[0x011A]), float(exif[0x011B]), exif[0x0128]), (300.0, 300.0, 2))
                else:
                    np.testing.assert_allclose([float(v) for v in image.info["dpi"]], (300, 300), atol=0.01)
                if suffix != "jpg":
                    np.testing.assert_allclose(np.asarray(image.convert("RGB")) / 255, picture, atol=1 / 255)

    def test_alpha_is_kept_or_laid_on_white(self):
        picture = np.zeros((8, 8, 4), np.float32)
        with Image.open(save(picture, self.folder / "a.png")) as image:
            self.assertEqual(image.mode, "RGBA")
        with Image.open(save(picture, self.folder / "a.jpg")) as image:
            self.assertEqual(image.convert("RGB").getpixel((4, 4)), (255, 255, 255))

    def test_sheet_keeps_its_own_dpi(self):
        sheet = print_sheet(gradient(300, 444), "postcard", dpi=150)
        with Image.open(save(sheet, self.folder / "s.png")) as image:
            self.assertAlmostEqual(image.info["dpi"][0], 150, delta=0.02)

    def test_pdf_boxes_image_and_profile(self):
        sheet = print_sheet(gradient(600, 888), "postcard")
        data = save(sheet, self.folder / "s.pdf").read_bytes()
        height, width = sheet.pixels.shape[:2]
        media = pdf_box(data, "MediaBox")
        np.testing.assert_allclose(media, (0, 0, width * 72 / 300, height * 72 / 300), atol=1e-3)
        for name, box in (("TrimBox", sheet.trim_box), ("BleedBox", sheet.bleed_box)):
            left, top, right, bottom = box
            np.testing.assert_allclose(pdf_box(data, name), np.array((left, height - bottom, right, height - top)) * 72 / 300, atol=1e-3)
        trim = pdf_box(data, "TrimBox")
        np.testing.assert_allclose((trim[2] - trim[0], trim[3] - trim[1]), (100 / 25.4 * 72, 148 / 25.4 * 72), atol=0.15)
        objects = pdf_objects(data)
        raw = zlib.decompress(objects[5].split(b"stream\n", 1)[1])
        rows = np.frombuffer(raw, np.uint8).reshape(height, width * 3 + 1)
        self.assertTrue((rows[:, 0] == 2).all())
        decoded = np.cumsum(rows[:, 1:], axis=0, dtype=np.uint8).reshape(height, width, 3)
        np.testing.assert_array_equal(decoded, (sheet.pixels * 255 + 0.5).astype(np.uint8))
        profile = zlib.decompress(objects[6].split(b"stream\n", 1)[1])
        self.assertEqual(ImageCms.ImageCmsProfile(io.BytesIO(profile)).profile.xcolor_space.strip(), "RGB")

    def test_pdf_with_jpeg_inside(self):
        picture = gradient(120, 80)
        data = save(picture, self.folder / "p.pdf", quality=92).read_bytes()
        self.assertIn(b"/DCTDecode", data)
        with Image.open(io.BytesIO(pdf_objects(data)[5].split(b"stream\n", 1)[1])) as image:
            np.testing.assert_allclose(np.asarray(image) / 255, picture, atol=0.03)
        self.assertEqual(pdf_box(data, "TrimBox"), pdf_box(data, "MediaBox"))

    def test_non_ascii_path(self):
        folder = self.folder / "导出 テスト é"
        folder.mkdir()
        for suffix in ("png", "pdf"):
            path = save(gradient(20, 20), folder / f"画稿（最终）.{suffix}")
            self.assertGreater(path.stat().st_size, 100)

    def test_a_failed_write_leaves_the_old_file(self):
        path = self.folder / "keep.png"
        path.write_bytes(b"old")
        with mock.patch("underlight.export.files.os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            save(gradient(20, 20), path)
        self.assertEqual(path.read_bytes(), b"old")
        self.assertEqual([p.name for p in self.folder.iterdir()], ["keep.png"])

    def test_unknown_extension(self):
        with self.assertRaises(ValueError):
            save(gradient(4, 4), self.folder / "a.bmp")


class ProofTests(Base):
    def setUp(self):
        super().setUp()
        self.profile = self.folder / "油墨.icc"
        self.profile.write_bytes(cmyk_profile())

    def swatches(self):
        picture = np.zeros((40, 80, 3), np.float32)
        picture[:, :20] = (0.5, 0.5, 0.5)
        picture[:, 20:40] = (0.0, 1.0, 0.0)
        picture[:, 40:60] = (0.0, 0.0, 1.0)
        picture[:, 60:] = (0.75, 0.65, 0.6)
        return picture

    def test_colours_the_inks_cannot_reach_are_marked(self):
        result = proof(self.swatches(), self.profile)
        columns = result.out_of_gamut.mean(axis=0)
        self.assertTrue((columns[20:60] == 1).all(), columns)
        self.assertTrue((columns[:20] == 0).all() and (columns[60:] == 0).all(), columns)
        self.assertAlmostEqual(result.share, 0.5)
        self.assertGreater(np.abs(result.picture[0, 30] - (0, 1, 0)).max(), 0.2)
        np.testing.assert_allclose(result.picture[0, 10], (0.5, 0.5, 0.5), atol=0.04)

    def test_clear_pixels_are_not_counted(self):
        picture = np.dstack([self.swatches(), np.zeros((40, 80), np.float32)])
        picture[:, :40, 3] = 1.0
        result = proof(picture, self.profile)
        self.assertAlmostEqual(result.share, 0.5)
        self.assertEqual(result.out_of_gamut[:, 40:].max(), 0.0)

    def test_cmyk_tiff(self):
        path = save_cmyk(self.swatches(), self.folder / "印刷.tif", self.profile)
        with Image.open(path) as image:
            self.assertEqual((image.mode, image.size), ("CMYK", (80, 40)))
            self.assertEqual(image.info["icc_profile"], self.profile.read_bytes())
            np.testing.assert_allclose([float(v) for v in image.info["dpi"]], (300, 300), atol=0.01)
            magenta = np.asarray(image)[0, 30, 1]
        self.assertLess(magenta, 40)

    def test_wrong_profiles_are_refused(self):
        screen = self.folder / "screen.icc"
        screen.write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
        junk = self.folder / "junk.icc"
        junk.write_bytes(b"not a profile")
        for path in (screen, junk):
            with self.assertRaises(ValueError):
                proof(self.swatches(), path)
        with self.assertRaises(ValueError):
            proof(self.swatches(), self.profile, intent="vivid")
        with self.assertRaises(ValueError):
            save_cmyk(self.swatches(), self.folder / "a.jpg", self.profile)


if __name__ == "__main__":
    unittest.main()
