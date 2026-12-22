import json
import re
import unittest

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
        for folder in ("editor", "cards", "models", "hub", "desk"):
            for file in (places.PACK / folder).rglob("texts/en.json"):
                words |= json.loads(file.read_text(encoding="utf-8"))
        said = {key for code in CODE.values() for key in re.findall(r"say\('([\w.]+)'", code)}
        self.assertTrue(said)
        self.assertEqual(said - set(words), set())

    def test_nothing_is_fetched_from_elsewhere(self):
        """ComfyUI loads every script in this folder for everybody, also without a net."""
        for name, code in CODE.items():
            self.assertEqual(re.findall(r"(?:from|import\(|url\(|fetch\()\s*['\"`](?:https?:)?//[^'\"`]+", code), [], name)
            for wanted in re.findall(r"from '\./([\w.]+)'", code):
                self.assertIn(wanted, CODE, name)

    def test_the_persons_settings_are_never_written(self):
        for name, code in CODE.items():
            self.assertEqual(re.findall(r"setting(?:s\(\))?\.set\w*\(|storeSetting\w*\(", code), [], name)


if __name__ == "__main__":
    unittest.main()
