import json
import re
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from underlight.cards import pretend
from underlight.editor.ruler import judge, ruler

HERE = Path(__file__).parent


def sheet(id, box, pictures=(), type="Any", hidden=""):
    return {"id": id, "title": id, "type": type, "box": box, "pictures": list(pictures), "hidden": hidden}


def line(id, *points):
    return {"id": id, "points": [list(point) for point in points]}


def text(words="words", px=14, ink=(0, 0, 0, 1), screen=(10, 10, 60, 30), shot=0):
    return {"text": words, "px": px, "ink": list(ink), "screen": list(screen), "shot": shot}


def page(**known):
    return {"zoom": 1, "sheets": [], "lines": [], "texts": [], "red": [], "notices": [], "stock": [], **known}


class Judge(unittest.TestCase):
    def level(self, outside=True, ground="white", **known):
        values, places = judge.level(page(**known), [Image.new("RGB", (200, 100), ground)], outside)
        return {value.name: value for value in values}, places

    def test_overlap_and_distance(self):
        found, _ = self.level(sheets=[sheet("a", [0, 0, 100, 100]), sheet("b", [90, 50, 200, 150]), sheet("c", [240, 0, 300, 100])])
        self.assertEqual((found["overlaps"].value, found["overlaps"].reached), (1, False))
        self.assertEqual(found["gap_smallest"].value, 40)

    def test_sheets_that_only_touch_do_not_overlap(self):
        found, _ = self.level(sheets=[sheet("a", [0, 0, 100, 100]), sheet("b", [100, 0, 200, 100])])
        self.assertTrue(found["overlaps"].reached)

    def test_edges_and_stacks(self):
        found, _ = self.level(sheets=[sheet("a", [0, 0, 100, 100]), sheet("b", [2, 140, 101, 200]), sheet("c", [20, 240, 160, 300])])
        self.assertEqual([found[name].value for name in ("left_edges", "widths", "ragged")], [2, 2, 1])

    def test_a_line_over_a_sheet_in_its_way(self):
        sheets = [sheet("a", [0, 0, 100, 100]), sheet("b", [200, 0, 300, 100]), sheet("c", [400, 0, 500, 100])]
        through = line("a to c", *((x, 50) for x in range(100, 401, 10)))
        beside = line("a to b", *((x, 50) for x in range(94, 207, 8)))
        found, places = self.level(sheets=sheets, lines=[through, beside])
        self.assertEqual(places["lines_over"], ["a to c over b (b)"])
        self.assertFalse(found["lines_over"].reached)

    def test_crossing_counts_outside_only_and_never_for_lines_from_one_slot(self):
        lines = [line("1", (0, 0), (100, 100)), line("2", (0, 100), (100, 0)), line("3", (0, 0), (100, 50))]
        outside, places = self.level(lines=lines)
        inside, _ = self.level(outside=False, lines=lines)
        self.assertEqual(places["crossings"], [["1", "2"], ["2", "3"]])
        self.assertEqual((outside["crossings"].reached, inside["crossings"].reached), (False, None))

    def test_a_straight_line_does_not_bend(self):
        found, _ = self.level(lines=[line("1", (0, 0), (50, 25), (100, 50)), line("2", (0, 0), (50, 60), (100, 0))])
        self.assertEqual((found["lines"].value, found["lines_bent"].value), (2, 1))

    def test_text_is_held_against_the_ground_on_the_screen(self):
        grey, faint = text("grey", ink=(118, 118, 118, 1)), text("faint", px=13, ink=(0, 0, 0, 0.3))
        found, places = self.level(texts=[text(), grey, faint])
        self.assertEqual([each["text"] for each in places["contrast"]], ["faint", "grey", "words"])
        self.assertEqual(places["contrast"][2]["contrast"], 21)
        self.assertAlmostEqual(places["contrast"][1]["contrast"], 4.54, delta=0.02)
        self.assertFalse(found["contrast"].reached)
        self.assertEqual((found["text_smallest"].value, found["text_smallest"].reached, found["text_small"].value), (13, False, 1))
        self.assertTrue(self.level(outside=False, texts=[faint])[0]["text_smallest"].reached)

    def test_the_letters_themselves_are_not_the_ground(self):
        shot = Image.new("RGB", (100, 40), "white")
        shot.paste("black", (10, 10, 40, 40))
        self.assertEqual(judge.ground_of(shot), (255, 255, 255))

    def test_text_nobody_could_look_at_has_no_contrast(self):
        found, places = self.level(texts=[text(shot=None)])
        self.assertIsNone(found["contrast"].value)
        self.assertEqual(places["contrast_not_seen"], 1)

    def test_pictures_are_counted_once_and_an_empty_picture_sheet_counts_too(self):
        full = sheet("a", [0, 0, 100, 100], [[0, 0, 100, 50], [0, 25, 100, 80]])
        found, places = self.level(sheets=[full, sheet("b", [200, 0, 300, 100], type="SaveImage")])
        self.assertEqual((found["pictures"].value, found["picture_part"].value), (40, 40))
        self.assertFalse(found["pictures"].reached)
        self.assertEqual(places["picture_part"], {"a (a)": 80, "b (b)": 0})

    def test_a_picture_that_is_dimmed_or_tinted_is_not_the_one_in_the_file(self):
        def shown(colour):
            places = [{"screen": [at, 10, at + 20, 40], "colour": [200, 150, 100]} for at in range(0, 200, 20)]
            return self.level(ground=colour, sheets=[{**sheet("a", [0, 0, 200, 100]), "colours": places}])[0]["picture_true"]

        self.assertEqual((shown((200, 150, 100)).value, shown((200, 150, 100)).reached), (0, True))
        self.assertEqual((shown((178, 134, 89)).value, shown((178, 134, 89)).reached), (22, False))
        self.assertIsNone(self.level(sheets=[sheet("a", [0, 0, 100, 100])])[0]["picture_true"].value)

    def test_the_edges_of_a_goal_reach_it(self):
        for zoom, reached in ((0.89, False), (0.9, True), (1.1, True), (1.11, False)):
            self.assertEqual(self.level(zoom=zoom)[0]["zoom"].reached, reached, zoom)


class Report(unittest.TestCase):
    def found(self, now):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        shot = Path(folder.name) / "film.png"
        Image.new("RGB", (200, 100), "white").save(shot)
        quiet = {"changed": False, "undo": 0, "where": []}
        kind = next(iter(pretend.NODES))
        node = {"class_type": kind, "inputs": {"seed": 1}}
        job = {"class_type": kind, "inputs": {"seed": now}}
        level = page(name="film", shots=[str(shot)], sheets=[sheet("a", [0, 0, 100, 100])], texts=[text(px=9)])
        return {"milliseconds": 1234, "opened": quiet, "after": quiet, "before": {"1": node}, "now": {"1": job}, "later": {"1": job}, "said": [],
                "levels": [level, {**level, "name": "film.inside"}]}

    def test_a_changed_job_and_a_missed_goal_are_said(self):
        result, table = ruler.report("film", self.found(2), pretend.NODES)
        self.assertEqual(result["job_differences"], ["1.seed: 1 became 2"])
        self.assertFalse(result["whole"]["job"]["reached"])
        self.assertIn("| smallest text, px | 14 or more, inside 13 or more | 9 (no) | 9 (no) |", table)
        json.dumps(result, allow_nan=False)

    def test_the_same_job_reaches_the_goal(self):
        self.assertTrue(ruler.report("film", self.found(1), pretend.NODES)[0]["whole"]["job"]["reached"])

    def test_a_picture_of_the_workflow_is_not_called_missing_and_the_server_answer_stays(self):
        known = {"LoadImage": {"input": {"required": {"image": [["there.png"], {}]}}}, "New": {"input": {"required": {"image": ["COMBO", {}]}}}}
        inner = {"nodes": [{"type": "New", "widgets_values": ["inner.png"]}]}
        added = ruler.with_pictures(known, {"nodes": [{"type": "LoadImage", "widgets_values": ["mine.png", "image"]}], "definitions": {"subgraphs": [inner]}})
        self.assertEqual(added["LoadImage"]["input"]["required"]["image"][0], ["there.png", "mine.png"])
        self.assertEqual(added["New"]["input"]["required"]["image"][1]["options"], ["inner.png"])
        self.assertEqual(known["LoadImage"]["input"]["required"]["image"][0], ["there.png"])


class Folder(unittest.TestCase):
    def test_comfyui_loads_no_script_of_the_ruler_for_everybody(self):
        self.assertEqual(list(HERE.glob("*.js")), [])
        self.assertTrue(re.search(r"export function reader", (HERE / "reader.mjs").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
