"""A person and an AI turn the values of the same sheet."""
import json
import threading
import time
from dataclasses import replace
from unittest import mock

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from underlight.cards import drawing, from_editor, holding, knobs, on_the_canvas, shelf, trying, turning
from underlight.cards.test_dials import GoingOn
from underlight.desk import drawing as page
from underlight.hub import events, jobs, operations, settings, sheets, table, texts, turned


class TwoHands(GoingOn):
    def by_hand(self, sheet, still=False, **values):
        return turning.turn_by_hand(self.page, sheet, values, still=still).result["turned"]

    def by_ai(self, sheet, call=None, **given):
        return turning.turn_values(call or self.chat, sheet=sheet, written_by="Claude", **given).result

    def pending(self, sheet):
        return {name: (its["was"], its["to"], its["by"]) for name, its in sheets.turned_on(sheets.read(self.page, sheet)).items()}


class Turning(TwoHands):
    def test_what_a_hand_turns_lies_on_the_sheet_and_is_no_version(self):
        sheet = self.first()
        self.by_hand(sheet, cfg=6)
        paper = sheets.read(self.page, sheet)
        self.assertEqual((len(paper.versions), self.pending(sheet), sheets.held_by(paper.version())), (1, {"cfg": (3, 6, "person")}, ["cfg"]))
        self.assertEqual(paper.version().settings["cfg"], 3)
        self.assertEqual(table.read_sheet(self.chat, sheet).result["turned_and_not_drawn_yet"], "cfg 3 to 6, by the person")

    def test_it_is_gone_when_it_was_drawn_or_taken_back(self):
        sheet = self.first()
        self.by_hand(sheet, cfg=6)
        self.by_hand(sheet, cfg=3)
        self.assertEqual(self.pending(sheet), {})
        self.by_hand(sheet, cfg=6)
        told = self.make(sheet=sheet)
        self.assertEqual((self.pending(sheet), self.top(sheet).settings["cfg"], self.top(sheet).touched), ({}, 6, ("cfg",)))
        self.assertEqual(told["with_what_was_turned"], "cfg 3 to 6, by the person")

    def test_a_lora_put_on_and_taken_off_again_is_nothing_turned(self):
        put_on = turned.turn({}, {"styles": [{"name": "ink", "strength": 0.8}]}, {})
        self.assertEqual(turned.turn(put_on, {"styles": []}, {}), {})
        self.assertIn("styles", turned.turn({}, {"styles": []}, {"styles": [{"name": "ink", "strength": 0.8}]}))

    def test_turning_draws_nothing_and_keeps_the_seed_when_it_is_drawn(self):
        sheet = self.first()
        begun, seed = self.started.call_count, self.top(sheet).settings["seed"]
        self.by_ai(sheet, settings={"cfg": 2}, why="less gloss")
        self.by_hand(sheet, steps=24)
        self.assertEqual(self.started.call_count, begun)
        self.make(sheet=sheet)
        self.assertEqual({name: self.top(sheet).settings[name] for name in ("cfg", "steps", "seed")}, {"cfg": 2, "steps": 24, "seed": seed})
        self.assertEqual(self.top(sheet).touched, ("steps",))

    def test_an_ai_says_why_and_cannot_turn_what_the_person_holds(self):
        sheet = self.first()
        told = self.by_ai(sheet, settings={"cfg": 2, "steps": 24}, why="less gloss")
        self.assertEqual(told["turned_and_not_drawn_yet"], "cfg 3 to 2, by Claude (less gloss); steps 20 to 24, by Claude (less gloss)")
        self.by_hand(sheet, cfg=5)
        trouble = self.refused(lambda: self.by_ai(sheet, settings={"cfg": 2}, why="less gloss"))
        self.assertEqual((trouble.code, trouble.facts["held"], trouble.repairs[0].do), ("person_holds", "CFG 5", "turn_values"))
        self.assertEqual(self.pending(sheet)["cfg"], (3, 5, "person"))
        turning.turn_values(self.chat, **trouble.repairs[0].given)
        self.assertEqual(self.pending(sheet)["cfg"][1], 2)
        self.assertIn("cfg", sheets.held_by(self.top(sheet)))

    def test_a_size_is_taken_the_way_it_is_told(self):
        sheet = self.first()
        told = self.by_ai(sheet, settings={"size": "1024x1024"})
        self.assertRegex(told["turned_and_not_drawn_yet"], r"^size \d+x\d+ to 1024x1024, by Claude$")
        self.make(sheet=sheet, settings={"size": "832 x 1216"})
        self.assertEqual([self.top(sheet).settings[name] for name in ("width", "height")], [832, 1216])

    def test_make_does_not_turn_it_back_either(self):
        sheet = self.first()
        self.by_hand(sheet, cfg=5)
        self.assertEqual(self.refused(lambda: self.make(sheet=sheet, settings={"cfg": 2})).code, "person_holds")

    def test_giving_back_goes_to_the_picture_and_not_to_what_was_never_drawn(self):
        sheet = self.first()
        self.by_ai(sheet, settings={"cfg": 2}, why="less gloss")
        self.by_hand(sheet, cfg=5)
        told = turning.give_back(self.page, ["cfg"], sheet).result
        self.assertEqual((told["now"], told["still_held"], self.pending(sheet)), ({"cfg": 3}, [], {}))
        self.by_ai(sheet, settings={"cfg": 2}, why="less gloss")
        self.by_hand(sheet, cfg=3)
        self.assertEqual((self.pending(sheet), sheets.held_by(self.top(sheet))), ({"cfg": (3, 3, "person")}, ["cfg"]))

    def test_a_sampler_that_only_comfyui_knows_leaves_the_other_values_free(self):
        sheet = self.first(model="anima")
        self.by_hand(sheet, sampler="ddim")
        self.assertEqual(self.by_hand(sheet, seed=42)["seed"]["to"], 42)
        self.assertEqual(self.by_hand(sheet, steps=12)["sampler"]["to"], "ddim")
        self.assertEqual(self.refused(lambda: self.by_hand(sheet, sampler="eulr")).code, "not_a_choice")

    def test_a_value_the_model_cannot_do_comes_back_as_the_nearest(self):
        sheet = self.first()
        self.assertEqual(self.by_hand(sheet, steps=9999)["steps"]["to"], shelf.card("text_to_picture").choice("moss").dial("steps").high)
        size = self.by_hand(sheet, width=1000)
        self.assertEqual({"width", "height"} & size.keys(), {"width", "height"} & size.keys())
        self.assertEqual(self.refused(lambda: self.by_hand(sheet, glow=3)).code, "unknown_setting")

    def test_a_sampler_nobody_tried_here_does_not_stop_the_next_turn(self):
        sheet = self.first(model="anima")
        self.by_hand(sheet, sampler="heun")
        self.by_hand(sheet, scheduler="karras")
        self.by_hand(sheet, steps=9)
        self.assertEqual({name: to for name, (_, to, _) in self.pending(sheet).items()}, {"sampler": "heun", "scheduler": "karras", "steps": 9})

    def test_a_sheet_with_values_this_comfyui_cannot_take_says_so_and_goes_on(self):
        sheet = self.first(model="anima")
        drew = self.top(sheet)
        sheets.change(self.page, sheet, drew.id, settings={**drew.settings, "sampler": "res_6s", "steps": 0})
        lying = {knob["id"]: knob for knob in knobs.knobs_of(self.page, sheet).result["knobs"]}
        self.assertIn("res_6s", lying["sampler"]["all"])
        for go_on in ({"once_more": True}, {}):
            trouble = self.refused(lambda: page.draw(self.page, drew.idea, sheet=sheet, **go_on))
            self.assertEqual((trouble.code, trouble.facts["given"], trouble.facts["tested"]), ("choice_not_here", "res_6s", drew.settings["sampler"]))
        page.draw(self.page, **trouble.repairs[0].given)
        now = self.top(sheet)
        self.assertEqual((now.settings["sampler"], now.settings["steps"], now.prompt), (drew.settings["sampler"], shelf.card("text_to_picture").choice("anima").dial("steps").low, drew.prompt))

    def faulty(self, model="anima", **values):
        sheet = self.first(model=model)
        drew = self.top(sheet)
        sheets.change(self.page, sheet, drew.id, settings={**drew.settings, **values})
        return sheet, drew

    def test_the_editor_opens_a_sheet_with_the_tested_value_for_what_is_not_here(self):
        sheet, drew = self.faulty(sampler="res_6s", scheduler="beta57", steps=0, cfg="much", seed=9)
        for language in texts.LANGUAGES:
            laid = on_the_canvas.lay_sheet(replace(self.page, language=language), sheet).result
            said = {name: one["say"] for one in laid["brought"] for name in one["now"]}
            self.assertEqual({name: value for one in laid["brought"] for name, value in one["now"].items()}, {"sampler": drew.settings["sampler"], "scheduler": drew.settings["scheduler"], "steps": 4, "cfg": 1})
            for name, was in (("sampler", "res_6s"), ("scheduler", "beta57"), ("steps", "0"), ("cfg", "much")):
                self.assertIn(was, said[name])
        mark = laid["document"]["extra"]["underlight"]
        self.assertEqual({name: mark["settings"][name] for name in mark["brought"]}, mark["brought"])
        ids = {name: id for id, name in mark["parts"].items()}
        graph = {id: {"class_type": "", "inputs": {}} for id in ids.values()}
        for name, value in mark["settings"].items():
            for part, _, port in (place.rpartition(".") for place in mark["recipe"]["bind"].get(name, ())):
                graph[ids[part]]["inputs"][port] = value
        version, _ = from_editor.keep(self.page, graph, {**mark, "sheet": sheet, "version": drew.id})
        self.assertEqual((version.settings["sampler"], [name for name in version.touched if name != "model"]), (drew.settings["sampler"], []), "nobody's hand set these")

    def test_a_sheet_with_nothing_wrong_says_nothing(self):
        sheet, _ = self.faulty(steps=2)
        laid = on_the_canvas.lay_sheet(self.page, sheet).result
        self.assertEqual((laid["brought"], laid["document"]["extra"]["underlight"]["settings"]["steps"]), ([], 2), "typed into ComfyUI's own field, which takes it")
        self.assertNotIn("brought", laid["document"]["extra"]["underlight"])
        self.assertFalse(any(knob["brought"]["was"] != knob["brought"]["now"] for knob in knobs.knobs_of(self.page, sheet).result["knobs"] if "brought" in knob))
        self.assertNotIn("brought_to", self.make(sheet=sheet))

    def test_a_number_past_the_end_of_its_ruler_stays_and_everybody_hears_the_end(self):
        sheet, _ = self.faulty(cfg=99)
        cfg = next(knob for knob in knobs.knobs_of(self.page, sheet).result["knobs"] if knob["id"] == "cfg")
        self.assertEqual((cfg["brought"]["was"], cfg["brought"]["now"]), ({"cfg": 99}, {"cfg": 99}))
        self.assertIn(str(cfg["high"]), cfg["brought"]["say"])
        self.assertTrue(self.make(sheet=sheet)["past_the_end"]["cfg"].startswith("99. This model draws well"))

    def test_a_seed_has_no_ruler_and_no_end(self):
        self.assertNotIn("past_the_end", self.make(sheet=self.first(), settings={"seed": 424242}))

    def test_a_word_that_is_not_here_says_so_in_its_field(self):
        sheet, _ = self.faulty(sampler="res_6s")
        sampler = next(knob for knob in knobs.knobs_of(self.page, sheet).result["knobs"] if knob["id"] == "sampler")
        self.assertIn("res_6s", sampler["brought"]["lacks"])

    def test_a_rebuilt_sheet_is_still_the_persons_and_an_untouched_one_ours(self):
        for rebuilt in (False, True):
            sheet, drew = self.faulty()
            laid = on_the_canvas.lay_sheet(self.page, sheet).result["document"]
            graph = self.started.call_args.args[1]
            sampler = next(node for node in graph.values() if "sampler_name" in node["inputs"])
            sampler["inputs"]["sampler_name"] = laid["extra"]["underlight"]["settings"]["sampler"] = "res_6s"
            laid["extra"]["by_hand"] = True
            about = PngInfo()
            about.add_text("prompt", json.dumps({**graph, **({"99": {"class_type": "Note", "inputs": {}}} if rebuilt else {})}))
            about.add_text("workflow", json.dumps(laid))
            (self.root / "output").mkdir(exist_ok=True)
            Image.new("RGB", (8, 8)).save(self.root / "output" / "a.png", pnginfo=about)
            sheets.change(self.page, sheet, drew.id, state="done", picture="a.png", settings={**drew.settings, "sampler": "res_6s"})
            again = on_the_canvas.lay_sheet(self.page, sheet).result
            self.assertEqual((again["document"]["extra"]["underlight"]["settings"]["sampler"], len(again["brought"])), (drew.settings["sampler"], 1))
            self.assertEqual("by_hand" in again["document"]["extra"], rebuilt)

    def test_a_number_that_is_not_drawn_with_says_so_at_its_ruler_and_to_an_ai(self):
        sheet, _ = self.faulty(steps=0, width=100000)
        lying = {knob["id"]: knob for knob in knobs.knobs_of(self.page, sheet).result["knobs"]}
        self.assertEqual((lying["steps"]["brought"]["was"], lying["steps"]["brought"]["now"]), ({"steps": 0}, {"steps": 4}))
        self.assertIn("4 instead of 0", lying["steps"]["brought"]["say"])
        self.assertEqual({*lying["size"]["brought"]["now"]}, {"width", "height"})
        self.assertNotIn("brought", lying["cfg"])
        told = self.make(sheet=sheet)
        self.assertEqual(told["brought_to"], {**lying["size"]["brought"]["now"], "steps": 4})
        self.assertRegex(told["brought_because"], r"^Size: .+ instead of 100000 × \d+, .+\. Steps: 4 instead of 0, .+\.$")
        self.assertNotIn("brought_because", self.make(sheet=sheet))
        asked = self.make(sheet=sheet, settings={"steps": 900})
        self.assertRegex(asked["brought_because"], r"^Steps: \d+ instead of 900, the most")
        self.assertRegex(self.by_ai(sheet, settings={"steps": 900}, asked_for=["steps"])["brought_because"], r"^Steps: \d+ instead of 900, the most")

    def test_several_that_are_not_here_are_one_question(self):
        sheet, drew = self.faulty(sampler="res_6s", scheduler="beta57", cfg="much")
        for language in texts.LANGUAGES:
            told = self.refused(lambda: page.draw(replace(self.page, language=language), drew.idea, sheet=sheet)).told(language)
            self.assertEqual(told["code"], "choices_not_here")
            for value in ("res_6s", "beta57"):
                self.assertIn(value, told["say"])
            self.assertIn(drew.settings["scheduler"], told["repairs"][0]["say"])
        answer = page.draw(self.page, **told["repairs"][0]["with"]).result
        self.assertEqual({name: self.top(sheet).settings[name] for name in ("sampler", "scheduler", "cfg")}, {name: drew.settings[name] for name in ("sampler", "scheduler", "cfg")})
        self.assertEqual((answer["brought_to"], "much" in answer["brought_because"]), ({"cfg": drew.settings["cfg"]}, True))

    def test_what_an_ai_is_offered_goes_through_and_a_held_value_is_asked_about_once(self):
        sheet, drew = self.faulty(sampler="res_6s", scheduler="beta57")
        sheets.change(self.page, sheet, drew.id, touched=("sampler", "scheduler"), idea="雾里的灯塔", written_by="Claude", wrote="a boat")
        given, codes = {"sheet": sheet}, []
        while not (told := operations.run("make", given, self.chat))["ok"] and len(codes) < 5:
            codes.append(told["trouble"]["code"])
            given = told["trouble"]["repairs"][0]["with"]
        self.assertEqual(codes, ["choices_not_here", "person_holds"])
        now = self.top(sheet)
        self.assertEqual((now.choice, now.settings["sampler"], now.idea, now.prompt, now.written_by, now.wrote), (drew.choice, drew.settings["sampler"], "雾里的灯塔", drew.prompt, "Claude", "a boat"))

    def test_a_file_of_somebody_else_is_told_what_this_comfyui_takes(self):
        theirs = {"sampler": "res_6s" * 40, "steps": 3, "cfg": 999, "nobody_knows": 1, "styles": []}
        laid = on_the_canvas.lay_sheet(self.page, "zzzz", empty_for="text_to_picture", model="anima", standing=theirs).result
        self.assertEqual({name: value for one in laid["brought"] for name, value in one["now"].items()}, {"sampler": "euler", "cfg": shelf.card("text_to_picture").choice("anima").dial("cfg").high})
        self.assertLess(max(len(one["say"]) for one in laid["brought"]), 140)

    def test_five_tell_an_ai_which_numbers_lay_outside(self):
        sheet, _ = self.faulty(cfg=999)
        told = trying.try_values(self.chat, "steps", [0, 8, 99], sheet=sheet).result
        dial = shelf.card("text_to_picture").choice("anima").dial("steps")
        self.assertEqual(told["brought_to"], {"cfg": 2, "steps": [dial.low, dial.high]})
        self.assertIn("instead of 99", told["brought_because"])

    def test_five_say_the_value_they_were_drawn_with(self):
        sheet, _ = self.faulty(sampler="res_6s", steps=0)
        trying.try_values(self.page, "steps", sheet=sheet)
        self.assertGreaterEqual(min(piece.facts["steps"] for piece in self.top(sheet).pieces or [mock.Mock(facts=fact) for fact in self.started.call_args.args[6]]), 4)

    def test_letting_go_draws_with_the_tested_value(self):
        sheet, drew = self.faulty(sampler="res_6s")
        self.by_hand(sheet, cfg=2)
        its = shelf.card("text_to_picture")
        self.assertEqual(turning._instead(self.page, its, holding.before(sheets.read(self.page, sheet), its)), {"sampler": drew.settings["sampler"]})

    def test_pages_hear_a_turn_in_a_short_message_and_can_tell_which_is_newer(self):
        sheet = self.first()
        with mock.patch.object(events, "tell") as tell:
            turning.turn_by_hand(self.page, sheet, {"cfg": 4}, still=True, hand="a")
            turning.turn_by_hand(self.page, sheet, {"cfg": 5}, hand="a")
        (first, second) = [call.kwargs for call in tell.call_args_list]
        self.assertEqual([call.args for call in tell.call_args_list], [("turned",), ("turned",)])
        self.assertEqual((first["still"], second["still"], second["hand"], second["turned"]["cfg"]["to"]), (True, False, "a", 5))
        self.assertGreater(second["turns"], first["turns"])


class Words(TwoHands):
    def test_words_the_person_rewrote_are_not_written_over_unread(self):
        sheet = self.first()
        self.by_hand(sheet, prompt="a lighthouse, a storm")
        self.assertIn("the prompt is now “a lighthouse, a storm”, by the person", table.read_sheet(self.chat, sheet).result["turned_and_not_drawn_yet"])
        trouble = self.refused(lambda: self.make(sheet=sheet, prompt="a calm lighthouse"))
        self.assertEqual((trouble.code, trouble.facts["words"]), ("person_wrote", "a lighthouse, a storm"))
        for language, person in {"en": "The person", "zh-Hans": "对方", "zh-Hant": "本人", "ja": "本人", "ko": "본인"}.items():
            self.assertIn(person, texts.say(language, "trouble.person_wrote", words=""), "an AI reads this, and it did not write them")
        self.make(sheet=sheet)
        top = self.top(sheet)
        self.assertEqual((top.prompt, top.wrote, top.idea, self.pending(sheet)), ("a lighthouse, a storm", "a lighthouse", "a lighthouse in fog", {}))

    def test_a_new_idea_waits_for_somebody_to_write_it(self):
        sheet = self.first()
        self.by_hand(sheet, idea="a lighthouse in a storm")
        told = self.make(sheet=sheet)
        self.assertEqual((told["drawn"], told["the_person_wrote"]), (False, "a lighthouse in a storm"))
        self.make(sheet=sheet, idea="a lighthouse in a storm", prompt="lighthouse, storm")
        self.assertEqual((self.top(sheet).idea, self.top(sheet).prompt, self.pending(sheet)), ("a lighthouse in a storm", "lighthouse, storm", {}))

    def test_the_old_idea_brings_the_old_prompt_back(self):
        sheet = self.first()
        self.by_hand(sheet, idea="a lighthouse in a storm", prompt="a lighthouse")
        self.assertEqual(self.pending(sheet)["prompt"][1], "a lighthouse")
        self.by_hand(sheet, idea="a lighthouse in fog", prompt="a lighthouse")
        self.assertEqual(self.pending(sheet), {})

    def test_the_page_draws_words_that_were_changed_in_the_editor(self):
        sheet = self.first()
        self.by_hand(sheet, prompt="a lighthouse, a storm")
        page.draw(self.page, "a lighthouse in fog", "text_to_picture", settings={}, sheet=sheet)
        self.assertEqual(self.top(sheet).prompt, "a lighthouse, a storm")


class Joining(TwoHands):
    def test_a_new_version_of_the_ai_leaves_what_the_person_turned_meanwhile(self):
        sheet = self.first()
        add = sheets.add

        def meanwhile(*given, **known):
            self.by_hand(sheet, cfg=5)
            self.by_hand(sheet, prompt="mine")
            return add(*given, **known)

        with mock.patch.object(sheets, "add", meanwhile):
            self.make(sheet=sheet, prompt="softer", settings={"steps": 20})
        top = self.top(sheet)
        self.assertEqual((top.id, top.prompt, top.settings["steps"], top.settings["cfg"], top.touched), ("v2", "softer", 20, 3, ()))
        self.assertEqual(self.pending(sheet), {"cfg": (3, 5, "person"), "prompt": ("softer", "mine", "person")})
        self.assertEqual(sheets.read(self.page, sheet).version("v1").turned, {})

    def test_a_version_that_comes_or_goes_in_the_same_moment_takes_nothing_from_the_hand(self):
        sheet = self.first()
        fitted, happens = turning._fitted, []

        def meanwhile(*given, **more):
            if happens:
                happens.pop()()
            return fitted(*given, **more)

        with mock.patch.object(turning, "_fitted", meanwhile):
            happens.append(lambda: self.make(sheet=sheet, prompt="softer"))
            self.by_hand(sheet, cfg=5)
            self.assertEqual((self.top(sheet).id, self.pending(sheet)), ("v2", {"cfg": (3, 5, "person")}))
            happens.append(lambda: sheets.take_out(self.page, sheet, "v2", {}))
            self.by_ai(sheet, settings={"steps": 24})
        self.assertEqual((self.top(sheet).id, self.pending(sheet)), ("v1", {"cfg": (3, 5, "person"), "steps": (20, 24, "Claude")}))

    def test_an_ai_does_not_turn_what_the_person_took_in_the_same_moment(self):
        fitted, happens = turning._fitted, []

        def meanwhile(*given, **more):
            found = fitted(*given, **more)
            if happens:
                happens.pop()()
            return found

        with mock.patch.object(turning, "_fitted", meanwhile):
            sheet = self.first()
            happens.append(lambda: self.by_hand(sheet, cfg=5))
            self.assertEqual(self.refused(lambda: self.by_ai(sheet, settings={"cfg": 2})).code, "person_holds")
            self.assertEqual((self.pending(sheet), sheets.held_by(self.top(sheet))), ({"cfg": (3, 5, "person")}, ["cfg"]))
            happens.append(lambda: self.by_hand(sheet, idea="a lighthouse in a storm"))
            self.assertEqual(self.refused(lambda: self.by_ai(sheet, prompt="a calm lighthouse")).code, "person_wrote")
            happens.append(lambda: self.by_hand(sheet, steps=24))
            self.by_ai(sheet, settings={"cfg": 2}, asked_for=["cfg"])
        self.assertEqual({name: to for name, (_, to, _) in self.pending(sheet).items()}, {"cfg": 2, "idea": "a lighthouse in a storm", "steps": 24})

    def test_letting_go_of_one_value_leaves_what_a_hand_turns_in_the_same_moment(self):
        sheet = self.first()
        self.by_hand(sheet, cfg=5)
        of_every_card = holding.of_every_card

        def meanwhile(paper):
            drew = of_every_card(paper)
            self.by_hand(sheet, steps=24)
            return drew

        with mock.patch.object(holding, "of_every_card", meanwhile):
            turning.give_back(self.chat, ["cfg"], sheet)
        self.assertEqual((self.pending(sheet), sheets.held_by(self.top(sheet))), ({"steps": (20, 24, "person")}, ["steps"]))

    def test_a_value_the_person_asked_the_ai_for_does_not_come_back_as_turned(self):
        sheet = self.first()
        self.by_hand(sheet, cfg=5)
        self.make(sheet=sheet, settings={"cfg": 4}, asked_for=["cfg"])
        self.assertEqual((self.top(sheet).settings["cfg"], self.pending(sheet)), (4, {}))

    def test_a_run_from_the_editor_takes_only_what_it_shows(self):
        sheet = self.first()
        self.by_ai(sheet, settings={"steps": 24}, why="finer")
        laid = on_the_canvas.lay_sheet(self.page, sheet).result
        self.assertEqual((laid["turned"]["steps"]["to"], laid["document"]["extra"]["underlight"]["settings"]["steps"]), (24, 20))
        mark = laid["document"]["extra"]["underlight"]
        choice = shelf.card(mark["card"]).choice(mark["choice"])
        names = {name: id for id, name in mark["parts"].items()}
        graph = {names[name]: node for name, node in shelf.card(mark["card"]).graph(choice, {"prompt": "a lighthouse", **mark["settings"], "steps": 24}).items() if name in names}
        self.by_hand(sheet, cfg=5)
        version, _ = from_editor.keep(self.page, graph, mark)
        self.assertEqual((version.settings["steps"], version.settings["cfg"]), (24, 3))
        self.assertNotIn("steps", version.touched)
        self.assertEqual(self.pending(sheet), {"cfg": (3, 5, "person")})

    def test_five_values_and_going_on_know_what_was_turned(self):
        sheet = self.first()
        self.by_hand(sheet, steps=20)
        trying.try_values(self.chat, "cfg", [2, 4], sheet)
        self.assertEqual((self.top(sheet).settings["steps"], self.pending(sheet)), (20, {}))

    def test_two_pages_and_an_ai_at_once_end_with_one_last_hand(self):
        sheet = self.first()

        def drag(values):
            for value in values:
                self.by_hand(sheet, still=True, cfg=value)

        def ai():
            for value in (10, 12, 14, 16):
                self.by_ai(sheet, settings={"steps": value})

        hands = [threading.Thread(target=drag, args=([2, 2.5, 4],)), threading.Thread(target=drag, args=([5, 4.5, 4.2],)), threading.Thread(target=ai)]
        with mock.patch.object(events, "tell") as tell:
            for hand in hands:
                hand.start()
            for hand in hands:
                hand.join()
        self.assertEqual(tell.call_count, 10)
        last = tell.call_args.kwargs["turned"]
        self.assertIn(last["cfg"]["to"], (4, 4.2))
        self.assertEqual(self.pending(sheet), {name: (its["was"], its["to"], its["by"]) for name, its in last.items()})
        self.assertEqual(self.pending(sheet)["steps"], (20, 16, "Claude"))


class Rulers(TwoHands):
    def test_an_ai_lays_out_the_rulers_of_the_talk_and_a_new_version_keeps_them(self):
        sheet = self.first()
        shown = lambda: [item["control"] for item in on_the_canvas.lay_sheet(self.page, sheet).result["document"]["extra"]["underlight"]["recipe"]["cards"]["draw"]["show"]]
        usual = shown()
        self.by_ai(sheet, rulers=["cfg", "steps"])
        self.assertEqual(shown(), ["prompt", "cfg", "steps"])
        self.make(sheet=sheet, prompt="another")
        self.assertEqual(shown(), ["prompt", "cfg", "steps"])
        self.by_ai(sheet, rulers=["usual"])
        self.assertEqual(shown(), usual)
        self.assertEqual(self.refused(lambda: self.by_ai(sheet, rulers=["glow"])).code, "unknown_setting")

    def test_six_rulers_are_refused_and_nothing_is_turned(self):
        sheet = self.first(model="anima")
        six = ["cfg", "steps", "shift", "size", "sampler", "scheduler"]
        trouble = self.refused(lambda: self.by_ai(sheet, settings={"cfg": 1.5}, rulers=six))
        self.assertEqual((trouble.code, trouble.facts), ("too_many_rulers", {"count": 6, "most": 5}))
        self.assertEqual((self.pending(sheet), sheets.read(self.page, sheet).outside), ({}, None))
        self.by_ai(sheet, rulers=[*six[:5], "seed"])
        self.assertEqual(sheets.read(self.page, sheet).outside, ("cfg", "steps", "shift", "width", "height", "sampler", "seed"))

    def test_the_job_is_the_same_whatever_lies_outside(self):
        sheet = self.first()
        ground = lambda outside: turning.shelf.card("text_to_picture") and on_the_canvas.laying.lay(self.page, card, choice, "a boat", card.settings({"seed": 1}, choice), outside=outside).graph
        card = shelf.card("text_to_picture")
        for choice in card.choices:
            its = [dial.id for dial in choice.dials]
            values = lambda graph: json.dumps(sorted((node["class_type"], sorted((name, value) for name, value in node["inputs"].items() if not isinstance(value, list))) for node in graph.values()), default=str)
            self.assertEqual(values(ground(None)), values(ground((its[-1],))), choice.id)
        self.assertTrue(sheet)


class Waiting(TwoHands):
    def setUp(self):
        super().setUp()
        from dataclasses import replace

        self.chat, self.now, self.steps = replace(self.chat, who="one", patience=20), 100.0, []
        for what, name, stand_in in ((turned, "time", mock.Mock(monotonic=lambda: self.now)), (turned._moved, "wait", self.asleep)):
            patch = mock.patch.object(what, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.comfy.get.return_value = {"queue_running": [], "queue_pending": []}

    def asleep(self, seconds):
        """Whoever waits for the hand sleeps on a pretended clock. The next step of the hand wakes them a tenth of a second later."""
        if self.steps:
            self.now += 0.1
            self.steps.pop(0)()
        else:
            self.now += seconds

    def finished(self):
        sheet = self.first()
        sheets.change(self.page, sheet, "v1", state="done", seconds=40)
        return sheet

    def test_wait_with_nothing_to_wait_for_ends_when_the_hand_lets_go(self):
        sheet = self.finished()
        self.assertEqual(table.wait(self.chat, sheet).next.do, "look")

        began = self.now
        self.steps = [*(lambda value=value: self.by_hand(sheet, still=True, cfg=value) for value in (4, 5, 6)), lambda: self.by_hand(sheet, cfg=6)]
        answer = table.wait(self.chat, sheet)
        self.assertAlmostEqual(self.now - began, 0.4 + turned.LET_GO)
        self.assertEqual((answer.result["turned_and_not_drawn_yet"], answer.next.do), ("cfg 3 to 6, by the person", "make"))

    def test_it_says_when_nobody_turned_and_another_chat_is_not_held_up(self):
        from dataclasses import replace

        sheet = self.finished()
        table.wait(self.chat, sheet)
        answer = table.wait(replace(self.chat, patience=0.3), sheet)
        self.assertEqual((answer.next.do, "turned_and_not_drawn_yet" in answer.result), ("wait", False))
        began = self.now
        table.wait(replace(self.chat, who="two"), sheet)
        self.assertEqual(self.now, began)

    def test_a_drawing_is_not_given_up_for_a_hand(self):
        sheet = self.first()
        job = mock.Mock(sheet=sheet, version="v1", share=0.5, accepted=False)
        with mock.patch.dict(jobs._running, {"p": job}):
            self.by_hand(sheet, cfg=5)
            from dataclasses import replace

            answer = table.wait(replace(self.chat, patience=0.2), sheet)
        self.assertEqual((answer.next.do, answer.result["share_done"]), ("wait", 0.5))


class AtOnce(TwoHands):
    def setUp(self):
        super().setUp()
        self.running = {}
        for name, act in {"on": lambda sheet: [*self.running.values()], "wait": lambda sheet, seconds: time.sleep(0.02) or next(iter(self.running.values()), None), "stop": self.stop}.items():
            patch = mock.patch.object(jobs, name, side_effect=act)
            setattr(self, name + "s", patch.start())
            self.addCleanup(patch.stop)
        self.started.side_effect = lambda call, graph, sheet, version, *_: self.running.update({version: mock.Mock(sheet=sheet, version=version)})
        self.sheet = self.first()
        self.finish()
        self.during(mock.patch.object(turning.timing, "at_best", side_effect=lambda *_, **__: self.seconds))
        self.during(mock.patch.object(turning, "_QUIET", 0.05))
        self.seconds = 2
        settings.change(self.page, "cards", at_once=True)

    def during(self, patch):
        patch.start()
        self.addCleanup(patch.stop)

    def stop(self, sheet, seconds=10):
        for version in [*self.running]:
            sheets.change(self.page, sheet, version, state="stopped")
            del self.running[version]
        return True

    def finish(self):
        for version in [*self.running]:
            sheets.change(self.page, self.sheet, version, state="done", picture="a.png", pieces=(sheets.Piece("a.png"),))
            del self.running[version]
        self.settles()

    def settles(self):
        """Until no timer and no drawing hand is at work."""
        time.sleep(0.05)
        until = time.monotonic() + 20
        while time.monotonic() < until:
            busy = turning._one_by_one.get(self.sheet)
            timers = [one for one in threading.enumerate() if isinstance(one, threading.Timer)]
            stopped = [version for version, _ in turning._begun.values() if version not in self.running]
            if not timers and not stopped and not (busy and busy.locked()):
                return
            time.sleep(0.02)

    def names(self):
        return [version.id for version in sheets.read(self.page, self.sheet).versions]

    def test_several_quick_turns_are_one_version_and_nothing_is_left_of_the_others(self):
        for value in (4, 5, 5.5, 6):
            self.by_hand(self.sheet, cfg=value)
            self.settles()
        self.assertEqual((len(self.names()), self.top(self.sheet).settings["cfg"], self.pending(self.sheet)), (2, 6, {}))
        self.finish()
        self.assertEqual([version.state for version in sheets.read(self.page, self.sheet).versions], ["done", "done"])
        self.assertEqual(self.stops.call_count, 3)

    def test_turned_back_while_it_draws_the_picture_before_lies_there_again(self):
        self.by_hand(self.sheet, cfg=4)
        self.settles()
        self.by_hand(self.sheet, cfg=3)
        self.settles()
        self.assertEqual((self.names(), self.top(self.sheet).id, self.pending(self.sheet), self.running), (["v1"], "v1", {}, {}))

    def test_a_value_that_was_drawn_before_shows_its_picture(self):
        self.by_hand(self.sheet, cfg=4)
        self.settles()
        self.finish()
        begun = self.started.call_count
        self.by_hand(self.sheet, cfg=3)
        self.settles()
        self.assertEqual((self.started.call_count, self.top(self.sheet).id, self.top(self.sheet).touched, self.pending(self.sheet)), (begun, "v1", ("cfg",), {}))

    def test_what_is_turned_while_an_old_picture_comes_back_is_not_lost(self):
        self.by_hand(self.sheet, cfg=4)
        self.settles()
        self.finish()
        lay = sheets.lay_on_top

        def meanwhile(*given):
            self.seconds = 9
            self.by_hand(self.sheet, cfg=5.5)
            return lay(*given)

        with mock.patch.object(sheets, "lay_on_top", meanwhile):
            self.by_hand(self.sheet, cfg=3)
            self.settles()
        self.assertEqual((self.top(self.sheet).id, self.pending(self.sheet)), ("v1", {"cfg": (3, 5.5, "person")}))

    def test_stopped_by_the_person_it_leaves_what_was_turned(self):
        self.by_hand(self.sheet, cfg=4)
        self.settles()
        self.stop(self.sheet)
        self.settles()
        self.assertEqual((self.names(), self.pending(self.sheet)), (["v1"], {"cfg": (3, 4, "person")}))

    def test_what_was_turned_several_times_while_another_picture_was_drawn_is_begun_once(self):
        def waits(sheet, seconds):
            while self.running:
                time.sleep(0.01)

        self.addCleanup(self.running.clear)
        self.make(sheet=self.sheet, prompt="another")
        begun, self.waits.side_effect = self.started.call_count, waits
        for value in (4, 5, 6):
            self.by_hand(self.sheet, cfg=value)
            time.sleep(0.1)
        self.finish()
        self.assertEqual((self.started.call_count - begun, self.stops.call_count), (1, 0))
        self.assertEqual((self.names(), self.top(self.sheet).settings["cfg"]), (["v1", "v2", "v3"], 6))

    def turned_while_it_loads(self, seconds):
        """ComfyUI cannot be stopped while it loads a model. Until then `jobs.stop` says that it is still busy."""
        self.by_hand(self.sheet, cfg=4)
        self.settles()
        self.stops.side_effect = lambda sheet, patience=10: patience >= seconds and self.stop(sheet)
        self.by_hand(self.sheet, cfg=5)
        self.settles()

    def test_a_picture_that_still_loads_its_model_makes_room_too(self):
        self.turned_while_it_loads(30)
        self.assertEqual((len(self.names()), self.top(self.sheet).settings["cfg"], self.pending(self.sheet)), (2, 5, {}))

    def test_one_that_could_not_be_stopped_in_time_leaves_nothing_behind_either(self):
        self.turned_while_it_loads(90)
        self.stop(self.sheet)
        self.settles()
        self.assertEqual((self.names(), self.pending(self.sheet)), (["v1"], {"cfg": (3, 5, "person")}))

    def test_a_slow_computer_a_hand_that_goes_on_and_an_ai_draw_nothing(self):
        begun = self.started.call_count
        self.seconds = 9
        self.by_hand(self.sheet, cfg=4)
        self.settles()
        self.seconds = 2
        self.by_hand(self.sheet, still=True, cfg=5)
        self.by_ai(self.sheet, settings={"steps": 20})
        self.by_hand(self.sheet, idea="another")
        self.settles()
        self.assertEqual(self.started.call_count, begun)

    def test_a_picture_somebody_asked_for_is_not_stopped(self):
        self.make(sheet=self.sheet, prompt="another")
        self.by_hand(self.sheet, cfg=4)
        self.settles()
        self.assertEqual((self.stops.call_count, self.names()), (0, ["v1", "v2"]))
        self.running.clear()
