import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from underlight.hub import places

EDITOR = places.PACK / "editor"
CODE = {path.name: path.read_text(encoding="utf-8") for path in EDITOR.glob("*.*") if path.suffix in (".js", ".css")}
READABLE = 4.5


def light(colour):
    parts = [int(colour[at:at + 2], 16) / 255 for at in (1, 3, 5)]
    red, green, blue = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one, other):
    dark, bright = sorted((light(one), light(other)))
    return (bright + 0.05) / (dark + 0.05)


class Editor(unittest.TestCase):
    def test_everything_written_on_a_sheet_can_be_read(self):
        skins = re.findall(r"id: '(\w+)'(.*?)\n  \}", CODE["skins.js"], re.S)
        self.assertEqual({name for name, _ in skins}, {"lit", "night"})
        for name, body in skins:
            colour = dict(re.findall(r"(\w+): '(#\w{6})'", body))
            for ink, paper in (("youInk", "you"), ("ink", "sheet"), ("ink", "well"), ("soft", "sheet"), ("litInk", "lit")):
                self.assertGreaterEqual(contrast(colour[ink], colour[paper]), READABLE, f"{name}: {ink} on {paper}")

    def test_every_word_the_editor_says_is_there(self):
        words = {}
        for file in places.PACK.rglob("texts/en.json"):
            words |= json.loads(file.read_text(encoding="utf-8"))
        said = {key for code in CODE.values() for key in re.findall(r"say\('([\w.]+)'", code)}
        self.assertTrue(said)
        self.assertEqual({key for key in said - set(words) if (places.PACK / key.partition(".")[0]).is_dir()}, set())

    def test_nothing_is_fetched_from_elsewhere(self):
        """ComfyUI loads every script in this folder for everybody, also without a net."""
        for name, code in CODE.items():
            self.assertEqual(re.findall(r"(?:from|import\(|url\(|fetch\()\s*['\"`](?:https?:)?//[^'\"`]+", code), [], name)
            for wanted in re.findall(r"from '\./([\w.]+)'", code):
                self.assertIn(wanted, CODE, name)

    def test_the_names_other_scripts_build_on_are_there(self):
        for name, given in {"table.js": ("sheets", "standing", "quietly"), "moment.js": ("moment", "follow"), "own.js": ("own",)}.items():
            for each in given:
                self.assertRegex(CODE[name], rf"export function {each}\(", name)
        for name, code in CODE.items():
            for wanted, source in re.findall(r"import \{([^}]*)\} from '\./([\w.]+)'", code):
                for each in re.split(r"\s*,\s*", wanted.strip()):
                    self.assertRegex(CODE[source], rf"export (?:async )?(?:function|const|let|class) {each}\b", f"{name} takes {each} from {source}")

    def test_a_document_is_looked_at_before_anything_of_it_is_touched(self):
        """ComfyUI tells every script about every file, also about those that are not ours."""
        for hook in ("beforeConfigureGraph", "afterConfigureGraph", "afterLoadGraph"):
            body = re.search(rf"  (?:async )?{hook}\(.*?\n  \}},", CODE["settle.js"], re.S).group()
            self.assertRegex(body, r"^(?:[^\n]*\n){1,2}[^\n]*(?:markOf\(graph\)|extra\?\.underlight)\)[^\n]*return", hook)

    def test_the_persons_settings_are_never_written(self):
        for name, code in CODE.items():
            self.assertEqual(re.findall(r"setting(?:s\(\))?\.set\w*\(|storeSetting\w*\(", code), [], name)


STAGE = {
    "page.js": "globalThis.document = globalThis.window = Object.assign(new EventTarget(), { documentElement: { dataset: {} } }); globalThis.setInterval = () => 0",
    "app.js": "export const app = { graph: null, canvas: { setDirty() {} }, extensionManager: { workflow: { openWorkflows: [] } }, loadGraphData: async document => { globalThis.lay(document) } }",
    "api.js": "export const api = new EventTarget()",
    "hub.js": "export const asked = []\nexport const ask = async (name, given) => { asked.push([name, given]); return globalThis.answer(name, given) }\nexport const say = key => key, hear = () => {}",
    "moment.js": "export const showPicture = () => {}", "slip.js": "export const closeSlip = () => {}, copyLetter = () => {}, showSlip = () => {}, note = {}",
    "table.js": "export const markOf = graph => graph?.extra.underlight, quietly = act => act(), front = () => globalThis.shown?.(), standing = act => { globalThis.stand = act }, sheets = () => globalThis.lying?.() ?? []", "underlight.js": "", "yellow.js": "export const markYellow = marks => { globalThis.yellow = marks.map(([, name]) => name) }",
}
"""What `sheet.js` and `live.js` stand on in ComfyUI's page, as little of it as it takes."""
SCENE = """
import { rest } from './pretended_clock.js'
import './page.js'
import { app } from './app.js'
import { asked } from './hub.js'
import * as sheet from './sheet.js'
const VALUES = { anima: { steps: 8, seed: 5 }, moss: { steps: 15, cfg: 3, seed: 5 } }
globalThis.lay = document => {
  const settings = document.extra.underlight.settings
  app.graph = { extra: document.extra, nodes: [{ id: 1, properties: { underlight: 'draw' }, widgets: Object.entries({ prompt: document.words, ...settings }).map(([name, value]) => ({ name, value })), addWidget(type, name, value, callback) { const its = { name, value, callback }; this.widgets.push(its); return its } }] }
}
const top = { id: 'v1', choice: 'anima', prompt: 'a boat', touched: [], given_back: {}, settings: VALUES.anima, state: 'done' }
globalThis.answer = (name, { sheet, version, model = 'anima', settings = {}, words = 'a boat' }) => {
  if (name === 'give_back') return { next_time: {} }
  if (name === 'read_sheet') return { id: 'abcd', now: 'v1', turns: 2, versions: [top] }
  const free = { ...VALUES[model], ...top.given_back }, now = { ...free, ...settings }
  const underlight = { sheet, version, choice: model, settings: now, recipe: { bind: Object.fromEntries(['prompt', ...Object.keys(now)].map(each => [each, [`draw.${each}`]])) } }
  const touched = [...top.touched, ...Object.keys(settings).filter(each => settings[each] !== free[each])]
  return { sheet, version, title: 'a boat', words, free, held: top.touched, touched, as_drawn: model === 'anima', on_top: true, drew_with: 'anima', turned: {}, turns: 1, outside: null, dials: Object.keys(now).filter(each => each !== 'seed'), presets: [], brought: [], kinds: ['anima', 'moss'].map(id => ({ id, name: id, reads: [] })), document: { words, extra: { underlight } } }
}
globalThis.shown = () => app.graph
const live = await import('./live.js'), opens = async (...given) => { await sheet.open(...given); await sheet.dress(); globalThis.stand([], 'open') }
const kind = async model => { sheet.refresh(); await app.graph.nodes[0].widgets.find(each => each.name === 'underlight_kind').callback(model); await sheet.dress() }
Object.defineProperty(globalThis, 'steps', { get: () => sheet.widget('steps').widget.value })
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Turned(unittest.TestCase):
    """What the fields of a sheet do when its model changes or the person lets go of a value."""

    def played(self, scene):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            for name, code in STAGE.items():
                Path(folder, name).write_text(code, encoding="utf-8")
            for name in ("sheet.js", "live.js", "lamps.js", "aside.js", "said.js"):
                Path(folder, name).write_text(CODE[name].replace("/scripts/", "./").replace("/underlight/page/", "./"), encoding="utf-8")
            Path(folder, "table_itself.js").write_text(CODE["table.js"].replace("/scripts/", "./"), encoding="utf-8")
            for name in ("page/hands.js", "pretended_clock.js"):
                shutil.copy(EDITOR.parent / "desk" / name, folder)
            Path(folder, "scene.js").write_text(SCENE + scene, encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_another_model_gets_only_what_the_person_turned(self):
        change = "await sheet.dress(); %s; await kind('moss').catch(() => {}); console.log(JSON.stringify([asked.at(-1)[1].settings, steps]))"
        opened = "await sheet.open('abcd');"
        self.assertEqual(self.played(opened + change % ""), [{}, 15])
        self.assertEqual(self.played(opened + change % "sheet.put({ steps: 12 })"), [{"steps": 12}, 12])

    def test_a_sheet_the_desk_does_not_know_yet_lets_go_too(self):
        said = self.played("await sheet.open('abcd'); sheet.put({ steps: 12 }); await sheet.giveBack(); console.log(JSON.stringify([asked.map(([name]) => name), steps, yellow]))")
        self.assertEqual(said, [["lay_sheet", "lay_sheet"], 8, []])

    def test_what_was_given_back_in_the_chat_is_no_longer_yellow(self):
        said = self.played("""
top.touched = ['steps', 'seed']
await opens('abcd', 'v1')
sheet.refresh()
const before = yellow
top.touched = ['seed']
await live.follow({ id: 'abcd', now: 'v1', turns: 1, versions: [top] })
console.log(JSON.stringify([before, steps, yellow]))""")
        self.assertEqual(said, [["steps", "seed"], 8, ["seed"]])

    def test_a_file_from_another_desk_has_its_dials_and_nothing_in_yellow(self):
        said = self.played("""
await sheet.open('abcd', 'v1')
const mine = globalThis.answer
globalThis.answer = (name, given) => { if (given.version) throw new Error('unknown'); return mine(name, { ...given, settings: {} }) }
Object.assign(app.graph.extra.underlight, { sheet: 'wxyz', card: 'c', settings: { steps: 11, seed: 5 } })
sheet.put({ steps: 11 })
await sheet.dress().catch(() => {})
sheet.refresh()
console.log(JSON.stringify([asked.at(-1)[1], sheet.facts().dials, yellow]))""")
        self.assertEqual(said, [{"sheet": "wxyz", "empty_for": "c", "model": "anima", "standing": {"steps": 11, "seed": 5}}, ["steps"], []])

    def test_a_file_from_another_desk_stands_with_the_values_this_comfyui_takes(self):
        said = self.played("""
await sheet.open('abcd', 'v1')
const mine = globalThis.answer
globalThis.answer = (name, given) => { if (given.version) throw new Error('unknown'); return { ...mine(name, given), brought: [{ was: { steps: 0 }, now: { steps: 6 }, say: 'Steps: 6 instead of 0.', line: '6 instead of 0.' }] } }
Object.assign(app.graph.extra.underlight, { sheet: 'wxyz', card: 'c', settings: { steps: 0, seed: 5 } })
sheet.put({ steps: 0 })
await sheet.dress()
const { settings, brought } = app.graph.extra.underlight, line = sheet.broughtHere().map(({ line }) => line)
sheet.put({ steps: 9 })
console.log(JSON.stringify([settings, brought, line, yellow, sheet.broughtHere(), sheet.byHand()]))""")
        self.assertEqual(said, [{"steps": 6, "seed": 5}, {"steps": 6}, ["6 instead of 0."], ["steps"], [], {"steps": 9}])

    def test_a_card_handed_out_as_a_file_knows_nothing_of_the_file_before_it(self):
        said = self.played("""
await sheet.open('abcd', 'v1')
const mine = globalThis.answer
globalThis.answer = (name, given) => ({ ...mine(name, given), kinds: given.empty_for === 'colours' ? ['words', 'chart'].map(id => ({ id, name: id })) : [{ id: 'type', name: 'type' }] })
const load = async (card, choice) => {
  globalThis.lay({ words: '', extra: { underlight: { card, choice, settings: { steps: 8, seed: 5 }, recipe: { bind: { prompt: ['draw.prompt'], steps: ['draw.steps'], seed: ['draw.seed'] } } } } })
  await sheet.dress()
  return app.graph.nodes[0].widgets.some(({ name }) => name === 'underlight_kind')
}
const before = asked.length, kinds = [await load('colours', 'words'), await load('letters', 'type'), await load('colours', 'words')]
const given = asked.slice(before).map(([, { sheet, empty_for }]) => [sheet, empty_for])
await sheet.giveBack()
await sheet.lay({ model: 'moss' })
console.log(JSON.stringify([kinds, given, asked.slice(-2).map(([, { sheet, empty_for }]) => [sheet, empty_for])]))""")
        self.assertEqual(said, [[True, False, True], [["new", "colours"], ["new", "letters"]], [["new", "colours"]] * 2])

    def test_the_words_belong_on_the_sheet_of_the_prompt_and_what_is_no_setting_waits(self):
        said = self.played("""
document.querySelector = () => null
const field = (name, type = 'text') => ({ name, type }), node = (id, part, widgets, subgraph) => ({ id, type: part, properties: { underlight: part }, widgets, subgraph, graph: app.graph })
await sheet.open('abcd', 'v1')
const cards = { find: { show: [{ control: 'things' }] }, behind: { show: [{ control: 'prompt' }, { control: 'steps' }] }, flats: { parts: ['flats'], show: [{ control: 'shadow' }] }, save: { parts: ['save'], picture: true } }
app.graph.extra.underlight.recipe = { cards, bind: { prompt: ['words.value'], things: ['find.things'], steps: ['draw.steps'], shadow: ['flats.shadow'], colours: ['flats.colours'] } }
app.graph.nodes = [node(1, 'find', [field('things', 'customtext')], {}), node(2, 'behind', [field('prompt', 'customtext'), field('steps', 'number')], {}), node(3, 'flats', [field('shadow', 'toggle'), field('colours'), field('ground', 'toggle')]), node(4, 'save', [field('strokes', 'toggle'), field('filename_prefix')])]
app.canvas.graph = app.graph
sheet.facts().taken = ['things', 'colours']
const { sheets } = await import('./table_itself.js'), { aside, layOutField } = await import('./aside.js')
globalThis.lying = sheets
const before = aside([]).map(({ widget }) => widget.name)
layOutField(app.graph.nodes[3], app.graph.nodes[3].widgets[0])
const { wordless } = await import('./said.js')
globalThis.lying = () => sheets().filter(({ role }) => role !== 'writes').slice(1)
console.log(JSON.stringify([sheets().map(({ role }) => role), before, aside([]).filter(({ isOut }) => isOut).map(({ widget }) => widget.name), wordless().node.id]))""")
        self.assertEqual(said, [["numbers", "writes", "numbers", "gives"], ["things", "colours", "ground", "strokes"], ["strokes"], 3])

    def test_a_value_that_comes_from_another_sheet_is_no_field_of_this_one(self):
        said = self.played("""
document.querySelector = () => null
const { fed } = await import('./aside.js')
const node = { id: 7, inputs: [{ name: 'strokes', widget: { name: 'strokes' }, link: 3 }, { name: 'shadow', widget: { name: 'shadow' }, link: null }, { name: 'picture', link: 4 }] }
console.log(JSON.stringify([fed({ node, role: 'numbers' }), fed({ node, role: 'given' })]))""")
        self.assertEqual(said, [[[7, "strokes"]], []])

    def test_the_button_is_measured_again_when_only_its_sheet_was_moved(self):
        said = self.beside("reach.js", {
            "app.js": "export const app = { canvas: { graph: 1, ds: { scale: 1 } } }",
            "table.js": "export const front = () => 1, standing = act => { globalThis.stand = act }",
            "go.js": """
globalThis.watched = new Map()
globalThis.MutationObserver = class { constructor(act) { this.act = act } observe(it) { watched.set(it, this.act) } disconnect() { watched.clear() } }
globalThis.ResizeObserver = class { observe() {} disconnect() {} }
globalThis.requestAnimationFrame = act => { act(); return 0 }
globalThis.addEventListener = () => {}
globalThis.innerHeight = 900
globalThis.document = { head: { appendChild: it => it }, createElement: () => ({}), querySelector: () => null }
globalThis.down = 200
const box = (top, bottom) => () => ({ top: top + down, bottom: bottom + down, left: 0, right: 500 }), marks = new Set(), kept = {}
export const sheet = { getBoundingClientRect: box(300, 800) }, foot = { getBoundingClientRect: box(340, 790) }
export const row = { closest: () => sheet, getBoundingClientRect: box(720, 780), hasAttribute: name => marks.has(name), setAttribute: name => marks.add(name), removeAttribute: name => marks.delete(name), style: { setProperty(name, value) { kept[name] = value }, getPropertyValue: name => kept[name] } }
export const key = { isConnected: true, parentElement: row }""",
        }, """
import { row, sheet } from './go.js'
import './reach.js'
stand([], 'open')
const before = row.hasAttribute('data-ul-raised')
down = 0
watched.get(sheet)?.()
console.log(JSON.stringify([before, row.hasAttribute('data-ul-raised')]))""")
        self.assertEqual(said, [True, False])

    def test_the_slip_asks_for_what_this_card_wants_not_the_one_before(self):
        said = self.beside("words.js", {
            "hub.js": "export const say = key => key", "own.js": "export const own = () => {}", "place.js": "export const layAgain = () => {}, sizing = new Set()", "yellow.js": "export const changedWords = () => []",
            "speaks.js": "export const reading = () => ({ element: globalThis.element(), show() {} })", "type.js": "export const sizeOf = () => [20, 26]", "slip.js": "export const note = globalThis.element()",
            "table.js": "export const sheets = () => [{ role: 'given' }], standing = () => {}",
            "signs.js": """
globalThis.element = () => ({ style: { setProperty() {} }, classList: { toggle() {}, contains: () => false }, addEventListener() {}, replaceChildren() {}, scrollHeight: 0, clientHeight: 0, offsetHeight: 0 })
globalThis.made = []
globalThis.ResizeObserver = class { observe() {} }
globalThis.document = { head: { appendChild: it => it }, createElement: () => ({}), fonts: { addEventListener() {} } }
export const h = (tag, given) => { const it = Object.assign(globalThis.element(), given); made.push(it); return it }, sign = () => ''""",
            "said.js": "export const heed = act => { globalThis.heard = act }, look = () => {}, said = () => null, step = () => {}, useOlder = () => {}, writeIdea = () => {}, writePrompt = () => {}",
        }, """
import './signs.js'
await import('./words.js')
const hint = (card, label) => { heard({ mark: { card }, box: { label }, prompt: '', idea: '' }); return made.map(({ placeholder }) => placeholder).find(Boolean) }
console.log(JSON.stringify([hint('light', 'Light'), hint('lettering', 'Words')]))""")
        self.assertEqual(said, ["Light", "Words"])

    def beside(self, name, others, scene):
        """One script of the editor with stand-ins for all it builds on."""
        with tempfile.TemporaryDirectory() as folder:
            for file, code in {"package.json": '{"type": "module"}', **others, name: re.sub(r"(from ')/(?:[\w.-]+/)*", r"\1./", CODE[name]), "scene.js": scene}.items():
                Path(folder, file).write_text(code, encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_a_choice_that_is_called_size_is_no_width_and_height(self):
        """Clips have a `size` of 576p. Only the knob of that kind stands for two sides."""
        for name, code in {"rulers.js": CODE["rulers.js"], "panel.js": (EDITOR.parent / "desk/page/knobs/panel.js").read_text(encoding="utf-8")}.items():
            self.assertNotIn("id === 'size'", code, name)

    def test_after_a_lost_connection_the_sheet_is_read_again(self):
        said = self.played("""
import { api } from './api.js'
await opens('abcd', 'v1')
top.turned = { steps: { to: 12, was: 8, by: 'Claude', why: 'finer', held: false } }
api.dispatchEvent(new Event('reconnected'))
await rest(50)
console.log(JSON.stringify([asked.at(-1)[0], steps, yellow, live.values().steps.why]))""")
        self.assertEqual(said, ["read_sheet", 12, [], "finer"])

    def test_the_sheet_is_not_laid_anew_for_other_rulers_while_ours_stand(self):
        laid = """
await opens('abcd', 'v1')
document.documentElement.dataset.ulKnobs = %s
const before = asked.length
await live.follow({ id: 'abcd', now: 'v1', turns: 2, outside: ['seed'], versions: [top] })
await rest(200)
console.log(JSON.stringify([asked.slice(before).map(([name]) => name), live.values().steps.outside, live.values().seed.outside]))"""
        self.assertEqual(self.played(laid % "''"), [[], False, True])
        self.assertEqual(self.played(laid.replace("document.documentElement.dataset.ulKnobs = %s", ""))[0], ["lay_sheet"])

    def test_a_strength_goes_to_every_half_of_a_model_and_words_have_none(self):
        said = self.played("""
await opens('abcd', 'v1')
const field = value => ({ name: 'strength_model', value }), mark = app.graph.extra.underlight
const fields = [field(.8), field(.8), field(.5)]
fields.forEach((one, place) => app.graph.nodes.push({ id: 11 + place, widgets: [one] }))
app.graph.getNodeById = id => app.graph.nodes.find(node => String(node.id) === id)
mark.parts = { 11: 'style_1_high', 12: 'style_1_low', 13: 'style_2' }
mark.settings.styles = [{ name: 'words' }, { name: 'ink', strength: .8 }, { name: 'oil', strength: .5 }]
live.turn({ styles: [{ name: 'words' }, { name: 'ink', strength: .6 }, { name: 'oil', strength: .5 }] })
console.log(JSON.stringify([fields.map(({ value }) => value), live.values().styles.value.map(style => style.strength ?? null)]))""")
        self.assertEqual(said, [[0.6, 0.6, 0.5], [None, 0.6, 0.5]])

    def test_a_picture_that_is_finished_arrives_though_nothing_else_is_new(self):
        said = self.played("""
await opens('abcd', 'v1')
await live.follow({ id: 'abcd', now: 'v1', turns: 1, versions: [{ ...top, picture: 'underlight/one.png' }] })
console.log(JSON.stringify(app.graph.extra.underlight.shown))""")
        self.assertEqual(said, {"filename": "one.png", "subfolder": "underlight", "type": "output"})

    def test_the_file_of_the_picture_a_card_works_on_is_never_the_name_of_its_version(self):
        said = self.played("""
const real = globalThis.answer
globalThis.answer = (name, given) => {
  const laid = real(name, given), mark = laid.document?.extra.underlight
  if (mark) { mark.settings = { ...mark.settings, picture: 'v1' }; mark.recipe.bind.picture = ['draw.picture']; laid.stands_for = ['picture'] }
  return laid
}
const lay = globalThis.lay
globalThis.lay = document => { lay(document); app.graph.nodes[0].widgets.find(({ name }) => name === 'picture').value = 'underlight/a.png [output]' }
await opens('abcd', 'v1')
await live.follow({ id: 'abcd', now: 'v1', turns: 1, versions: [{ ...top, turned: { steps: { to: 12, by: 'person', held: true } } }] })
await rest(900)
console.log(JSON.stringify([sheet.widget('picture').widget.value, asked.filter(([name]) => name === 'turn_by_hand').map(([, given]) => given.settings)]))""")
        self.assertEqual(said, ["underlight/a.png [output]", []])

    def test_a_clip_that_is_finished_arrives_as_the_clip(self):
        said = self.played("""
await opens('abcd', 'v1')
const clip = { ...top, picture: 'underlight/run.png', pieces: [{ file: 'underlight/run.png', kind: 'picture' }, { file: 'underlight/run.mp4', kind: 'clip' }] }
await live.follow({ id: 'abcd', now: 'v1', turns: 1, versions: [clip] })
console.log(JSON.stringify(app.graph.extra.underlight.shown.filename))""")
        self.assertEqual(said, "run.mp4")

    def test_english_that_arrives_while_the_picture_is_drawn_stands_on_the_sheet_and_is_nobodys_yellow(self):
        said = self.played("""
await opens('abcd', 'v1')
await live.follow({ id: 'abcd', now: 'v1', turns: 1, versions: [{ ...top, state: 'drawing', prompt: 'a boat in the rain', written_by: 'this computer', wrote: '' }] })
await rest(50)
console.log(JSON.stringify([sheet.widget('prompt').widget.value, sheet.facts().words, app.graph.extra.underlight.written_by, yellow, asked.map(([name]) => name).includes('turn_by_hand')]))""")
        self.assertEqual(said, ["a boat in the rain", "a boat in the rain", "this computer", [], False])

    def test_a_picture_finished_while_its_sheet_was_still_asked_for_arrives_too(self):
        said = self.played("""
await opens('abcd', 'v1')
const real = globalThis.answer
globalThis.answer = async (name, given) => { await new Promise(done => setTimeout(done, name === 'lay_sheet' ? 200 : 0)); return real(name, given) }
const next = { ...top, id: 'v2', state: 'waiting' }, told = (turns, version) => live.follow({ id: 'abcd', now: 'v2', turns, versions: [top, version] })
await told(2, next)
await rest(100)
await told(3, { ...next, state: 'done', picture: 'underlight/two.png' })
await rest(800)
console.log(JSON.stringify([app.graph.extra.underlight.version, app.graph.extra.underlight.shown?.filename]))""")
        self.assertEqual(said, ["v2", "two.png"])


if __name__ == "__main__":
    unittest.main()
