import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).parent


def box(left, top, right, bottom, edges=0):
    return {"left": left, "top": top, "right": right, "bottom": bottom, "edges": edges}


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Page(unittest.TestCase):
    def ask(self, what):
        given = {**{name: "ways.js" for name in ("clear", "hook", "traced", "way")}, **{name: "stages.js" for name in ("intoInk", "keep")}}
        code = "".join(f"const {{ {name} }} = await import({json.dumps((HERE / file).as_uri())}); " for name, file in given.items()) + f"console.log(JSON.stringify({what} ?? null))"
        done = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Ways(Page):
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

    def test_no_curve_is_squeezed_into_a_narrow_gutter_behind(self):
        self.assertIsNone(self.way(box(376, 482, 744, 785), box(16, 160, 356, 472, 10)))
        self.assertIsNotNone(self.way(box(600, 482, 744, 785), box(16, 160, 356, 472, 10)))

    def test_a_sheet_under_another_one_turns_into_the_next_from_below(self):
        one, other = box(240, 645, 584, 770, 10), box(640, 218, 1096, 657, 10)
        its = self.ask(f"hook({json.dumps(one)}, {json.dumps(other)})")
        self.assertEqual((its["x"], its["y"]), (604, 707.5))
        self.assertTrue(640 < its["x"] + its["end"][0] < 1096)
        self.assertEqual(its["y"] + its["end"][1], 677)
        self.assertIsNone(self.ask(f"hook({json.dumps(one)}, {json.dumps(box(640, 218, 1096, 700, 10))})"))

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


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Stages(Page):
    def test_twenty_steps_stay_spread_over_the_whole_run(self):
        kept = self.ask("(() => { const list = []; for (let step = 1; step <= 90; step++) keep(list, { share: step / 90 }, 20); return list.map(({ share }) => share) })()")
        self.assertEqual((len(kept), kept[-1]), (20, 1))
        self.assertLess(kept[0], 0.05)
        self.assertLess(max(late - early for early, late in zip(kept, kept[1:])), 0.2)

    def test_a_step_that_arrives_late_finds_its_place(self):
        self.assertEqual(self.ask("(() => { const list = [{ share: .1 }, { share: .3 }]; keep(list, { share: .2 }, 20); return list.map(({ share }) => share) })()"), [0.1, 0.2, 0.3])

    def test_only_a_line_drawing_becomes_ink(self):
        def of(*pixels):
            return json.dumps([value for colour, many in pixels for _ in range(many) for value in (*colour, 255)])

        lines = "(() => { const data = %s; return [intoInk(data), data[3], data.at(-1)] })()"
        self.assertEqual(self.ask(lines % of(((255, 255, 255), 95), ((10, 10, 10), 5))), [True, 0, 255])
        self.assertFalse(self.ask(lines % of(((120, 170, 230), 80), ((10, 10, 10), 20)))[0])
        self.assertFalse(self.ask(lines % of(((255, 255, 255), 100)))[0])


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Words(unittest.TestCase):
    def said(self, file, begins, what):
        """One function of a script that needs the whole page for everything else."""
        code = (HERE / file).read_text(encoding="utf-8")
        piece = code[code.index(begins):].split("\n\n")[0].replace("export ", "")
        done = subprocess.run(["node", "--input-type=module", "-e", f"const say = key => key\n{piece}\nconsole.log(JSON.stringify({what}))"], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_empty_paper_names_what_comes_onto_it(self):
        self.assertEqual(self.said("drawing-paper.js", "const COMES", "[{ type: 'SaveImage' }, { type: 'UnderlightSaveClip' }, { type: 'folded', subgraph: { nodes: [{ type: 'x' }, { type: 'UnderlightKeepSolid' }] } }].map(coming)"), ["editor.blank", "editor.blank.moves", "editor.blank.solid"])

    def test_the_slip_asks_for_what_the_card_needs(self):
        self.assertEqual(self.said("words.js", "export const asked", "['What happens', 'card.text_to_picture.words', undefined].map(asked)"), ["What happens", "editor.write_here", "editor.write_here"])


if __name__ == "__main__":
    unittest.main()
