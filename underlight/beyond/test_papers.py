import json
import shutil
import subprocess
import unittest
from pathlib import Path

from underlight.beyond import papers

PAGE = Path(__file__).parents[1] / "desk" / "page" / "beyond" / "papers.js"


class Reading(unittest.TestCase):
    def test_parts_pixels_and_percent(self):
        for given, sides in (
            ({"top": 0.5}, (0, 400, 0, 0)), ({"right": 400}, (0, 0, 400, 0)), ({"all": 0.25}, (150, 200, 150, 200)), ({"left": "30%"}, (180, 0, 0, 0)), ({"all": 0.25, "top": 0}, (150, 0, 150, 200)), ({}, (0, 0, 0, 0)),
        ):
            self.assertEqual(tuple(papers.read(given, 600, 800).told().values()), sides, given)

    def test_a_shape_adds_paper_on_one_way_only_and_lies_where_it_should(self):
        for shape, (wide, high) in papers.SHAPES.items():
            for size in ((600, 800), (1216, 832), (512, 512), (4000, 700)):
                laid = papers.read({"shape": shape}, *size)
                self.assertFalse((laid.left or laid.right) and (laid.top or laid.bottom), (shape, size))
                self.assertEqual(papers.shape_of(*laid.size(*size)), shape, size)
        self.assertEqual(papers.read({"shape": "phone", "at": [0.5, 1]}, 600, 800), papers.Paper(top=500))
        self.assertEqual(papers.read("21:9", 900, 900).size(900, 900), (2100, 900))
        self.assertEqual(papers.read({"shape": "print"}, 600, 800).size(600, 800), (600, 900), "a standing picture stands")

    def test_what_is_told_is_read_as_the_same_paper(self):
        for given, size in (({"shape": "screen"}, (1920, 1088)), ({"shape": "square"}, (1000, 996)), ({"shape": "print"}, (6016, 4000)), ({"top": 1}, (600, 800))):
            laid = papers.read(given, *size)
            self.assertEqual(papers.read({**laid.told(), "of": "v1"}, *size), laid, given)
        self.assertEqual(papers.read({"top": 1, "of": "v1"}, 600, 800).top, 800, "a part is still a part")

    def test_what_is_no_paper_is_told(self):
        for given in ({"above": 3}, {"top": -1}, {"top": "much"}, {"top": True}, {"shape": "round"}, {"shape": "1:90"}, {"shape": "square", "at": [2, 0]}, [1, 2], 7):
            with self.assertRaises(ValueError, msg=given):
                papers.read(given, 600, 800)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Pulling(unittest.TestCase):
    """What a hand does to the paper on the page."""

    def played(self, scene):
        known = json.dumps([{"id": name, "ratio": wide / high, "either": name in papers.EITHER_WAY} for name, (wide, high) in papers.SHAPES.items()])
        script = f"import * as p from {json.dumps(PAGE.as_uri())}\nconst size = [600, 800], known = p.ratios({known})\nconst none = p.none()\nconsole.log(JSON.stringify({scene}))"
        done = subprocess.run(["node", "--input-type=module", "-"], input=script, capture_output=True, text=True, timeout=60, encoding="utf-8")
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_an_edge_moves_its_side_and_a_corner_two(self):
        self.assertEqual(self.played("[p.pulled(none, size, [-1, 0], [-90, 50]).paper, p.pulled(none, size, [1, -1], [40, -30]).paper, p.pulled(none, size, [1, 0], [-90, 0]).paper]"), [
            {"left": 90, "top": 0, "right": 0, "bottom": 0}, {"left": 0, "top": 30, "right": 40, "bottom": 0}, {"left": 0, "top": 0, "right": 0, "bottom": 0}])

    def test_a_step_back_grows_every_side_alike(self):
        self.assertEqual(self.played("p.pulled(none, size, [1, 1], [60, 20], { all: true }).paper"), {"left": 60, "top": 80, "right": 60, "bottom": 80})

    def test_it_holds_near_a_shape_and_lets_go_beyond(self):
        near, far = self.played("[p.pulled(none, size, [1, 0], [194, 0], { near: 9, known }), p.pulled(none, size, [1, 0], [180, 0], { near: 9, known })]")
        self.assertEqual((near["shape"], near["paper"]["right"]), ("square", 200))
        self.assertEqual((far["shape"], far["paper"]["right"]), ("", 180))

    def test_the_page_and_an_ai_mean_the_same_shape(self):
        for size in ((600, 800), (1216, 832), (4000, 700)):
            on_page = self.played(f"known.map(([id, ratio]) => [id, p.shaped(ratio, {list(size)}, [.5, 1])])")
            for name in papers.SHAPES:
                here = papers.read({"shape": name, "at": [0.5, 1]}, *size).told()
                self.assertTrue(any(id == name and all(abs(there[side] - here[side]) <= 1 for side in papers.SIDES) for id, there in on_page), (name, size))

    def test_the_picture_never_leaves_its_paper(self):
        self.assertEqual(self.played("p.moved({ left: 50, top: 0, right: 100, bottom: 30 }, 500, -500)"), {"left": 150, "top": 0, "right": 0, "bottom": 30})


if __name__ == "__main__":
    unittest.main()
