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


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Feed(unittest.TestCase):
    def played(self, code, stubs=None):
        with tempfile.TemporaryDirectory() as folder:
            for script in [*PAGE.glob("*.js"), *PAGE.glob("batch/*.js"), *PAGE.glob("feed/*.js"), *PAGE.glob("menus/*.js"), *PAGE.glob("placing/*.js"), *PAGE.glob("asking/*.js"), PAGE / "drawers" / "by_base.js"]:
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

    def lies(self, *cases):
        return self.played(f"const {{ arranged }} = await import('./feed/grid.js'); console.log(JSON.stringify({json.dumps(cases)}.map(given => arranged(...given))))")

    def test_as_many_whole_pictures_fit_the_window_as_were_asked_for(self):
        cases = [(count, ratio, *room) for count in (4, 8, 16) for ratio in (TALL, 1, WIDE) for room in (PANE, WINDOW, PHONE)]
        for (count, ratio, wide, high), its in zip(cases, self.lies(*cases)):
            rows = -(-count // 4 // its["inRow"])
            words = 0 if its["words"] == "beside" else 36
            down = rows * (4 // its["across"] * (its["size"] / ratio + 30) + 12 + words) + 24 * (rows - 1)
            across = its["inRow"] * (its["across"] * its["size"] + 8 * (its["across"] - 1) + 24 + (256 if its["words"] == "beside" else 0)) + 24 * (its["inRow"] - 1)
            if its["size"] > 40:
                self.assertLessEqual((down, across), (high + 4, wide + 1) if down > high else (high, wide + 1), (count, ratio, wide, high, its))
                self.assertLessEqual(across, wide + 1, (count, ratio, wide, high, its))

    def test_four_tall_ones_leave_the_words_room_beside_them_and_four_wide_ones_do_not(self):
        tall, wide, eight, sixteen, phone = self.lies((4, TALL, *PANE), (4, WIDE, *PANE), (8, TALL, *PANE), (16, TALL, *PANE), (4, TALL, *PHONE))
        self.assertEqual([(its["across"], its["words"]) for its in (tall, wide, eight, sixteen)], [(2, "beside"), (2, "below"), (4, "below"), (4, "beside")])
        self.assertEqual((phone["across"], phone["words"]), (2, "below"))
        self.assertGreater(tall["size"], eight["size"])
        self.assertGreater(eight["size"], sixteen["size"])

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

    def test_one_or_two_pictures_lie_larger_and_on_paper_that_ends_with_them(self):
        one, two, phone = self.played(f"const {{ arrangedFew }} = await import('./feed/grid.js'); console.log(JSON.stringify([[1, {WIDE}, ...{list(PANE)}], [2, {TALL}, ...{list(PANE)}], [1, {WIDE}, ...{list(PHONE)}]].map(given => arrangedFew(...given))))")
        self.assertEqual([its["words"] for its in (one, two, phone)], ["beside", "beside", "below"])
        self.assertGreater(one["size"], self.lies((4, WIDE, *PANE))[0]["size"])
        self.assertLessEqual(phone["size"] + 24, PHONE[0])


    def test_a_set_that_is_kept_lies_there_until_something_is_turned_again(self):
        stubs = {
            "dom.js": "export const h = (tag, given, ...inside) => ({ tag, given, inside: inside.flat().filter(Boolean) })",
            "icons.js": "export const icon = () => ''",
            "state.js": "export const desk = { card: { id: 'text_to_picture', model: 'moss', models: [{ id: 'moss', dials: [{ id: 'steps', tested: 8 }, { id: 'cfg', tested: 1 }] }] }, touched: {}, model: '' }, model = () => desk.model || 'moss', show = () => {}",
            "dials.js": "import { desk } from './state.js'\nconst USUAL = { steps: 8, cfg: 1, width: 1216, height: 832 }\nexport const valueOf = name => desk.touched[name] ?? USUAL[name], presets = () => [{ id: 'shape', stands_for: { tall: { width: 832, height: 1216 } } }], set = (values, model) => Object.assign(desk, { touched: { ...desk.touched, ...values }, model })",
            "batch/values.js": "import { desk } from '../state.js'\nconst USUAL = { count: 4, variety: 40, quality: 'standard' }\nexport const valueNow = name => desk.touched[name] ?? USUAL[name], batchOf = () => Object.fromEntries(Object.entries(USUAL).map(([name, tested]) => [name, { tested }]))",
            "server.js": """
                let sets = [{ id: 's-1', name: 'Poster', model: '', settings: { shape: 'tall', quality: 'hd' }, holds: ['HD', '2:3'], lacks: [] }]
                const does = { list_sets: () => ({ sets }), keep_set: ({ model, settings }) => { sets = [...sets, { id: 's-2', name: 'Two', model, settings: { steps: 8, cfg: 1, width: 1216, height: 832, count: 4, variety: 40, quality: 'standard', ...settings }, holds: [], lacks: [] }]; return {} } }
                export const say = key => key, ask = async (name, given) => ({ ok: true, result: does[name](given) })
            """,
        }
        code = """
            globalThis.document = { querySelector: () => null }
            const { desk } = await import('./state.js'), { learn, keptSets } = await import('./menus/server_side.js'), { sets, setsKey } = await import('./menus/sets.js')
            desk.offers = new Set(['list_sets', 'keep_set'])
            await learn()
            const all = one => [one, ...(one.inside ?? []).flatMap(all)]
            const told = [], look = () => { const shown = all(sets(keptSets())); told.push([shown.filter(({ given }) => given?.class?.startsWith('menu-set now')).map(({ given }) => given['data-id']), shown.some(({ given }) => given?.class === 'menu-keep'), JSON.stringify(setsKey())]) }
            look()
            desk.touched = { count: 2 }; look()
            await all(sets(keptSets())).find(({ given }) => given?.class === 'menu-keep').given.onclick(); look()
            desk.touched = { count: 2, steps: 12 }; look()
            all(sets(keptSets())).filter(({ given }) => given?.class === 'menu-lay')[0].given.onclick(); look()
            console.log(JSON.stringify({ told, touched: desk.touched }))
        """
        said = self.played(code, stubs)
        self.assertEqual([one[:2] for one in said["told"]], [[[], False], [[], True], [["s-2"], False], [[], True], [["s-1"], False]])
        self.assertEqual(len({one[2] for one in said["told"]}), 5, "what is shown is made anew each time")
        self.assertEqual(said["touched"], {"width": 832, "height": 1216, "quality": "hd"})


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


    def test_eight_and_sixteen_lie_in_columns_and_a_press_takes_as_many_as_it_has_pictures(self):
        code = """
            const { columns, taking, widthOf, SPREAD, MARGIN, WORDS } = await import('./feed/grid.js'), told = []
            for (const [wide, high] of [[960, 860], [1376, 560], [860, 700]]) for (const ratio of [1.46, 1, .68]) for (const count of [8, 16]) {
              const its = columns(count, ratio, wide, high), rows = Math.ceil(count / its.cols), lies = n => taking(its, n)
              const whole = rows * (its.size / ratio + MARGIN + WORDS.below) + SPREAD.rows * (rows - 1) <= high + 1 && widthOf(lies(4)) <= wide
              told.push(whole && [1, 2, 4].every(n => lies(n).across === n) && lies(20).across === its.cols && widthOf(lies(1)) * 2 + SPREAD.between === widthOf(lies(2)))
            }
            const phone = columns(16, .68, 360, 600)
            console.log(JSON.stringify([told.every(Boolean), phone.cols, phone.alone, columns(8, .68, 360, 600).alone]))
        """
        self.assertEqual(self.played(code, {}), [True, 4, True, False])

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
