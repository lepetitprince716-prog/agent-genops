import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
WIDE, SMALL, LOW = (1590, 792), (1350, 732), (1276, 600)
PANE = (728, 860)
TRY = """
import { hang, plan } from './plan.js'
if (process.argv[3]) console.log(JSON.stringify(Object.fromEntries(hang(new Map(Object.entries(JSON.parse(process.argv[2]))), new Map(Object.entries(JSON.parse(process.argv[3])))))))
else console.log(JSON.stringify(JSON.parse(process.argv[2]).map(([sheets, [wide, high], beside]) => {
  const { scale, boxes } = plan(sheets.map(({ least, wants, ...rest }) => ({ ...rest, least: wide => (Array.isArray(least) ? least[wide < least[0] ? 1 : 2] : least), wants: () => wants })), { wide, high }, beside)
  return [scale, Object.fromEntries(boxes)]
})))
"""


def picture(id, kind, column, ratio=1.46, wide=760):
    return {"id": id, "kind": kind, "column": column, "wide": wide, "ratio": ratio, "chrome": 90, "inset": 16}


def words(id, column, least=330, wants=420, open=False):
    return {"id": id, "kind": "writes", "column": column, "wide": 440, "least": least, "wants": wants, "open": open}


CARD = [words("words", 1), picture("result", "gives", 2)]
CIRCLE = [picture("old", "given", 1, wide=330), picture("mark", "given", 1, wide=330), words("words", 2), picture("result", "gives", 3)]


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Plan(unittest.TestCase):
    def plans(self, *cases):
        """Each case is sheets, room and whether it is the window beside a chat. Every plan is whole, in the room and without overlaps."""
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "plan.js", folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(TRY, encoding="utf-8")
            done = subprocess.run(["node", "try.js", json.dumps(cases)], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        plans = json.loads(done.stdout)
        for (sheets, room, *_), (scale, boxes) in zip(cases, plans, strict=True):
            self.assertEqual(set(boxes), {sheet["id"] for sheet in sheets})
            for name, (left, top, wide, high) in boxes.items():
                self.assertGreaterEqual(min(left, top), 0, name)
                self.assertLessEqual((left + wide) * scale, room[0] + 1, name)
                self.assertLessEqual((top + high) * scale, room[1] + 1, name)
                for other, (x, y, w, h) in boxes.items():
                    self.assertTrue(other == name or left + wide <= x or x + w <= left or top + high <= y or y + h <= top, f"{name} and {other} in {room}")
        return plans

    def test_a_sheet_that_only_does_its_part_shows_none_of_comfyuis_buttons_and_an_empty_one_no_field(self):
        code = "import { bare } from './plan.js'; console.log(JSON.stringify([bare(2, false), bare(3, true)]))"
        done = subprocess.run(["node", "--input-type=module", "-e", code], cwd=HERE, capture_output=True, text=True, timeout=60)
        part, empty = json.loads(done.stdout)
        for button in ("advanced-inputs-button", "subgraph-enter-button"):
            self.assertIn(button, part)
            self.assertIn(button, empty)
        self.assertEqual(("node-widget" in part, "node-widget" in empty), (False, True))

    def test_what_is_written_under_a_picture_has_the_height_it_needs_when_it_gets_as_narrow_as_the_picture(self):
        ((_, boxes),) = self.plans(([words("words", 1, least=[760, 540, 500]), picture("result", "gives", 2)], (948, 1100), True))
        self.assertLess(boxes["words"][2], 760)
        self.assertGreaterEqual(boxes["words"][3], 540)

    def test_what_goes_in_lies_above_the_words_where_the_new_picture_gets_much_larger_by_it(self):
        short = [*CIRCLE[:2], words("words", 2, least=290, wants=290), CIRCLE[3]]
        tall = [picture("old", "given", 1, 0.68, 320), words("words", 2, least=290, wants=700), picture("result", "gives", 3, 0.68)]
        (_, boxes), (_, beside) = self.plans((short, WIDE, False), (tall, WIDE, False))
        self.assertGreater(boxes["result"][2], 900)
        self.assertGreater(boxes["words"][1], boxes["old"][1] + boxes["old"][3])
        self.assertLess(boxes["words"][1] + 60, boxes["result"][3])
        self.assertEqual(beside["words"][1], 0)

    def test_what_is_written_reaches_down_to_every_picture_that_goes_in(self):
        low = [*CIRCLE[:2], words("words", 2, least=280, wants=280), CIRCLE[3]]
        for scale, boxes in self.plans((low, WIDE, False), (low, SMALL, False)):
            self.assertGreaterEqual(boxes["words"][1] + boxes["words"][3] - boxes["mark"][1], 60)

    def test_the_parts_inside_are_as_high_as_what_is_on_them_and_those_below_move_up(self):
        file = {"start": [0, 0, 225, 330], "words": [0, 380, 225, 370], "one": [280, 0, 340, 330], "two": [680, 0, 340, 330], "steps": [280, 380, 740, 370], "last": [1080, 0, 450, 750]}
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "plan.js", folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(TRY, encoding="utf-8")
            needs = {"start": 260, "words": 370, "one": 420, "two": 300, "steps": 230, "last": 380}
            boxes = json.loads(subprocess.run(["node", "try.js", json.dumps(file), json.dumps(needs)], cwd=folder, capture_output=True, text=True, timeout=60, check=True).stdout)
        self.assertEqual({name: box[3] for name, box in boxes.items()}, needs)
        self.assertEqual([(box[0], box[2]) for box in boxes.values()], [(file[name][0], file[name][2]) for name in boxes])
        self.assertEqual((boxes["words"][1], boxes["steps"][1], boxes["last"][1]), (260 + 48, 420 + 48, 0))

    def test_beside_a_chat_a_part_comes_after_all_it_gets_something_from(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "plan.js", folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text("""import { inOrder } from './plan.js'
const flow = [['read', 'start'], ['start', 'move'], ['steps', 'move'], ['move', 'last'], ['outside', 'read']]
console.log(JSON.stringify([inOrder(['start', 'read', 'move', 'steps', 'last'], flow), inOrder(['b', 'a'], []), inOrder(['a', 'b'], [['a', 'b'], ['b', 'a']])]))""", encoding="utf-8")
            flow, free, circle = json.loads(subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, timeout=60, check=True).stdout)
        self.assertEqual(flow, ["read", "start", "steps", "move", "last"])
        self.assertEqual(free, ["b", "a"])
        self.assertEqual(sorted(circle), ["a", "b"])

    def test_two_that_go_in_lie_on_one_line_and_are_equally_high_under_the_new_picture(self):
        ((_, boxes),) = self.plans((CIRCLE, (948, 1130), True))
        self.assertEqual(boxes["old"][1], boxes["mark"][1])
        self.assertEqual(boxes["old"][3], boxes["mark"][3])
        self.assertLess(boxes["old"][2], boxes["result"][2])

    def test_a_title_inside_gets_the_room_it_needs_from_the_window_or_from_the_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "plan.js", folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text("""import { loosen } from './plan.js'
const boxes = new Map(Object.entries({ first: [0, 0, 200, 90], under: [0, 100, 200, 90], next: [240, 0, 200, 90], wide: [240, 100, 440, 90], other: [480, 0, 200, 90], last: [720, 0, 500, 300] }))
const out = (tight, room) => Object.fromEntries([...loosen(boxes, new Map(Object.entries(tight)), room, ['last', 360])].map(([id, box]) => [id, [box[0], box[2]]]))
console.log(JSON.stringify([out({ under: 30, next: 20 }, 100), out({ under: 30, next: 20 }, 0), out({ first: 400 }, 0), out({ first: -9 }, 80)]))""", encoding="utf-8")
            free, lent, least, none = json.loads(subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, timeout=60, check=True).stdout)
        self.assertEqual(free, {"first": [0, 230], "under": [0, 230], "next": [270, 220], "wide": [270, 460], "other": [530, 200], "last": [770, 500]})
        self.assertEqual(lent, {**free, "last": [770, 450]})
        self.assertEqual((least["first"], least["last"]), ([0, 340], [860, 360]))
        self.assertEqual(none, {"first": [0, 200], "under": [0, 200], "next": [240, 200], "wide": [240, 440], "other": [480, 200], "last": [720, 500]})

    def test_inside_the_picture_takes_the_room_at_its_right_and_no_more(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "plan.js", folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text("import { widen } from './plan.js'\nconsole.log(JSON.stringify([[1590, 740], [1590, 500], [1300, 740]].map(([wide, high]) => widen([900, 0, 400, 340], { ratio: 1.5, chrome: 74 }, { wide, high }))))", encoding="utf-8")
            boxes = json.loads(subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, timeout=60, check=True).stdout)
        self.assertEqual(boxes, [[900, 0, 690, 534], [900, 0, 639, 500], [900, 0, 400, 340]])

    def assertShape(self, box, ratio):
        self.assertAlmostEqual((box[2] - 16) / (box[3] - 90), ratio, delta=0.02)

    def test_a_card_is_whole_at_full_size_in_every_window(self):
        cases = [(ratio, room) for ratio in (1.46, 1, 0.68) for room in (WIDE, SMALL, LOW)]
        for (ratio, _), (scale, boxes) in zip(cases, self.plans(*(([words("words", 1), picture("result", "gives", 2, ratio)], room, False) for ratio, room in cases))):
            self.assertEqual(scale, 1)
            self.assertShape(boxes["result"], ratio)
            self.assertEqual(boxes["words"][2:], [560, 420])

    def test_beside_a_chat_too(self):
        cases = [(ratio, room) for ratio in (1.46, 1, 0.68) for room in ((528, 860), (628, 860), (728, 860), (928, 640))]
        for (ratio, _), (scale, boxes) in zip(cases, self.plans(*(([words("words", 1), picture("result", "gives", 2, ratio)], room, True) for ratio, room in cases))):
            self.assertGreaterEqual(scale, 0.9)
            self.assertShape(boxes["result"], ratio)
            self.assertGreaterEqual(boxes["words"][3], 330)

    def test_the_picture_lies_where_it_is_larger(self):
        (_, tall), (_, flat) = self.plans(*(([words("words", 1), picture("result", "gives", 2, ratio)], PANE, True) for ratio in (0.68, 1.9)))
        self.assertGreater(tall["result"][0], tall["words"][2])
        self.assertGreater(flat["words"][1], flat["result"][3])

    def test_beside_a_chat_the_picture_is_above_and_as_wide_as_there_is_room(self):
        ((scale, boxes),) = self.plans((CARD, (948, 1100), True))
        self.assertEqual((scale, boxes["result"][:3]), (1, [0, 0, 948]))
        self.assertEqual((boxes["words"][0], boxes["words"][2]), (0, 948))
        self.assertGreater(boxes["words"][1], boxes["result"][3])

    def test_beside_a_chat_what_one_writes_comes_before_places_that_may_stay_empty(self):
        empty = {**words("empty", 1, 160, 160), "kind": "words"}
        for _, boxes in self.plans(([empty, words("words", 2), picture("result", "gives", 3)], (948, 1130), True), ([empty, words("words", 2), picture("result", "gives", 3)], PANE, True)):
            self.assertLess(boxes["words"][1], boxes["empty"][1])

    def test_what_goes_in_is_there_in_every_window(self):
        today = [{**sheet, "chrome": 210} if sheet["kind"] == "given" else sheet for sheet in CIRCLE]
        for scale, _ in self.plans(*((sheets, *where) for sheets in (CIRCLE, today, today[1:]) for where in ((WIDE, False), (SMALL, False), (PANE, True), ((528, 860), True)))):
            self.assertGreaterEqual(scale, 0.8)

    def test_the_words_give_way_before_the_picture(self):
        (_, long), (_, short) = self.plans(([words("words", 1, 330, 2000), CARD[1]], WIDE, False), (CARD, WIDE, False))
        self.assertEqual(long["words"][3], WIDE[1])
        self.assertEqual(long["result"], short["result"])

    def test_an_empty_slip_is_as_high_as_the_picture(self):
        ((_, boxes),) = self.plans(([words("words", 1, open=True), picture("result", "gives", 2, 1)], WIDE, False))
        self.assertEqual(boxes["words"][3], boxes["result"][3])


if __name__ == "__main__":
    unittest.main()
