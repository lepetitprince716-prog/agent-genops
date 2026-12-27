import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from underlight.fonts import elsewhere, letters

HERE = Path(__file__).parent
AGAIN = "cut the faces again: python underlight/fonts/cut.py <folder with the whole faces> pen heavy"


class Letters(unittest.TestCase):
    def test_every_letter_of_a_title_is_in_the_typeface(self):
        held = {file: letters.spread(ranges) for file, ranges in letters.held().items()}
        for step in ("pen", "heavy"):
            for language in ("en", *letters.LANGUAGES):
                latin = held[f"{step}-latin"] | held["figures"]
                missing = letters.wanted(step, language) - latin - held.get(f"{step}-{language}", set())
                self.assertEqual("".join(sorted(missing)), "", f"{step}, {language}: {AGAIN}")

    def test_what_people_write_with_is_in_the_hand(self):
        written = {"en": "Una niña über Straßen, où ? Żółty", "zh-Hans": "雪天傍晚的电车站，狐耳女孩正往杯盖里倒热茶。", "zh-Hant": "雪天傍晚的電車站，狐耳女孩正往杯蓋裡倒熱茶。", "ja": "雪の夕方の停留所で、狐の耳の女の子がお茶を注いでいる。", "ko": "눈 오는 저녁 정류장에서 여우 귀 소녀가 차를 따른다."}
        for language, text in written.items():
            pieces = [letters.spread(ranges) for file, ranges in letters.held().items() if file.startswith(f"hand-{language if language != 'en' else 'zh-Hans'}-")]
            self.assertEqual(letters.letters([text]) - set().union(*pieces), set(), language)

    def test_every_file_is_there_small_and_named_in_the_style(self):
        files = {path.stem: path.stat().st_size for path in (HERE / "files").glob("*.woff2")}
        self.assertEqual(set(files), set(letters.held()))
        self.assertEqual({name for name, size in files.items() if size > 1_000_000}, set())
        self.assertEqual((HERE / "faces.css").read_text("utf-8"), letters.faces(letters.held()))
        self.assertEqual(set(re.findall(r"files/([\w-]+)\.woff2", (HERE / "faces.css").read_text("utf-8"))), set(files))

    def test_every_face_named_by_a_role_is_there(self):
        made = set(re.findall(r"font-family: '([^']+)'", (HERE / "faces.css").read_text("utf-8")))
        used = set(re.findall(r"'(Desk [^']+)'", (HERE / "roles.css").read_text("utf-8")))
        self.assertEqual(used, made)

    def test_the_roles_name_no_class_that_somebody_else_may_have(self):
        """ComfyUI's page gets them too, with whatever other packs lay into it."""
        named = set(re.findall(r"\.([a-z][\w-]*)", re.sub(r"/\*.*?\*/", "", (HERE / "roles.css").read_text("utf-8"), flags=re.S)))
        self.assertEqual({name for name in named if not name.startswith("ul-")}, set())


class Elsewhere(unittest.TestCase):
    def test_sizes_faces_and_line_heights_stand_only_here(self):
        found = {elsewhere.name(path): [f"{number}: {what}" for number, what in elsewhere.in_file(path)] for path in elsewhere.files()}
        may = elsewhere.still()
        new = [f"{file}:{line}" for file, lines in found.items() if file not in may for line in lines]
        self.assertEqual(new, [], "take a role of fonts/roles.css, such as `font: var(--type-word)`:\n" + "\n".join(new))
        self.assertEqual([file for file in may if file in found and not found[file]], [], "these are done, take them out of fonts/still.txt")
        if not (elsewhere.PACK / "piece.json").exists():
            self.assertEqual([file for file in may if file not in found], [], "these are gone, take them out of fonts/still.txt")

    def test_it_sees_what_is_written_and_lets_a_role_pass(self):
        cases = {
            "a.css": (["a { font: 600 16px/24px var(--pen) }", "a { font-size: 1.2em }", "a { line-height: 1.4 }", "a { font-family: Georgia, serif }", "a { font: var(--body) }", "a { font-size: var(--title) }", ":root { --mine: 'Segoe UI' }"],
                      ["a { font: var(--type-word) }", "a { font: inherit }", "a { font-family: var(--values); font-size: 0 }", "/* font-size: 3px */", "a { width: 16px }"]),
            "a.js": (["one.style.fontSize = '12px'", "pen.font = '12px Arial'", "const css = `p { font-size: 12px }`", "h('p', { style: 'line-height: 2' })"],
                     ["pen.font = fontOf('small')", "const [size, line] = sizeOf('sentence'); one.style = { fontSize: `${size}px` }", "one.style.fontFamily = 'inherit'"]),
        }
        with tempfile.TemporaryDirectory() as folder:
            for name, (bad, good) in cases.items():
                path = Path(folder, name)
                for line, wrong in [*((line, True) for line in bad), *((line, False) for line in good)]:
                    path.write_text(line, encoding="utf-8")
                    self.assertEqual(bool([*elsewhere.in_file(path)]), wrong, line)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Speaks(unittest.TestCase):
    def played(self, code, given=None):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "speaks.js", folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "given.json").write_text(json.dumps(given), encoding="utf-8")
            Path(folder, "try.js").write_text("import { readFileSync } from 'node:fs'\nimport { languageOf, parts } from './speaks.js'\nconst given = JSON.parse(readFileSync('given.json', 'utf8'))\n" + code, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_a_sentence_is_heard_in_its_own_language(self):
        said = [["写下你想看见的画面", "ja", "zh-Hans"], ["寫下你想看見的畫面", "en", "zh-Hant"], ["設定", "ja", "ja"], ["直骨角令", "zh-Hant", "zh-Hant"], ["雪の夜", "zh-Hans", "ja"], ["여우", "en", "ko"], ["a fox", "ja", "en"], ["1.5", "ko", "ko"]]
        self.assertEqual(self.played("console.log(JSON.stringify(given.map(([text, page]) => languageOf(text, page))))", said), [heard for *_, heard in said])

    def test_our_own_texts_are_never_taken_for_another_language(self):
        given = {language: [text for _, text in letters.told(language) if re.search(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7a3]", text)] for language in letters.LANGUAGES}
        wrong = self.played("console.log(JSON.stringify(Object.entries(given).flatMap(([page, texts]) => texts.filter(text => languageOf(text, page) !== page).map(text => [page, languageOf(text, page), text]))))", given)
        self.assertEqual(wrong, [])

    def test_a_line_breaks_between_words_and_never_leaves_one_letter_behind(self):
        given = ["雪天傍晚的电车站，狐耳女孩正往杯盖里倒热茶。", "写下你想看见的画面，一句就够", "圈一处改"]
        found = self.played("console.log(JSON.stringify(given.map(text => parts(text, 'zh-Hans'))))", given)
        for text, pieces in zip(given, found):
            self.assertEqual("".join(pieces or [text]), text)
            if pieces:
                self.assertGreaterEqual(len(re.findall(r"\w", pieces[-1])), 3)
                self.assertFalse([piece for piece in pieces if re.match(r"[，。、]", piece)])
        self.assertIn("女孩", "|".join(found[0]))

    def test_a_number_stays_with_what_it_counts_and_our_own_words_stay_whole(self):
        given = {"zh-Hans": ["第 37 步，约 14 分钟", "一共 55 张图，都看过了", "画桌，桌面上有 Underlight"], "zh-Hant": ["畫的圖會出現在這裡", "沒有找到顯示卡，什麼都沒學", "6 列裡只學會 1 列"]}
        whole = ["第 37 步", "14 分钟", "55 张", "画桌", "會出現", "顯示卡", "都沒學", "6 列"]
        found = "/".join("|".join(pieces) for pieces in self.played("console.log(JSON.stringify(Object.entries(given).flatMap(([language, texts]) => texts.map(text => parts(text, language)))))", given))
        self.assertEqual([word for word in whole if word not in found], [], found)


if __name__ == "__main__":
    unittest.main()
