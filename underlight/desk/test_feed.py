"""The feed: how large the pictures lie, what of a press is said in words, and how what is drawn meanwhile finds its place."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PAGE = Path(__file__).parent / "page"
LANGUAGES = ("en", "zh-Hans", "zh-Hant", "ja", "ko")
PANE, WINDOW, PHONE = (940, 860), (1376, 590), (370, 550)
TALL, WIDE = 832 / 1216, 1216 / 832
PAPER, BARE = (8, 36, 6, 22), (0, 0, 3, 12)
"""Prints with an edge and room for their words, and pictures without any."""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Feed(unittest.TestCase):
    def played(self, code, stubs=None):
        with tempfile.TemporaryDirectory() as folder:
            for script in [*PAGE.glob("*.js"), *PAGE.glob("batch/*.js"), *PAGE.glob("feed/*.js"), *PAGE.glob("menus/*.js"), *PAGE.glob("placing/*.js"), *PAGE.glob("asking/*.js"), PAGE / "drawers" / "by_base.js", PAGE / "drawers" / "closer.js", PAGE / "drawers" / "zoom.js", PAGE / "knobs" / "list.js"]:
                goes = Path(folder, script.relative_to(PAGE))
                goes.parent.mkdir(exist_ok=True)
                shutil.copy(script, goes)
            for name, script in (stubs or {}).items():
                Path(folder, name).write_text(script, encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(code, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def rows(self, presses, count, wide, high, print_=PAPER):
        """The rows in which these presses lie, each with its width, its height and what stands in it."""
        measures = dict(zip(("edge", "foot", "inside", "between"), print_))
        code = f"""
            const {{ inRows }} = await import('./feed/grid.js'), presses = {json.dumps(presses)}.map(([ratio, pictures]) => ({{ ratio, pictures }})), rows = [[]]
            for (const [place, one] of inRows(presses, {json.dumps({"count": count, "wide": wide, "high": high, **measures})}).entries()) {{
              const {{ ratio, pictures }} = presses[place]
              rows.at(-1).push({{ ...one, pictures, tall: one.size / ratio, down: Math.ceil(pictures / one.across) }})
              if (one.ends) rows.push([])
            }}
            console.log(JSON.stringify(rows.filter(row => row.length)))
        """
        return [{"prints": row, "high": row[0]["high"], "wide": sum(one["width"] for one in row) + measures["between"] * (len(row) - 1)} for row in self.played(code)]

    MIXED = [(TALL, 1), (WIDE, 1), (TALL, 1), (TALL, 1), (TALL, 4), (WIDE, 1), (1.4, 1), (WIDE, 4), (WIDE, 4), (1.4, 4), (TALL, 4), (WIDE, 20), (1, 1), (1.33, 2)] * 2

    def test_whatever_lies_in_one_row_is_equally_high_and_a_full_row_ends_at_the_edge(self):
        for count, print_ in ((4, PAPER), (8, PAPER), (16, PAPER), (8, BARE), (16, BARE)):
            for wide, high in (PANE, WINDOW, PHONE):
                rows = self.rows(self.MIXED, count, wide, high, print_)
                self.assertEqual([one["pictures"] for row in rows for one in row["prints"]], [pictures for _, pictures in self.MIXED], "the order is that of their time")
                for row in rows:
                    self.assertLessEqual(row["wide"], wide + 1, (count, wide, high, row))
                    self.assertLess(max(one["high"] for one in row["prints"]) - min(one["high"] for one in row["prints"]), 3, (count, wide, high, row))
                if count > 4 and wide > PHONE[0]:
                    self.assertGreater(sum(row["wide"] > wide * .97 for row in rows) / len(rows), .7, (count, wide, high))

    def test_with_four_at_a_glance_the_newest_press_is_seen_whole_and_large(self):
        for ratio in (TALL, 1, WIDE):
            for wide, high in (PANE, WINDOW):
                [first, *_] = self.rows([(ratio, 4)] * 6, 4, wide, high)
                [press, *_] = first["prints"]
                self.assertLessEqual(press["high"], high, (ratio, wide, high, press))
                self.assertGreaterEqual(press["tall"], self.rows([(ratio, 4)] * 6, 8, wide, high)[0]["prints"][0]["tall"], (ratio, wide, high))

    def test_single_pictures_lie_like_those_of_one_press(self):
        first, second, *_ = self.rows([(TALL, 1)] * 4 + [(TALL, 4)], 4, *PANE)
        self.assertEqual([len(first["prints"]), len(second["prints"])], [4, 1])
        self.assertGreater(first["wide"], PANE[0] * .97)
        first, *_ = self.rows([(16 / 9, 1), (9 / 16, 1), (21 / 9, 1), (21 / 9, 4)], 4, 1536, 700)
        self.assertEqual(len(first["prints"]), 3)
        self.assertGreater(first["wide"], 1536 * .97, "a row that lacks one reaches the edge too")
        first, *_ = self.rows([(TALL, 1), (TALL, 4)], 4, *PANE)
        self.assertLessEqual(first["high"], PANE[1], "one alone does not grow beyond the window")

    def test_an_older_press_that_almost_reaches_the_edge_reaches_it_and_the_newest_is_seen_whole(self):
        first, second = self.rows([(21 / 9, 4)] * 2, 4, 1376, 624)
        self.assertLessEqual(first["high"], 624)
        self.assertGreater(second["wide"], 1376 * .99)

    def test_eight_and_sixteen_are_really_there_at_a_glance(self):
        for presses in (self.MIXED, [(TALL, 4)] * 10, [(1, 4)] * 10, [(WIDE, 1)] * 30):
            for wide, high in (PANE, WINDOW):
                for count in (8, 16):
                    top = seen = 0
                    for row in self.rows(presses, count, wide, high):
                        seen += sum(one["across"] for one in row["prints"] for line in range(one["down"]) if top + line * (one["tall"] + 6) + one["tall"] * .5 < high)
                        top += row["high"] + 22
                    self.assertGreaterEqual(seen, count, (presses[0], wide, high))

    def test_a_row_stays_as_it_is_when_older_ones_come_below_it(self):
        few, more = self.rows(self.MIXED[:14], 8, *PANE), self.rows(self.MIXED, 8, *PANE)
        self.assertEqual(few[:3], more[:3])

    def test_one_picture_alone_does_not_fill_the_whole_table(self):
        for count in (4, 8, 16):
            [row] = self.rows([(WIDE, 1)], count, *WINDOW)
            self.assertLessEqual(row["high"], WINDOW[1])
            self.assertLess(row["wide"], WINDOW[0] * .7)

    def test_a_press_goes_back_onto_the_slip_with_every_value_and_drafts_as_drafts(self):
        code = """
            globalThis.document = { hidden: true, documentElement: { lang: 'en' } }
            globalThis.matchMedia = () => ({ matches: false })
            const { reused } = await import('./feed/reused.js')
            const shape = sizes => [{ id: 'shape', only_for: ['m'], stands_for: sizes }], models = [{ id: 'm' }, { id: 'n' }]
            const cards = [
              { id: 'p', gives: 'picture', takes: { idea: 'words' }, model: 'm', models, settings: shape({ tall: { width: 832, height: 1216 }, wide: { width: 1216, height: 832 } }) },
              { id: 'd', gives: 'drafts', takes: { idea: 'words' }, model: 'm', models, settings: shape({ tall: { width: 512, height: 768 }, wide: { width: 768, height: 512 } }) }]
            const press = { sheet: 's', version: 'v2', card: 'p', choice: 'n', idea: 'a fox', prompt: 'a fox at dusk', written_by: 'Claude', pieces: [1, 2, 3, 4], settings: {}, by_hand: { cfg: 2 }, batch: { count: 4, variety: 40, quality: 'standard', views: ['x'] } }
            const drafts = { ...press, card: 'd', choice: 'm', prompt: 'a fox at dusk\\na fox asleep', pieces: Array(20).fill(1), settings: { width: 768, height: 512, count: 20 }, by_hand: { width: 768, height: 512, count: 20, cfg: 2 }, batch: { count: 4, variety: 90, quality: 'draft' } }
            console.log(JSON.stringify([press, drafts, { ...press, written_by: 'this computer' }].map(its => { const { card, model, touched, like } = reused(its, cards); return [card.id, model, touched, like?.prompt ?? null] })))
            process.exit(0)
        """
        one, drafts, plain = self.played(code)
        self.assertEqual(one, ["p", "n", {"cfg": 2, "count": 4, "variety": 40, "quality": "standard"}, "a fox at dusk"])
        self.assertEqual(drafts, ["p", "", {"cfg": 2, "width": 1216, "height": 832, "count": 20, "variety": 90, "quality": "draft"}, "a fox at dusk"])
        self.assertIsNone(plain[3])

    def test_one_finger_opens_a_picture_of_the_gallery_and_two_change_its_size(self):
        stubs = {
            "dom.js": """
                export const h = (tag, given = {}) => Object.assign(new EventTarget(), { tag, isConnected: true, setAttribute() {} }, given)
                export const remember = () => {}, remembered = () => null
            """,
            "server.js": "export const say = key => key",
            "icons.js": "export const icon = () => ''",
            "drawers/tiles.js": "export const face = () => ''",
        }
        code = """
            Object.assign(globalThis, { innerWidth: 400, devicePixelRatio: 1 })
            const { zoom } = await import('./drawers/zoom.js')
            const size = {}, place = Object.assign(new EventTarget(), { scrollTop: 0, style: { setProperty: (name, value) => { size.now = value } }, querySelector: () => ({}), querySelectorAll: () => [], getBoundingClientRect: () => ({ top: 0 }) })
            zoom(place)
            let opened = 0
            place.addEventListener('click', event => { if (!event.defaultPrevented) opened++ })
            const sends = (kind, pointerId, clientX, isPrimary = false) => place.dispatchEvent(Object.assign(new Event(kind, { cancelable: true }), { pointerType: 'touch', pointerId, clientX, clientY: 0, isPrimary }))
            const tap = id => { sends('pointerdown', id, 10, true); sends('pointerup', id, 10, true); sends('click', id, 10) }
            tap(1); tap(2)
            const said = [opened]
            sends('pointerdown', 3, 0, true); sends('pointerdown', 4, 100); sends('pointermove', 4, 200)
            said.push(size.now)
            sends('pointerup', 4, 200); sends('pointerup', 3, 0, true); sends('click', 3, 0)
            said.push(opened)
            await new Promise(done => setTimeout(done, 450))
            sends('pointerdown', 5, 0, true)
            tap(6)
            said.push(opened)
            console.log(JSON.stringify(said))
            process.exit(0)
        """
        self.assertEqual(self.played(code, stubs), [2, 2, 2, 3], "a finger that was lost with its picture counts no longer")

    def test_a_picture_is_looked_at_from_near_and_the_place_under_the_hand_stays(self):
        stubs = {
            "dom.js": """
                export const made = []
                export const h = (tag, given = {}, ...inside) => {
                  const its = Object.assign(new EventTarget(), { tag, style: {}, dataset: {}, classList: { toggle() {}, remove() {} }, clientWidth: 1440, clientHeight: 900, setAttribute() {}, append() {}, remove() {}, focus() {}, showModal() {}, setPointerCapture() {}, attachShadow: () => ({ append() {} }), getBoundingClientRect: () => ({ left: 0, top: 0, width: 1440, height: 900 }) })
                  its.close = () => given.onclose()
                  made.push(its)
                  return its
                }
            """,
            "server.js": "export const say = key => key",
            "icons.js": "export const icon = () => ''",
        }
        code = """
            Object.assign(globalThis, { innerWidth: 1440, innerHeight: 900, addEventListener() {}, removeEventListener() {}, document: { activeElement: null, body: { append() {} } }, Image: class { naturalWidth = 3840; naturalHeight = 1600; decode = async () => {} } })
            const { closer } = await import('./drawers/closer.js'), { made } = await import('./dom.js'), said = []
            const one = n => ({ n, src: `${n}.png`, small: `${n}.webp`, alt: '', wide: 3840, high: 1600 })
            closer(one(1), { step: by => by > 0 ? one(2) : null, closed: ({ n }) => said.push(n) })
            await new Promise(done => setTimeout(done))
            const img = made.find(({ tag }) => tag === 'img'), share = made.find(({ tag }) => tag === 'output'), room = made.find(({ onpointerdown }) => onpointerdown), dialog = made.find(({ tag }) => tag === 'dialog')
            const under = (x, y) => { const [dx, dy] = img.style.translate.split(' ').map(parseFloat), scale = Number(img.style.scale); return [(x - 720 - dx) / scale, (y - 450 - dy) / scale].map(Math.round) }
            const wheel = (deltaY, clientX, clientY) => room.dispatchEvent(Object.assign(new Event('wheel'), { deltaY, clientX, clientY }))
            const key = name => dialog.dispatchEvent(Object.assign(new Event('keydown'), { key: name }))
            said.push(share.value)
            for (let n = 0; n < 6; n++) wheel(-120, 900, 500)
            const was = under(900, 500)
            wheel(-120, 900, 500)
            said.push(JSON.stringify(was) === JSON.stringify(under(900, 500)))
            for (let n = 0; n < 40; n++) wheel(120, 900, 500)
            said.push(share.value)
            key('ArrowLeft'); key('ArrowRight')
            await new Promise(done => setTimeout(done))
            said.push(img.src); dialog.close()
            console.log(JSON.stringify(said))
            process.exit(0)
        """
        self.assertEqual(self.played(code, stubs), ["38%", True, "38%", "2.png", 2])

    def test_one_that_was_only_laid_on_top_is_no_press_of_its_own(self):
        code = """
            const { isPress } = await import('./feed/press.js'), of = (id, source, state, ...files) => ({ id, source, state, card: 'text_to_picture', pieces: files.map(file => ({ file })) })
            const sheet = [of('v1', '', 'done', '1.png', '2.png'), of('v2', 'v1', 'done', '2.png'), of('v3', 'v2', 'done', '2 large.png'), of('v4', 'v3', 'drawing', ''), of('v5', 'v3', 'failed'), { ...of('v6', '', 'done', 'brought.png'), card: '' }]
            console.log(JSON.stringify(sheet.filter(isPress).map(({ id }) => id)))
        """
        self.assertEqual(self.played(code), ["v1", "v3", "v4", "v5"])

    def test_a_press_goes_when_all_its_pictures_were_put_away(self):
        code = """
            const { isPress } = await import('./feed/press.js'), of = (id, ...away) => ({ id, source: '', state: 'done', card: 'text_to_picture', pieces: away.map((away, at) => ({ file: `${id} ${at}.png`, ...away && { away } })) })
            console.log(JSON.stringify([of('v1', true, true), of('v2', true, false), of('v3', false)].filter(isPress).map(({ id }) => id)))
        """
        self.assertEqual(self.played(code), ["v2", "v3"])

    def test_only_what_somebody_set_by_hand_is_said_and_in_few_words(self):
        stubs = {
            "wearing.js": "export const titleOf = name => name.replace('.safetensors', '')",
            "server.js": "export const known = key => ['cards.dial.cfg', 'cards.batch.variety'].includes(key), say = key => ({ 'cards.dial.cfg': 'CFG', 'cards.batch.variety': 'Variety', 'cards.batch.quality.hd': 'HD' })[key] ?? key",
        }
        code = """
            const { handWords } = await import('./feed/set.js'), card = { card: 'text_to_picture', choices: [{ id: 'moss', called: 'MOSS-Image Base' }] }
            const words = (values, model) => handWords(values, { ...card, model }).map(({ words }) => words)
            console.log(JSON.stringify([words({}), words({ width: 832, height: 1216 }), words({ width: 1000, height: 600 }), words({ styles: [{ name: 'ink.safetensors', strength: .9 }, { name: 'film.safetensors', strength: 1 }], cfg: 3.123 }), words({ quality: 'hd', count: 4, variety: 60 }, 'moss'), words({ quality: 'standard' })]))
        """
        self.assertEqual(self.played(code, stubs), [[], ["2:3"], ["1000 × 600"], ["ink 0.9", "film", "CFG 3.12"], ["HD", "Variety 60", "MOSS-Image Base"], []])

    def test_a_set_that_is_kept_lies_there_until_something_is_turned_again(self):
        stubs = {
            "dom.js": "export const h = (tag, given, ...inside) => ({ tag, given, inside: inside.flat().filter(Boolean) }), composes = () => false",
            "icons.js": "export const icon = () => ''",
            "knobs/list.js": "export const listRow = row => row, openList = (anchor, name, make) => { globalThis.rows = make({ close() {} }) }",
            "state.js": "export const desk = { card: { id: 'text_to_picture', model: 'moss', models: [{ id: 'moss', dials: [{ id: 'steps', tested: 8 }, { id: 'cfg', tested: 1 }] }] }, touched: {}, model: '' }, model = () => desk.model || 'moss', show = () => {}, refused = () => {}",
            "dials.js": "import { desk } from './state.js'\nconst USUAL = { steps: 8, cfg: 1, width: 1216, height: 832 }\nexport const valueOf = name => desk.touched[name] ?? USUAL[name], presets = () => [{ id: 'shape', stands_for: { tall: { width: 832, height: 1216 }, '9:16': { width: 720, height: 1280 }, '21:9': { width: 1536, height: 640 } } }], set = (values, model) => Object.assign(desk, { touched: { ...desk.touched, ...values }, model })",
            "batch/values.js": "import { desk } from '../state.js'\nconst USUAL = { count: 4, variety: 40, quality: 'standard' }\nexport const valueNow = name => desk.touched[name] ?? USUAL[name], batchOf = () => Object.fromEntries(Object.entries(USUAL).map(([name, tested]) => [name, { tested }]))",
            "server.js": """
                let sets = [{ id: 's-1', name: 'Poster', model: '', settings: { shape: 'tall', quality: 'hd' }, holds: ['HD', '2:3'], lacks: [] }, { id: 's-3', name: 'Wall', model: '', settings: { shape: '16:9', quality: 'hd' }, shapes: [{ shape: '9:16', name: 'Phone' }, { shape: '21:9', name: 'Ultrawide' }], holds: [], lacks: [] }]
                const does = { list_sets: () => ({ sets }), keep_set: ({ model, settings }) => { sets = [...sets, { id: 's-2', name: 'Two', model, settings: { steps: 8, cfg: 1, width: 1216, height: 832, count: 4, variety: 40, quality: 'standard', ...settings }, holds: [], lacks: [] }]; return {} } }
                export const say = key => key, ask = async (name, given) => ({ ok: true, result: does[name](given) })
            """,
        }
        code = """
            globalThis.document = { querySelector: () => null }
            const { desk } = await import('./state.js'), { learn, keptSets } = await import('./menus/server_side.js'), { nowCalled, sets, setsKey } = await import('./menus/sets.js')
            desk.offers = new Set(['list_sets', 'keep_set'])
            await learn()
            const all = one => [one, ...(one.inside ?? []).flatMap(all)]
            const told = [], look = () => { const shown = all(sets(keptSets())); told.push([shown.filter(({ given }) => given?.class?.startsWith('menu-set now')).map(({ given }) => given['data-id']), shown.some(({ given }) => given?.class?.includes('menu-keep')), JSON.stringify(setsKey())]) }
            look()
            desk.touched = { count: 2 }; look()
            await all(sets(keptSets())).find(({ given }) => given?.class?.includes('menu-keep')).given.onclick(); look()
            desk.touched = { count: 2, steps: 12 }; look()
            all(sets(keptSets())).filter(({ given }) => given?.class === 'menu-lay')[0].given.onclick(); look()
            const { touched } = desk
            all(sets(keptSets())).filter(({ given }) => given?.class === 'menu-lay')[1].given.onclick({}); globalThis.rows[1].act()
            console.log(JSON.stringify({ told, touched, wall: [desk.touched, nowCalled()] }))
        """
        said = self.played(code, stubs)
        self.assertEqual([one[:2] for one in said["told"]], [[[], False], [[], True], [["s-2"], False], [[], True], [["s-1"], False]])
        self.assertEqual(len({one[2] for one in said["told"]}), 5, "what is shown is made anew each time")
        self.assertEqual(said["touched"], {"width": 832, "height": 1216, "quality": "hd"})
        self.assertEqual(said["wall"], [{"width": 1536, "height": 640, "quality": "hd"}, "Wall 21:9"])


    def test_the_slip_holds_fast_near_an_edge_and_never_leaves_the_window(self):
        code = """
            const { laidIn, settled } = await import('./placing/where.js'), window = { wide: 1440, high: 900, top: 60, bottom: 818 }, at = (left, top) => settled({ left, top, wide: 820, high: 108 }, window)
            const free = at(40, 300), low = at(-300, 860), small = { wide: 900, high: 600, top: 60, bottom: 518 }
            console.log(JSON.stringify({ top: at(330, 100), bottom: at(290, 700), aside: at(40, 100), free, low, moved: laidIn(free, 820, small), lowered: laidIn({ at: 'free', x: 1300, above: 850 }, 820, small) }))
        """
        said = self.played(code)
        self.assertEqual((said["top"], said["bottom"], said["aside"]["at"]), ({"at": "top"}, {"at": "bottom"}, "free"))
        self.assertEqual((said["free"], said["low"]), ({"at": "free", "x": 450, "above": 300}, {"at": "free", "x": 422, "below": 12}))
        self.assertEqual((said["moved"]["left"], said["lowered"]["left"], said["lowered"]["above"]), (40, 68, 520))


    def test_a_chat_that_takes_a_request_before_the_page_has_its_answer_keeps_it(self):
        stubs = {
            "server.js": "export const heard = {}, hear = (kind, act) => { heard[kind] = act }, say = (key, { who = '' } = {}) => `${key} ${who}`",
            "state.js": "export const desk = { opened: true, offers: new Set(['ask_ai', 'near_ai']), guest: { near: { way: 'listens', who: 'Claude' } } }, show = () => {}, view = () => {}",
            "actions.js": """
                import { heard } from './server.js'
                const ask = { id: 'a-1', kind: 'imagine', sheet: 'k7dq', state: 'waiting', who: '', idea: 'a fox', version: '', made_at: new Date().toISOString(), taken_at: '' }
                export const first = { taken: true }, act = async () => { if (first.taken) heard.ask({ ask: { ...ask, state: 'taken', who: 'Claude', taken_at: ask.made_at } }); return { ask, way: 'listens' } }
            """,
        }
        code = """
            globalThis.addEventListener = () => {}
            globalThis.setTimeout = () => 0
            const { heard } = await import('./server.js'), { desk } = await import('./state.js'), { first } = await import('./actions.js'), { askAi, asksOf, stage } = await import('./asking/asking.js')
            const told = [], look = () => { const [ask] = asksOf('imagine'); told.push([ask.state, stage(ask).says]) }
            await askAi('imagine', { idea: 'a fox' }); look()
            // the chat went away and the server laid the request back
            heard.ask({ ask: { ...desk.asks['a-1'], state: 'waiting', who: '' } }); look()
            const real = Date.now
            Date.now = () => real() + 20000; look()
            desk.guest.near = { way: 'listens', who: 'Claude', busy: true }; look()
            // another program is the near one now, the request was meant for this one
            Date.now = real; desk.guest.near = { way: 'program', who: 'Codex' }; look()
            desk.asks = {}; first.taken = false; desk.guest.near = { way: 'listens', who: 'Claude' }; await askAi('imagine', { idea: 'a fox' }); look()
            console.log(JSON.stringify(told))
        """
        self.assertEqual(self.played(code, stubs), [
            ["taken", "desk.ask.taken.imagine Claude"], ["waiting", "desk.ask.taken.imagine Claude"], ["waiting", "desk.ask.nobody "], ["waiting", "desk.ask.after Claude"],
            ["waiting", "desk.ask.taken.imagine Claude"], ["waiting", "desk.ask.taken.imagine Claude"],
        ])

    def test_loras_lie_under_the_base_model_they_were_made_for(self):
        code = """
            const { byBase } = await import('./drawers/by_base.js')
            const items = [['a', 'fits'], ['b', 'other', 'Krea 2'], ['c', 'unsure'], ['d', 'other', 'MOSS'], ['e', 'other', '', 'MOSS'], ['f', 'fits', '', '', true]].map(([id, state, needs = '', made_for = '', helper = false]) => ({ id, state, needs, made_for, helper }))
            console.log(JSON.stringify(byBase(items, { name: 'Anima' }).map(({ id, group }) => [id, group])))
        """
        self.assertEqual(self.played(code, {"server.js": "export const say = key => key"}), [["a", "Anima"], ["d", "MOSS"], ["e", "MOSS"], ["b", "Krea 2"], ["c", "drawers.group.unknown"], ["f", "drawers.group.helper"]])


class Texts(unittest.TestCase):
    def test_the_same_words_are_there_in_every_language(self):
        for part in ("feed", "menus", "asking", "placing"):
            texts = {language: json.loads((PAGE / part / "texts" / f"{language}.json").read_text(encoding="utf-8")) for language in LANGUAGES}
            for language, words in texts.items():
                self.assertEqual(set(words), set(texts["en"]), language)
                self.assertTrue(all(words.values()), language)
