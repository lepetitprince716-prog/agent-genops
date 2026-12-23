import json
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
