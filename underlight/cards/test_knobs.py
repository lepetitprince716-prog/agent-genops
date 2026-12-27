"""What can be turned on a sheet, in one description for every door."""
import json
import os
from unittest import mock

from underlight.cards import knobs, shelf, turning, wearing
from underlight.cards.dials import Dial
from underlight.cards.test_dials import GoingOn, every
from underlight.hub import settings, sheets, texts


def title_and_best(call, style):
    return {"ink.safetensors": ("Ink", 0.85), "oil.safetensors": ("Oil", None)}[style]


class Knobs(GoingOn):
    def told(self, sheet="", **given):
        return knobs.knobs_of(self.page, sheet, **given).result

    def ids(self, sheet="", usual=False, **given):
        return [knob["id"] for knob in self.told(sheet, **given)["knobs"] if knob["usual"] or not usual]

    def wearing(self, *styles, model="anima", **known):
        """A sheet whose picture wears styles, without the files of any."""
        sheet = self.first(model=model)
        top = self.top(sheet)
        sheets.change(self.page, sheet, top.id, settings={**top.settings, "styles": [{"name": style, "strength": strength, "trigger": ""} for style, strength in styles]}, **known)
        for method, act in {"known": title_and_best, "fitted": lambda call, choice, settings, given: {name: settings[name] for name in wearing.NAMES if name in settings}}.items():
            patch = mock.patch.object(wearing, method, side_effect=act)
            patch.start()
            self.addCleanup(patch.stop)
        return sheet

    def test_every_knob_of_every_card_can_be_turned_by_what_it_says(self):
        with mock.patch.dict(os.environ, {"UNDERLIGHT_DEV": "1"}):
            shelf.cards.cache_clear()
            self.addCleanup(shelf.cards.cache_clear)
            for card, choice in every():
                told = [knob for knob in self.told(card=card.id, model=choice.id)["knobs"] if "of" not in knob]
                self.assertEqual({knob["id"] for knob in told if knob["kind"] not in ("size", "seed")} - {"model"}, {dial.id for dial in choice.dials if dial.id not in shelf.SIZE} | {control.id for control in card.own_controls(choice) if control.kind in ("number", "choice", "switch")}, card.id)
                for knob in told:
                    self.assertTrue(knob["name"], knob)
                    if knob["kind"] == "number":
                        self.assertLess(knob["low"], knob["high"])
                        self.assertTrue(knob["low"] <= knob["tested"] <= knob["high"], knob)
                    if knob["kind"] == "choice":
                        self.assertTrue({*knob["tried"]} <= {*knob["all"]} and knob["all"], knob)

    def test_rulers_come_first_then_the_size_the_lists_and_the_seed(self):
        self.assertEqual(self.ids(card="text_to_picture", model="anima"), ["cfg", "steps", "shift", "size", "sampler", "scheduler", "model", "seed"])
        self.assertEqual(self.ids(card="text_to_picture", model="anima", usual=True), ["cfg", "steps", "size", "sampler", "scheduler", "seed"])

    def test_a_worn_style_is_the_first_ruler_and_five_lie_outside_at_most(self):
        sheet = self.wearing(("ink.safetensors", 0.8), ("oil.safetensors", 0.5))
        told = self.told(sheet)["knobs"]
        self.assertEqual([(knob["style"], knob["title"], knob.get("tested")) for knob in told[:2]], [("ink.safetensors", "Ink", 0.85), ("oil.safetensors", "Oil", None)])
        self.assertEqual(self.ids(sheet, usual=True), ["strength", "strength", "cfg", "steps", "size", "seed"])

    def test_a_style_that_goes_is_said_with_the_words_that_go_with_it(self):
        sheet = self.wearing(("ink.safetensors", 0.8))
        spoken = lambda call, words, settings, sheet: words + ", @ink" if settings.get("styles") else words
        with mock.patch.object(wearing, "said", spoken):
            prompt = self.top(sheet).prompt
            self.assertEqual(self.told(sheet)["words"], {"from": prompt, "to": f"{prompt}, @ink"})
            other = self.told(sheet, model="moss")
            self.assertEqual((other["left"], "words" in other), (["Ink"], False))
            self.by_hand(sheet, model="moss", styles=[{"name": "oil.safetensors", "strength": 0.5}])
            turned = self.told(sheet, model="moss")
            self.assertEqual(([knob["style"] for knob in turned["knobs"] if "style" in knob], "left" in turned), (["oil.safetensors"], False), "it was put on for this model")
            self.by_hand(sheet, styles=[])
            self.assertFalse({"left", "words"} & {*self.told(sheet)}, "taken off by hand it is not left behind")

    def test_a_strength_its_maker_names_lies_on_the_ruler(self):
        sheet = self.wearing(("ink.safetensors", 0.8))
        with mock.patch.object(wearing, "known", return_value=("Ink", 1.5)):
            knob = self.told(sheet)["knobs"][0]
        self.assertEqual((knob["tested"], knob["high"]), (1.5, 1.5))

    def test_another_model_brings_its_own_ranges_and_tested_values(self):
        sheet = self.first(model="moss")
        cfg = {model: next((knob for knob in self.told(sheet, model=model)["knobs"] if knob["id"] == "cfg"), None) for model in ("", "moss", "anima", "krea2")}
        card = shelf.card("text_to_picture")
        for model in ("moss", "anima"):
            dial = card.choice(model).dial("cfg")
            self.assertEqual((cfg[model]["low"], cfg[model]["high"], cfg[model]["tested"]), (dial.low, dial.high, card.tested(card.choice(model))["cfg"]))
        self.assertEqual((cfg[""], cfg["krea2"]), (cfg["moss"], None))
        self.by_hand(sheet, model="anima")
        self.assertEqual([knob for knob in self.told(sheet)["knobs"] if knob["id"] == "cfg"], [cfg["anima"]])

    def by_hand(self, sheet, **values):
        return turning.turn_by_hand(self.page, sheet, values).result["turned"]

    def test_a_shape_brings_both_sides(self):
        size = next(knob for knob in self.told(card="text_to_picture", model="anima")["knobs"] if knob["id"] == "size")
        self.assertEqual({shape["id"]: (shape["width"], shape["height"]) for shape in size["shapes"]}["tall"], (832, 1216))
        self.assertEqual((size["width"]["tested"], size["height"]["high"]), (1216, 1536))

    def test_what_is_written_on_a_card_stands_apart_with_the_value_above_which_it_counts(self):
        self.assertEqual(self.told(card="text_to_picture", model="moss-turbo")["writes"], [{"id": "negative", "name": "Negative prompt", "above": {"cfg": 1}}])
        self.assertEqual(self.told(card="text_to_picture", model="krea2")["writes"], [])

    def test_the_words_at_the_ends_are_those_of_card_model_and_dial(self):
        words = {f"card.text_to_picture.ends.anima.cfg.{end}": word for end, word in (("low", "softer"), ("high", "harder"))}
        with mock.patch.dict(texts.load("en"), words):
            told = {knob["id"]: knob.get("ends") for knob in self.told(card="text_to_picture", model="anima")["knobs"]}
            self.assertEqual((told["cfg"], told["steps"]), (["softer", "harder"], None))
            self.assertNotIn("ends", next(knob for knob in self.told(card="text_to_picture", model="moss")["knobs"] if knob["id"] == "cfg"))
        for_all = {f"card.text_to_picture.ends.cfg.{end}": word for end, word in (("low", "free"), ("high", "strict"))}
        with mock.patch.dict(texts.load("en"), {**words, **for_all}):
            told = {model.id: shelf.ends(self.page, shelf.card("text_to_picture"), model, "cfg") for model in shelf.card("text_to_picture").choices}
            self.assertEqual((told["anima"], told["moss"]), ({"ends": ["softer", "harder"]}, {"ends": ["free", "strict"]}))

    def test_a_sampler_of_ones_own_does_not_hide_the_knobs(self):
        sheet = self.first(model="anima", settings={"sampler": "ddim"}, asked_for=["sampler"])
        self.assertIn("sampler", self.ids(sheet))
        self.assertIn("seconds", self.told(sheet)["takes"])

    def drew(self, sheet, *seconds):
        for took in seconds:
            self.make(sheet=sheet)
            sheets.change(self.page, sheet, self.top(sheet).id, state="done", seconds=took, picture="a.png")

    def test_quick_is_what_this_computer_did_here_and_the_first_picture_contains_loading_the_model(self):
        sheet = self.first(model="anima")
        first = self.told(sheet)["takes"]
        self.assertEqual((first["quick"], first["at_once"], "seconds" in first), (False, False, True))
        self.drew(sheet, 31, 2)
        takes = self.told(sheet)["takes"]
        self.assertEqual((takes["quick"], takes["at_once"]), (True, True))
        self.assertGreater(takes["five"], takes["seconds"])

    def test_more_steps_can_be_slow_where_fewer_were_quick(self):
        sheet = self.first(model="anima")
        self.drew(sheet, 3)
        self.by_hand(sheet, steps=16)
        self.assertEqual((self.told(sheet)["takes"]["quick"], self.told(sheet)["takes"]["at_once"]), (False, False))
        self.by_hand(sheet, steps=8)
        self.assertTrue(self.told(sheet)["takes"]["quick"])

    def test_the_choice_of_the_person_stands(self):
        sheet = self.first(model="anima")
        self.drew(sheet, 2)
        turning.draw_at_once(self.page, False)
        self.assertEqual((self.told(sheet)["takes"]["quick"], self.told(sheet)["takes"]["at_once"], settings.read(self.page)["cards"]["at_once"]), (True, False, False))

    def test_a_typed_number_is_drawn_as_it_was_typed(self):
        sheet = self.wearing(("ink.safetensors", 0.8))
        turned = self.by_hand(sheet, styles=[{"name": "ink.safetensors", "strength": 0.63}], cfg=1.37, steps=9.4)
        self.assertEqual((turned["styles"]["to"][0]["strength"], turned["cfg"]["to"], turned["steps"]["to"]), (0.63, 1.37, 9))
        plain = self.first(model="anima")
        self.by_hand(plain, cfg=1.37)
        self.make(sheet=plain)
        self.assertIn(1.37, [value for node in self.started.call_args.args[1].values() for value in node["inputs"].values()])


class FivePlaces(GoingOn):
    STRENGTH = Dial("strength", 0, 1.2, 0.05, five=(0, 0.3, 0.6, 0.9, 1.2))

    def test_the_tested_value_and_the_present_one_take_the_nearest_places(self):
        self.assertEqual(self.STRENGTH.spread(), [0, 0.3, 0.6, 0.9, 1.2])
        self.assertEqual(self.STRENGTH.spread(None, 0.8), [0, 0.3, 0.6, 0.8, 1.2])
        self.assertEqual(self.STRENGTH.spread(1.0, 0.5), [0, 0.3, 0.5, 1, 1.2])

    def test_two_values_that_look_alike_are_drawn_once(self):
        self.assertEqual(self.STRENGTH.spread(0.85, 0.8), [0, 0.3, 0.6, 0.85, 1.2])
        self.assertEqual(self.STRENGTH.spread(0.85, 0.97), [0, 0.3, 0.6, 0.85, 0.97])

    def test_without_values_somebody_looked_at_they_are_even(self):
        self.assertEqual(Dial("cfg", 1, 3, 0.1).spread(1, 1), [1, 1.5, 2, 2.5, 3])
        self.assertEqual(Dial("steps", 6, 20, 1).spread(10, 10), [6, 10, 13, 16, 20])
        self.assertEqual(Dial("steps", 2, 4, 1).spread(4, 2), [2, 3, 4])

    def test_every_dial_of_ours_has_two_to_five_with_the_tested_one_among_them(self):
        for card, choice in every():
            for dial in choice.dials:
                tested = card.tested(choice)[dial.id]
                five = dial.spread(tested, tested)
                self.assertIn(tested, five)
                self.assertTrue(2 <= len(five) <= 5, f"{card.id} {choice.id} {dial.id} {five}")
            for looked_at in (*(dial.five for dial in choice.dials), choice.strength.five):
                self.assertEqual([*looked_at], sorted({*looked_at}))
                self.assertIn(len(looked_at), (0, 5))


class Written(GoingOn):
    def test_a_card_file_says_five_and_how_far_a_style_goes(self):
        data = json.loads((shelf.HERE / "text_to_picture" / "card.json").read_text(encoding="utf-8"))
        data["choices"][0] |= {"strength": {"low": 0, "high": 1, "step": 0.05, "five": [0, 0.25, 0.5, 0.75, 1]}}
        data["choices"][0]["dials"][2] |= {"five": [1, 1.2, 1.5, 1.7, 2]}
        choice = shelf.from_json(data, shelf.HERE / "text_to_picture").choices[0]
        self.assertEqual((choice.strength.high, choice.strength.five, choice.dials[2].five), (1, (0, 0.25, 0.5, 0.75, 1), (1, 1.2, 1.5, 1.7, 2)))
