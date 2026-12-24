from unittest import mock

from underlight.cards import drawing, lighter
from underlight.cards.test_cards import Desk
from underlight.hub import sheets, texts


class Lighter(Desk):
    """What is offered after the graphics card was full."""

    def failed(self, model="anima", card="text_to_picture", **settings):
        call = self.call("page")
        sheet = sheets.new(call, "a cat").id
        sheets.add(call, sheet, card=card, choice=model, idea="a cat", prompt="a cat", settings={"width": 832, "height": 1216, **settings}, state="failed")
        return sheet

    def offered(self, sheet, step="drawing", here=(), version="v1", runs="good"):
        with mock.patch.object(lighter, "missing", side_effect=lambda call, model: [] if model in here else [{"id": "x", "name": model, "bytes": 1}]), mock.patch.object(lighter, "fit", return_value=runs):
            trouble = lighter.lighter(self.call("page"), sheet, version, step)
        return trouble and (trouble.code, [repair.given for repair in trouble.repairs], trouble)

    def test_a_smaller_size_the_model_draws_well_until_there_is_none(self):
        sheet, sizes = self.failed(), []
        for version in ("v1", "v2", "v3"):
            code, given, trouble = self.offered(sheet, version=version)
            if not given:
                break
            size = given[0]["settings"]
            self.assertEqual((code, given[0]["sheet"]), ("card_full_smaller", f"{sheet}/{version}"))
            for language in texts.LANGUAGES:
                self.assertIn(f"{size['width']} × {size['height']}", trouble.told(language)["repairs"][0]["say"])
            drawing.make(self.call("page"), **given[0])
            top = sheets.read(self.call("page"), sheet).version()
            self.assertEqual({name: top.settings[name] for name in size}, size)
            sizes.append(tuple(size.values()))
        self.assertEqual(code, "card_full_least")
        self.assertEqual(len(sizes), 2)
        for wide, high in sizes:
            self.assertGreaterEqual(wide * high, 600_000)
            self.assertAlmostEqual(wide / high, 832 / 1216, delta=0.03)
        self.assertLess(sizes[1][0], sizes[0][0])

    def test_then_the_model_of_the_card_that_needs_less_and_is_here(self):
        small = {"width": 640, "height": 944}
        code, given, trouble = self.offered(self.failed("krea2", **small), here=("anima-turbo", "krea2-turbo"))
        self.assertEqual((code, given[0]["model"], given[0]["settings"]), ("card_full_leaner", "anima", small))
        self.assertIn("Anima", trouble.told("en")["repairs"][0]["say"])
        drawing.make(self.call("page"), **given[0])
        top = sheets.read(self.call("page"), given[0]["sheet"].partition("/")[0]).version()
        self.assertEqual((top.choice, top.idea, top.settings["width"]), ("anima", "a cat", 640))
        for here, runs in (((), "good"), (("krea2-turbo",), "good"), (("anima-turbo",), "card")):
            self.assertEqual(self.offered(self.failed("krea2", **small), here=here, runs=runs)[:2], ("card_full_least", []))

    def test_a_model_that_did_not_load_is_not_helped_by_a_smaller_picture(self):
        self.assertEqual(self.offered(self.failed("krea2"), "loading", here=("anima-turbo",))[0], "card_full_leaner")
        self.assertEqual(self.offered(self.failed(), "loading")[0], "card_full_least")

    def test_nothing_is_said_of_a_picture_no_card_drew(self):
        self.assertIsNone(self.offered(self.failed(card="", model="")))
