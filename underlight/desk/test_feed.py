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
            for script in [*PAGE.glob("*.js"), *PAGE.glob("batch/*.js"), *PAGE.glob("feed/*.js")]:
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

    def test_taking_one_word_off_leaves_the_others(self):
        code = """
            const { desk } = await import('./state.js'), { takeOff } = await import('./feed/taking_off.js')
            Object.assign(desk, { touched: { width: 832, height: 1216, styles: [{ name: 'ink' }, { name: 'film' }] }, model: 'moss' })
            const said = [], tell = () => said.push([Object.keys(desk.touched), (desk.touched.styles ?? []).map(({ name }) => name), desk.model, desk.unsent])
            takeOff({ names: ['styles'], style: 'ink' }); tell()
            takeOff({ names: ['width', 'height'] }); tell()
            takeOff({ names: ['styles'], style: 'film' }); takeOff({ names: ['model'] }); tell()
            console.log(JSON.stringify(said))
        """
        self.assertEqual(self.played(code), [[["width", "height", "styles"], ["film"], "moss", True], [["styles"], ["film"], "moss", True], [[], [], "", False]])


class Texts(unittest.TestCase):
    def test_the_same_words_are_there_in_every_language(self):
        texts = {language: json.loads((PAGE / "feed/texts" / f"{language}.json").read_text(encoding="utf-8")) for language in LANGUAGES}
        for language, words in texts.items():
            self.assertEqual(set(words), set(texts["en"]), language)
            self.assertTrue(all(words.values()), language)
