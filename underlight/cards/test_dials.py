import json
import os
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from underlight.cards import dials, drawing, from_editor, holding, knobs, on_the_canvas, picking, pretend, shelf, timing, trying, turning, wearing
from underlight.cards.test_cards import Desk
from underlight.hub import jobs, operations, places, sheets, texts
from underlight.hub.troubles import Trouble

EARLIER = json.loads((Path(__file__).parent / "captured" / "before_the_dials.json").read_text(encoding="utf-8"))
FAST = json.loads((Path(__file__).parent / "captured" / "before_the_fast_model.json").read_text(encoding="utf-8"))
WORLD = ("width", "height", "steps", "cfg", "sampler", "scheduler", "denoise", "shift")
PAPER = ("left", "top", "right", "bottom")
"""The sides of the new paper, which one take fills together."""
GOES_TO = {
    "EmptyLatentImage": {"width": "width", "height": "height"}, "EmptyFlux2LatentImage": {"width": "width", "height": "height"}, "CFGGuider": {"cfg": "cfg"}, "Flux2Scheduler": {"steps": "steps"},
    "KSampler": {"steps": "steps", "cfg": "cfg", "sampler_name": "sampler", "scheduler": "scheduler"}, "UnderlightMossSteps": {"steps": "steps"}, "UnderlightMossFastSteps": {"steps": "steps"}, "ModelSamplingAuraFlow": {"shift": "shift"}, "UnderlightRedraw": {"denoise": "denoise"},
    "UnderlightDrafts": {"cfg": "cfg"}, "KSamplerSelect": {"sampler_name": "sampler"}, "BasicScheduler": {"steps": "steps", "scheduler": "scheduler"},
    "UnderlightStrokes": {"width": "width", "height": "height", "steps": "steps", "cfg": "cfg", "sampler_name": "sampler"},
    "UnderlightLayMovement": {"steps": "steps", "cfg": "cfg", "sampler": "sampler", "scheduler": "scheduler"},
    "UnderlightRingByRing": {"steps": "steps", "cfg": "cfg", "sampler_name": "sampler", "scheduler": "scheduler"},
}
SAMPLES = ("KSampler", "CFGGuider", "UnderlightDrafts", "UnderlightLayMovement", "UnderlightRingByRing")


def has_its_own_name(card, dial):
    """A card without a model may turn something that is no dial of a model. Then it says itself what that is called."""
    return all(f"card.{card.id}.knob.{dial.id}" in texts.load(language) for language in ("en", "zh-Hans", "zh-Hant", "ja", "ko"))


def every():
    with mock.patch.dict(os.environ, {"UNDERLIGHT_DEV": "1"}):
        shelf.cards.cache_clear()
        known = shelf.cards()
    shelf.cards.cache_clear()
    return [(card, choice) for card in known.values() for choice in card.choices if choice.dials]


def other_than(dial, tested):
    if not dial.is_number:
        return next(value for value in dial.tried if value != tested)
    return dial.low if tested != dial.low else dial.high


class Dials(unittest.TestCase):
    def test_every_dial_changes_the_job_where_it_should_and_nowhere_else(self):
        for card, choice in every():
            settings = card.settings({"seed": 1} if any(control.id == "seed" for control in card.controls) else {}, choice)
            before = card.graph(choice, settings)
            for dial in choice.dials:
                wanted = other_than(dial, settings[dial.id])
                after = card.graph(choice, {**settings, dial.id: wanted})
                changed = [(before[name]["class_type"], port, value) for name, node in after.items() for port, value in node["inputs"].items() if before[name]["inputs"][port] != value]
                self.assertEqual([(GOES_TO.get(kind, {}).get(port, port), value) for kind, port, value in changed], [(dial.id, wanted)], f"{card.id} {choice.id}")

    def test_every_other_value_of_a_card_changes_the_job_too(self):
        """A ruler, a switch or a word that turns nothing is worse than none."""
        for card in shelf.cards().values():
            for choice in card.choices if not card.page else ():
                own = card.own_controls(choice)
                begins = {**({"seed": 1} if any(control.kind == "seed" for control in own) else {}), **{control.above[0]: control.above[1] + 0.5 for control in own if control.above}}
                for control in own:
                    other = {"seed": lambda: 2, "switch": lambda: not control.default, "words": lambda: "hats", "choice": lambda: next(one for one in control.options if one != control.default), "number": lambda: control.low if control.default != control.low else control.high}.get(control.kind)
                    if other is None:
                        continue
                    before, after = (card.graph(choice, card.settings({**begins, **turned}, choice)) for turned in ({}, {control.id: other()}))
                    self.assertNotEqual(before, after, f"{card.id} {choice.id} {control.id}")
                for control in card.presets(choice):
                    self.assertGreater(len({json.dumps(card.graph(choice, card.settings({**begins, control.id: option}, choice)), sort_keys=True) for option in control.options}), 1, f"{card.id} {choice.id} {control.id}")

    def test_a_dial_says_its_range_and_never_its_tested_value(self):
        for card, choice in every():
            tested = card.tested(choice)
            for dial in choice.dials:
                self.assertTrue(dial.id in WORLD or has_its_own_name(card, dial), f"{card.id} {dial.id}")
                self.assertEqual(dial.fitted(tested[dial.id]), tested[dial.id], f"{card.id} {choice.id} {dial.id}")
                self.assertTrue(2 <= len(dial.spread(tested[dial.id])) <= 5)
        for path in Path(shelf.HERE).glob("*/card.json"):
            for choice in json.loads(path.read_text(encoding="utf-8"))["choices"]:
                for dial in choice.get("dials", ()):
                    self.assertLessEqual(dial.keys(), {"id", "low", "high", "step", "tried", "inside"})

    def test_the_first_five_stand_on_the_outside_of_the_card_in_the_editor(self):
        for card, choice in every():
            shown = [item["control"] for its in card.recipe(choice)["cards"].values() for item in its.get("show", ()) if item["control"] not in ("prompt", "seed", "negative", "row", *PAPER, *card.takes)]
            laid = {item["control"] for its in card.recipe(choice)["cards"].values() for item in its.get("show", ())}
            its_own = [control.id for control in card.own_controls(choice) if control.kind in ("number", "choice") or control.kind == "switch" and control.id in laid]
            outside = [*its_own, *(dial.id for dial in choice.dials if not dial.inside)][: 6 if choice.dial("width") else 5]
            self.assertEqual(shown, outside, f"{card.id} {choice.id}")
            for its in card.recipe(choice)["cards"].values():
                for item in its.get("show", ()):
                    if item["control"] in outside and item["control"] not in its_own:
                        self.assertEqual(item["label"], f"{'dial' if item['control'] in WORLD else 'knob'}.{item['control']}")

    def test_a_dial_without_an_effect_is_not_there(self):
        """At a CFG of 1 the second pass is left out, so either it can be turned higher or it is not there. The first picture of a clip has no dials of its own."""
        for card, choice in every():
            sampled = [node for name, node in card.graph(choice, {}).items() if not name.startswith("first_") and node["class_type"] in SAMPLES]
            if not sampled and not choice.model:
                continue
            fixed = [node["inputs"]["cfg"] for node in sampled if isinstance(node["inputs"]["cfg"], (int, float))]
            dial = choice.dial("cfg")
            self.assertTrue(dial.high > 1 if dial else {*fixed} == {1.0}, f"{card.id} {choice.id}")

    def test_every_dial_is_called_by_its_name_in_every_language(self):
        for language in texts.LANGUAGES if hasattr(texts, "LANGUAGES") else ("en", "zh-Hans", "zh-Hant", "ja", "ko"):
            for name in (*WORLD, "size", "seed", "strength", "model", "base"):
                self.assertIn(f"cards.dial.{name}", texts.load(language), language)

    def test_presets_are_names_for_values_a_model_can_do(self):
        for card, choice in every():
            for control in card.presets(choice):
                for option, values in control.options.items():
                    settings = card.settings({control.id: option}, choice)
                    self.assertEqual({name: settings[name] for name in values}, values, f"{card.id} {choice.id} {option}")
                    self.assertEqual(card.standing(settings, choice)[control.id], option)
                    self.assertNotIn(control.id, settings)

    def test_no_preset_is_claimed_for_a_number_of_ones_own(self):
        card = shelf.card("text_to_picture")
        choice = card.choice("krea2")
        self.assertEqual(card.standing(card.settings({}, choice), choice), {"shape": "wide"})
        self.assertEqual(card.standing(card.settings({"width": 1200, "steps": 12}, choice), choice), {})
        self.assertEqual(card.settings({"shape": "tall", "width": 1024}, choice)["width"], 1024)

    def test_wide_and_tall_screens_are_exactly_that(self):
        for shape in (control for control in shelf.card("text_to_picture").controls if control.id == "shape"):
            self.assertEqual(shape.options["16:9"]["width"] * 9, shape.options["16:9"]["height"] * 16)
            self.assertEqual(shape.options["9:16"]["width"] * 16, shape.options["9:16"]["height"] * 9)

    def test_a_size_a_model_cannot_do_comes_to_the_nearest_in_the_same_proportion(self):
        card = shelf.card("text_to_picture")
        for choice in card.choices:
            fewest, most = choice.pixels
            for asked in ((3840, 2160), (1920, 1080), (256, 256), (300, 700), (1216, 832)):
                fitted = card.settings(dict(zip(("width", "height"), asked)), choice)
                width, height = fitted["width"], fitted["height"]
                self.assertTrue(fewest * 0.9 <= width * height <= most * 1.05, f"{asked} {width}x{height}")
                self.assertAlmostEqual(width / height, asked[0] / asked[1], delta=0.06)
                self.assertEqual((width % 16, height % 16), (0, 0))

    def test_the_doctor_finds_no_size_too_large_that_a_card_brought_there(self):
        families = json.loads((places.PACK / "doctor" / "families.json").read_text(encoding="utf-8"))
        largest = {"anima": "anima", "moss": "moss", "moss-turbo": "moss", "krea2": "krea2"}
        for card in ("text_to_picture", "words_to_lines"):
            for choice in shelf.card(card).choices:
                for high in range(512, 1537, 8):
                    size = dials.fitted_size(1536, high, {name: choice.dial(name) for name in dials.SIZE}, choice.pixels)
                    self.assertLessEqual(size["width"] * size["height"] / 1e6, families[largest[choice.id]]["largest"], (card, choice.id, size))

    def test_what_is_no_number_and_no_name_is_said(self):
        card = shelf.card("text_to_picture")
        choice = card.choice("anima")
        for given, code in (({"steps": "many"}, "wrong_argument"), ({"steps": True}, "wrong_argument"), ({"sampler": "eulr"}, "not_a_choice"), ({"width": None}, ""), ({"cfg": 4}, ""), ({"glow": 1}, "unknown_setting"), ({"seed": "x"}, "wrong_argument")):
            if not code:
                card.settings(given, choice)
                continue
            with self.assertRaises(Trouble) as caught:
                card.settings(given, choice)
            self.assertEqual(caught.exception.code, code, given)
        self.assertEqual(card.settings({"sampler": "Euler Ancestral"}, choice)["sampler"], "euler_ancestral")
        self.assertEqual(card.settings({"sampler": "ddim"}, choice, {"sampler": ["euler", "ddim"]})["sampler"], "ddim")


class GoingOn(Desk):
    """A sheet that goes on, the way a chat and a page go on with it."""

    def setUp(self):
        super().setUp()
        there = mock.patch.object(trying, "missing", return_value=[])
        there.start()
        self.addCleanup(there.stop)
        known = mock.patch.object(shelf, "ours", return_value={**shelf.ours(), "text_to_picture": pretend.moss_with_dials()})
        known.start()
        self.addCleanup(known.stop)
        self.chat, self.page = self.call("chat"), self.call("page")

    def make(self, call=None, **given):
        return drawing.make(call or self.chat, **given).result

    def first(self, **given):
        return self.make(idea="a lighthouse in fog", prompt="a lighthouse", **{"model": "moss", **given})["sheet"]

    def top(self, sheet):
        return sheets.read(self.page, sheet).version()

    def refused(self, act):
        with self.assertRaises(Trouble) as caught:
            act()
        return caught.exception


class Turning(GoingOn):
    def test_a_setting_changes_and_everything_else_stays(self):
        sheet = self.first(settings={"shape": "tall"})
        before = self.top(sheet)
        told = self.make(sheet=sheet, settings={"cfg": 4}, asked_for=["cfg"])
        after = self.top(sheet)
        self.assertEqual(after.settings, {**before.settings, "cfg": 4})
        self.assertEqual((after.idea, after.prompt, after.choice, after.touched, told["version"]), (before.idea, before.prompt, "moss", ("cfg",), "v2"))

    def test_nobody_turns_back_what_the_person_holds(self):
        sheet = self.first()
        self.make(sheet=sheet, settings={"cfg": 4}, asked_for=["cfg"])
        trouble = self.refused(lambda: self.make(sheet=sheet, idea="softer", prompt="a lighthouse, soft light", settings={"cfg": 2}))
        self.assertEqual((trouble.code, trouble.facts["names"], trouble.facts["held"]), ("person_holds", "cfg", "CFG 4"))
        self.assertEqual(self.top(sheet).id, "v2")
        self.make(sheet=sheet, idea="softer", prompt="a lighthouse, soft light")
        self.assertEqual((self.top(sheet).settings["cfg"], self.top(sheet).touched), (4, ("cfg",)))
        repair = trouble.repairs[0]
        self.make(**repair.given)
        self.assertEqual((repair.do, self.top(sheet).settings["cfg"], self.top(sheet).touched, self.top(sheet).prompt), ("make", 2, ("cfg",), "a lighthouse, soft light"))

    def test_the_size_and_the_model_are_held_too(self):
        sheet = self.first(settings={"shape": "16:9"}, asked_for=["shape", "model"])
        self.assertEqual(set(self.top(sheet).touched), {"width", "height", "model"})
        self.assertEqual(self.refused(lambda: self.make(sheet=sheet, settings={"shape": "tall"})).facts["names"], "size")
        self.assertEqual(self.refused(lambda: self.make(sheet=sheet, idea="x", prompt="y", model="krea2")).facts["names"], "model")
        self.make(sheet=sheet, idea="x", prompt="y", model="krea2", asked_for=["model"])
        self.assertEqual((self.top(sheet).choice, self.top(sheet).settings["width"]), ("krea2", 1280))

    def test_the_same_value_is_no_change(self):
        sheet = self.first(settings={"cfg": 4}, asked_for=["cfg"])
        self.make(sheet=sheet, settings={"cfg": "4.0", "steps": 20})
        self.assertEqual((self.top(sheet).settings["steps"], self.top(sheet).touched), (20, ("cfg",)))

    def test_the_seed_stays_while_something_else_changes(self):
        sheet = self.first()
        seed = self.top(sheet).settings["seed"]
        for change in ({"settings": {"steps": 24}}, {"idea": "x", "prompt": "a boat"}):
            self.make(sheet=sheet, **change)
            self.assertEqual(self.top(sheet).settings["seed"], seed, change)
        self.make(sheet=sheet)
        self.assertNotEqual(self.top(sheet).settings["seed"], seed)
        self.make(sheet=sheet, settings={"seed": 5}, asked_for=["seed"])
        self.make(sheet=sheet)
        self.assertEqual(self.top(sheet).settings["seed"], 5)

    def test_another_model_takes_over_the_size_and_what_is_held(self):
        sheet = self.first(settings={"shape": "tall", "cfg": 4, "steps": 12}, asked_for=["steps", "cfg"])
        self.make(sheet=sheet, model="krea2", prompt="a photograph")
        top = self.top(sheet)
        self.assertEqual((top.settings["width"], top.settings["steps"], top.touched), (832, 12, ("steps",)))
        self.assertNotIn("cfg", top.settings)

    def test_what_is_given_back_stays_as_drawn_and_may_be_turned(self):
        sheet = self.first(settings={"cfg": 2.5})
        self.make(sheet=sheet, settings={"cfg": 4, "steps": 20}, asked_for=["cfg", "steps"])
        self.make(sheet=sheet, settings={"cfg": 5}, asked_for=["cfg"])
        told = turning.give_back(self.chat, ["cfg"], sheet).result
        self.assertEqual((told["now"], told["tested"], told["still_held"]), ({"cfg": 5}, {"cfg": 3}, ["steps"]))
        self.make(sheet=sheet)
        self.assertEqual((self.top(sheet).settings["cfg"], self.top(sheet).touched), (5, ("steps",)))
        self.make(sheet=sheet, settings={"cfg": 3})
        self.assertEqual(self.top(sheet).settings["cfg"], 3)
        turning.give_back(self.chat, [], sheet)
        self.assertEqual(self.top(sheet).touched, ())
        self.make(sheet=sheet)
        self.assertEqual((self.top(sheet).settings["steps"], self.top(sheet).touched), (20, ()))

    def test_a_dial_of_another_model_is_said_with_a_way_there(self):
        sheet = self.first(model="krea2")
        trouble = self.refused(lambda: self.make(sheet=sheet, settings={"cfg": 1.5}, asked_for=["cfg"]))
        self.assertEqual((trouble.code, trouble.facts["setting"], trouble.repairs[0].given["model"]), ("dial_not_here", "CFG", "anima"))
        told = self.make(**trouble.repairs[0].given)
        self.assertIn("Anima", told["writing"])

    def test_what_a_model_cannot_do_is_said(self):
        sheet = self.first()
        told = self.make(sheet=sheet, settings={"width": 3840, "height": 2160, "steps": 99})
        self.assertEqual(told["brought_to"]["steps"], CHOICE.dial("steps").high)
        self.assertEqual(told["brought_to"], {name: self.top(sheet).settings[name] for name in ("width", "height", "steps")})
        self.assertNotIn("brought_to", self.make(sheet=sheet, settings={"steps": 20}))

    def test_new_words_without_a_prompt_give_the_writing_card_and_the_words_so_far(self):
        sheet = self.first()
        answer = drawing.make(self.chat, "a softer one", sheet=sheet)
        self.assertEqual((answer.result["drawn"], answer.result["words_now"], answer.next.given["sheet"]), (False, "a lighthouse", sheet))
        self.make(settings={"cfg": 5})
        self.assertEqual((self.top(sheet).settings["cfg"], self.top(sheet).prompt), (5, "a lighthouse"))

    def test_a_number_from_comfyuis_own_field_stays_until_somebody_turns_it(self):
        for part, port, name, value in (("KSampler", "steps", "steps", 20), ("EmptyLatentImage", "width", "width", 1000)):
            sheet = self.first(model="anima", settings={"seed": 5})
            version = self.run_in_the_editor(sheet, {(part, port): value})
            self.assertEqual((version.settings[name], name in version.touched), (value, True))
            self.assertEqual(on_the_canvas.lay_sheet(self.page, sheet).result["document"]["extra"]["underlight"]["settings"][name], value)
            self.make(sheet=sheet, idea="softer", prompt="a lighthouse, soft light")
            self.assertEqual((self.top(sheet).settings[name], self.top(sheet).prompt), (value, "a lighthouse, soft light"))
            trouble = self.refused(lambda: self.make(sheet=sheet, settings={name: 640}))
            self.assertTrue(trouble.facts["held"])
            self.make(sheet=sheet, settings={"steps": 99}, asked_for=["steps"])
            self.assertEqual(self.top(sheet).settings["steps"], 16)

    def run_in_the_editor(self, sheet, turned={}, **laid):
        """Lay a sheet, turn fields of its nodes, and run it."""
        document = on_the_canvas.lay_sheet(self.page, sheet, **laid).result["document"]
        mark = document["extra"]["underlight"]
        card = shelf.card(mark["card"])
        settings = {name: value for name, value in mark["settings"].items()}
        graph = drawing.laying.lay(self.page, card, card.choice(mark["choice"]), mark["prompt"], settings).graph
        for (kind, port), value in turned.items():
            next(node for node in graph.values() if node["class_type"] == kind)["inputs"][port] = value
        return from_editor.keep(self.page, graph, mark)[0]

    def test_another_model_in_the_editor_starts_from_its_own_values(self):
        for one, other, tested in (("anima", "moss", 20), ("moss", "anima", 8)):
            sheet = self.first(model=one)
            laid = on_the_canvas.lay_sheet(self.page, sheet, model=other).result
            self.assertEqual((laid["free"]["steps"], laid["touched"], laid["as_drawn"]), (tested, ["model"], False))
            version = self.run_in_the_editor(sheet, model=other)
            self.assertEqual((version.settings["steps"], version.touched), (tested, ("model",)))

    def test_what_the_person_turned_goes_along_to_another_model_in_the_editor(self):
        sheet = self.first(model="anima")
        laid = on_the_canvas.lay_sheet(self.page, sheet, model="moss", settings={"steps": 12, "seed": 7}).result
        self.assertEqual(set(laid["touched"]), {"steps", "model"})
        version = self.run_in_the_editor(sheet, model="moss", settings={"steps": 12})
        self.assertEqual((version.settings["steps"], set(version.touched)), (12, {"steps", "model"}))

    def test_a_shape_nobody_set_goes_along_as_that_shape_and_a_size_that_is_held_stays(self):
        for given, wanted in (({}, (960, 1440)), ({"asked_for": ["shape"]}, (832, 1216))):
            sheet = self.first(model="anima", settings={"shape": "tall"}, **given)
            self.make(sheet=sheet, model="moss-turbo", prompt="a lighthouse")
            top = self.top(sheet)
            self.assertEqual((top.settings["width"], top.settings["height"]), wanted)
        self.make(sheet=self.first(settings={"width": 1200, "height": 832}), model="moss-turbo", prompt="a lighthouse")
        self.assertEqual(sheets.read(self.page).version().settings["width"], 1200)

    def test_what_should_not_be_there_says_when_it_does_nothing(self):
        sheet = self.first(model="moss-turbo")
        told = self.make(sheet=sheet, settings={"negative": "boats"})
        self.assertEqual(told["without_effect"], {"negative": "needs cfg above 1"})
        told = self.make(sheet=sheet, settings={"cfg": 1.5})
        self.assertNotIn("without_effect", told)
        seed = self.top(sheet).settings["seed"]
        self.assertEqual(self.top(sheet).settings["negative"], "boats")
        self.make(sheet=sheet, settings={"negative": ""})
        self.assertEqual(("negative" in self.top(sheet).settings, self.top(sheet).settings["seed"]), (False, seed))

    def test_words_written_for_one_moss_go_on_with_the_other(self):
        sheet = self.first()
        self.make(sheet=sheet, model="moss-turbo")
        self.assertEqual((self.top(sheet).choice, self.top(sheet).prompt), ("moss-turbo", "a lighthouse"))

    def test_a_seed_that_is_held_goes_along_to_another_model(self):
        sheet = self.first(settings={"seed": 5}, asked_for=["seed"])
        self.make(sheet=sheet, model="krea2", prompt="a photograph")
        self.make(sheet=sheet)
        self.assertEqual((self.top(sheet).settings["seed"], self.top(sheet).touched), (5, ("seed",)))
        self.assertEqual(self.refused(lambda: self.make(sheet=sheet, settings={"seed": 9})).facts["names"], "seed")

    def test_what_is_worn_is_not_taken_off_unasked(self):
        for name, worn in (("styles", [{"name": "ink.safetensors", "strength": 0.8, "trigger": ""}]), ("base", "mine.safetensors")):
            sheet = self.first(model="anima")
            sheets.change(self.page, sheet, "v1", settings={**self.top(sheet).settings, name: worn}, touched=(name,))
            with mock.patch.object(wearing, "_wardrobe", None):
                self.assertEqual(self.refused(lambda: self.make(sheet=sheet, settings={name: worn[:0]})).code, "person_holds", name)
                self.make(sheet=sheet, settings={name: worn[:0]}, asked_for=[name])

    def test_what_another_model_cannot_do_of_what_is_held_is_said(self):
        sheet = self.first(settings={"steps": 30}, asked_for=["steps"])
        self.assertEqual(self.make(sheet=sheet, model="krea2", prompt="a photograph")["brought_to"], {"steps": 16})

    def test_when_one_side_moves_the_other_both_are_told(self):
        sheet = self.first()
        told = self.make(sheet=sheet, settings={"width": 4000})
        self.assertEqual(told["brought_to"], {name: self.top(sheet).settings[name] for name in ("width", "height")})

    def test_giving_back_reaches_what_is_held_below_a_changed_place(self):
        sheet = self.first(settings={"cfg": 4}, asked_for=["cfg"])
        sheets.add(self.page, sheet, card="circle_it", choice="klein", idea="a red door", prompt="a red door", settings={"seed": 1, "cfg": 4}, source="v1", state="done")
        told = turning.give_back(self.chat, ["cfg"], sheet).result
        self.assertEqual((told["given_back"], told["now"], told["still_held"]), (["cfg"], {"cfg": 4}, []))
        self.make(sheet=sheet, card="text_to_picture", idea="x", prompt="y", settings={"cfg": 2})
        self.assertEqual(self.top(sheet).settings["cfg"], 2)

    def test_a_name_is_known_as_people_write_it_and_an_unknown_one_is_said(self):
        sheet = self.first(settings={"cfg": 4, "shape": "tall"}, asked_for=["CFG", "Shape"])
        self.assertEqual(turning.give_back(self.chat, ["CFG", "size"], sheet).result["given_back"], ["cfg", "size"])
        self.assertEqual(self.refused(lambda: turning.give_back(self.chat, ["glow"], sheet)).code, "unknown_setting")

    def test_a_word_of_another_model_can_be_given_back(self):
        sheet = self.first(model="anima")
        sheets.change(self.page, sheet, "v1", touched=("pace", "steps"))
        self.assertEqual(turning.give_back(self.chat, [], sheet).result["given_back"], ["steps"])

    def test_the_wrong_first_call_of_an_ai_does_what_it_means(self):
        sheet = self.first(settings={"cfg": 4}, asked_for=["cfg"])
        answer = operations.run("give_back", {"setting": "cfg", "sheet": sheet}, self.chat)
        self.assertEqual(answer["result"]["given_back"], ["cfg"])
        self.assertTrue(operations.run("try_values", {"settings": ["cfg"], "values": "[2, 3]", "sheet": sheet}, self.chat)["ok"])
        self.assertTrue(operations.run("make", {"settings": {"cfg": 5}, "sheet": sheet, "asked_for": "cfg"}, self.chat)["ok"])

    def test_a_refusal_offers_to_ask_or_to_let_go(self):
        sheet = self.first(settings={"cfg": 4}, asked_for=["cfg"])
        trouble = self.refused(lambda: self.make(sheet=sheet, settings={"cfg": 2}))
        self.assertEqual([repair.do for repair in trouble.repairs], ["make", "give_back"])
        operations.run("give_back", trouble.repairs[1].given, self.chat)
        self.make(sheet=sheet, settings={"cfg": 2})
        self.assertEqual((self.top(sheet).settings["cfg"], self.top(sheet).touched), (2, ()))

    def test_the_time_is_told_before(self):
        takes = lambda **settings: knobs.knobs_of(self.page, "", "text_to_picture", "moss", settings).result["takes"]
        self.assertEqual(takes(steps=20)["seconds"], CHOICE.seconds["RTX 5080"])
        self.assertGreater(takes(steps=30)["seconds"], takes(steps=20)["seconds"])
        self.assertGreater(takes()["five"], 15)


CHOICE = pretend.moss_with_dials().choice("moss")
CHOICE_TESTED = pretend.moss_with_dials().tested(CHOICE)


class Several(GoingOn):
    def five(self, setting, values=(), **given):
        sheet = self.first(**given)
        told = trying.try_values(self.chat, setting, [*values], sheet).result
        return sheet, told, self.started.call_args

    def test_five_values_are_one_job_and_one_version(self):
        sheet, told, started = self.five("sampler", model="anima")
        graph, facts, saves = started.args[1], started.args[6], started.args[7]
        kinds = [node["class_type"] for node in graph.values()]
        self.assertEqual({kind: kinds.count(kind) for kind in kinds if kinds.count(kind) != 1}, {"CLIPTextEncode": 2, "KSampler": 5, "VAEDecode": 5, "SaveImage": 5})
        self.assertEqual([fact["sampler"] for fact in facts], [*told["values"].values()])
        self.assertEqual(told["values"]["1"], "euler")
        for save, fact in zip(saves, facts):
            developed = graph[graph[save]["inputs"]["images"][0]]
            self.assertEqual(graph[developed["inputs"]["samples"][0]]["inputs"]["sampler_name"], fact["sampler"])
        self.assertEqual(len({json.dumps(node["inputs"]["seed"]) for node in graph.values() if node["class_type"] == "KSampler"}), 1)
        self.assertEqual((told["version"], started.args[4] > 4 * 1.7), ("v2", True))

    def test_each_of_five_draws_what_it_would_draw_alone(self):
        for setting, model in (("cfg", "moss"), ("steps", "moss"), ("scheduler", "krea2"), ("shape", "moss"), ("seed", "anima")):
            sheet, told, started = self.five(setting, model=model)
            graph, facts, saves = started.args[1], started.args[6], started.args[7]
            for save, fact in zip(saves, facts):
                self.make(sheet=self.first(model=model), settings={**self.top(sheet).settings, **fact})
                self.assertEqual(unrolled(graph, save), unrolled(self.started.call_args.args[1], None), f"{setting} {fact}")

    def test_a_setting_that_is_younger_than_the_sheet_is_tried_and_kept_too(self):
        sheet = self.first()
        old = {name: value for name, value in self.top(sheet).settings.items() if name in ("width", "height", "seed")}
        sheets.change(self.page, sheet, "v1", settings=old)
        told = trying.try_values(self.chat, "steps", [], sheet).result
        facts, saves = self.started.call_args.args[6:8]
        self.assertEqual(len(set(saves)), len(facts))
        self.assertEqual(self.top(sheet).settings, {**CHOICE_TESTED, **old})
        sheets.change(self.page, sheet, told["version"], settings=old, state="done", pieces=tuple(sheets.Piece("c.png", facts=fact) for fact in facts))
        with mock.patch.object(jobs, "keep"), mock.patch.object(picking, "path_of"), mock.patch.object(picking, "_measured", return_value={}):
            trying.pick_one(self.chat, 1, sheet)
        self.assertEqual(self.top(sheet).settings["steps"], facts[0]["steps"])

    def test_the_strength_of_a_style_is_tried_like_any_other_number(self):
        style = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["model", 0], "lora_name": "a", "strength_model": 1}}
        one, two = ({"model": {"class_type": "UNETLoader", "inputs": {}}, "style": {**style, "inputs": {**style["inputs"], "strength_model": n}}, "draw": {"class_type": "KSampler", "inputs": {"model": ["style", 0]}}} for n in (0.3, 0.9))
        whole, saves = trying.side_by_side([one, two])
        self.assertEqual((sorted(whole), saves), (["draw_1", "draw_2", "model", "style_1", "style_2"], ("draw_1", "draw_2")))
        worn = {"styles": [{"name": "ink", "strength": 1}, {"name": "fog", "strength": 1}]}
        self.assertEqual(trying.with_facts(worn, {"strength": 0.3, "style": "fog"})["styles"], [{"name": "ink", "strength": 1}, {"name": "fog", "strength": 0.3}])

    def test_going_on_with_one_holds_its_value_and_draws_nothing(self):
        sheet, told, _ = self.five("cfg", [2, 3, "4", 5, 6])
        output = self.root / "output"
        output.mkdir(exist_ok=True)
        Image.new("RGB", (32, 24)).save(output / "c.png")
        pieces = tuple(sheets.Piece("c.png" if number == 2 else f"{number}.png", facts={"cfg": value}) for number, value in enumerate((2, 3, 4, 5, 6)))
        sheets.change(self.page, sheet, "v2", state="done", picture="0.png", pieces=pieces)
        self.started.reset_mock()
        with mock.patch.object(jobs, "keep") as kept:
            told = trying.pick_one(self.chat, 3, sheet).result
        self.started.assert_not_called()
        top = self.top(sheet)
        self.assertEqual((top.settings["cfg"], top.touched, top.picture, top.width, top.state, top.source), (4, ("cfg",), "c.png", 32, "done", "v2"))
        self.assertEqual([node["inputs"]["cfg"] for node in kept.call_args.args[1].values() if node["class_type"] == "CFGGuider"], [4])
        self.assertIn("The person holds cfg", told["settings"])
        self.make(sheet=sheet, settings={"shape": "16:9"}, asked_for=["shape"])
        self.assertEqual((self.top(sheet).settings["cfg"], self.top(sheet).settings["width"], self.top(sheet).touched), (4, 1280, ("cfg", "width", "height")))
        self.assertEqual(self.refused(lambda: trying.pick_one(self.chat, 9, sheet)).code, "unknown_picture")

    def laid_out(self, setting, values, sheet):
        """Values side by side, with every picture there."""
        version = trying.try_values(self.chat, setting, values, sheet).result["version"]
        (self.root / "output").mkdir(exist_ok=True)
        Image.new("RGB", (32, 24)).save(self.root / "output" / "c.png")
        sheets.change(self.page, sheet, version, state="done", picture="c.png", pieces=tuple(sheets.Piece("c.png", facts=fact) for fact in self.started.call_args.args[6]))

    def picked(self, number, sheet, **given):
        with mock.patch.object(jobs, "keep"):
            trying.pick_one(self.chat, number, sheet, **given)
        return self.top(sheet)

    def test_what_the_person_set_while_the_pictures_lay_there_stays_theirs(self):
        sheet = self.first(settings={"steps": 20})
        self.laid_out("steps", [12, 16, 20], sheet)
        self.make(sheet=sheet, settings={"cfg": 5}, asked_for=["cfg"])
        top = self.picked(3, sheet)
        self.assertEqual((top.settings["cfg"], top.settings["steps"], top.given_back, set(top.touched)), (3, 20, {"cfg": 5}, {"cfg", "steps"}))
        self.assertIn("The next one has cfg 5", sheets.settings_of(top))
        self.make(sheet=sheet, idea="x", prompt="y")
        self.assertEqual((self.top(sheet).settings["cfg"], set(self.top(sheet).touched)), (5, {"cfg", "steps"}))

    def test_what_was_given_back_while_the_pictures_lay_there_stays_given_back(self):
        sheet = self.first(settings={"cfg": 5}, asked_for=["cfg"])
        self.laid_out("steps", [12, 16, 20], sheet)
        turning.give_back(self.chat, ["cfg"], sheet)
        top = self.picked(1, sheet)
        self.assertEqual((top.settings["cfg"], top.given_back, top.touched), (5, {}, ("steps",)))

    def test_what_was_set_since_and_never_drawn_is_let_go_of_too(self):
        sheet = self.first()
        self.laid_out("steps", [12, 16, 20], sheet)
        self.make(sheet=sheet, settings={"cfg": 5}, asked_for=["cfg"])
        self.picked(3, sheet)
        self.assertEqual(turning.give_back(self.chat, ["cfg"], sheet).result["now"], {"cfg": 3})
        self.make(sheet=sheet, idea="x", prompt="y")
        self.assertEqual(self.top(sheet).settings["cfg"], 3)

    def test_pictures_are_counted_from_one(self):
        sheet = self.first()
        self.laid_out("steps", [12, 16, 20], sheet)
        for number in (0, -1, 4):
            self.assertEqual(self.refused(lambda: trying.pick_one(self.chat, number, sheet)).code, "unknown_picture", number)

    def test_the_newest_try_counts_also_when_only_one_of_it_arrived(self):
        sheet = self.first()
        self.laid_out("cfg", [2, 4], sheet)
        self.laid_out("steps", [12, 16], sheet)
        first, second = self.top(sheet).pieces
        sheets.change(self.page, sheet, self.top(sheet).id, state="stopped", pieces=(sheets.Piece("", facts=first.facts), second))
        self.assertEqual(self.refused(lambda: trying.pick_one(self.chat, 1, sheet)).code, "unknown_picture")
        self.assertEqual(self.picked(2, sheet).settings["steps"], 16)

    def test_the_strength_of_a_style_keeps_its_limits(self):
        sheet = self.first(model="anima")
        worn = [{"name": "ink.safetensors", "strength": 0.8, "trigger": ""}]
        sheets.change(self.page, sheet, "v1", settings={**self.top(sheet).settings, "styles": worn})
        with mock.patch.object(trying.Ground, "laid", side_effect=lambda call, facts: mock.Mock(graph={"save": {"class_type": "S", "inputs": {}}}, document={"extra": {"underlight": {}}})):
            told = trying.try_values(self.chat, "strength", [0.5, 100], sheet).result
        self.assertEqual(told["values"], {"1": 0.5, "2": 2})

    def test_the_time_for_several_is_that_of_their_own_values(self):
        for sheet in (self.first(), self.first()):
            sheets.change(self.page, sheet, "v1", state="done", seconds=4.1)
        card, each = shelf.card("text_to_picture"), [{"steps": number} for number in (28, 29, 30)]
        told = trying.try_values(self.chat, "steps", [28, 29, 30], sheet).result
        self.assertAlmostEqual(told["expected_seconds"], sum(timing.expected(self.chat, card, CHOICE, one) for one in each), delta=1.1)
        sheets.change(self.page, sheet, told["version"], state="done", seconds=told["expected_seconds"], pieces=tuple(sheets.Piece(f"{number}.png", facts=one) for number, one in enumerate(each)))
        self.assertAlmostEqual(timing.expected(self.chat, card, CHOICE, {}), 4.1, delta=0.1)

    def test_a_value_that_is_not_shown_is_named(self):
        sheet = self.first(model="anima")
        with mock.patch.object(shelf.dials.Dial, "spread", lambda dial, *known: [*dial.tried][:4]):
            self.assertEqual(trying.try_values(self.chat, "sampler", [], sheet).result["not_shown"], ["res_multistep"])

    def test_what_cannot_be_tried_is_said(self):
        sheet = self.first()
        for setting, values, code in (("sampler", [], "dial_not_here"), ("cfg", [1.6, 2, 3, 4, 5, 6], "too_many_values"), ("cfg", [90, 80], "one_value_only"), ("width", [], "unknown_setting"), ("strength", [], "strength_of_which"), ("glow", [], "unknown_setting")):
            self.assertEqual(self.refused(lambda: trying.try_values(self.chat, setting, values, sheet)).code, code, setting)
        self.assertEqual(self.refused(lambda: trying.pick_one(self.chat, 1, sheet)).code, "nothing_to_pick")


def unrolled(graph, name):
    """A graph from the node that saves backwards, without the names of its nodes."""
    fed = {value[0] for node in graph.values() for value in node["inputs"].values() if isinstance(value, list)}
    name = name or next(each for each in graph if each not in fed)
    node = graph[name]
    return node["class_type"], {port: unrolled(graph, value[0]) if isinstance(value, list) else value for port, value in node["inputs"].items()}


class Earlier(Desk):
    """A sheet from before the dials, as it lies on somebody's computer."""

    def lay(self, name):
        its = json.loads(json.dumps(EARLIER[name]))
        page = self.call("page")
        made = sheets.new(page, "a cat")
        version = {key: value for key, value in its["sheet"]["versions"][0].items() if key not in ("id", "made_at", "pieces")}
        sheets.add(page, made.id, **{**version, "touched": tuple(version["touched"])})
        its["document"]["extra"]["underlight"] |= {"sheet": made.id, "version": "v1"}
        return page, made.id, its

    def test_it_opens_with_its_values_on_the_dials(self):
        for name, wanted in {"anima": (832, 1216, 8, 7)}.items():
            page, sheet, its = self.lay(name)
            self.drawn(sheet, its)
            laid = on_the_canvas.lay_sheet(page, sheet).result
            mark = laid["document"]["extra"]["underlight"]
            self.assertEqual(tuple(mark["settings"][each] for each in ("width", "height", "steps", "seed")), wanted, name)
            self.assertIn("steps", mark["recipe"]["bind"], name)

    def test_one_that_was_rebuilt_by_hand_opens_as_it_was_built(self):
        page, sheet, its = self.lay("anima")
        its["graph"][next(id for id, node in its["graph"].items() if node["class_type"] == "KSampler")]["inputs"]["cfg"] = 1.4
        self.drawn(sheet, its)
        self.assertNotIn("steps", on_the_canvas.lay_sheet(page, sheet).result["document"]["extra"]["underlight"]["recipe"]["bind"])

    def drawn(self, sheet, its):
        from PIL.PngImagePlugin import PngInfo

        about = PngInfo()
        about.add_text("prompt", json.dumps(its["graph"]))
        about.add_text("workflow", json.dumps(its["document"]))
        (self.root / "output").mkdir(exist_ok=True)
        Image.new("RGB", (8, 8)).save(self.root / "output" / "a.png", pnginfo=about)
        sheets.change(self.call("page"), sheet, "v1", state="done", picture="a.png")

    def test_it_goes_on_with_its_values_and_can_be_turned(self):
        page, sheet, _ = self.lay("moss-quick")
        drawing.make(self.call("chat"), sheet=sheet, settings={"shape": "tall"}, asked_for=["shape"])
        top = sheets.read(page, sheet).version()
        self.assertEqual((top.settings, top.touched), ({"width": 832, "height": 1216, "seed": 8}, ("width", "height", "seed")))

    def test_a_model_that_draws_by_another_recipe_now_opens_its_old_sheets_as_they_were_drawn(self):
        page, sheet, its = self.lay("moss")
        self.drawn(sheet, its)
        document = on_the_canvas.lay_sheet(page, sheet).result["document"]
        kinds = lambda document: sorted(node["type"] for inner in document["definitions"]["subgraphs"] for node in inner["nodes"])
        self.assertEqual(kinds(document), kinds(its["document"]))

    def test_a_run_of_its_old_document_is_read_in_the_names_of_today(self):
        for name, steps in {"moss-quick": None, "moss": None, "anima": 8}.items():
            page, sheet, its = self.lay(name)
            version, _ = from_editor.keep(page, its["graph"], its["document"]["extra"]["underlight"])
            self.assertEqual((version.settings.get("steps"), "shape" in version.settings, version.settings["width"] > 0), (steps, False, True), name)


class BeforeTheFastModel(Earlier):
    """A sheet with dials from before CFG and shift could be turned on Anima, and MOSS drew with the plain base."""

    def lay(self, name):
        with mock.patch.dict(EARLIER, FAST):
            return super().lay(name)

    def test_it_opens_with_its_values_on_the_dials(self):
        for name, wanted in {"anima": (1216, 832, 10, 7)}.items():
            page, sheet, its = self.lay(name)
            self.drawn(sheet, its)
            mark = on_the_canvas.lay_sheet(page, sheet).result["document"]["extra"]["underlight"]
            self.assertEqual(tuple(mark["settings"][each] for each in ("width", "height", "steps", "seed")), wanted, name)
            self.assertIn("cfg", mark["recipe"]["bind"], name)

    def test_it_goes_on_with_its_values_and_can_be_turned(self):
        page, sheet, _ = self.lay("moss")
        drawing.make(self.call("chat"), sheet=sheet)
        top = sheets.read(page, sheet).version()
        self.assertEqual((top.choice, top.settings["width"], top.settings["seed"] == 9), ("moss", 1216, "seed" in top.touched))
        self.assertIn("moss_image_base_int8_convrot.safetensors", [node["inputs"].get("unet_name") for node in self.started.call_args.args[1].values()])
        page, sheet, _ = self.lay("anima")
        drawing.make(self.call("chat"), sheet=sheet, settings={"cfg": 1.4})
        top = sheets.read(page, sheet).version()
        self.assertEqual({name: top.settings[name] for name in ("cfg", "shift", "steps", "seed")}, {"cfg": 1.4, "shift": 3, "steps": 10, "seed": 7})

    def test_one_that_was_rebuilt_by_hand_opens_as_it_was_built(self):
        page, sheet, its = self.lay("anima")
        next(node for node in its["graph"].values() if node["class_type"] == "KSampler")["inputs"]["denoise"] = 0.9
        self.drawn(sheet, its)
        self.assertNotIn("cfg", on_the_canvas.lay_sheet(page, sheet).result["document"]["extra"]["underlight"]["recipe"]["bind"])

    def test_a_run_of_its_old_document_is_read_in_the_names_of_today(self):
        for name, width in {"moss": 1216, "anima": 1216}.items():
            page, sheet, its = self.lay(name)
            version, _ = from_editor.keep(page, its["graph"], its["document"]["extra"]["underlight"])
            self.assertEqual((version.choice, version.settings["width"]), (name, width))


if __name__ == "__main__":
    unittest.main()
