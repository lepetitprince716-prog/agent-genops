import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from underlight.drawings import files
from underlight.flats.areas import find_areas
from underlight.hub import Trouble
from underlight.ink import weighing
from underlight.ink.hands import HANDS, WAYS, opened
from underlight.trace import LARGER, REACH, THINNEST, ink, line_drawing, strokes, weigh

PACK = Path(__file__).resolve().parents[1]


def drawn(size: int = 640) -> np.ndarray:
    """What a model gives: a ring of two or three soft pixels, a black hat in it, a grey wash across, and grain on cream paper."""
    big = Image.new("L", (size * 4, size * 4), 255)
    draw = ImageDraw.Draw(big)
    draw.rectangle((0, size * 2, size * 4, size * 4), fill=205)
    draw.ellipse((size, size, size * 3, size * 3), outline=20, width=12)
    draw.rectangle((size * 1.6, size * 1.5, size * 2.4, size * 2), fill=8)
    grey = np.asarray(big.resize((size, size), Image.Resampling.LANCZOS), np.float32) / 255
    grain = np.random.default_rng(3).normal(0, 0.012, (size, size)).astype(np.float32)
    return np.clip((grey + grain)[..., None] * np.array([1, 0.97, 0.92], np.float32), 0, 1)


def on_the_page(cover: np.ndarray, weight: float) -> np.ndarray:
    """What the browser draws over the picture while the hand turns the weight."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        weighing._keep(path / "map.png", cover)
        stored = np.asarray(Image.open(path / "map.png").convert("RGBA"))
        (path / "map.raw").write_bytes(stored.tobytes())
        shutil.copy(PACK / "desk" / "page" / "strokes" / "weigh.js", path)
        (path / "package.json").write_text('{"type": "module"}')
        thinnest = THINNEST * min(1, weighing.SIDE / max(cover.shape))
        (path / "try.js").write_text(f"""
            import {{ readFileSync, writeFileSync }} from 'node:fs'
            import {{ weighed }} from './weigh.js'
            const map = new Uint8ClampedArray(readFileSync('map.raw'))
            writeFileSync('seen.raw', weighed(map, {{ weight: {weight}, reach: {REACH}, thinnest: {thinnest} }}))
        """)
        subprocess.run(["node", "try.js"], cwd=folder, check=True, timeout=60)
        return np.frombuffer((path / "seen.raw").read_bytes(), np.uint8).reshape(stored.shape)[..., 3] / 255


class OnlyInk(unittest.TestCase):
    def test_paper_and_wash_leave_nothing(self) -> None:
        for hand in HANDS:
            with self.subTest(hand=hand):
                cover = line_drawing(drawn(), hand)
                self.assertEqual(cover.shape, (640 * LARGER, 640 * LARGER))
                self.assertEqual(float(cover[40:280].max()), 0, "the empty paper")
                self.assertEqual(float(cover[1000:1240].max()), 0, "the grey wash")
                self.assertGreater(float(cover[310:330, 600:680].max()), 0.9, "the line itself")

    def test_a_black_shape_is_open_where_colour_shall_go(self) -> None:
        middle = np.s_[540:580, 600:680]
        self.assertEqual(float(line_drawing(drawn(), "even")[middle].max()), 0)
        self.assertGreater(float(line_drawing(drawn(), "brush")[middle].min()), 0.9)

    def test_colour_finds_the_shapes(self) -> None:
        cover = line_drawing(drawn(), "even")
        areas = find_areas(ink(cover))
        inside, hat, outside = (int(areas.labels[at]) for at in ((400, 640), (560, 640), (100, 100)))
        self.assertEqual(len({inside, hat, outside}), 3)

    def test_an_empty_sheet_stays_empty(self) -> None:
        self.assertEqual(float(line_drawing(np.ones((256, 320, 3), np.float32), "pen").max()), 0)

    def test_the_words_carry_the_hand_once(self) -> None:
        self.assertEqual(opened(" safe, a fox asleep", "one", "tags").count("safe,"), 1)
        for way, hands in WAYS.items():
            self.assertEqual(tuple(hands), HANDS)
            self.assertEqual(opened("a fox asleep", "one", way), hands["one"] + "a fox asleep")

    def test_the_card_offers_every_hand(self) -> None:
        card = json.loads((PACK / "cards" / "words_to_lines" / "card.json").read_text(encoding="utf-8"))
        hand = next(control for control in card["controls"] if control["id"] == "hand")
        self.assertEqual([its["hand"] for its in hand["options"].values()], list(HANDS))


class Weight(unittest.TestCase):
    def setUp(self) -> None:
        self.cover = line_drawing(drawn(), "pen")

    def test_half_way_is_as_drawn_and_no_line_is_lost(self) -> None:
        self.assertIs(weigh(self.cover, 0.5), self.cover)
        amounts = [float(weigh(self.cover, weight).sum()) for weight in (0, 0.25, 0.5, 0.75, 1)]
        self.assertEqual(amounts, sorted(amounts))
        self.assertGreater(float(weigh(self.cover, 0)[310:330, 600:680].max()), 0.5)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_page_draws_what_the_file_will_hold(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            weighing._keep(path / "map.png", self.cover)
            stored = np.asarray(Image.open(path / "map.png").convert("RGBA"))
            (path / "map.raw").write_bytes(stored.tobytes())
            shutil.copy(PACK / "desk" / "page" / "strokes" / "weigh.js", path)
            (path / "package.json").write_text('{"type": "module"}')
            (path / "try.js").write_text(f"""
                import {{ readFileSync, writeFileSync }} from 'node:fs'
                import {{ weighed }} from './weigh.js'
                const map = new Uint8ClampedArray(readFileSync('map.raw'))
                for (const weight of [0, .3, .8, 1]) writeFileSync(`${{weight}}.raw`, weighed(map, {{ weight, reach: {REACH}, thinnest: {THINNEST} }}))
            """)
            subprocess.run(["node", "try.js"], cwd=folder, check=True, timeout=60)
            for weight in (0, 0.3, 0.8, 1):
                with self.subTest(weight=weight):
                    seen = np.frombuffer((path / f"{weight:g}.raw").read_bytes(), np.uint8).reshape(stored.shape)[..., 3] / 255
                    off = np.abs(seen - strokes(self.cover).drawn(weight))
                    self.assertLess(float(off.mean()), 0.002)
                    self.assertLess(float((off > 0.2).mean()), 0.0005)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_beside_heavy_strokes_a_black_shape_leaves_the_paper_empty(self) -> None:
        large = Image.new("L", (2400, 1600))
        draw = ImageDraw.Draw(large)
        draw.line((160, 160, 1000, 1440), fill=255, width=52)
        draw.ellipse((1600, 640, 1920, 960), fill=255)
        cover = np.asarray(large.resize((600, 400), Image.Resampling.BOX), np.float32) / 255
        seen, holds = on_the_page(cover, 1), strokes(cover).drawn(1)
        self.assertEqual(float(holds[:, 550:].max()), 0)
        self.assertEqual(float(seen[:, 550:].max()), 0)
        self.assertLess(float(np.abs(seen - holds).mean()), 0.01)

    def test_the_lines_as_they_were_drawn_stay_beside_thicker_ones(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "x.png")
            files.keep(path, files.in_ink(self.cover, 0.9))
            thick = files.picture(files.clear_beside(path)).marks[..., 3]
            self.assertGreater(float(thick.sum()), 1.2 * float(self.cover.sum()))
            self.assertLess(float(np.abs(files.own_cover(path) - self.cover).max()), 0.01)

    def test_a_photo_has_no_strokes_and_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "x.png")
            Image.new("RGB", (32, 32)).save(path)
            with mock.patch.object(weighing, "path_of", return_value=path), self.assertRaises(Trouble) as raised:
                weighing.open_strokes(mock.Mock(), "a", "v1")
        self.assertEqual(raised.exception.code, "not_a_drawing")
