import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WALL = Path(__file__).parent / "page" / "wall"
BEGIN = """
import { difference } from './difference.js'
import { broughtBack, chosen, group, isLater, touches } from './rounds.js'
const none = { best: 0, kept: [], passed: [], want: [], said: [] }
const wall = (count, more = {}) => ({ drafts: Array.from({ length: count }, (_, at) => ({ number: at + 1, prompt: String(at), ...more.each?.(at) })), rating: none, coming: more.coming ?? 0 })
function play(its, pick) {
  const seen = []
  for (let lying; (lying = group(its))?.length;) {
    const left = touches(its), number = pick(lying, seen.length, isLater(its))
    seen.push({ lying, left, number })
    its = { ...its, rating: { ...its.rating, ...chosen(its, lying, number) } }
  }
  return { seen, rating: its.rating }
}
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Rounds(unittest.TestCase):
    """Which four drafts lie side by side, and what the rating says after each touch."""

    @staticmethod
    def told(what):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("rounds.js", "difference.js"):
                shutil.copy(WALL / name, folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "scene.js").write_text(f"{BEGIN}\nconsole.log(JSON.stringify({what}))", encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        if done.stderr:
            raise AssertionError(done.stderr)
        return json.loads(done.stdout)

    def test_a_wall_of_32_takes_eleven_touches_and_one_of_16_five_and_the_count_says_so(self):
        for count, wanted in ((32, 11), (16, 5), (5, 3), (4, 1), (30, 11)):
            its = self.told(f"play(wall({count}), (lying, at) => lying[at % lying.length])")
            self.assertEqual([one["left"] for one in its["seen"]], [*range(wanted, 0, -1)], count)
            self.assertEqual((its["rating"]["best"], len(its["rating"]["kept"])), (its["seen"][-1]["number"], -(-count // 4)))

    def test_every_draft_is_seen_once_before_two_that_were_kept_meet(self):
        its = self.told("play(wall(32), lying => lying[0])")
        self.assertEqual(sorted(number for one in its["seen"][:8] for number in one["lying"]), [*range(1, 33)])
        kept = {one["number"] for one in its["seen"][:8]}
        self.assertTrue(all({*one["lying"]} <= kept for one in its["seen"][8:]))

    def test_none_of_all_leaves_nothing_and_one_of_all_ends_at_once(self):
        self.assertEqual(self.told("play(wall(32), () => 0).rating")["best"], 0)
        its = self.told("play(wall(32), (lying, at) => at === 5 ? lying[2] : 0)")
        self.assertEqual((len(its["seen"]), its["rating"]["best"], its["rating"]["kept"]), (8, its["seen"][5]["number"], [its["seen"][5]["number"]]))

    def test_drafts_alike_do_not_meet_while_others_are_there(self):
        groups = self.told("play(wall(32, { each: at => ({ parts: ['m' + at % 8, 's', '', 'l' + at % 16, ''] }) }), lying => lying[0]).seen.slice(0, 8).map(one => one.lying)")
        self.assertTrue(all(len({(number - 1) % 8 for number in group}) == 4 for group in groups), groups)
        groups = self.told("play(wall(32, { each: at => ({ prompt: at % 2 ? 'view ' + at % 16 : 'plain' }) }), lying => lying[0]).seen.slice(0, 8).map(one => one.lying)")
        self.assertTrue(all(sum(number % 2 for number in group) <= 2 for group in groups), groups)

    def test_a_dark_one_that_is_brought_back_meets_the_others_again(self):
        its = self.told("(() => { const first = play(wall(8), lying => lying[0]).rating, now = { ...first, ...broughtBack(first, first.passed[0][0]) }; return [first, now, group({ ...wall(8), rating: now })] })()")
        first, now, lying = its
        back = first["passed"][0][0]
        self.assertEqual((now["best"], back in now["kept"], any(back in group for group in now["passed"]), sorted(lying)), (0, True, False, sorted([first["best"], back])))

    def test_while_drafts_arrive_a_group_waits_until_four_are_there(self):
        self.assertEqual(self.told("[group(wall(3, { coming: 29 })), group(wall(4, { coming: 28 })), group(wall(6, { coming: 26 })).length, group(wall(3)), touches(wall(4, { coming: 28 }))]"), [None, [1, 2, 3, 4], 4, [1, 2, 3], 11])

    def test_only_what_a_touch_changes_is_written_down(self):
        before = {"best": 0, "kept": [3, 1], "passed": [[2, 4]], "want": [], "said": [{"number": 1, "words": "darker"}]}
        for change, given, away in (
            ({}, {}, {}),
            ({"kept": [3, 1, 7], "passed": [[2, 4], [5, 6]]}, {"kept": [7], "passed": [[5, 6]]}, {}),
            ({"kept": [1, 3], "passed": [[2, 4], [1]], "best": 3}, {"best": 3, "kept": [3], "passed": [[1]]}, {}),
            ({"kept": [3, 1, 2], "passed": [[4]]}, {"kept": [2], "passed": [[4]]}, {"passed": [[2, 4]]}),
            ({"kept": [3]}, {}, {"kept": [1]}),
            ({"kept": [], "passed": []}, {}, {"kept": [3, 1], "passed": [[2, 4]]}),
            ({"said": [{"number": 1, "words": "darker", "at": [0.2, 0.2]}]}, {"said": [{"number": 1, "words": "darker", "at": [0.2, 0.2]}]}, {}),
            ({"said": []}, {}, {"said": [{"number": 1, "words": "darker"}]}),
        ):
            self.assertEqual(self.told(f"difference({json.dumps(before)}, {json.dumps({**before, **change})})"), {"rating": given, "take_back": away}, change)

@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Frames(unittest.TestCase):
    def test_where_more_lies_below_the_last_row_is_cut(self):
        code = "import { framesIn } from './frames.js'\nconst cut = (width, height, ratio) => { const { columns, wide } = framesIn(32, width, height, ratio), rows = (height - 6) / (wide / ratio + 28); return [32 / columns > rows, rows % 1] }\nconst seen = []\nfor (const [width, ratio] of [[370, 2 / 3], [370, 3 / 2], [340, 2 / 3], [370, 1]]) for (let height = 300; height < 520; height += 7) seen.push(cut(width, height, ratio))\nconsole.log(JSON.stringify(seen))"
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(WALL / "frames.js", folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "scene.js").write_text(code, encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        for more, share in json.loads(done.stdout):
            self.assertTrue(not more or 0.29 < share < 0.71, (more, share))
