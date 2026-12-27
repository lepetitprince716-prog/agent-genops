import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PAGE = Path(__file__).parent / "page"
CLOCK = PAGE.with_name("pretended_clock.js")
STAGE = """
import { rest } from './pretended_clock.js'
import { hands } from './hands.js'
let turns = 1, answer = sent => ({ sheet: 'a', version: 'v1', turned: Object.fromEntries(Object.entries(sent.settings).map(([name, to]) => [name, { to }])), outside: null, turns: ++turns })
const sent = [], seen = []
const table = hands({ send: async message => { sent.push(message); await new Promise(done => setTimeout(done, 5)); return answer(message) }, changed: answered => seen.push([answered, table?.news().turned.cfg?.to]) })
table.take({ sheet: 'a', version: 'v1', turned: {}, turns: 1 })
"""


def played(test, script, scene):
    """What a scene with one script of the page writes."""
    with tempfile.TemporaryDirectory() as folder:
        shutil.copy(PAGE / script, folder)
        shutil.copy(CLOCK, folder)
        Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
        Path(folder, "scene.js").write_text(scene + "\nprocess.exit(0)", encoding="utf-8")
        done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
    test.assertEqual(done.stderr, "")
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Hands(unittest.TestCase):
    """One page's side of a sheet that several hands turn."""

    def played(self, scene):
        return played(self, "hands.js", STAGE + scene)

    def test_a_drag_is_sent_ten_times_a_second_at_most_and_always_with_its_last_value(self):
        took, sent = self.played("""
const began = Date.now()
for (let cfg = 1; cfg <= 50; cfg++) { table.turn({ cfg }, { still: true }); await rest(10) }
const took = Date.now() - began
table.rest(); await rest(400)
console.log(JSON.stringify([took, sent.map(({ settings, still }) => [settings.cfg, still])]))""")
        self.assertLessEqual(len(sent), took / 100 + 3)
        self.assertEqual(sent[-1], [50, False])
        self.assertTrue(all(still for _, still in sent[:-1]))

    def test_a_finger_that_rests_on_a_value_has_not_let_go(self):
        lying, up = self.played("""
let down = true
const quiet = hands({ holds: () => down, send: async message => { sent.push(message); return answer(message) }, changed() {} })
quiet.take({ sheet: 'a', version: 'v1', turned: {}, turns: 1 })
quiet.turn({ cfg: 4 }, { still: true }); await rest(4300)
const lying = sent.map(({ still }) => still)
down = false; await rest(2200)
console.log(JSON.stringify([lying, sent.at(-1).still]))""")
        self.assertGreater(len(lying), 2)
        self.assertEqual((all(lying), up), (True, False))

    def test_nothing_moves_under_the_hand_and_the_last_hand_wins(self):
        during, after, late = self.played("""
answer = () => ({ sheet: 'a', version: 'v1', turned: { cfg: { to: 6 } }, turns: ++turns })
table.turn({ cfg: 6 }, { still: true }); await rest(150)
table.take({ sheet: 'a', version: 'v1', turned: { cfg: { to: 2 } }, turns: ++turns })
const during = table.own('cfg').value
table.rest(); await rest(250)
const after = [table.own('cfg') ?? null, table.news().turned.cfg.to]
table.take({ sheet: 'a', version: 'v1', turned: { cfg: { to: 3 } }, turns: 2 })
console.log(JSON.stringify([during, after, table.news().turned.cfg.to]))""")
        self.assertEqual((during, after, late), (6, [None, 6], 6))

    def test_what_was_turned_while_nobody_answered_goes_out_later(self):
        sent, own = self.played("""
let lost = true; const real = answer
answer = message => lost ? null : real(message)
table.turn({ cfg: 4, seed: 7 }); await rest(50); table.turn({ cfg: 5, steps: 9 }); await rest(50)
lost = false; await rest(1800)
console.log(JSON.stringify([sent.at(-1).settings, table.names()]))""")
        self.assertEqual((sent, own), ({"cfg": 5, "seed": 7, "steps": 9}, []))

    def test_what_the_desk_refuses_goes_back_to_what_it_knows(self):
        self.assertEqual(self.played("""
answer = () => ({ refused: { code: 'unknown_setting' } })
table.turn({ glow: 4 }); await rest(100)
console.log(JSON.stringify([table.names(), seen.length > 1]))"""), [[], True])


SHEET = """
import { staying } from './staying.js'
const version = (id, picture = id + '.png') => ({ id, picture })
const before = { id: 'a', now: 'v1', versions: [version('v1')] }, after = { id: 'a', now: 'v2', versions: [version('v1'), version('v2', '')] }
const told = ({ sheet, stays, came }) => [sheet.now, sheet.versions.length, stays, came]
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class ToolInTheHand(unittest.TestCase):
    """A tool lies on a picture while somebody else goes on with its sheet."""

    def test_the_picture_under_a_tool_stays_and_what_came_is_told(self):
        held, free = played(self, "staying.js", SHEET + "console.log(JSON.stringify([told(staying(before, after, true)), told(staying(before, after, false))]))")
        self.assertEqual(held, ["v1", 2, "v1", ["v2"]])
        self.assertEqual(free, ["v2", 2, "", []])

    def test_another_sheet_takes_its_place_and_a_picture_that_is_drawn_anew_waits(self):
        """Drawn once more, the version keeps its name while its picture goes. What is begun on the old one would go with it."""
        other, anew, gone = played(self, "staying.js", SHEET + """
const other = { ...after, id: 'b' }, anew = { ...after, versions: [version('v1', 'again.png'), version('v2')] }
console.log(JSON.stringify([other, anew, null].map(sheet => staying(before, sheet, true)).map(({ sheet, stays }) => [sheet?.now ?? null, stays, sheet?.versions[0].picture])))""")
        self.assertEqual((other, anew, gone), (["v2", "", "v1.png"], ["v1", "v1", "v1.png"], [None, "", None]))

    def test_a_tool_that_is_put_away_takes_nobody_back_who_went_on(self):
        """Somebody wrote on the newer version, in ComfyUI's editor for example. The old picture on top would take their words away."""
        told = played(self, "staying.js", SHEET + """
const { comesBack } = await import('./staying.js')
console.log(JSON.stringify([['v1', after, false], ['v1', after, true], ['v2', after, false]].map(given => comesBack(...given))))""")
        self.assertEqual(told, [True, False, False])

    def test_what_was_begun_is_there_after_the_tool_and_after_a_reload(self):
        again, after_reload, made, room = played(self, "begun.js", """
const lying = new Map(), full = { most: 1e9 }
globalThis.sessionStorage = { getItem: key => lying.get(key) ?? null, setItem(key, value) { if (value.length > full.most) throw new Error('full'); lying.set(key, value) } }
globalThis.addEventListener = (what, act) => { globalThis.leave = act }
const { begun } = await import('./begun.js')
begun('slipOn', 'a/v1').keep({ words: 'a hat', strokes: [[0.123456789, 1]] })
const again = begun('slipOn', 'a/v1').had.words
leave()
const { begun: anew, made: done } = await import('./begun.js?again')
const after = [anew('slipOn', 'a/v1').had, anew('lampOn', 'a/v1').had]
done('slipOn', 'a/v1')
const gone = anew('slipOn', 'a/v1').had
full.most = 60
anew('one', 'x').keep('x'.repeat(40)); anew('two', 'x').keep('y'.repeat(30)); leave()
console.log(JSON.stringify([again, after, gone, JSON.parse(lying.get('underlight-begun')).map(([key]) => key)]))""")
        self.assertEqual(again, "a hat")
        self.assertEqual(after_reload, [{"words": "a hat", "strokes": [[0.12346, 1]]}, None])
        self.assertEqual((made, room), (None, ["two x"]))

    def test_the_page_opens_whatever_lies_where_begun_work_is_kept(self):
        self.assertEqual(played(self, "begun.js", """
const found = []
for (const kept of [null, '', '{', 'null', '5', '"words"', '{"a": 1}', '[1, null, [], [7, 8]]', '[null, ["slipOn a/v1", {"words": "a hat"}]]']) {
  globalThis.sessionStorage = { getItem: () => kept }
  const { begun } = await import(`./begun.js?${found.length}`)
  found.push(begun('slipOn', 'a/v1').had?.words ?? null)
}
console.log(JSON.stringify(found))"""), [None] * 8 + ["a hat"])

    def test_one_of_five_begins_at_nothing(self):
        begun, further, whole = played(self, "going.js", """
const { goesOn } = await import('./going.js')
let its = {}
const begun = []
for (let place = 1; place <= 5; place++) {
  its = goesOn(its, { share: (place - 1) / 5, place, of_place: 0 })
  begun.push([its.place, its.ofPlace, its.preview ?? null])
  its = goesOn(goesOn(its, { share: (place - .5) / 5, place, of_place: .5 }), { number: place * 10, place })
}
console.log(JSON.stringify([begun, [its.ofPlace, its.preview], goesOn({ since: 1, share: .3 }, { share: .4 }).share]))""")
        self.assertEqual(begun, [[place, 0, None] for place in range(1, 6)])
        self.assertEqual((further, whole), ([0.5, 50], 0.4))

    def test_a_wrong_hand_is_known_before_it_is_drawn(self):
        """Repairing a hand nearly always fails, so the slip says it while somebody writes."""
        mends = ["Repair the hand.", "fix her fingers", "six fingers on his hand, too many", "修一下手", "手画坏了", "手指多了一根", "手を直して", "指がおかしい", "손을 고쳐 줘"]
        others = ["put a gold ring on her finger", "she waves with this hand", "把手表修好", "给她戴手套", "手袋を直して", "fix the lamp", "손목시계를 고쳐 줘", "", "make her smile"]
        known = played(self, "slip/hand.js", f"import {{ wrongHand }} from './hand.js'; console.log(JSON.stringify([{json.dumps(mends)}, {json.dumps(others)}].map(all => all.filter(wrongHand))))")
        self.assertEqual(known, [mends, []])


if __name__ == "__main__":
    unittest.main()
