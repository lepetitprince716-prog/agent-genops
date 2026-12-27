import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLACES = Path(__file__).parent / "page" / "knobs" / "places.js"
CFG, LORA, STEPS = {"low": 1, "high": 3, "step": 0.1, "tested": 1}, {"low": 0, "high": 1.2, "step": 0.05, "tested": 0.85}, {"low": 6, "high": 20, "step": 1, "tested": 10}


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Places(unittest.TestCase):
    """Where things lie on a ruler and in the strip of five."""

    @staticmethod
    def told(what):
        with tempfile.TemporaryDirectory() as folder:
            for script in (PLACES, PLACES.with_name("brought.js")):
                shutil.copy(script, folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "scene.js").write_text(f"import * as p from './places.js'\nimport * as b from './brought.js'\nconsole.log(JSON.stringify({what}))", encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        if done.stderr:
            raise AssertionError(done.stderr)
        return json.loads(done.stdout)

    def test_every_mark_is_a_value_one_can_set_and_the_tall_ones_are_round(self):
        for knob in (CFG, LORA, STEPS):
            marks = self.told(f"p.ticks({json.dumps(knob)}, 268)")
            for mark in marks:
                steps = (mark["value"] - knob["low"]) / knob["step"]
                self.assertAlmostEqual(steps, round(steps), 5, knob)
            self.assertTrue(2 <= sum(mark["tall"] for mark in marks) <= 6)
            self.assertGreaterEqual(268 / len(marks), 11)

    def test_the_ruler_shows_what_is_drawn_with_and_says_so_until_somebody_turns_it(self):
        knob = {"id": "steps", "brought": {"was": {"steps": 0}, "now": {"steps": 6}, "say": "6 instead of 0"}}
        sampler = {"id": "sampler", "brought": {"was": {"sampler": "res_6s"}, "now": {"sampler": "euler"}, "say": "euler instead of res_6s"}}

        def shown(value, turned=False):
            values = json.dumps({"steps": {"value": value, "was": 0, "turned": turned}, "sampler": {"value": "res_6s", "turned": False}})
            return self.told(f"(k => {{ const now = b.drawnWith({values}, k); return [now.steps.value, now.steps.was, b.broughtTo(k[0], now), now.sampler.value, b.broughtTo(k[1], now), b.broughtTo({{ id: 'cfg' }}, now) ?? ''] }})({json.dumps([knob, sampler])})")

        self.assertEqual(shown(0), [6, 6, "6 instead of 0", "res_6s", "", ""])
        self.assertEqual(shown(6), [6, 0, "6 instead of 0", "res_6s", "", ""], "in the editor the field holds it already")
        self.assertEqual(shown(6, True)[2], "")
        self.assertEqual(shown(9, True)[:3], [9, 0, ""])

    def test_a_typed_number_stays_and_only_the_ruler_goes_by_steps(self):
        knob = json.dumps(LORA)
        self.assertEqual(self.told(f"[p.kept({knob}, .63), p.snapped({knob}, .63), p.kept({knob}, 7), p.worded({knob}, .63), p.worded({knob}, .6), p.worded({json.dumps(STEPS)}, 12)]"), [0.63, 0.65, 1.2, "0.63", "0.60", "12"])

    def test_a_scale_that_grows_gives_every_factor_the_same_room(self):
        rate, looks, rank = {"low": 1e-6, "high": 1e-3, "grows": True}, {"low": 1, "high": 200, "step": 1, "grows": True}, {"low": 1, "high": 128, "step": 1, "grows": True}
        for knob in (rate, looks, rank):
            marks = self.told(f"p.ticks({json.dumps(knob)}, 400)")
            self.assertTrue(4 <= sum(mark["tall"] for mark in marks) <= 9, knob)
            self.assertEqual([mark["value"] for mark in marks], sorted({mark["value"] for mark in marks}))
            for mark in marks:
                self.assertAlmostEqual(self.told(f"p.valueAt({json.dumps(knob)}, p.share({json.dumps(knob)}, {mark['value']}))") / mark["value"], 1, 5)
                break
        its = json.dumps(rate)
        self.assertEqual(self.told(f"[p.snapped({its}, 3.4567e-5), p.nudged({its}, 5e-5, 1), p.worded({its}, 5e-5), p.kept({its}, 1.25e-5), p.same(5e-5, 5.1e-5)]"), [3.5e-5, 5.1e-5, "5e-5", 1.25e-5, False])
        self.assertEqual(self.told(f"[p.nudged({json.dumps(looks)}, 24, 1), p.nudged({json.dumps(looks)}, 1, -1), p.snapped({json.dumps(looks)}, 1.3)]"), [25, 1, 1])

    def test_words_that_would_lie_on_each_other_move_apart_and_plain_numbers_make_room(self):
        left = self.told("p.standing([{at: 200, wide: 70, firm: true}, {at: 210, wide: 70, firm: true}, {at: 0, wide: 10}, {at: 268, wide: 20}, {at: 110, wide: 20}], 268)")
        self.assertGreaterEqual(left[1] - left[0], 80)
        self.assertLessEqual(left[1] + 70, 268)
        self.assertEqual(left[2:], [0, None, None])
        self.assertEqual(self.told("p.standing([{at: 0, wide: 70, firm: true}, {at: 5, wide: 70, firm: true}], 268)"), [0, 80])

    def strip(self, values, room=688):
        return self.told(f"(s => ({{ bands: s.bands, from: s.from, to: s.to, back: {values}.map(v => s.value(s.x(v))), own: {values}.map(s.of) }}))(p.strip({values}, {room}, {{ low: {values[0]}, high: {values[-1]} }}))")

    def test_even_values_have_even_bands_and_each_lies_under_its_own_number(self):
        its = self.strip([0, 0.3, 0.6, 0.9, 1.2])
        self.assertEqual({round(band["wide"], 3) for band in its["bands"]}, {137.6})
        self.assertEqual([round(band["at"] - band["left"], 1) for band in its["bands"]], [68.8] * 5)
        self.assertEqual((round(its["from"], 1), round(its["to"], 1)), (68.8, 619.2))

    def test_crowded_values_keep_bands_wide_enough_to_see_something(self):
        for values in ([0, 0.3, 0.8, 0.85, 1.2], [4, 7, 8, 9, 16], [0, 0.01, 0.02, 0.03, 1]):
            its = self.strip(values)
            self.assertGreaterEqual(min(band["wide"] for band in its["bands"]), 688 / 5 * 0.7 - 0.01, values)
            self.assertAlmostEqual(sum(band["wide"] for band in its["bands"]), 688, 3)
            self.assertEqual(its["back"], values)
            self.assertEqual(its["own"], [0, 1, 2, 3, 4])
            for band in its["bands"]:
                self.assertTrue(band["left"] <= band["at"] <= band["left"] + band["wide"])

    def test_two_or_three_that_came_before_it_was_stopped_fill_the_strip(self):
        self.assertAlmostEqual(sum(band["wide"] for band in self.strip([0.6, 0.9])["bands"]), 688, 3)

    def test_five_finer_ones_hold_the_recommended_one(self):
        self.assertEqual(self.told(f"p.finer(0, 1.3, {json.dumps(LORA)})"), [0, 0.3, 0.6, 0.85, 1.2])
        self.assertEqual(self.told(f"p.finer(.7, .5, {json.dumps(LORA)})"), [0.5, 0.55, 0.6, 0.65, 0.7])
        self.assertEqual(self.told(f"p.finer(6, 9, {json.dumps(STEPS)})"), [6, 7, 8, 9])

    def test_a_wide_and_a_tall_picture_fill_their_band_and_show_the_same_place(self):
        for ratio in (1216 / 832, 832 / 1216):
            for zoom in (1, 3):
                for x in (0, 0.5, 1):
                    its = self.told(f"p.laid({{ wide: 138, high: 640, ratio: {ratio}, zoom: {zoom}, x: {x}, y: .5 }})")
                    self.assertAlmostEqual(its["width"] / its["height"], ratio, 5)
                    self.assertTrue(its["left"] <= 0 and its["left"] + its["width"] >= 138 - 1e-6)
                    self.assertTrue(its["top"] <= 0 and its["top"] + its["height"] >= 640 - 1e-6)


if __name__ == "__main__":
    unittest.main()
