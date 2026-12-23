import json
import os
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from underlight.cards import drawing, from_editor, holding, on_the_canvas, pretend, shelf, trying, turning
from underlight.cards.test_cards import Desk
from underlight.hub import jobs, sheets, texts
from underlight.hub.troubles import Trouble

EARLIER = json.loads((Path(__file__).parent / "captured" / "before_the_dials.json").read_text(encoding="utf-8"))
WORLD = ("width", "height", "steps", "cfg", "sampler", "scheduler", "denoise")
GOES_TO = {
    "EmptyLatentImage": {"width": "width", "height": "height"}, "EmptyFlux2LatentImage": {"width": "width", "height": "height"}, "CFGGuider": {"cfg": "cfg"},
    "KSampler": {"steps": "steps", "cfg": "cfg", "sampler_name": "sampler", "scheduler": "scheduler"}, "UnderlightMossSteps": {"steps": "steps"}, "UnderlightRedraw": {"denoise": "denoise"},
    "UnderlightStrokes": {"width": "width", "height": "height", "steps": "steps", "cfg": "cfg", "sampler_name": "sampler"},
}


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
            settings = card.settings({"seed": 1}, choice)
            before = card.graph(choice, settings)
            for dial in choice.dials:
                wanted = other_than(dial, settings[dial.id])
                after = card.graph(choice, {**settings, dial.id: wanted})
                changed = [(before[name]["class_type"], port, value) for name, node in after.items() for port, value in node["inputs"].items() if before[name]["inputs"][port] != value]
                self.assertEqual([(GOES_TO[kind].get(port), value) for kind, port, value in changed], [(dial.id, wanted)], f"{card.id} {choice.id}")

    def test_a_dial_says_its_range_and_never_its_tested_value(self):
        for card, choice in every():
            tested = card.tested(choice)
            for dial in choice.dials:
                self.assertIn(dial.id, WORLD)
                self.assertEqual(dial.fitted(tested[dial.id]), tested[dial.id], f"{card.id} {choice.id} {dial.id}")
                self.assertTrue(2 <= len(dial.spread(tested[dial.id])) <= 5)
        for path in Path(shelf.HERE).glob("*/card.json"):
            for choice in json.loads(path.read_text(encoding="utf-8"))["choices"]:
                for dial in choice.get("dials", ()):
                    self.assertLessEqual(dial.keys(), {"id", "low", "high", "step", "tried"})

    def test_the_first_five_stand_on_the_outside_of_the_card_in_the_editor(self):
        for card, choice in every():
            shown = [item["control"] for its in card.recipe(choice)["cards"].values() for item in its.get("show", ()) if item["control"] not in ("prompt", "seed")]
            its_own = [control.id for control in card.own_controls() if control.kind == "number"]
            outside = [*its_own, *(dial.id for dial in choice.dials)][: 6 if choice.dial("width") else 5]
            self.assertEqual(shown, outside, f"{card.id} {choice.id}")
            for its in card.recipe(choice)["cards"].values():
                for item in its.get("show", ()):
                    if item["control"] in outside and item["control"] not in its_own:
                        self.assertEqual(item["label"], f"dial.{item['control']}")

    def test_a_dial_without_an_effect_is_not_there(self):
        """At a CFG of 1 the second pass is left out, so no other number would do anything."""
        for card, choice in every():
            fixed = [node["inputs"]["cfg"] for node in card.graph(choice, {}).values() if node["class_type"] in ("KSampler", "CFGGuider") and isinstance(node["inputs"]["cfg"], (int, float))]
            self.assertEqual(choice.dial("cfg") is None, fixed == [1.0], f"{card.id} {choice.id}")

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
        choice = card.choice("moss")
        self.assertEqual(card.standing(card.settings({}, choice), choice), {"shape": "wide", "pace": "careful"})
        self.assertEqual(card.standing(card.settings({"width": 1200, "steps": 12}, choice), choice), {})
        self.assertEqual(card.settings({"shape": "tall", "width": 1024}, choice)["width"], 1024)

    def test_wide_and_tall_screens_are_exactly_that(self):
        shape = next(control for control in shelf.card("text_to_picture").controls if control.id == "shape")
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

    def test_what_is_no_number_and_no_name_is_said(self):
        card = shelf.card("text_to_picture")
        choice = card.choice("anima")
        for given, code in (({"steps": "many"}, "wrong_argument"), ({"steps": True}, "wrong_argument"), ({"sampler": "eulr"}, "not_a_choice"), ({"width": None}, ""), ({"cfg": 4}, "dial_not_here"), ({"glow": 1}, "unknown_setting"), ({"seed": "x"}, "wrong_argument")):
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
        self.assertEqual(self.refused(lambda: self.make(sheet=sheet, settings={"shape": "tall"})).facts["names"], "width, height")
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
        for change in ({"settings": {"steps": 20}}, {"idea": "x", "prompt": "a boat"}):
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

    def test_giving_back_goes_to_the_last_value_that_was_not_theirs(self):
        sheet = self.first(settings={"cfg": 2.5})
        self.make(sheet=sheet, settings={"cfg": 4, "steps": 20}, asked_for=["cfg", "steps"])
        self.make(sheet=sheet, settings={"cfg": 5}, asked_for=["cfg"])
        told = turning.give_back(self.chat, ["cfg"], sheet).result
        self.assertEqual((told["next_time"], told["still_held"]), ({"cfg": 2.5}, ["steps"]))
        self.assertIn("Given back, so the next one has cfg 2.5", sheets.settings_of(self.top(sheet)))
        self.make(sheet=sheet, settings={"cfg": 3})
        self.assertEqual(self.top(sheet).settings["cfg"], 3)
        turning.give_back(self.chat, [], sheet)
        self.assertEqual(self.top(sheet).touched, ())
        self.make(sheet=sheet)
        self.assertEqual((self.top(sheet).settings["steps"], self.top(sheet).given_back), (15, {}))

    def test_what_nobody_else_ever_set_goes_back_to_the_tested_value(self):
        sheet = self.first(settings={"cfg": 5}, asked_for=["cfg"])
        self.assertEqual(turning.give_back(self.page, [], sheet).result["next_time"], {"cfg": 3})

    def test_a_dial_of_another_model_is_said_with_a_way_there(self):
        sheet = self.first(model="anima")
        trouble = self.refused(lambda: self.make(sheet=sheet, settings={"cfg": 4}, asked_for=["cfg"]))
        self.assertEqual((trouble.code, trouble.facts["setting"], trouble.repairs[0].given["model"]), ("dial_not_here", "CFG", "moss"))
        told = self.make(**trouble.repairs[0].given)
        self.assertIn("MOSS-Image", told["writing"])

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

    def test_the_time_is_told_before(self):
        self.assertEqual(turning.how_long(self.page, "text_to_picture", "moss", {"steps": 10}).result["seconds"], 2.9)
        self.assertGreater(turning.how_long(self.page, "text_to_picture", "moss", {}, pictures=5).result["seconds"], 15)


CHOICE = shelf.card("text_to_picture").choice("moss")
CHOICE_TESTED = shelf.card("text_to_picture").tested(CHOICE)


class Several(GoingOn):
    def five(self, setting, values=(), **given):
        sheet = self.first(**given)
        told = trying.try_values(self.chat, setting, [*values], sheet).result
        return sheet, told, self.started.call_args

    def test_five_values_are_one_job_and_one_version(self):
        sheet, told, started = self.five("sampler", model="anima")
        graph, facts, saves = started.args[1], started.args[6], started.args[7]
        kinds = [node["class_type"] for node in graph.values()]
        self.assertEqual({kind: kinds.count(kind) for kind in kinds if kinds.count(kind) != 1}, {"KSampler": 5, "VAEDecode": 5, "SaveImage": 5})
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
        with mock.patch.object(jobs, "keep"), mock.patch.object(trying, "path_of"), mock.patch.object(trying, "_measured", return_value={}):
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
        for name, wanted in {"anima": (832, 1216, 8, 7), "moss-quick": (1024, 1024, 10, 8), "moss": (1216, 832, 15, 9)}.items():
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
        drawing.make(self.call("chat"), sheet=sheet, settings={"cfg": 4})
        top = sheets.read(page, sheet).version()
        self.assertEqual((top.settings, top.touched), ({"width": 1024, "height": 1024, "cfg": 4, "steps": 10, "seed": 8}, ("steps", "width", "height", "seed")))

    def test_a_run_of_its_old_document_is_read_in_the_names_of_today(self):
        for name, steps in {"moss-quick": 10, "moss": 15, "anima": 8}.items():
            page, sheet, its = self.lay(name)
            version, _ = from_editor.keep(page, its["graph"], its["document"]["extra"]["underlight"])
            self.assertEqual((version.settings["steps"], "shape" in version.settings, version.settings["width"] > 0), (steps, False, True), name)


if __name__ == "__main__":
    unittest.main()
