"""Several pictures of one press: which sheets count as such, what goes on from one of them, and the words around them."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PAGE = Path(__file__).parent / "page"
LANGUAGES = ("en", "zh-Hans", "zh-Hant", "ja", "ko")

SCENE = """
    globalThis.document = { documentElement: { lang: 'en' } }
    const { desk } = await import('./state.js'), which = await import('./brothers.js')
    const words = { id: 'text_to_picture', takes: { idea: 'words' }, gives: 'picture', settings: [], models: [], envelope: 'draw' }
    desk.cards = [words, { id: 'enlarge', takes: { picture: 'larger' }, gives: 'picture', settings: [], models: [] }]
    const piece = (n, facts) => ({ kind: 'picture', file: `${n}.png`, facts: { seed: n, ...facts } })
    const version = (id, pieces, more) => ({ id, card: 'text_to_picture', idea: 'a cat', prompt: 'A cat.', state: 'done', settings: { count: pieces.length }, picture: '1.png', pieces, ...more })
    const four = version('v1', [piece(1), piece(2, { variety: 40 }), piece(3, { variety: 40, prompt: 'A cat from above.' }), piece(4, { variety: 40 })])
    desk.sheet = { id: 'cat', now: 'v1', versions: [four] }
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Batch(unittest.TestCase):
    def played(self, code, instead=None):
        with tempfile.TemporaryDirectory() as folder:
            for script in [*PAGE.glob("*.js"), *PAGE.glob("batch/*.js"), *PAGE.glob("feed/*.js")]:
                goes = Path(folder, script.relative_to(PAGE))
                goes.parent.mkdir(exist_ok=True)
                shutil.copy(script, goes)
            for name, script in (instead or {}).items():
                Path(folder, name).parent.mkdir(exist_ok=True)
                Path(folder, name).write_text(script, encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(SCENE + code, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_pictures_that_differ_by_seed_are_a_batch_and_five_values_of_a_setting_are_not(self):
        code = """
            const strip = version('v2', [1, 2, 3, 4, 5].map(n => piece(n, { strength: n / 5, style: 'ink' })))
            console.log(JSON.stringify([four, version('v3', [piece(1)]), strip, { ...four, card: 'enlarge' }, undefined].map(one => Boolean(which.isBatch(one)))))
        """
        self.assertEqual(self.played(code), [True, True, False, False, False])

    def test_the_words_shown_are_those_of_the_very_picture(self):
        self.assertEqual(self.played("console.log(JSON.stringify([1, 3].map(n => which.promptOf(four, n))))"), ["A cat.", "A cat from above."])

    def test_a_picture_lies_open_until_another_version_comes_and_never_before_it_is_there(self):
        code = """
            const said = []
            which.lay(3); said.push(which.openedIn(four))
            four.pieces[3].file = ''; which.lay(4); said.push(which.openedIn(four))
            which.lay(2)
            const next = version('v2', [piece(1), piece(2)])
            desk.sheet = { ...desk.sheet, now: 'v2', versions: [four, next] }
            said.push(which.openedIn(next))
            console.log(JSON.stringify(said))
        """
        self.assertEqual(self.played(code), [3, 0, 0])

    def test_going_on_from_a_picture_names_it_and_takes_the_number_that_stands_in_the_row(self):
        stubs = {
            "actions.js": "export const asked = []; export const sendOrKeep = (name, given) => asked.push(given), act = async (name, given) => { asked.push({ name, ...given }); return true }, lift = async () => {}, putOnTop = async id => asked.push({ top: id })",
            "taking.js": "import { asked } from './actions.js'; export const take = id => asked.push({ take: id }), takes = card => card.id === 'enlarge'",
            "batch/values.js": "export const valueNow = () => 2",
        }
        code = """
            const go = await import('./batch/going_on.js'), { asked } = await import('./actions.js')
            go.vary(four, 3, 'slight'); go.vary(four, 3, 'new'); go.enlarge(four, 3); go.finish(four, 3)
            await go.onto(four, 3, 'circle_it')
            desk.sheet.versions.push({ id: 'v5', source: 'v1', picture: '3.png', state: 'done', settings: {} })
            await go.onto(four, 3, 'circle_it')
            console.log(JSON.stringify(asked))
        """
        slight, new, larger, fine, *tools = self.played(code, stubs)
        self.assertEqual((slight["number"], slight["settings"]), (3, {"vary": "slight", "count": 2}))
        self.assertEqual((new["number"], new["once_more"], new["settings"]), (3, True, {"count": 2}))
        self.assertEqual((larger["card"], larger["number"]), ("enlarge", 3))
        self.assertEqual((fine["number"], fine["settings"]), (3, {"quality": "hd"}))
        self.assertEqual({press["sheet"] for press in (slight, new, larger, fine)}, {"cat/v1"}, "a press that waits for a file means the same four when its turn comes")
        once = {"name": "pick_one", "sheet": "cat", "version": "v1", "number": 3}
        self.assertEqual(tools, [once, {"take": "circle_it"}, {"top": "v5"}, {"take": "circle_it"}], "one of the four becomes a picture of its own once, not each time")

    def test_a_tool_out_of_an_envelope_lies_on_the_one_that_is_looked_at(self):
        nothing = "export const putAway = () => {}, toolOn = putAway, afterTurned = putAway, best = putAway, choosePicture = putAway, setUp = putAway, stagedOn = putAway, unfinished = putAway, begun = () => ({ keep() {} }), inUse = {}, TOOLS = { grades: 'gradingOn' }"
        stubs = {
            "actions.js": """
                import { desk } from './state.js'
                export const asked = [], newSheet = () => asked.push('new sheet'), putOnTop = () => {}
                export const act = async (name, { number }) => { asked.push([name, number]); return true }
                export const lift = async () => { desk.sheet = { ...desk.sheet, now: 'v2', versions: [...desk.sheet.versions, { ...desk.sheet.versions[0], id: 'v2', source: 'v1', picture: '3.png', pieces: [desk.sheet.versions[0].pieces[2]] }] } }
            """,
            **dict.fromkeys(("wish.js", "colours/drop.js", "stage/mount.js", "hand.js", "live.js", "begun.js"), nothing),
        }
        code = """
            globalThis.addEventListener = () => {}; document.querySelector = () => null
            desk.cards.push({ id: 'grade', takes: { picture: 'grades' }, gives: 'picture', settings: [], models: [] })
            const { take } = await import('./taking.js'), { asked } = await import('./actions.js')
            which.lay(3)
            for (const card of ['text_to_picture', 'grade']) { take(card); await new Promise(done => setTimeout(done, 20)) }
            asked.push(desk.gradingOn)
            console.log(JSON.stringify(asked))
        """
        self.assertEqual(self.played(code, stubs), ["new sheet", ["pick_one", 3], "cat/v23.png"], "a card for words needs none of the four")

    def test_a_place_that_was_repainted_can_be_tried_once_more_and_an_enlargement_cannot(self):
        stubs = {
            "actions.js": "export const asked = [], sendOrKeep = (name, given) => asked.push({ name, ...given }), act = () => {}, lift = act, putOnTop = act",
            "taking.js": "export const take = () => {}, takes = () => false",
            "batch/values.js": "export const valueNow = () => 2",
        }
        code = """
            const { again } = await import('./batch/going_on.js'), { asked } = await import('./actions.js')
            again(version('v2', [piece(1)], { card: 'circle_it', idea: 'a red hat', settings: { seed: 5, mark: 'm.png' } }))()
            console.log(JSON.stringify([asked, again(version('v3', [piece(1)], { card: 'enlarge', settings: {} }))]))
        """
        self.assertEqual(self.played(code, stubs), [[{"name": "draw", "idea": "a red hat", "card": "circle_it", "sheet": "cat/v2", "once_more": True}], None])


class Words(unittest.TestCase):
    def test_the_same_words_are_there_in_every_language_and_every_question_mark_has_its_answer(self):
        texts = {language: json.loads((PAGE / "batch/texts" / f"{language}.json").read_text(encoding="utf-8")) for language in LANGUAGES}
        for language, words in texts.items():
            self.assertEqual(set(words), set(texts["en"]), language)
        rows = (PAGE / "batch/rows.js").read_text(encoding="utf-8")
        for name in set(re.findall(r"(?:row|rulerRow)\([^\n]*?, '(\w+)', ", rows)) & {"variety", "strength", "vary", "enlarge"}:
            for language, words in texts.items():
                self.assertGreater(len(words[f"batch.tip.{name}"].split("\n")), 1, (language, name))
