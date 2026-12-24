import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
PAGE = HERE.parent / "desk" / "page"
CLOCK = PAGE.with_name("pretended_clock.js")
STAND_INS = {
    "app.js": """
export const field = { name: 'prompt', value: 'a cat' }
globalThis.writes = false
globalThis.window = globalThis
globalThis.addEventListener = () => {}
globalThis.document = { hidden: false, hasFocus: () => true, addEventListener() {}, documentElement: { dataset: {} }, get activeElement() { return { matches: () => globalThis.writes } } }
export const app = { extensionManager: { workflow: {} }, canvas: {}, graph: {} }
""",
    "api.js": "export const api = { addEventListener() {}, dispatchEvent() {} }\n",
    "hub.js": """
export const heard = [], asked = []
export const hear = act => { heard.push(act) }
export const answers = {}
export async function ask(name, given) { asked.push([name, given]); return answers[name]?.(given) ?? null }
""",
    "moment.js": "export const showPicture = () => {}\n",
    "table.js": "export const front = () => ({ serialize: () => ({}) })\nexport const quietly = act => act()\nexport const stands = []\nexport const standing = act => { stands.push(act) }\nexport const box = {}\nexport const markOf = () => null\n",
    "sheet.js": """
import { field } from './app.js'
import { stands } from './table.js'
export const lays = [], ink = { name: 'ink', strength: 1, trigger: '' }
/** What the desk knows: the versions with their model and styles, and what is turned. */
export const server = { on: 'v1', turned: {}, turns: 1, versions: { v1: ['moss', [ink]], v2: ['moss', [ink]], v3: ['anima', []] } }
export function laid(version, settings = {}) {
  const [choice, worn] = server.versions[version], styles = settings.styles ?? worn
  const its = { sheet: 'a', version, card: 'text_to_picture', choice, parts: [], idea: 'a cat', prompt: 'a cat', shown: { filename: version }, recipe: { bind: {}, cards: {} }, settings: styles.length ? { styles } : {} }
  return { version, turned: version === server.on ? { ...server.turned } : {}, outside: null, turns: server.turns, on_top: true, touched: [], lead: '', words: 'a cat', stands_for: [], drew_with: choice, back: {}, document: { extra: { underlight: its } } }
}
let known = laid('v1'), mark = { ...known.document.extra.underlight }
export const current = () => mark
export const facts = () => known
export const keep = next => { known = next }
export const fields = name => name === 'prompt' ? [field] : []
export const valueOf = name => fields(name)[0].value
export const wordFor = (name, value) => value
export const widget = () => undefined
export const unwritten = () => ({})
export const strengths = () => []
export const worn = () => mark.settings.styles
export const refresh = () => {}
export const isBroken = version => ['failed', 'stopped'].includes(version?.state)
export async function open(sheet, version, dress = {}) {
  lays.push([version, dress.settings ?? null])
  field.value = 'a cat'
  known = laid(version, dress.settings)
  mark = { ...known.document.extra.underlight }
  stands.forEach(act => act([], 'open'))
  return known
}
""",
}
HEAD = """
import { rest } from './pretended_clock.js'
import { app, field } from './app.js'
import { lays, laid, current, server } from './sheet.js'
import { answers, heard } from './hub.js'
import { stands } from './table.js'
const live = await import('./live.js')
answers.lay_sheet = ({ version }) => laid(version)
answers.turn_by_hand = ({ settings }) => {
  if (server.on !== current().version) Object.assign(server, { on: current().version, turned: {} })
  for (const [name, to] of Object.entries(settings)) server.turned[name] = { to, by: 'person', held: true }
  return { sheet: 'a', version: current().version, turned: { ...server.turned }, outside: null, turns: ++server.turns }
}
const turned = its => { Object.assign(server.turned, its); for (const act of heard) act({ kind: 'turned', sheet: 'a', version: current().version, turned: { ...server.turned }, outside: null, turns: ++server.turns }) }
const comes = version => { server.turned = {}; for (const act of heard) act({ kind: 'sheet', sheet: { id: 'a', now: version, outside: null, turns: ++server.turns, versions: Object.entries(server.versions).map(([id, [choice, styles]]) => ({ id, choice, state: 'done', picture: `${id}.png`, prompt: 'a cat', touched: [], turned: {}, given_back: {}, idea: 'a cat', settings: { styles } })) } }) }
const off = { styles: { to: [], was: [], by: 'person', held: true } }
stands.forEach(act => act([], 'open'))
await rest(50)
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Live(unittest.TestCase):
    """A sheet in ComfyUI's editor while somebody else goes on with it."""

    def played(self, scene: str):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            place.joinpath("live.js").write_text((HERE / "live.js").read_text(encoding="utf-8").replace("/scripts/", "./").replace("/underlight/page/hands.js", "./hands.js"), encoding="utf-8")
            shutil.copy(PAGE / "hands.js", place)
            shutil.copy(CLOCK, place)
            shutil.copy(HERE / "lamps.js", place)
            for name, code in STAND_INS.items():
                place.joinpath(name).write_text(code, encoding="utf-8")
            place.joinpath("package.json").write_text('{"type": "module"}')
            place.joinpath("scene.js").write_text(HEAD + scene + "\nprocess.exit(0)", encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return json.loads(done.stdout)

    def test_a_style_that_is_taken_off_lays_the_sheet_anew_once(self):
        lays = self.played("turned(off); await rest(1200)\nconsole.log(JSON.stringify(lays))")
        self.assertEqual(lays, [["v1", {"styles": []}]])

    def test_a_sheet_waits_with_another_style_while_somebody_writes_on_it(self):
        during, words, after = self.played("""
globalThis.writes = true; field.value = 'a cat in the rain'
turned(off); await rest(1200)
const during = lays.length, words = field.value
globalThis.writes = false; await rest(300)
console.log(JSON.stringify([during, words, lays]))""")
        self.assertEqual((during, words, after), (0, "a cat in the rain", [["v1", {"styles": []}]]))

    def test_a_version_of_another_kind_waits_until_the_field_is_left_and_is_told(self):
        during, told, words, after, over, still, kept = self.played("""
globalThis.writes = true; current().idea = field.value = 'a cat in the rain'
comes('v2'); await rest(100); comes('v3'); await rest(1200)
const during = lays.length, told = live.came(), words = field.value
globalThis.writes = false; await rest(400)
console.log(JSON.stringify([during, told, words, lays, live.came(), [server.on, server.turned.idea?.to], field.value]))""")
        self.assertEqual((during, told, words), (0, {"drawing": False}, "a cat in the rain"))
        self.assertEqual((after, over), ([["v3", None]], None))
        self.assertEqual((still, kept), (["v3", "a cat in the rain"], "a cat in the rain"), "the words go along")

    def test_the_button_draws_with_the_style_that_waits(self):
        before, after = self.played("""
globalThis.writes = true
turned(off); await rest(300)
const before = lays.length
await live.beforeDrawing()
console.log(JSON.stringify([before, lays]))""")
        self.assertEqual((before, after), (0, [["v1", {"styles": []}]]))


if __name__ == "__main__":
    unittest.main()
