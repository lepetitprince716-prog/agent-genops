from __future__ import annotations

import base64
import json
import subprocess
import sys
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.cards import shelf
from underlight.circle.pixels import Pixels
from underlight.flats.colour import oklab
from underlight.grade import cube, numbers, pretend, rule
from underlight.grade.work import Grade
from underlight.hub.places import ForNow
from underlight.poster import SYSTEM_FLAGS, BrowserNotFound, find_browser

PAGE = Path(__file__).resolve().parents[1] / "desk" / "page" / "grade"
PICTURES = {name: made() for name, made in pretend.PICTURES.items()}
ENDS = {f"{name} {end}": {name: end} for name in ("exposure", "contrast", "warmth", "tint", "saturation") for end in numbers.LIMITS[name]}
ENDS |= {f"{tone} {hue}": {f"{tone}_hue": hue, f"{tone}_strength": 1} for tone in numbers.TONES for hue in (30, 260)}
TOGETHER = {"all at once": {"exposure": 1, "contrast": 0.7, "warmth": 0.6, "tint": -0.4, "saturation": 0.8, "shadows_hue": 200, "shadows_strength": 0.7, "highlights_hue": 60, "highlights_strength": 0.6}}


def looks() -> dict[str, dict[str, float]]:
    return next((control.options for control in shelf.card("grade").controls if control.id == "look"), {})


def every() -> dict[str, dict[str, float]]:
    return {**looks(), **ENDS, **TOGETHER}


class RuleTest(unittest.TestCase):
    def test_at_rest_nothing_is_worked_out_at_all(self) -> None:
        for name, picture in PICTURES.items():
            self.assertIs(rule.graded(picture, numbers.REST), picture, name)
            self.assertIs(rule.graded(picture, {"shadows_hue": 200}), picture, name)

    def test_from_rest_a_little_is_a_little(self) -> None:
        for name in numbers.TURNED:
            for of, picture in PICTURES.items():
                apart = np.abs(rule.graded(picture, {name: 0.001}) - picture).max() * 255
                self.assertLess(apart, 1.5, f"{name} {of}")

    def test_greys_stay_grey_while_no_colour_is_asked_for(self) -> None:
        for said in ({"exposure": 1.4}, {"exposure": -2}, {"contrast": 1}, {"contrast": -1}, {"saturation": 1}, {"saturation": -1}):
            made = rule.graded(pretend.ramp(), said)
            self.assertLess(np.ptp(made, axis=2).max() * 255, 0.5, said)

    def test_what_was_brighter_stays_brighter_and_no_grey_jumps(self) -> None:
        greys = pretend.ramp(4096)[:1]
        for name, said in every().items():
            tone = oklab(rule.graded(greys, said))[0, :, 0]
            self.assertGreater(np.diff(tone).min(), -2e-4, name)
            fine = oklab(greys)[0, :, 0]
            self.assertLess((np.diff(tone) / np.maximum(np.diff(fine), 1e-6))[64:].max(), 4.2, name)

    def test_a_clear_sky_keeps_its_steps(self) -> None:
        picture = np.rint(pretend.sky(1024) * 255) / 255
        for name, said in every().items():
            made = np.rint(rule.graded(picture[:, :1], said) * 255)[:, 0]
            self.assertLessEqual(np.abs(np.diff(made, axis=0)).max(), 5, name)

    def test_no_look_drowns_or_burns_what_had_form(self) -> None:
        for name, said in looks().items():
            for of in ("skin", "snow", "leaves"):
                before, after = PICTURES[of], rule.graded(PICTURES[of], said)
                drowned = (after.max(-1) <= 1 / 255) & (before.max(-1) > 4 / 255)
                burnt = (after.max(-1) >= 254.5 / 255) & (before.max(-1) < 0.97)
                lost = (drowned | burnt).mean()
                self.assertLess(lost, 0.002, f"{name} {of}")

    def test_lips_keep_their_form_at_the_end_of_every_ruler(self) -> None:
        lips = np.s_[130:150, 80:140]
        for name, said in ENDS.items():
            made = rule.graded(PICTURES["skin"], said)[lips]
            before, after = (oklab(one)[..., 0] for one in (PICTURES["skin"][lips], made))
            self.assertGreater((np.ptp(after) / after.max()) / (np.ptp(before) / before.max()), 0.33, name)
            self.assertGreater(len(np.unique(np.rint(made * 255).reshape(-1, 3), axis=0)), 20, name)

    def test_no_number_falls_outside(self) -> None:
        for name, said in every().items():
            for of, picture in PICTURES.items():
                made = rule.graded(picture, said)
                self.assertTrue(np.isfinite(made).all() and made.min() >= 0 and made.max() <= 1, f"{name} {of}")

    def test_hues_do_not_wander_when_only_light_changes(self) -> None:
        for said in ({"exposure": 1}, {"exposure": -1.5}, {"contrast": 0.8}, {"contrast": -0.8}, {"saturation": 0.7}):
            before, after = (oklab(one).reshape(-1, 3) for one in (PICTURES["chart"], rule.graded(PICTURES["chart"], said)))
            sure = (np.hypot(*before.T[1:]) > 0.04) & (np.hypot(*after.T[1:]) > 0.02)
            turned = np.angle(np.exp(1j * (np.arctan2(after[sure, 2], after[sure, 1]) - np.arctan2(before[sure, 2], before[sure, 1]))))
            self.assertLess(np.degrees(np.abs(turned)).max(), 3, said)


class WorkTest(unittest.TestCase):
    def test_the_long_search_is_spared_only_where_it_finds_nothing(self) -> None:
        red, green, blue = np.meshgrid(np.arange(0, 40), np.arange(0, 256), np.arange(1, 256, 3), indexing="ij")
        deep_blues = np.stack([red.ravel(), green.ravel(), blue.ravel()]).astype(np.float32) / 255
        lab = rule._times(rule.TO_LAB, np.cbrt(rule._times(rule.TO_LMS, rule.linear(deep_blues))))
        spared = np.ones(lab.shape[1], bool)
        spared[rule._beyond_the_knee(lab, rule._SURELY)] = False
        self.assertGreater(spared.sum(), 10000)
        self.assertLess(rule._filled(lab[:, spared]).max(), rule._KNEE + 0.001)

    def test_a_place_that_is_left_alone_keeps_every_bit(self) -> None:
        for most, kind in ((255, np.uint8), (65535, np.uint16)):
            values = np.random.default_rng(4).integers(0, most, (300, 400, 4), kind, endpoint=True)
            share = np.zeros((300, 400), np.float32)
            share[50:200, 100:300] = 1
            share[200:210, 100:300] = 0.5
            made = Grade({"warmth": 1, "exposure": 1}).on_pixels(Pixels(values), share).values
            self.assertEqual(made.dtype, kind)
            self.assertTrue((made[share == 0] == values[share == 0]).all())
            self.assertTrue((made[..., 3] == values[..., 3]).all(), "nothing see-through changes")
            self.assertGreater((made[share == 1] != values[share == 1]).any(-1).mean(), 0.95)

    def test_sixteen_bits_stay_sixteen(self) -> None:
        greys = np.arange(65536, dtype=np.uint16).reshape(256, 256, 1).repeat(3, 2)
        made = Grade({"exposure": 0.5, "contrast": 0.2}).on_pixels(Pixels(greys)).values
        self.assertGreater(len(np.unique(made[..., 0])), 40000)

    def test_a_large_picture_takes_seconds(self) -> None:
        """What makes it slow is counted, for no two computers reckon equally fast. 24 megapixels took 7 s on twelve cores."""
        picture = np.random.default_rng(1).random((1000, 1500, 3), np.float32)
        colours, table = picture.size // 3, cube.of(lambda colours: colours, 33)
        with mock.patch.object(rule, "graded", wraps=rule.graded) as graded, mock.patch.object(rule, "_filled", wraps=rule._filled) as searched, mock.patch.object(cube.Cube, "on", autospec=True, side_effect=cube.Cube.on) as looked_up:
            Grade(TOGETHER["all at once"], table).on(picture)
        self.assertEqual(sum(call.args[0].size // 3 for call in graded.call_args_list), colours)
        self.assertLess(graded.call_count, 100, "pieces")
        self.assertEqual(sum(call.args[1].size // 3 for call in looked_up.call_args_list), colours)
        self.assertLess(sum(call.args[0].shape[1] for call in searched.call_args_list) * rule._HALVINGS / colours, 18, "steps of the long search for a colour")


class CubeTest(unittest.TestCase):
    def test_a_grade_goes_out_and_comes_in_the_same(self) -> None:
        for name, said in {**looks(), **TOGETHER}.items():
            made = cube.of(Grade(said).of)
            back = cube.read(cube.written(made, 'a "name"\nof two lines'))
            self.assertLess(np.abs(back.table - made.table).max(), 1e-6, name)
            for of, picture in PICTURES.items():
                apart = np.abs(back.on(picture) - rule.graded(picture, said)) * 255
                self.assertLess(np.quantile(apart, 0.99), 1, f"{name} {of}")

    def test_red_runs_fastest(self) -> None:
        lines = cube.written(cube.of(lambda colours: colours, 2), "x").splitlines()
        self.assertEqual(lines[1:4], ["LUT_3D_SIZE 2", "0.000000 0.000000 0.000000", "1.000000 0.000000 0.000000"])

    def test_cubes_of_other_programs_are_read(self) -> None:
        body = "\n".join(f"{r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1))
        swap = body.replace("0 0 1", "x").replace("1 0 0", "0 0 1").replace("x", "1 0 0")
        colours = np.array([[0.2, 0.5, 0.9]], np.float32)
        for text in (f"\ufeff# made elsewhere\r\nTITLE \"x\"\r\n\r\nLUT_3D_SIZE 2\r\nDOMAIN_MIN 0 0 0\r\nDOMAIN_MAX 1 1 1\r\n{body}\r\n", f"LUT_3D_SIZE 2\nLUT_3D_INPUT_RANGE 0.0 1.0\n{body}\n", "LUT_1D_SIZE 3\n0 0 0\n0.5 0.5 0.5\n1 1 1\n"):
            np.testing.assert_allclose(cube.read(text).on(colours), colours, atol=1e-5)
        self.assertFalse(np.allclose(cube.read(f"LUT_3D_SIZE 2\n{swap}").on(colours), colours))

    def test_a_table_stands_for_a_range_that_can_be_reckoned_with(self) -> None:
        body = "0.5 0.5 0.5\n" * 8
        greys = np.linspace(0, 1, 9, dtype=np.float32)[:, None].repeat(3, 1)
        for low, high in (("-0.1", "1.1"), ("0", "1000"), ("-0.0729", "1.09")):
            np.testing.assert_allclose(cube.read(f"LUT_3D_SIZE 2\nLUT_3D_INPUT_RANGE {low} {high}\n{body}").on(greys), 0.5, atol=1e-6)
        for low, high in (("0", "inf"), ("-inf", "1"), ("0", "1e999"), ("0", "1e300"), ("0", "1e-300"), ("1", "1.0000000001"), ("999999", "999999.001"), ("nan", "1"), ("1", "0"), ("1", "1")):
            with self.assertRaises(cube.NotACube, msg=f"{low} {high}"):
                cube.read(f"LUT_3D_SIZE 2\nDOMAIN_MIN {low} {low} {low}\nDOMAIN_MAX {high} {high} {high}\n{body}")

    def test_a_long_file_takes_no_more_memory_than_its_table(self) -> None:
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        text = "LUT_3D_SIZE 2\n" + "0 0 0\n" * 60_000
        tracemalloc.reset_peak()
        with self.assertRaises(cube.NotACube):
            cube.read(text)
        self.assertLess(tracemalloc.get_traced_memory()[1], 5_000_000)
        with mock.patch.object(cube, "_LINES", 9), self.assertRaises(cube.NotACube):
            cube.read("LUT_3D_SIZE 3\n" + "0 0 0\n" * 27)

    def test_a_table_that_is_too_fine_is_called_so_at_its_first_lines(self) -> None:
        with ForNow() as folder, mock.patch.object(cube, "_LONGEST", 1000):
            file = Path(folder) / "x.cube"
            for text, what in (("LUT_3D_SIZE 256\nx", cube.TooFine), ("LUT_3D_SIZE 33\n" + "0 0 0\n" * 35937, cube.TooFine), ("LUT_3D_SIZE 257\n", cube.NotACube), ("x" * 5000, cube.NotACube)):
                file.write_text(text, encoding="utf-8")
                self.assertLessEqual(len(cube.opened(file)), 1001)
                with self.assertRaises(cube.NotACube) as caught:
                    cube.read(cube.opened(file))
                self.assertIs(type(caught.exception), what, text[:20])
                self.assertIn("Export it once more", str(caught.exception))

    def test_what_is_no_cube_is_refused(self) -> None:
        for text in ("", "hello", "LUT_3D_SIZE 2\n0 0 0", "LUT_3D_SIZE two\n0 0 0", "LUT_3D_SIZE 500\n", "LUT_3D_SIZE 2\n" + "nan 0 0\n" * 8, "LUT_3D_SIZE 2\nDOMAIN_MAX 0 0 0\n" + "0 0 0\n" * 8):
            with self.assertRaises(cube.NotACube, msg=text[:30]):
                cube.read(text)


ON_THE_CARD = """<!doctype html><meta charset=utf-8><body><script type=module>
%s
const { width, height, picture, place, table, grades } = %s
const bytes = text => Uint8Array.from(atob(text), letter => letter.charCodeAt(0))
try {
  const canvas = Object.assign(document.createElement('canvas'), { width, height }), image = text => new ImageData(new Uint8ClampedArray(bytes(text)), width, height)
  const it = new Graded(canvas), gl = canvas.getContext('webgl2'), seen = []
  it.picture(image(picture))
  const look = (said, amount) => {
    it.draw(said, amount)
    const pixels = new Uint8Array(width * height * 4)
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels)
    let text = ''
    for (let at = 0; at < pixels.length; at += 32768) text += String.fromCharCode(...pixels.subarray(at, at + 32768))
    seen.push(btoa(text))
  }
  for (const said of grades) look(said, 1)
  it.cube({ size: table.size, low: [0, 0, 0], high: [1, 1, 1], values: new Uint16Array(bytes(table.values).buffer) })
  look({}, 1); look(grades[0], .4)
  it.cube(null)
  it.place(image(place))
  look(grades.at(-1), 1)
  document.body.textContent = 'SEEN' + seen.join(' ') + ' END'
} catch (error) { document.body.textContent = 'SEENfailed: ' + error.message + ' END' }
</script>"""


def on_the_graphics_card(picture: np.ndarray, place: np.ndarray, table: cube.Cube, grades: list[dict[str, float]]) -> list[np.ndarray]:
    """The same picture in the page's own rule in a browser: every grade, the table alone, the table over the first grade, and the last grade in its place."""
    try:
        browser = find_browser()
    except BrowserNotFound:
        raise unittest.SkipTest("no Edge or Chrome on this computer, so the page's rule cannot be tried") from None
    height, width = picture.shape[:2]

    def packed(colours: np.ndarray) -> str:
        return base64.b64encode(np.dstack([(colours * 255).round().astype(np.uint8), np.full((height, width), 255, np.uint8)]).tobytes()).decode()

    given = {
        "width": width, "height": height, "picture": packed(picture), "place": packed(np.repeat(place[..., None], 3, 2)), "grades": grades,
        "table": {"size": len(table.table), "values": base64.b64encode(table.halves()).decode()},
    }
    with ForNow() as folder:
        page = Path(folder) / "page.html"
        page.write_text(ON_THE_CARD % ((PAGE / "rule.js").read_text("utf-8").replace("export ", ""), json.dumps(given)), "utf-8")
        flags = ["--headless=new", "--no-first-run", "--disable-extensions", "--enable-unsafe-swiftshader", "--use-angle=swiftshader", "--virtual-time-budget=60000", f"--user-data-dir={folder}/browser", "--dump-dom"]
        told = subprocess.run([str(browser), *SYSTEM_FLAGS, *flags, page.as_uri()], capture_output=True, timeout=240).stdout.decode("utf-8", "replace")
    said = told.partition("SEEN")[2].partition(" END")[0]
    if not said or said.startswith("failed"):
        raise AssertionError(f"the browser drew nothing: {said or told[-400:]}")
    return [np.frombuffer(base64.b64decode(one), np.uint8).reshape(height, width, 4)[::-1, :, :3] for one in said.split(" ")]


class TheTwoRulesTest(unittest.TestCase):
    def test_the_page_shows_what_the_picture_becomes(self) -> None:
        tiles = [np.rint(PICTURES[name][:200, :220] * 255) / 255 for name in ("flat", "night", "snow", "skin", "sky", "leaves")]
        chart = np.rint(np.tile(PICTURES["chart"], (1, 3, 1))[:120, :660] * 255) / 255
        picture = np.concatenate([np.concatenate(tiles[:3], 1), np.concatenate(tiles[3:], 1), chart]).astype(np.float32)
        place = np.linspace(0, 1, picture.shape[1], dtype=np.float32)[None].repeat(len(picture), 0)
        place = (np.rint(place * 255) / 255).astype(np.float32)
        table = cube.of(lambda colours: rule.graded(colours, {"warmth": -0.6, "contrast": 0.5}), 33)
        named = every()
        grades = [{**numbers.REST, **said} for said in named.values()]
        seen = on_the_graphics_card(picture, place, table, grades)
        made = {name: Grade(said).on(picture) for name, said in named.items()}
        made |= {"a table": Grade({}, table).on(picture), "a table over a grade": Grade(grades[0], table, 0.4).on(picture), "in its place": Grade(grades[-1]).on(picture, place)}
        self.assertEqual(len(seen), len(made))
        for (name, ours), theirs in zip(made.items(), seen):
            apart = np.abs((ours * 255).round() - theirs)
            self.assertLess(apart.mean(), 0.3, name)
            self.assertLessEqual(np.quantile(apart, 0.999), 2, name)


if __name__ == "__main__":
    unittest.main()
