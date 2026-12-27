import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
STAND_INS = {
    "table.js": "export const mark = { sheet: 'abcd', version: 'v1', choice: 'one' }\nexport const front = () => 'graph'\nexport const markOf = () => mark\nexport const sheets = () => [{ node, role: 'writes' }]\nexport const box = { name: 'prompt', type: 'customtext', value: '' }\nexport const node = { widgets: [box] }\nexport const acts = []\nexport const standing = act => acts.push(act)\n",
    "sheet.js": "import { box, node } from './table.js'\nexport const laid = { lead: 'safe, ', document: { extra: { underlight: {} } } }\nexport const facts = () => laid\nexport const widget = name => name === 'prompt' ? { node, widget: box } : undefined\n",
    "underlight.js": "",
    "page.js": "export const app = { canvas: { graph: 'graph' }, extensionManager: {} }\nglobalThis.document = { addEventListener() {}, head: { appendChild: it => it }, createElement: () => ({}) }\n",
}


class Words(unittest.TestCase):
    def test_every_word_the_editor_says_is_there_in_every_language(self):
        """Many of them belong to the page, so that one thing has one name. When the page renames one, this says so."""
        said = {key: path.name for path in HERE.glob("*.js") for key in re.findall(r"""['"]((?:editor|desk|trouble|cards|models)\.[a-z_.]+)['"]""", path.read_text(encoding="utf-8"))}
        self.assertIn("desk.draw", said)
        for language in ("en", "zh-Hans", "zh-Hant", "ja", "ko"):
            known = {key for path in HERE.parent.glob(f"**/texts/{language}.json") for key in json.loads(path.read_text(encoding="utf-8"))}
            self.assertEqual({key: file for key, file in said.items() if key not in known}, {}, language)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Hand(unittest.TestCase):
    def run_in_node(self, script: str):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("said.js", "yellow.js"):
                Path(folder, name).write_text((HERE / name).read_text(encoding="utf-8").replace("/scripts/app.js", "./page.js"), encoding="utf-8")
            for name, code in STAND_INS.items():
                Path(folder, name).write_text(code, encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text("import './page.js'\n" + script, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")
        return [json.loads(line) for line in done.stdout.splitlines()]

    def said(self, *steps: str):
        head = "const { writeIdea, writePrompt, useOlder, takePrompt } = await import('./said.js')\nconst { box, mark, acts, node } = await import('./table.js')\nconst { laid } = await import('./sheet.js')\nconst tell = () => console.log(JSON.stringify({ prompt: box.value, idea: mark.idea, by: mark.written_by ?? '', older: mark.older?.prompt ?? null, wrote: mark.wrote ?? '' }))\n"
        return self.run_in_node(head + "\n".join(f"{step}\ntell()" for step in steps))

    def test_a_sentence_is_the_prompt_until_somebody_writes_one(self):
        typed, longer, gone = self.said("mark.idea = ''; writeIdea('a cat')", "writeIdea('a cat in the rain ')", "writeIdea('')")
        self.assertEqual((typed["prompt"], longer["prompt"], longer["idea"]), ("safe, a cat", "safe, a cat in the rain", "a cat in the rain "))
        self.assertEqual((gone["prompt"], gone["older"]), ("", None))

    def test_a_sentence_typed_letter_by_letter_never_lands_inside_another_word(self):
        words = "a safe cat, as far as I see"
        steps = ["mark.idea = ''; writeIdea('a')", *(f"writeIdea({words[:end]!r})" for end in range(2, len(words) + 1)), *(f"writeIdea({words[:end]!r})" for end in range(len(words) - 1, -1, -1))]
        for told in self.said(*steps):
            self.assertEqual(told["prompt"], f"safe, {told['idea'].strip()}" if told["idea"].strip() else "")
        changed, = self.said("mark.idea = 'a'; box.value = 'safe, a, ink'; writeIdea('a dog')")
        self.assertEqual(changed["prompt"], "safe, a dog, ink")

    def test_what_stands_around_the_sentence_stays_there(self):
        changed, emptied, again = self.said("mark.idea = 'a cat'; box.value = 'inked, a cat, rough paper'; writeIdea('a dog')", "writeIdea('')", "writeIdea('a bird')")
        self.assertEqual((changed["prompt"], again["prompt"]), ("inked, a dog, rough paper", "inked, a bird, rough paper"))

    def test_a_prompt_does_not_outlive_its_sentence(self):
        changed, back, changed_again, kept = self.said(
            "Object.assign(mark, { idea: '猫', written_by: 'an AI' }); box.value = '1girl, cat ears'; writeIdea('狗')", "writeIdea('猫')", "writeIdea('狗')", "useOlder()"
        )
        self.assertEqual((changed["prompt"], changed["by"], changed["older"]), ("safe, 狗", "", "1girl, cat ears"))
        self.assertEqual((back["prompt"], back["by"], back["older"]), ("1girl, cat ears", "an AI", None))
        self.assertEqual(changed_again, changed)
        self.assertEqual((kept["prompt"], kept["idea"], kept["by"], kept["older"]), ("1girl, cat ears", "狗", "an AI", None))

    def test_the_prompt_before_a_change_is_kept_until_it_stands_there_again(self):
        changed, more, back = self.said("Object.assign(mark, { idea: 'x', written_by: 'an AI' }); box.value = 'red hair'; writePrompt('blue hair')", "writePrompt('blue eyes')", "writePrompt('red hair')")
        self.assertEqual((changed["wrote"], more["wrote"], more["prompt"], back["wrote"]), ("red hair", "red hair", "blue eyes", ""))

    def test_another_kind_of_picture_keeps_what_was_written(self):
        script = "mark.idea = 'a cat'; box.value = 'safe, a cat'; acts[0]([], 'level'); writeIdea('a dog'); {0}; mark.choice = 'two'; mark.idea = 'safe, a dog'; laid.lead = ''; acts[0]([], 'open'); acts[0]([], 'left')"
        plain, = self.said(script.replace("{0}", ""))
        self.assertEqual((plain["prompt"], plain["idea"]), ("a dog", "a dog"))
        written, = self.said(script.replace("{0}", "takePrompt('1dog, solo', 'an AI')"))
        self.assertEqual((written["prompt"], written["idea"], written["by"]), ("1dog, solo", "a dog", "an AI"))

    def test_a_file_of_another_card_keeps_its_own_words(self):
        """Neither file lies on a sheet of the desk yet, so only their cards tell them apart."""
        opened, = self.said("mark.card = 'one'; mark.idea = 'a cat'; box.value = 'safe, a cat'; acts[0]([], 'level'); Object.assign(mark, { card: 'other', choice: 'two', idea: 'a boat' }); box.value = 'a boat'; acts[0]([], 'open'); acts[0]([], 'left')")
        self.assertEqual((opened["prompt"], opened["idea"]), ("a boat", "a boat"))

    def test_only_words_that_were_changed_are_yellow(self):
        pairs = [("a red cat, sleeping", "a blue cat, sleeping"), ("one two three", "one two three"), ("the lamp is on", "the old brass lamp is on"), ("a b c d", "a x c y"), ("cat", "cat and\n\ndog "), ("a long tail", "a tail")]
        found = self.run_in_node(f"const {{ changedWords }} = await import('./yellow.js')\nfor (const [before, now] of {json.dumps(pairs)}) console.log(JSON.stringify(changedWords(before, now)))")
        for (_, now), pieces in zip(pairs, found):
            self.assertEqual("".join(text for text, _ in pieces), now)
        self.assertEqual([[text for text, changed in pieces if changed] for pieces in found], [["blue"], [], ["old brass"], ["x", "y"], ["and\n\ndog"], []])


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Card(unittest.TestCase):
    """A workflow becomes a card on the desk, which lies in a tab of its own."""

    def made(self, tab: str) -> list[str]:
        script = (HERE / "make_card.js").read_text("utf-8").replace("'/scripts/app.js'", "'./app.js'")
        scene = f"""
            const acts = []
            const app = {{ graphToPrompt: async () => {{ acts.push('read'); return {{ workflow: {{}}, output: {{}} }} }}, registerExtension(one) {{ make = one.commands[0].function }},
              extensionManager: {{ toast: {{ add: one => acts.push(one.detail) }}, workflow: {{ activeWorkflow: {{ filename: 'usual' }} }} }} }}
            let make
            globalThis.window = {{ open: () => {{ acts.push('tab'); return {tab} }} }}
            globalThis.location = {{ assign: address => acts.push('here ' + address) }}
            globalThis.app = app
            await import('./make_card.js')
            await make()
            console.log(JSON.stringify(acts))
        """
        with tempfile.TemporaryDirectory() as folder:
            for name, text in {"package.json": '{"type": "module"}', "app.js": "export const app = globalThis.app", "hub.js": "export const answer = async () => ({ result: { id: 'w-1' } })\nexport const hear = () => {}, language = () => 'en', loadWords = async () => {}, say = key => key", "make_card.js": script, "try.js": scene}.items():
                Path(folder, name).write_text(text, "utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_the_tab_opens_with_the_click_and_the_editor_says_where_the_card_is(self):
        self.assertEqual(self.made("{ location: { replace: address => acts.push('there ' + address) } }"), ["tab", "read", "there /underlight/?language=en&workflow=w-1", "workshop.editor.made"])

    def test_where_no_tab_may_open_the_card_comes_here(self):
        self.assertEqual(self.made("null"), ["tab", "read", "here /underlight/?language=en&workflow=w-1"])


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Pane(unittest.TestCase):
    """The narrow window beside a chat, where ComfyUI's bars are away."""

    def test_bars_that_were_called_back_stay_also_where_the_browser_has_no_room_left(self):
        scene = """
            const element = () => ({ dataset: {}, classList: { toggle() {} }, append() {}, addEventListener() {}, remove() {} })
            Object.assign(globalThis, { innerWidth: 900, document: { documentElement: { toggleAttribute() {} }, head: { appendChild: one => one }, body: { append() {} }, createElement: element } })
            const seen = []
            for (const most of [99, 0]) {
              const kept = new Map(), sessionStorage = { getItem: name => kept.get(name) ?? null, setItem(name, value) { if (value.length > most) throw new Error('full'); kept.set(name, value) }, removeItem: name => kept.delete(name) }
              Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: sessionStorage })
              const { bars } = await import('./app.js'), { fold } = await import(`./pane.js?${most}`)
              bars.focusMode = false
              fold(); seen.push(bars.focusMode)
              bars.focusMode = false
              fold(); fold(); seen.push(bars.focusMode)
              innerWidth = 1400; fold(); innerWidth = 900; fold(); seen.push(bars.focusMode)
            }
            console.log(JSON.stringify(seen))
        """
        with tempfile.TemporaryDirectory() as folder:
            for name in ("hub.js", "pane.js"):
                Path(folder, name).write_text((HERE / name).read_text("utf-8").replace("/scripts/", "./").replace("/underlight/fonts/", "./"), "utf-8")
            for name, text in {"package.json": '{"type": "module"}', "api.js": "export const api = {}", "app.js": "export const bars = { setting: { get: () => 'en' } }\nexport const app = { extensionManager: bars, canvas: { graph: 'graph' } }", "speaks.js": "export const languageOf = () => 'en'",
                               "moment.js": "export const follow = () => {}", "table.js": "export const front = () => 'graph', hostOf = () => null, markOf = () => ({ sheet: 'a' }), sheets = () => [], standing = () => {}", "try.js": scene}.items():
                Path(folder, name).write_text(text, "utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")
        self.assertEqual(json.loads(done.stdout), [True, False, True] * 2)


if __name__ == "__main__":
    unittest.main()
