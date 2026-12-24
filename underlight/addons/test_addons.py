import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.addons import finding, loading, trying
from underlight.cards import shelf
from underlight.hub import operations, places, requests, settings, texts, toolbox

HERE = Path(__file__).parent
SERVICES = [path.parent.name for path in (HERE.parents[1] / "addons").glob("*/addon.json")]

CODE = '''
from ...hub import Answer, Call, operation
from . import inside

@operation(doors=("page",))
def pretend_hello(call: Call) -> Answer:
    """Says hello."""
    return Answer({"said": call.say("pretend.hello"), "inside": inside.NUMBER})

def cards():
    return []
'''
WITH_A_CARD = '''
from pathlib import Path
from ..outside import OutsideCard, read_card

def cards():
    return [OutsideCard(**read_card(Path(__file__).parent)[0])]
'''
CARD = {
    "id": "pretend", "envelope": "draw", "takes": {"idea": "words"}, "gives": "picture",
    "controls": [{"id": "shape", "kind": "choice", "options": {"wide": {"paper": "A4"}}}, {"id": "border", "kind": "switch", "default": False}],
    "choices": [{
        "id": "by_hand", "graph": "scissors", "model": "", "writing": "by_hand", "tested": {"paper": "A4", "steps": 3}, "offers": {"paper": ["A4", "A5"]},
        "dials": [{"id": "paper", "tried": ["A4"]}, {"id": "steps", "low": 1, "high": 9, "step": 1}],
    }],
}
ITS_WORDS = [f"card.pretend.{name}" for name in ("name", "line", "asks", "shape", "shape.wide", "border", "knob.paper", "model.by_hand")]


def state():
    return {"operations": {*operations._known}, "modules": {name for name in sys.modules if name.startswith("underlight.")}, "cards": {*shelf.cards()}, "texts": {*texts.everything("en")}}


class Switching(trying.Desk):
    def setUp(self):
        super().setUp()
        box = Path(tempfile.mkdtemp(dir=self.root))
        self.home = box / "underlight" / "extras" / "pretend"
        (self.home / "words").mkdir(parents=True)
        (self.home / "page").mkdir()
        self.write("addon.json", json.dumps({"for": "underlight-sketchiii", "terms": "https://example.com"}))
        self.write("__init__.py", CODE)
        self.write("inside.py", "NUMBER = 7")
        for language in texts.LANGUAGES:
            self.write(f"words/{language}.json", json.dumps({"addon.pretend.name": "Pretend", "addon.pretend.line": "It costs.", "pretend.hello": f"hello {language}"}))
        elsewhere = mock.patch.object(finding.places, "PACK", box / "underlight")
        elsewhere.start()
        self.addCleanup(elsewhere.stop)
        self.addCleanup(loading.turn_off, "pretend")

    def write(self, name, text):
        (self.home / name).write_text(text, encoding="utf-8")

    def test_nothing_of_it_is_there_while_it_is_off(self):
        before = state()
        listed = self.do("list_addons")["addons"]
        self.assertEqual([(one["id"], one["on"], one["line"]) for one in listed], [("pretend", False, "It costs.")])
        self.assertEqual(state(), before)
        self.assertEqual(self.trouble("pretend_hello")["code"], "unknown_operation")
        self.do("switch_addon", addon="pretend", on=True)
        self.assertEqual(self.do("pretend_hello", language="ko"), {"said": "hello ko", "inside": 7})
        self.assertEqual(state()["operations"] - before["operations"], {"pretend_hello"})
        self.do("switch_addon", addon="pretend", on=False)
        self.assertEqual(state(), before)
        self.assertEqual(self.trouble("pretend_hello")["code"], "unknown_operation")

    def test_a_question_it_asked_goes_with_it(self):
        self.do("switch_addon", addon="pretend", on=True)
        asked, other = (requests.file(self.call("chat"), do, {}, {}) for do in ("pretend_hello", "get_ready"))
        self.do("switch_addon", addon="pretend", on=False)
        self.assertEqual((requests.read(asked.id).state, [one.id for one in requests.waiting()]), ("no", [other.id]))

    def test_somebody_who_reads_the_shelf_meanwhile_can_still_name_what_lay_there(self):
        self.do("switch_addon", addon="pretend", on=True)
        heard = []
        with mock.patch.object(loading.time, "sleep", side_effect=lambda _: heard.append((texts.has("pretend.hello"), loading.cards_of("pretend")))):
            loading.turn_off("pretend")
        self.assertEqual(heard, [(True, [])])
        self.assertFalse(texts.has("pretend.hello"))

    def test_it_comes_back_changed_when_it_was_changed(self):
        self.do("switch_addon", addon="pretend", on=True)
        self.do("switch_addon", addon="pretend", on=False)
        self.write("inside.py", "NUMBER = 1234")
        self.do("switch_addon", addon="pretend", on=True)
        self.assertEqual(self.do("pretend_hello")["inside"], 1234)

    def test_what_the_person_left_on_is_on_after_a_restart(self):
        self.do("switch_addon", addon="pretend", on=True)
        loading.turn_off("pretend")
        loading.begin([*settings.read(self.call())["addons"]["on"], "gone since"])
        self.assertTrue(loading.is_on("pretend"))

    def test_one_that_does_not_start_harms_nothing(self):
        before = state()
        self.write("inside.py", "raise RuntimeError('no')")
        with self.assertLogs("underlight"):
            self.assertEqual(self.trouble("switch_addon", addon="pretend", on=True)["code"], "addon_broken")
            loading.begin(["pretend"])
        self.assertEqual(state(), before)
        self.assertNotIn("addons", settings.read(self.call()))

    def test_what_a_language_lacks_is_said_in_english(self):
        (self.home / "words" / "ko.json").unlink()
        self.assertEqual(self.do("list_addons", language="ko")["addons"][0]["line"], "It costs.")
        self.do("switch_addon", addon="pretend", on=True)
        self.assertEqual(self.do("pretend_hello", language="ko")["said"], "hello en")
        self.assertEqual([texts.everything(language)["pretend.hello"] for language in ("ko", "ja")], ["hello en", "hello ja"])

    def test_changed_words_come_with_off_and_on(self):
        self.do("switch_addon", addon="pretend", on=True)
        self.write("words/en.json", json.dumps({"pretend.hello": "good evening"}))
        self.assertEqual(self.do("pretend_hello")["said"], "hello en")
        self.do("switch_addon", addon="pretend", on=False)
        self.do("switch_addon", addon="pretend", on=True)
        self.assertEqual(self.do("pretend_hello")["said"], "good evening")

    def test_one_with_broken_words_hides_no_other_and_says_what_is_wrong(self):
        shutil.copytree(self.home, self.home.with_name("another"))
        self.write("words/ja.json", "{")
        self.assertEqual([(one["id"], one["name"]) for one in self.do("list_addons")["addons"]], [("another", "another"), ("pretend", "pretend")])
        with self.assertLogs("underlight"):
            self.assertIn("ja.json", self.trouble("switch_addon", addon="pretend", on=True)["say"])

    def test_a_card_that_lacks_a_text_is_refused_by_the_name_of_the_text(self):
        (self.home / "writing").mkdir()
        self.write("writing/by_hand.md", "Name the shapes.")
        self.write("card.json", json.dumps(CARD))
        self.write("__init__.py", WITH_A_CARD)
        known = json.loads((self.home / "words" / "en.json").read_text(encoding="utf-8")) | {key: key for key in ITS_WORDS}
        for lost in ITS_WORDS:
            with self.subTest(lost), self.assertLogs("underlight"):
                self.write("words/en.json", json.dumps({key: text for key, text in known.items() if key != lost}))
                self.assertIn(f"no words for {lost})", self.trouble("switch_addon", addon="pretend", on=True)["say"])
                self.assertNotIn("pretend", shelf.cards())
        self.write("words/en.json", json.dumps(known))
        self.do("switch_addon", addon="pretend", on=True)
        for door in ("page", "chat"):
            self.do("list_cards", door, "ja", card="pretend")
            self.do("make", door, "ja", card="pretend", idea="a boat", prompt="a boat")
        self.assertIn("pretend", [card["id"] for card in self.do("open_page", language="ja")["cards"]])

    def test_what_it_keeps_goes_with_one_click_on_or_off(self):
        kept = self.root / "user" / "underlight" / "addons" / "pretend"
        kept.mkdir(parents=True)
        (kept / "something").write_bytes(b"x")
        self.do("forget_addon", addon="pretend")
        self.assertEqual([*kept.iterdir()], [])

    def test_a_chat_and_a_terminal_never_hear_of_it(self):
        for door in ("chat", "shell"):
            for name in ("list_addons", "switch_addon", "forget_addon"):
                self.assertNotIn(name, [op.name for op in operations.offered(door)])
        self.assertNotIn("addon", json.dumps([[tool.name, tool.about, tool.schema] for tool in toolbox.tools()]))


class ThePackItself(unittest.TestCase):
    def test_it_names_no_service(self):
        for name in SERVICES:
            self.assertEqual([path.name for path in places.PACK.rglob("*") if name in path.name.lower()], [])
            self.assertEqual([key for language in texts.LANGUAGES for key, text in texts.load(language).items() if name in f"{key} {text}".lower()], [])
            self.assertEqual([op.name for op in operations._known.values() if name in f"{op.name} {op.about}".lower()], [])


if __name__ == "__main__":
    unittest.main()
