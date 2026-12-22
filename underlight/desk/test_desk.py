import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from underlight.cards import laying, shelf
from underlight.desk import fonts, letter, opening, waiting
from underlight.hub import Trouble, operations, places, settings, sheets
from underlight.hub.call import Call

CARD = "text_to_picture"


class Desk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.call = Call("en", "page", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), mock.Mock())
        self.call.comfy.get.return_value = {"devices": [{"name": "a card nobody measured"}]}
        self.call.comfy.post.return_value = {"prompt_id": "p"}
        self.here = mock.patch("underlight.cards.drawing.missing", return_value=[])
        self.here.start()
        self.addCleanup(self.here.stop)
        laid = mock.patch("underlight.cards.laying.lay", return_value=laying.Laid({}, {"extra": {"underlight": {}}}))
        laid.start()
        self.addCleanup(laid.stop)

    def do(self, name, **given):
        answer = operations.run(name, given, self.call)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def top(self, sheet):
        return sheets.read(self.call, sheet).version()

    def by_ai(self):
        return self.do("make", idea="a fox", prompt="a fox under a paper lamp", added="a lamp", written_by="Claude", settings={"shape": "tall"})["sheet"]


class Drawing(Desk):
    def test_another_try_keeps_the_words_of_the_ai_and_changes_the_seed(self):
        sheet = self.by_ai()
        first = self.top(sheet)
        self.do("draw", idea="a fox", sheet=sheet)
        second = self.top(sheet)
        self.assertEqual((second.prompt, second.added, second.written_by, second.settings["shape"]), (first.prompt, "a lamp", "Claude", "tall"))
        self.assertNotEqual(second.settings["seed"], first.settings["seed"])
        self.assertEqual(second.touched, ())

    def test_the_same_picture_again_keeps_the_seed(self):
        sheet = self.by_ai()
        seed = self.top(sheet).settings["seed"]
        self.do("draw", idea="a fox", sheet=sheet, exactly=True)
        self.assertEqual(self.top(sheet).settings["seed"], seed)

    def test_changed_words_drop_the_words_of_the_ai(self):
        sheet = self.by_ai()
        self.do("draw", idea="a red fox", sheet=sheet, settings={"shape": "square"})
        top = self.top(sheet)
        self.assertIn("a red fox", top.prompt)
        self.assertNotIn("paper lamp", top.prompt)
        self.assertEqual((top.written_by, top.added, top.touched, top.settings["shape"]), ("", "", ("shape",), "square"))

    def test_changed_words_keep_the_settings_that_the_page_shows(self):
        sheet = self.by_ai()
        self.do("draw", idea="a red fox", sheet=sheet)
        self.assertEqual((self.top(sheet).settings["shape"], self.top(sheet).touched), ("tall", ()))

    def test_words_that_the_model_cannot_read_are_not_drawn(self):
        trouble = operations.run("draw", {"idea": "沙滩上的一条狗", "model": "anima"}, self.call)["trouble"]
        self.assertEqual((trouble["code"], [repair["do"] for repair in trouble["repairs"]]), ("words_not_read", ["write_letter", "make"]))
        self.assertEqual(sheets.recent(self.call), [])

    def test_the_next_picture_starts_from_the_version_on_top(self):
        sheet = self.by_ai()
        self.do("draw", idea="a red fox", sheet=sheet)
        self.do("put_on_top", sheet=sheet, version="v1")
        self.do("draw", idea="a fox", sheet=sheet)
        self.assertEqual((self.top(sheet).source, self.top(sheet).prompt), ("v1", "a fox under a paper lamp"))


class Waiting(Desk):
    def test_an_idea_is_drawn_once_when_its_model_arrives(self):
        self.assertIn("a dog on a beach", self.waits("draw").prompt)

    def test_an_answer_waits_with_its_words(self):
        self.assertEqual(self.waits("take_answer", answer="PROMPT: a wet dog, low sun").prompt, "a wet dog, low sun")

    def waits(self, do, **more):
        with mock.patch.object(waiting, "_LOOK_AGAIN", 0.02), mock.patch("underlight.cards.drawing.missing", return_value=[{"name": "a file"}]) as missing:
            self.do("draw_when_ready", do=do, given={"idea": "a dog on a beach", "card": CARD, "model": "", "settings": {}, "sheet": "", **more})
            time.sleep(0.1)
            self.assertEqual(sheets.recent(self.call), [])
            self.assertEqual(self.do("open_page")["waiting"]["given"]["idea"], "a dog on a beach")
            missing.return_value = []
            until = time.monotonic() + 5
            while waiting.kept(self.call) and time.monotonic() < until:
                time.sleep(0.02)
        self.assertEqual([len(paper.versions) for paper in sheets.recent(self.call)], [1])
        self.assertIsNone(waiting.kept(self.call))
        return sheets.recent(self.call)[0].version()


class Opening(Desk):
    def test_the_page_gets_what_it_draws(self):
        sheet = self.by_ai()
        self.do("choose", language="ja", depth="more")
        page = self.do("open_page")
        self.assertEqual((page["language"], page["depth"], page["sheet"]["id"], page["first_start"]), ("ja", "more", sheet, False))
        self.assertEqual(self.do("open_page", language="ko")["language"], "ko")
        self.assertIn(CARD, [card["id"] for card in page["cards"]])

    def test_the_first_start_is_for_those_without_a_model(self):
        with mock.patch.object(opening, "missing", return_value=[{"name": "a file"}]):
            self.assertTrue(self.do("open_page")["first_start"])
            self.do("choose", begun=True)
            self.assertFalse(self.do("open_page")["first_start"])

    def test_a_choice_leaves_the_others_alone(self):
        self.do("choose", language="ko")
        self.do("choose", depth="more")
        self.assertEqual(settings.read(self.call)["desk"]["language"], "ko")


class Letters(Desk):
    def test_a_letter_holds_the_idea_and_how_to_answer(self):
        text = self.do("write_letter", idea="a {strange} fox")["letter"]
        self.assertTrue(text.startswith("a {strange} fox"))
        for part in ("PROMPT:", "ADDED:", "BY:", "SHAPE:"):
            self.assertIn(part, text)

    def test_answers_as_chats_write_them(self):
        card = shelf.card(CARD)
        plain = letter.parsed("PROMPT: a fox,\nat night: rain\nADDED: 雨\nBY: ChatGPT\nSHAPE: tall", card)
        self.assertEqual(plain, {"prompt": "a fox,\nat night: rain", "added": "雨", "written_by": "ChatGPT", "settings": {"shape": "tall"}})
        self.assertEqual(letter.parsed("Here you go!\n```\n**PROMPT:** a fox\n\n**ADDED:** rain\n```", card)["prompt"], "a fox")
        self.assertEqual(letter.parsed("**Prompt**：a fox\n**By**：豆包", card)["written_by"], "豆包")
        self.assertEqual(letter.parsed("a fox at night", card)["prompt"], "a fox at night")
        self.assertEqual(letter.parsed("PROMPT: a\nSHAPE: round", card)["settings"], {})

    def test_an_answer_without_words_is_a_trouble(self):
        self.assertEqual(operations.run("take_answer", {"answer": "ADDED: rain", "idea": "a fox"}, self.call)["trouble"]["code"], "answer_empty")

    def test_an_answer_without_a_name_is_still_kept_for_another_try(self):
        sheet = self.do("take_answer", answer="PROMPT: a fox under a lamp", idea="狐狸")["sheet"]
        self.do("draw", idea="狐狸", sheet=sheet)
        self.assertEqual((self.top(sheet).prompt, self.top(sheet).written_by), ("a fox under a lamp", "My AI"))

    def test_only_what_the_person_set_is_theirs(self):
        sheet = self.do("take_answer", answer="PROMPT: a fox\nSHAPE: tall\nBY: Kimi", idea="狐狸")["sheet"]
        top = self.top(sheet)
        self.assertEqual((top.touched, top.settings["shape"], top.written_by, top.idea), ((), "tall", "Kimi", "狐狸"))


class Page(unittest.TestCase):
    PAGE = Path(opening.__file__).parent / "page"

    def test_every_word_the_page_asks_for_exists(self):
        import re

        known = json.loads((self.PAGE.parent / "texts" / "en.json").read_text(encoding="utf-8"))
        for script in self.PAGE.glob("*.js"):
            for key in re.findall(r"'(desk\.[a-z_.]+)'", script.read_text(encoding="utf-8")):
                self.assertIn(key, known, script.name)

    def test_nothing_is_loaded_from_elsewhere(self):
        for path in [*self.PAGE.glob("*.js"), *self.PAGE.glob("*.css"), self.PAGE / "index.html"]:
            text = path.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
            self.assertNotRegex(text, r"https?://", path.name)

    def test_titles_have_letters(self):
        self.assertGreater(len(fonts.letters()), 100)


if __name__ == "__main__":
    unittest.main()
