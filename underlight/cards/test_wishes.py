"""What people say finds the card for it, or none. The page looks in the browser (`desk/page/wish.js`), by the rule in this folder's README; `best` is that rule once more, to measure the words with."""
import json
import re
import unicodedata
import unittest
from functools import cache
from pathlib import Path

from underlight.hub import texts

PACK = Path(__file__).resolve().parents[1]
FOLDERS = [*(path.parent for path in sorted((PACK / "cards").glob("*/wishes.json"))), PACK / "desk" / "own"]
NEAR = 24


def every():
    """The words of every card, all languages together: nobody writes only in the language of the page."""
    found = {folder.name: json.loads((folder / "wishes.json").read_text(encoding="utf-8")) for folder in FOLDERS}
    return {card: [wish for words in by_language.values() for wish in words] for card, by_language in found.items()}


def best(said, wishes):
    """The card whose words cover most of what was said, if one covers more than every other."""
    said = plain(said)
    covered = {card: len({at for wish in words for at in _places(plain(wish), said)}) for card, words in wishes.items()}
    first, second = sorted(covered, key=covered.get, reverse=True)[:2]
    return first if covered[first] > covered[second] else ""


def plain(text):
    return unicodedata.normalize("NFKC", text).lower()


def _places(wish, said):
    """The letters a wish covers."""
    match = _pattern(wish).search(said)
    return [at for start, end in match.regs[1:] for at in range(start, end)] if match else []


@cache
def _pattern(wish):
    """Its words stand in this order, close together; a word in Latin letters stands alone."""
    parts = [rf"(?<![a-z0-9]){re.escape(part)}(?![a-z0-9])" if re.fullmatch(r"[a-z0-9']+", part) else re.escape(part) for part in wish.split()]
    return re.compile(rf".{{0,{NEAR}}}?".join(f"({part})" for part in parts))


class Wishes(unittest.TestCase):
    def test_every_card_knows_everyday_words_in_every_language(self):
        for folder in FOLDERS:
            words = json.loads((folder / "wishes.json").read_text(encoding="utf-8"))
            self.assertEqual(sorted(words), sorted(texts.LANGUAGES), folder.name)
            for language, said in words.items():
                self.assertTrue(8 <= len(said) <= 20, f"{folder.name} {language}: {len(said)} words")
                self.assertEqual(len({*said}), len(said), f"{folder.name} {language}")

    def test_what_people_say_finds_its_card_or_none(self):
        wishes = every()
        for folder in FOLDERS:
            known = json.loads((folder / "wishes.json").read_text(encoding="utf-8"))
            for language, said in json.loads((folder / "test_wishes.json").read_text(encoding="utf-8")).items():
                self.assertGreaterEqual(len(said), 10, f"{folder.name} {language}")
                self.assertFalse({*said} & {*known[language]}, f"{folder.name} {language}")
                found = {one: best(one, wishes) for one in said}
                self.assertEqual({one: card for one, card in found.items() if card not in (folder.name, "")}, {}, f"{folder.name} {language}")
                self.assertGreater(sum(card == folder.name for card in found.values()), len(said) / 2, f"{folder.name} {language}")

    def test_an_idea_for_a_picture_and_a_wish_nobody_can_fulfil_find_none(self):
        for said in (
            "after the rain a fox girl reads on the window sill", "a cup of tea at dusk, lamp on the table", "傍晚雨停了，狐耳女孩窝在窗台上看书", "海边的灯塔，傍晚", "海邊的燈塔，傍晚", "夜の海と灯台", "바닷가 등대, 저녁",
            "ok", "谢谢", "",
        ):
            self.assertEqual(best(said, every()), "", said)


if __name__ == "__main__":
    unittest.main()
