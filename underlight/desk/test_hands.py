import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HANDS = Path(__file__).parent / "page" / "hands.js"
STAGE = """
import { hands } from './hands.js'
const rest = ms => new Promise(done => setTimeout(done, ms))
let turns = 1, answer = sent => ({ sheet: 'a', version: 'v1', turned: Object.fromEntries(Object.entries(sent.settings).map(([name, to]) => [name, { to }])), outside: null, turns: ++turns })
const sent = [], seen = []
const table = hands({ send: async message => { sent.push(message); await rest(5); return answer(message) }, changed: answered => seen.push([answered, table?.news().turned.cfg?.to]) })
table.take({ sheet: 'a', version: 'v1', turned: {}, turns: 1 })
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Hands(unittest.TestCase):
    """One page's side of a sheet that several hands turn."""

    def played(self, scene):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HANDS, folder)
            Path(folder, "package.json").write_text('{"type": "module"}')
            Path(folder, "scene.js").write_text(STAGE + scene + "\nprocess.exit(0)", encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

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
table.turn({ cfg: 4 }); await rest(50); table.turn({ cfg: 5, steps: 9 }); await rest(50)
lost = false; await rest(1800)
console.log(JSON.stringify([sent.at(-1).settings, table.names()]))""")
        self.assertEqual((sent, own), ({"cfg": 5, "steps": 9}, []))

    def test_what_the_desk_refuses_goes_back_to_what_it_knows(self):
        self.assertEqual(self.played("""
answer = () => ({ refused: { code: 'unknown_setting' } })
table.turn({ glow: 4 }); await rest(100)
console.log(JSON.stringify([table.names(), seen.length > 1]))"""), [[], True])


if __name__ == "__main__":
    unittest.main()
