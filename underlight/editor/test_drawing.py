import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).parent


def box(left, top, right, bottom, edges=0):
    return {"left": left, "top": top, "right": right, "bottom": bottom, "edges": edges}


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Ways(unittest.TestCase):
    def ask(self, what):
        code = f"const {{ clear, traced, way }} = await import({json.dumps((HERE / 'ways.js').as_uri())}); console.log(JSON.stringify({what} ?? null))"
        done = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def way(self, one, other, came="undefined"):
        return self.ask(f"way({json.dumps(one)}, {json.dumps(other)}, {came})")

    def test_an_arrow_lies_in_the_gutter_at_the_middle_of_what_both_share(self):
        its = self.way(box(0, 0, 100, 400), box(160, 100, 300, 300))
        self.assertEqual((its["x"], its["y"], its["end"], its["plain"]), (110, 200, [40, 0], True))

    def test_the_edges_of_a_stack_stay_free(self):
        self.assertEqual(self.way(box(0, 0, 100, 400, 10), box(160, 0, 300, 400))["x"], 120)

    def test_sheets_under_each_other_are_joined_downwards_and_upwards(self):
        over, under = box(0, 0, 200, 100), box(100, 160, 300, 260)
        self.assertEqual((self.way(over, under)["turn"], self.way(over, under)["x"], self.way(over, under)["end"]), (90, 150, [0, 40]))
        self.assertEqual((self.way(under, over)["turn"], self.way(under, over)["y"], self.way(under, over)["end"]), (-90, 150, [0, -40]))

    def test_a_row_reads_as_one_line(self):
        one, other = box(0, 0, 100, 800), box(160, 0, 300, 800)
        self.assertEqual(self.way(one, other, 216)["y"], 216)
        self.assertEqual(self.way(one, other, 900)["y"], 400)

    def test_an_arrow_never_leaves_a_narrow_gutter(self):
        its = self.way(box(0, 0, 100, 400), box(108, 0, 300, 400))
        self.assertGreaterEqual(its["x"], 100)
        self.assertLessEqual(its["x"] + its["end"][0], 108)

    def test_sheets_pulled_apart_get_a_curve_and_sheets_on_each_other_get_none(self):
        self.assertFalse(self.way(box(0, 0, 100, 100), box(300, 400, 500, 600))["plain"])
        self.assertIsNone(self.way(box(0, 0, 300, 300), box(100, 100, 400, 400)))

    def test_a_curve_goes_around_a_corner_when_the_gutter_is_narrow(self):
        one, other = box(0, 1200, 560, 1700), box(580, 0, 1500, 700)
        its = self.way(one, other)
        self.assertLess(its["x"], 560)
        self.assertEqual((its["y"], its["x"] + its["end"][0]), (1190, 570))
        self.assertTrue(0 < its["y"] + its["end"][1] < 700)
        self.assertTrue(self.ask(f"traced(way({json.dumps(one)}, {json.dumps(other)}))").startswith(f"M{its['x']} 1190C"))

    def test_a_sheet_in_between_is_seen(self):
        one, between, other = box(0, 0, 100, 400), box(200, 0, 300, 400), box(400, 0, 500, 400)
        boxes = json.dumps([["1", one], ["2", between], ["3", other]])
        ask = f"clear(way({json.dumps(one)}, {json.dumps(other)}), new Map({boxes}), %s)"
        self.assertFalse(self.ask(ask % "['1', '3']"))
        self.assertTrue(self.ask(ask % "['1', '2', '3']"))


if __name__ == "__main__":
    unittest.main()
