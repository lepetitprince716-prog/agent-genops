import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from unittest import mock

from PIL import Image

from underlight import drawers
from underlight.cards import drawing, shelf, trying, wearing
from underlight.drawers import acting, away, drawer, facts, finding, for_anyone, gallery, made_up, memory, order, ours, own, sharing, worn
from underlight.drawers.hand import of_sheet
from underlight.drawers.library import library
from underlight.drawers.test_library import Shelf
from underlight.drawers.test_pictures import Pictures
from underlight.drawers.word_styles import word_styles
from underlight.hub import jobs, operations, sheets, texts, turned
from underlight.models import catalogue
from underlight.hub.troubles import Trouble
from underlight.models import catalogue

PENCIL = catalogue()["styles"]["anima-pencil"]["words"]
NODES = json.loads((Path(shelf.__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))
LORA = {"input": {"required": {"model": ["MODEL"], "lora_name": [["x"]], "strength_model": ["FLOAT", {}]}}, "output": ["MODEL"], "output_name": ["MODEL"], "output_is_list": [False], "name": "LoraLoaderModelOnly", "display_name": "Load LoRA", "input_order": {"required": ["model", "lora_name", "strength_model"]}, "python_module": "nodes", "category": "loaders", "output_node": False}


class GoingOn(Pictures):
    def test_carry_on_with_the_second_of_four_goes_on_from_that_one(self):
        for name in "bcd":
            made_up.picture(self.root / "output" / "Underlight" / f"{name}.png")
        _, sheet = self.drawn(pieces=tuple(sheets.Piece(f"Underlight/{name}.png", facts={"seed": seed}) for seed, name in enumerate("abcd", 5)))
        second = self.picture("Underlight/b.png", {"underlight": json.dumps(memory.block(sheet, sheets.read(self.page, sheet).version("v1"))), "prompt": "{}"})
        self.comfy.get.side_effect = lambda path: NODES if "object_info" in path else {}
        told = acting.use_thing(self.page, second.id, "carry_on").result
        top = sheets.read(self.page, sheet).version()
        self.assertEqual((told, top.picture, top.settings["seed"], [piece.file for piece in top.pieces]), ({"sheet": sheet, "version": "v2"}, "Underlight/b.png", 6, ["Underlight/b.png"]))


class PuttingAway(Pictures):
    def test_a_style_goes_and_comes_back_with_everything_that_belongs_to_it(self):
        path = self.style("ink/rain")
        path.with_suffix(".preview.png").write_bytes(b"p")
        path.with_suffix(".metadata.json").write_text("{}")
        before = {file: file.read_bytes() for file in self.loras.rglob("*") if file.is_file()}
        (thing,) = self.look("style")
        told = acting.use_thing(self.page, thing.file.id, "put_away")
        self.assertEqual([file for file in self.loras.rglob("*") if file.is_file()], [])
        self.assertEqual(self.look("style"), [])
        self.assertEqual(drawer.list_put_away(self.page).result["items"][0]["name"], "rain.safetensors")
        operations.run(told.next.do, told.next.given, self.page)
        self.assertEqual({file: file.read_bytes() for file in self.loras.rglob("*") if file.is_file()}, before)
        self.assertEqual(away.lying_away(self.page), [])

    def test_what_a_sheet_wears_is_said_first(self):
        self.style("ink/rain")
        paper = sheets.new(self.page, "a tram")
        sheets.add(self.page, paper.id, card="text_to_picture", choice="anima", settings={"styles": [{"name": "ink/rain.safetensors", "strength": 1}]})
        (thing,) = self.look("style")
        with self.assertRaises(Trouble) as raised:
            acting.use_thing(self.page, thing.file.id, "put_away")
        self.assertEqual((raised.exception.code, raised.exception.facts["sheets"]), ("still_in_use", "a tram"))
        repair = raised.exception.repairs[0]
        self.assertTrue(operations.run(repair.do, repair.given, self.page)["ok"])

    def test_nothing_moves_while_something_is_drawn(self):
        self.style("rain")
        (thing,) = self.look("style")
        self.comfy.get.side_effect = lambda path: {"queue_running": [1]}
        with self.assertRaises(Trouble) as raised:
            acting.use_thing(self.page, thing.file.id, "put_away")
        self.assertEqual(raised.exception.code, "drawing_now")

    def test_coming_back_never_lies_down_on_another_file(self):
        path = self.style("rain")
        told = acting.use_thing(self.page, self.look("style")[0].file.id, "put_away").result
        path.write_bytes(b"another")
        with self.assertRaises(Trouble) as raised:
            away.bring_back(self.page, told["away"])
        self.assertEqual((raised.exception.code, path.read_bytes()), ("place_is_taken", b"another"))

    def test_two_of_the_same_name_lie_side_by_side(self):
        for _ in range(2):
            self.style("rain")
            acting.use_thing(self.page, self.look("style")[0].file.id, "put_away")
        self.assertEqual(len(away.lying_away(self.page)), 2)

    def test_a_move_that_fails_half_way_is_taken_back(self):
        path = self.style("rain")
        path.with_suffix(".json").write_text("{}")
        (thing,) = self.look("style")
        move = os.rename

        def stuck(source, target):
            if str(source).endswith(".json"):
                raise PermissionError(13, "in use")
            move(source, target)

        with mock.patch.object(away.os, "rename", stuck), self.assertRaises(Trouble) as raised:
            acting.use_thing(self.page, thing.file.id, "put_away")
        self.assertEqual((raised.exception.code, path.is_file(), away.lying_away(self.page)), ("cannot_move", True, []))

    def test_a_picture_goes_and_comes_back(self):
        picture, sheet = self.drawn()
        self.comfy.get.side_effect = lambda path: {"queue_running": [1]}
        with mock.patch.object(sheets.events, "tell") as tell:
            told = acting.use_thing(self.page, picture.id, "put_away").result
            self.assertFalse(picture.path.exists())
            acting.use_thing(self.page, told["away"], "bring_back")
        self.assertTrue(picture.path.exists())
        self.assertEqual([(call.kwargs["sheet"]["id"], call.kwargs["sheet"]["versions"][0]["pieces"][0].get("away", False)) for call in tell.call_args_list if call.args == ("sheet",)], [(sheet, True), (sheet, False)], "every open page hears of it")

    def test_a_picture_that_something_was_made_from_is_asked_about_first(self):
        picture, sheet = self.drawn()
        sheets.add(self.page, sheet, card="enlarge", choice="", source="v1", state="done", picture="large.png", pieces=(sheets.Piece("large.png"),))
        with self.assertRaises(Trouble) as raised:
            acting.use_thing(self.page, picture.id, "put_away")
        self.assertEqual(raised.exception.code, "still_in_use")

    def test_a_picture_that_lies_there_larger_is_shown_once_until_the_larger_one_goes(self):
        output = self.page.places.output
        output.mkdir(parents=True, exist_ok=True)
        paper = sheets.new(self.page, "a tram")
        names = ["1.png", "2.png", "large.png", f"{paper.id}-v4_00001_.png", f"{paper.id}-v4_00002_.png", "stranger-v4_00001_.png"]
        for name in names:
            Image.new("RGB", (8, 8)).save(output / name)
        piece = lambda name: (sheets.Piece(name),)
        sheets.add(self.page, paper.id, card="text_to_picture", choice="", state="done", picture="1.png", pieces=(*piece("1.png"), *piece("2.png")))
        sheets.add(self.page, paper.id, card="text_to_picture", choice="", source="v1", state="done", picture="2.png", pieces=piece("2.png"), width=8, settings={"seed": 7})
        sheets.add(self.page, paper.id, card="enlarge", choice="", source="v2", state="done", picture="large.png", pieces=piece("large.png"), width=32)
        sheets.add(self.page, paper.id, card="text_to_picture", choice="", source="v2", state="done", picture=names[4], pieces=piece(names[4]), width=24, settings={"seed": 7})
        for source, name in (("v4", "same.png"), ("v2", "other.png")):
            Image.new("RGB", (8, 8)).save(output / name)
            sheets.add(self.page, paper.id, card="text_to_picture", choice="", source=source, state="done", picture=name, pieces=piece(name), width=24 if source == "v4" else 8, settings={"seed": 7} if source == "v4" else {"seed": 7, "steps": 9})
        shown = lambda **given: {one["file"] for one in drawer.open_drawer(self.page, "picture", **given).result["items"]}
        self.assertEqual(shown(), {"1.png", "large.png", "other.png", "same.png", names[5]})
        self.assertEqual(shown(narrow=True, among=["2.png"]), {"2.png"})
        for name in ("large.png", names[4], "same.png"):
            (output / name).rename(output.parent / name)
        gallery.gallery(self.page).look_again()
        self.assertEqual(shown(), {"1.png", "2.png", "other.png", names[3], names[5]})

    def test_another_shape_or_model_is_another_picture_and_a_search_finds_what_only_the_smaller_one_knows(self):
        output = self.page.places.output
        output.mkdir(parents=True, exist_ok=True)
        paper = sheets.new(self.page, "a tram")

        def lies(name, source="", width=8, choice="moss-turbo", card="text_to_picture", prompt="a tram in the rain", **settings):
            Image.new("RGB", (8, 8)).save(output / name)
            sheets.add(self.page, paper.id, card=card, choice=choice, source=source, state="done", picture=name, pieces=(sheets.Piece(name),), width=width, prompt=prompt, settings=settings)

        lies("tall.png", seed=7, width_=8)
        lies("wide.png", "v1", 12, seed=7, width_=12)
        lies("painter.png", "v2", 16, "krea2", seed=7, width_=12)
        lies("large.png", "v3", 64, "", "enlarge", "")
        shown = lambda **given: {one["file"] for one in drawer.open_drawer(self.page, "picture", **given).result["items"]}
        self.assertEqual(shown(), {"tall.png", "wide.png", "large.png"})
        made = {"painter.png": ("krea.safetensors", frozenset({"ink.safetensors"}))}
        with mock.patch.object(drawer.narrowed, "made_with", return_value=made):
            self.assertEqual((shown(model_file="krea.safetensors"), shown(style_file="ink.safetensors")), ({"painter.png"}, {"painter.png"}))

    def test_of_four_only_the_one_that_was_gone_on_from_is_asked_about(self):
        paper = sheets.new(self.page, "a tram")
        four = tuple(sheets.Piece(f"{number}.png") for number in range(1, 5))
        sheets.add(self.page, paper.id, card="text_to_picture", choice="", state="done", picture="1.png", pieces=four)
        sheets.add(self.page, paper.id, card="text_to_picture", choice="", source="v1", state="done", picture="2.png", pieces=(four[1],))
        sheets.add(self.page, paper.id, card="enlarge", choice="", source="v2", state="done", picture="large.png", pieces=(sheets.Piece("large.png"),))
        sheets.add(self.page, paper.id, card="text_to_picture", choice="", source="v1", state="done", picture="5.png", pieces=(sheets.Piece("5.png"),), settings={"begins": {"files": ["3.png [output]"], "version": "v1", "numbers": [3]}})
        self.assertEqual([sheets.goes_on_from(sheets.read(self.page, paper.id), f"{number}.png") for number in range(1, 5)], [False, True, True, False])

    def test_an_ai_has_to_ask_and_paths_open_nothing(self):
        self.style("rain")
        (thing,) = self.look("style")
        self.assertIsNotNone(acting._asks(self.chat, id=thing.file.id, do="put_away"))
        for given in (str(thing.file.path), "../../x", "..\\output"):
            with self.assertRaises(Trouble) as raised:
                acting.use_thing(self.page, given, "share")
            self.assertEqual(raised.exception.code, "unknown_thing", given)


class DrawnElsewhere(Pictures):
    def test_a_picture_whose_workflow_is_nonsense_does_not_say_how(self):
        for number, said in enumerate(("[]", "{}", '{"1": {"class_type": "KSampler"}}', '{"1": 5}', "[" * 100_000 + "]" * 100_000)):
            with self.subTest(said[:40]):
                thing = self.picture(f"{number}.png", {"prompt": said})
                with self.assertRaises(Trouble) as raised:
                    acting.use_thing(self.page, thing.id, "again")
                self.assertEqual(raised.exception.code, "does_not_say_how")


class Wearing(Shelf):
    def setUp(self):
        super().setUp()
        for target, name in ((jobs, "start"), (drawing, "missing")):
            patch = mock.patch.object(target, name, return_value=[])
            setattr(self, name, patch.start())
            self.addCleanup(patch.stop)
        plain = self.comfy.get.side_effect
        kinds = {**NODES, "LoraLoaderModelOnly": LORA}
        self.comfy.get.side_effect = lambda path: {kind: kinds[kind]} if (kind := path.removeprefix("/object_info/")) in kinds else plain(path) or {"devices": []}
        made_up.base(self.painters / "anima-turbo-v1.2b.safetensors", "anima")
        self.style("ink/rain", notes={"modelspec.trigger_phrase": "rnwndw"})
        self.style("fog", "krea2")

    def id(self, title):
        return next(thing.file.id for thing in self.look("style") if thing.title == title)

    def make(self, call=None, **more):
        return drawing.make(call or self.page, "a tram", **{"prompt": "a tram", "model": "anima", **more})

    def test_a_style_hangs_between_the_model_and_everything_it_feeds(self):
        self.make(settings={"styles": [{"id": self.id("rain"), "strength": 0.7}]})
        graph = self.start.call_args.args[1]
        kind = {name: node["class_type"] for name, node in graph.items()}
        (lora,) = [name for name, one in kind.items() if one == "LoraLoaderModelOnly"]
        self.assertEqual((graph[lora]["inputs"]["lora_name"], graph[lora]["inputs"]["strength_model"]), (str(Path("ink/rain.safetensors")), 0.7))
        self.assertEqual(kind[graph[lora]["inputs"]["model"][0]], "UNETLoader")
        loader = graph[lora]["inputs"]["model"]
        self.assertEqual([name for name, node in graph.items() if loader in node["inputs"].values()], [lora])
        self.assertTrue(any([lora, 0] in node["inputs"].values() for node in graph.values()))

    def test_the_words_a_style_waits_for_come_and_go_with_it(self):
        told = self.make(settings={"styles": [self.id("rain")]}).result
        version = sheets.read(self.page, told["sheet"]).version()
        self.assertEqual(version.prompt, "a tram, rnwndw")
        again = self.make(sheet=told["sheet"], prompt=version.prompt).result
        self.assertEqual(sheets.read(self.page, again["sheet"]).version().prompt, "a tram, rnwndw")
        off = self.make(sheet=told["sheet"], prompt=version.prompt, settings={"styles": []}).result
        self.assertEqual(sheets.read(self.page, off["sheet"]).version().prompt, "a tram")

    def test_behind_a_sentence_the_words_of_a_style_stand_by_themselves(self):
        said, both = "A tram in the rain. Its lamp is lit.", {"styles": [{"name": "anima-pencil"}, self.id("rain")]}
        told = self.make(prompt=said, settings=both).result
        words = lambda: sheets.read(self.page, told["sheet"]).version().prompt
        self.assertEqual(words(), f"{said} {PENCIL}, rnwndw")
        self.make(sheet=told["sheet"], prompt=words(), settings={"styles": [self.id("rain")]})
        self.assertEqual(words(), f"{said} rnwndw")
        self.make(sheet=told["sheet"], prompt=words(), settings=both)
        self.make(sheet=told["sheet"], prompt=words().replace("graphite (medium), ", ""), settings={"styles": []})
        self.assertEqual(words(), said)

    def test_the_words_of_a_style_come_also_when_they_stand_inside_another_word(self):
        for word, prompt, wanted in (
            ("sks", "two masks on a wall", "two masks on a wall, sks"), ("ink", "a pink tram.", "a pink tram. ink"), ("rain", "a train", "a train, rain"),
            ("sks", "a photo of SKS tram", "a photo of SKS tram"), ("rain", "wet (rain:1.2)", "wet (rain:1.2)"), ("水墨", "一幅水墨画", "一幅水墨画"), ("@ink", "a tram, @ink", "a tram, @ink"),
        ):
            styles = {"styles": [{"name": "a.safetensors", "strength": 1, "trigger": word}]}
            self.assertEqual(worn.Wardrobe().said(self.page, prompt, styles, ""), wanted)

    def test_a_style_that_is_only_words_is_worn_and_taken_off_like_any_other(self):
        first = self.make().result
        plain, untouched = self.start.call_args.args[1], sheets.read(self.page, first["sheet"]).version()
        told = self.make(sheet=first["sheet"], settings={"styles": [{"name": "anima-pencil", "strength": 1}, self.id("rain")]}).result
        version = sheets.read(self.page, told["sheet"]).version()
        self.assertEqual(version.prompt, f"a tram, {PENCIL}, rnwndw")
        self.assertEqual(version.settings["styles"][0], {"name": "anima-pencil", "trigger": PENCIL})
        self.assertEqual([node["inputs"]["lora_name"] for node in self.start.call_args.args[1].values() if node["class_type"] == "LoraLoaderModelOnly"], [str(Path("ink/rain.safetensors"))])
        self.make(sheet=told["sheet"], prompt=version.prompt, settings={"strength": 0.4})
        self.assertEqual([style.get("strength") for style in sheets.read(self.page, told["sheet"]).version().settings["styles"]], [None, 0.4])
        off = self.make(sheet=told["sheet"], prompt=version.prompt, settings={"styles": []}).result
        version = sheets.read(self.page, off["sheet"]).version()
        self.assertEqual((version.prompt, "styles" in version.settings), (untouched.prompt, False))
        self.assertEqual({node["class_type"] for node in self.start.call_args.args[1].values()}, {node["class_type"] for node in plain.values()})

    def test_the_words_of_a_style_may_be_changed_and_still_go_with_it(self):
        wear = {"styles": ["anima-pencil"]}
        told = self.make(prompt="monochrome, a tram", settings=wear).result
        read = lambda: sheets.read(self.page, told["sheet"]).version().prompt
        self.assertEqual(read(), f"monochrome, a tram, {PENCIL}")
        self.make(sheet=told["sheet"], prompt="monochrome, a tram, sketch, charcoal", settings=wear)
        self.assertEqual(read(), "monochrome, a tram, sketch, charcoal")
        self.make(sheet=told["sheet"], prompt=read(), settings={"styles": []})
        self.assertEqual(read(), "monochrome, a tram, charcoal")

    def test_a_style_that_is_only_words_is_found_in_any_language_and_only_for_its_model(self):
        for language, words in ("en", "watercolour"), ("zh-Hans", "\u6c34\u5f69"):
            found = finding.find_things(self.call("chat", language), "style", words, model="anima")
            self.assertEqual((found.result["found"][0]["id"], found.next.given["settings"]), ("anima-watercolour", {"styles": [{"id": "anima-watercolour"}]}))
        self.assertEqual(finding.find_things(self.chat, "style", "watercolour", model="krea2").result["found"], [])
        with self.assertRaises(Trouble) as raised:
            acting.use_thing(self.page, "anima-watercolour", "put_away")
        self.assertEqual(raised.exception.code, "only_words")

    def test_a_style_for_another_model_stops_before_anything_is_drawn(self):
        with self.assertRaises(Trouble) as raised:
            self.make(settings={"styles": [self.id("rain"), self.id("fog")]})
        self.assertEqual((raised.exception.code, raised.exception.facts["needs"]), ("style_does_not_fit", "Krea 2"))
        self.start.assert_not_called()
        repair = raised.exception.repairs[0]
        self.assertTrue(operations.run(repair.do, repair.given, self.page)["ok"])
        self.assertEqual(len(sheets.read(self.page).version().settings["styles"]), 1)

    def test_a_style_that_is_gone_names_the_nearest_and_can_be_left_out(self):
        made_up.style(self.loras / "rainy in motion.safetensors", "krea2")
        with self.assertRaises(Trouble) as raised:
            self.make(settings={"styles": [{"name": "ink/rainy.safetensors"}]})
        self.assertIn("rain", raised.exception.facts["nearest"])
        self.assertNotIn("in motion", raised.exception.facts["nearest"], "the model of this card cannot wear it")
        self.assertTrue(operations.run("make", raised.exception.repairs[0].given, self.page)["ok"])

    def test_another_base_model_of_the_same_kind_takes_the_place_and_one_of_another_kind_does_not(self):
        made_up.base(self.painters / "mine.safetensors", "anima")
        made_up.base(self.painters / "krea.safetensors", "krea2")
        self.make(settings={"base": "mine.safetensors"})
        self.assertIn("mine.safetensors", [node["inputs"].get("unet_name") for node in self.start.call_args.args[1].values()])
        with self.assertRaises(Trouble) as raised:
            self.make(settings={"base": "krea.safetensors"})
        self.assertEqual(raised.exception.code, "base_does_not_fit")

    def test_a_base_model_of_ones_own_is_drawn_the_way_its_kind_wants(self):
        turbo, plain = (catalogue()["files"][file]["name"] for file in ("moss-turbo-int8", "moss-base-int8"))
        wanted = {turbo: ("ready", "moss-turbo"), plain: ("ready", "moss"), "my_moss.safetensors": ("same_kind", "moss"), "my_moss_turbo.safetensors": ("same_kind", "moss-turbo")}
        for name in wanted:
            made_up.base(self.painters / name, "moss")
        found, _ = order.bases(self.page, library(self.page), of_sheet(self.page, model="anima"), "", 5)
        self.assertEqual({base.thing.file.path.name: (base.way, base.choice) for base in found if base.thing.file.path.name in wanted}, wanted)

    def test_a_model_of_our_list_that_does_not_draw_is_no_base_for_a_sheet(self):
        turbo, edits = (catalogue()["files"][file]["name"] for file in ("moss-turbo-int8", "moss-sft-int8"))
        for name in (turbo, edits, "my_moss.safetensors"):
            made_up.base(self.painters / name, "moss")
        items = drawer.open_drawer(self.page, "base", model="anima").result["items"]
        self.assertEqual({Path(one["file"]).name: one["way"] for one in items if Path(one["file"]).name in (edits, "my_moss.safetensors")}, {edits: "nodes", "my_moss.safetensors": "same_kind"}, "it still lies in the drawer")
        heard = {one["id"] for one in finding.find_things(self.chat, "base", model="anima").result["found"]}
        self.assertEqual({Path(one["file"]).name for one in items if one["id"] in heard} & {edits, turbo, "my_moss.safetensors"}, {turbo, "my_moss.safetensors"})

    def test_the_drawers_open_for_every_card_and_each_of_its_models(self):
        """The menus ask for whatever card lies in hand, and stay empty without a word when the answer is a trouble."""
        self.make()
        for card in shelf.cards().values():
            for model in ("", *(choice.id for choice in card.choices)):
                for what in ("base", "style"):
                    with self.subTest(card=card.id, model=model, what=what):
                        hand = drawer.open_drawer(self.page, what, card=card.id, model=model).result["hand"]
                        self.assertIn(hand["choice"], {choice.id for choice in card.choices} if not model else {model})

    def test_wearing_is_no_setting_of_a_card_and_nonsense_is_said(self):
        self.assertNotIn("styles", {control.id for control in shelf.card("text_to_picture").controls})
        with self.assertRaises(Trouble) as raised:
            self.make(settings={"styles": [4]})
        self.assertEqual(raised.exception.code, "wrong_argument")

    def test_the_ai_finds_the_fitting_style_first_and_is_told_how_to_wear_it(self):
        answer = finding.find_things(self.chat, "style", words="r", model="anima")
        self.assertEqual((answer.result["found"][0]["name"], answer.result["found"][0]["fits"]), ("rain", "yes"))
        self.assertEqual(answer.next.given["settings"], {"styles": [{"id": self.id("rain")}]})
        found = finding.find_things(self.chat, "style", model="krea2").result["found"]
        self.assertEqual([(one["name"], one["fits"]) for one in found], [("fog", "yes"), ("rain", "no, made for Anima")])

    def test_the_ai_is_told_that_a_helper_file_is_no_style(self):
        self.style("reed controlnet")
        answer = finding.find_things(self.chat, "style", words="reed", model="anima")
        self.assertEqual([one["fits"] for one in answer.result["found"]], ["no, this is a helper file and no style"])
        self.assertIsNone(answer.next)

    def test_again_draws_with_the_same_words_and_styles(self):
        told = self.make(settings={"styles": [{"id": self.id("rain"), "strength": 0.6}], "seed": 7}).result
        made_up.picture(self.root / "output" / "a.png")
        sheets.change(self.page, told["sheet"], told["version"], state="done", picture="a.png")
        picture = drawers.drawer.open_drawer(self.page, "picture").result["items"][0]
        self.assertEqual(picture["says"], "a tram")
        for same in (False, True):
            again = acting.use_thing(self.page, picture["id"], "again", same=same).result
            version = sheets.read(self.page, again["sheet"]).version()
            self.assertEqual((again["sheet"], version.prompt, version.settings["styles"][0]["strength"], version.settings["seed"] == 7), (told["sheet"], "a tram, rnwndw", 0.6, same))


    def test_the_strength_of_the_one_style_is_turned_without_naming_it_and_tried_in_five(self):
        sheet = self.make(settings={"styles": [{"id": self.id("rain"), "strength": 0.7}]}).result["sheet"]
        chat = replace(self.page, door="chat")
        drawing.make(chat, sheet=sheet, settings={"strength": 0.4}, asked_for=["strength"])
        top = sheets.read(self.page, sheet).version()
        self.assertEqual((top.settings["styles"][0]["strength"], top.touched, top.prompt), (0.4, ("styles", "model"), "a tram, rnwndw"))
        with self.assertRaises(Trouble) as raised:
            drawing.make(chat, sheet=sheet, settings={"strength": 1})
        self.assertEqual((raised.exception.code, raised.exception.facts["held"]), ("person_holds", "LoRA strength rain 0.4"))
        with mock.patch.object(trying, "missing", return_value=[]):
            told = trying.try_values(chat, "strength", [0.2, 0.9], sheet).result
        graph = self.start.call_args.args[1]
        self.assertEqual(sorted(node["inputs"]["strength_model"] for node in graph.values() if node["class_type"] == "LoraLoaderModelOnly"), [0.2, 0.9])
        self.assertEqual((told["values"], sum(node["class_type"] == "UNETLoader" for node in graph.values())), ({"1": 0.2, "2": 0.9}, 1))

    def lay(self, name, notes=None):
        """The file as it lies there after it was fetched from our list, only small."""
        if not hasattr(self, "known"):
            self.known = {part: {id: dict(entry) for id, entry in entries.items()} for part, entries in catalogue().items()}
            patch = mock.patch.object(ours, "catalogue", lambda: self.known)
            patch.start()
            self.addCleanup(patch.stop)
        style = self.known["styles"][name]
        (its,) = (self.known["files"][file] for file in style["files"])
        path = self.style(its["name"].removesuffix(".safetensors"), style["base"], notes)
        its["bytes"] = path.stat().st_size
        return path

    def worn(self, name, **more):
        graphs = []
        for call in self.page, self.chat:
            family = self.known["styles"][name]["base"]
            thing = library(call).find(call, "style", self.known["files"][self.known["styles"][name]["files"][0]]["name"])
            drawing.make(call, "a tram", prompt="a tram", model=family, settings={"styles": [{"id": thing.file.id, **more}]}, written_by="An AI")
            graph = self.start.call_args.args[1]
            (one,) = (node["inputs"] for node in graph.values() if node["class_type"] == "LoraLoaderModelOnly" and node["inputs"]["lora_name"] != "moss_base_guide_r32.safetensors")
            graphs.append((one["strength_model"], json.dumps(graph, ensure_ascii=False)))
        return graphs

    def test_every_style_of_the_list_is_worn_with_its_words_and_its_strength(self):
        styles = [style for style in catalogue()["styles"].values() if style["files"]]
        guess = {"ss_tag_frequency": json.dumps({"a": {"guessed_word": 40}}), "ss_dataset_dirs": json.dumps({"a": {"img_count": 40}})}
        for style in styles:
            self.lay(style["id"], guess)
        self.assertGreater(len(styles), 20)
        for style in styles:
            for strength, graph in self.worn(style["id"]):
                self.assertEqual(strength, style["strength"], style["id"])
                self.assertIn(json.dumps(", ".join(filter(None, ("a tram", style["words"]))), ensure_ascii=False)[1:-1], graph, style["id"])
                self.assertNotIn("guessed_word", graph, style["id"])

    def test_a_style_of_the_list_has_its_name_and_below_it_what_it_looks_like(self):
        path = self.lay("moss-jewel-gouache")
        self.style("mine_too", "moss")
        for language in texts.LANGUAGES:
            page, chat = replace(self.page, language=language), replace(self.chat, language=language)
            looks = texts.say(language, "models.for.moss-jewel-gouache")
            items = {one["file"]: one for one in drawer.open_drawer(page, "style", model="moss").result["items"]}
            self.assertEqual((items[path.name]["name"], items[path.name]["good_for"], items["mine_too.safetensors"]["name"], items["mine_too.safetensors"]["good_for"]), ("Jewel Gouache", looks, "mine too", ""))
            about = drawer.about_thing(page, path.name).result
            self.assertEqual((about["name"], about["good_for"], about["file"]), ("Jewel Gouache", looks, path.name))
            for said in ("jewel", "gouache", looks, "moss-jewel-gouache"):
                self.assertIn(("Jewel Gouache", looks), [(one["name"], one.get("good_for")) for one in finding.find_things(chat, "style", words=said, model="moss").result["found"]], said)
        words = {one["name"]: one["good_for"] for one in drawer.open_drawer(replace(self.page, language="zh-Hans"), "style", model="anima").result["items"] if one["file"] == "anima-watercolour"}
        self.assertEqual(words, {"水彩": ""})

    def test_a_style_is_put_on_by_every_name_it_has(self):
        path = self.lay("moss-jewel-gouache")
        wanted = {"moss-jewel-gouache", "Jewel Gouache", "jewel gouache", path.name, path.stem, *(texts.say(language, "models.for.moss-jewel-gouache") for language in texts.LANGUAGES)}
        for call in self.page, self.chat:
            for name in wanted:
                for given in ({"name": name}, {"id": name}, name):
                    drawing.make(call, "a tram", prompt="a tram", model="moss", settings={"styles": [given]}, written_by="An AI")
                    self.assertEqual([one["name"] for one in sheets.read(self.page).version().settings["styles"]], [path.name], name)
        drawing.make(self.chat, "a tram", prompt="a tram", model="moss", settings={"styles": ["Jewel Gouache", path.name]}, written_by="An AI")
        self.assertEqual(len(sheets.read(self.page).version().settings["styles"]), 1)

    def test_of_two_with_one_name_the_model_gets_its_own(self):
        lying = {model: self.lay(f"{model}-spot-manga").name for model in ("anima", "moss")}
        for model, file in lying.items():
            for name in ("Spot Manga Ink", texts.say("ja", "models.for.moss-spot-manga")):
                drawing.make(self.chat, "a tram", prompt="a tram", model=model, settings={"styles": [name]}, written_by="An AI")
                self.assertEqual(sheets.read(self.page).version().settings["styles"][0]["name"], file)

    def test_whoever_is_told_of_a_sheet_reads_the_name_and_the_file_name_nowhere(self):
        path = self.lay("moss-jewel-gouache")
        told = drawing.make(self.page, "a tram", model="moss", settings={"styles": [{"name": path.name, "strength": 0.4}]}).result
        paper = sheets.read(self.page, told["sheet"])
        self.assertIn("style Jewel Gouache 0.4", sheets.settings_of(paper.version()))
        self.assertEqual(self.do_page("knobs_of", sheet=paper.id)["knobs"][0]["title"], "Jewel Gouache")
        self.do_page("turn_by_hand", sheet=paper.id, settings={"styles": [{"name": path.name, "strength": 0.6}]})
        now = sheets.read(self.page, paper.id).version()
        self.assertIn("Jewel Gouache 0.6", turned.line(now.turned))
        self.assertNotIn(path.stem, turned.line(now.turned) + sheets.settings_of(now))
        with self.assertRaises(Trouble) as raised:
            drawing.make(self.chat, sheet=paper.id, settings={"styles": [{"name": "Jewel Gouache", "strength": 1}]})
        self.assertIn("Jewel Gouache 0.6", raised.exception.facts["held"])

    def test_the_persons_name_goes_before_ours_and_ours_before_that_of_the_file(self):
        path = self.lay("moss-jewel-gouache", {"modelspec.title": "Editorial Thing"})
        path.with_suffix(".json").write_text(json.dumps({"model_name": "From a page"}))
        library(self.page).look_again()
        looks = self.page.say("models.for.moss-jewel-gouache")
        told = lambda: next((one["name"], one["good_for"]) for one in drawer.open_drawer(self.page, "style", model="moss").result["items"] if one["file"] == path.name)
        self.assertEqual(told(), ("Jewel Gouache", looks))
        own.name_thing(self.page, path.name, "Sunday paint", 0.5)
        self.assertEqual(told(), ("Sunday paint", looks))
        for name in ("Sunday paint", "sunday PAINT", "moss-jewel-gouache", "Jewel Gouache", looks, path.name, path.stem):
            sheet = drawing.make(self.chat, "a tram", prompt="a tram", model="moss", settings={"styles": [{"name": name}]}, written_by="An AI").result["sheet"]
            (style,) = sheets.read(self.page, sheet).version().settings["styles"]
            self.assertEqual((style["name"], style["strength"]), (path.name, 0.5), name)
        self.assertIn("style Sunday paint 0.5", sheets.settings_of(sheets.read(self.page, sheet).version()))
        self.assertEqual(sharing._public_name(self.page, "style", path.name), "Jewel Gouache", "a copy for others does not hold the person's own word")
        thing = library(self.page).find(self.page, "style", "Sunday paint")
        acting.use_thing(self.page, thing.file.id, "put_away", anyway=True)
        self.assertEqual(drawer.list_put_away(self.page).result["items"][0]["name"], "Sunday paint")
        with self.assertRaises(Trouble) as raised:
            drawing.make(self.page, sheet=sheet, settings={"styles": [{"name": path.name}]})
        self.assertEqual(raised.exception.facts["style"], "Sunday paint")

    def test_a_name_of_the_persons_own_stays_out_of_a_copy(self):
        path = self.style("rain", notes={})
        own.name_thing(self.page, path.name, "for Anna")
        self.assertEqual(sharing._public_name(self.page, "style", path.name), "")
        self.assertIn("for Anna", turned.style_called(path.name))

    def test_the_strength_of_a_style_is_tried_by_its_name(self):
        path = self.lay("moss-jewel-gouache")
        self.style("mine", "moss")
        sheet = drawing.make(self.chat, "a tram", prompt="a tram", model="moss", settings={"styles": ["mine", "Jewel Gouache"]}, written_by="An AI").result["sheet"]
        with mock.patch.object(trying, "missing", return_value=[]):
            trying.try_values(self.chat, "strength", [0.2, 0.9], sheet, style="Jewel Gouache")
        tried = {node["inputs"]["lora_name"]: {node["inputs"]["strength_model"]} for node in self.start.call_args.args[1].values() if node["class_type"] == "LoraLoaderModelOnly" and node["inputs"]["strength_model"] in (0.2, 0.9)}
        self.assertEqual({*tried}, {path.name})

    def test_a_style_that_went_away_keeps_its_name(self):
        path = self.lay("moss-jewel-gouache")
        sheet = drawing.make(self.page, "a tram", model="moss", settings={"styles": [{"name": path.name}]}).result["sheet"]
        thing = library(self.page).find(self.page, "style", path.name)
        with self.assertRaises(Trouble) as raised:
            acting.use_thing(self.page, thing.file.id, "put_away")
        self.assertEqual(raised.exception.facts["name"], "Jewel Gouache")
        self.assertEqual(acting.use_thing(self.page, thing.file.id, "put_away", anyway=True).result["name"], "Jewel Gouache")
        self.assertEqual(drawer.list_put_away(self.page).result["items"][0]["name"], "Jewel Gouache")
        with self.assertRaises(Trouble) as raised:
            drawing.make(self.page, sheet=sheet, settings={"styles": [{"name": path.name}]})
        self.assertEqual((raised.exception.code, raised.exception.facts["style"]), ("style_gone", "Jewel Gouache"))

    def test_a_file_of_the_same_name_and_another_size_is_the_persons_own(self):
        path = self.lay("moss-jewel-gouache")
        self.known["files"]["moss-jewel-gouache"]["bytes"] += 1
        library(self.page).look_again()
        (item,) = (one for one in drawer.open_drawer(self.page, "style", model="moss").result["items"] if one["file"] == path.name)
        self.assertEqual((item["name"], item["good_for"]), (path.stem.replace("_", " "), ""))
        sheet = drawing.make(self.page, "a tram", model="moss", settings={"styles": [{"name": path.name}]}).result["sheet"]
        self.assertIn(path.stem, sheets.settings_of(sheets.read(self.page, sheet).version()))

    def do_page(self, name, **given):
        answer = operations.run(name, given, self.page)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def test_the_person_and_a_note_beside_the_file_go_before_the_list(self):
        path = self.lay("moss-jewel-gouache")
        self.assertEqual({strength for strength, _ in self.worn("moss-jewel-gouache", strength=0.35)}, {0.35})
        path.with_suffix(".json").write_text(json.dumps({"activation text": "my own word", "preferred weight": 0.6}))
        library(self.page).look_again()
        for strength, graph in self.worn("moss-jewel-gouache"):
            self.assertEqual((strength, "my own word" in graph, "@jewelgouache" in graph), (0.6, True, False))

    def test_a_file_that_only_has_the_name_is_somebodys_own(self):
        self.lay("moss-jewel-gouache")
        self.known["files"]["moss-jewel-gouache"]["bytes"] += 1
        for strength, graph in self.worn("moss-jewel-gouache"):
            self.assertEqual((strength, "@jewelgouache" in graph), (1.0, False))


class Drawer(Shelf):
    def test_what_the_sheet_wears_comes_first_then_what_fits_then_the_rest(self):
        made_up.base(self.painters / "anima-turbo-v1.2b.safetensors", "anima")
        for name, family in ("a", "krea2"), ("b", "anima"), ("c", "anima"):
            self.style(name, family)
        self.look("style")
        found = drawer.open_drawer(self.page, "style", model="anima", worn=["c.safetensors"]).result
        words = [(thing.title, False, "fits", "Anima") for thing in word_styles(self.page)]
        self.assertEqual([(one["name"], one["worn"], one["state"], one["needs"]) for one in found["items"]], [("c", True, "fits", "Anima"), ("b", False, "fits", "Anima"), *words, ("a", False, "other", "Krea 2")])
        self.assertEqual({one["state"] for one in drawer.open_drawer(self.page, "style", model="-").result["items"]}, {"unsure"})

    def test_files_are_opened_several_at_once(self):
        import threading

        for number in range(8):
            self.style(f"style {number}")
        together, real = threading.Barrier(2), facts.read

        def read(file):
            together.wait(30)
            return real(file)

        with mock.patch.object(facts, "read", read):
            self.look("style")
        self.assertFalse(together.broken)
        self.assertEqual(drawer.open_drawer(self.page, "style").result["unread"], 0)

    def test_twelve_hundred_styles_are_there_at_once_the_second_time(self):
        for number in range(1200):
            self.style(f"set{number % 30}/style {number}")
        drawer.open_drawer(self.page, "style")
        self.look("style")
        drawers.finding.library(self.page).look_again()
        with mock.patch.object(facts.header, "read", side_effect=AssertionError("read again")) as read:
            found = drawer.open_drawer(self.page, "style").result
        read.assert_not_called()
        self.assertEqual((len(found["items"]), found["total"], found["unread"]), (60, 1200 + len(word_styles(self.page)), 0))


class ForAnyone(Pictures):
    def swap(self, nodes, links, **more):
        self.comfy.get.side_effect = lambda path: {"UNETLoader": {"python_module": "nodes"}, "Odd": {"python_module": "custom_nodes.odd-pack"}}
        document = {"last_node_id": 9, "last_link_id": 9, "nodes": nodes, "links": links, **more}
        return for_anyone.for_anyone(self.page, document).result

    def node(self, id, kind, values, inputs=(), outputs=()):
        return {"id": id, "type": kind, "pos": [0, 0], "size": [200, 100], "inputs": [{"name": name, "type": "*", "link": link} for name, link in inputs], "outputs": [{"name": str(n), "type": "*", "links": links} for n, links in enumerate(outputs)], "widgets_values": values}

    def test_our_nodes_become_core_nodes_and_every_wire_still_leads_somewhere(self):
        made_up.base(self.painters / "mine.safetensors", "anima")
        self.style("rain", notes={"modelspec.trigger_phrase": "rnwndw"})
        self.look("style")
        nodes = [
            self.node(1, "UnderlightBase", ["mine.safetensors"], outputs=([1], [2], [3])),
            self.node(2, "UnderlightStyle", ["rain.safetensors", 0.8], inputs=(("model", 1), ("clip", 2)), outputs=([4], [5], [6])),
            self.node(3, "Odd", [], inputs=(("model", 4), ("clip", 5), ("vae", 3), ("text", 6))),
        ]
        told = self.swap(nodes, [[1, 1, 0, 2, 0, "MODEL"], [2, 1, 1, 2, 1, "CLIP"], [3, 1, 2, 3, 2, "VAE"], [4, 2, 0, 3, 0, "MODEL"], [5, 2, 1, 3, 1, "CLIP"], [6, 2, 2, 3, 3, "STRING"]])
        document = told["document"]
        by_id = {node["id"]: node for node in document["nodes"]}
        self.assertEqual(sorted(node["type"] for node in by_id.values()), ["CLIPLoader", "LoraLoader", "Odd", "PrimitiveStringMultiline", "UNETLoader", "VAELoader"])
        self.assertEqual((told["swapped"], told["packs"], len(by_id)), (2, ["odd-pack"], 6))
        for id, source, out, target, port, _ in document["links"]:
            self.assertIn(id, by_id[source]["outputs"][out]["links"])
            self.assertEqual(by_id[target]["inputs"][port]["link"], id)
        leads = {id: by_id[source]["type"] for id, source, *_ in document["links"]}
        self.assertEqual(leads, {1: "UNETLoader", 2: "CLIPLoader", 3: "VAELoader", 4: "LoraLoader", 5: "LoraLoader", 6: "PrimitiveStringMultiline"})
        self.assertEqual(document["last_node_id"], max(by_id))
        added = [node for node in document["nodes"] if node["id"] > 3]
        self.assertEqual(len(added), 3)
        for one in added:
            for other in document["nodes"]:
                if other is not one:
                    self.assertGreaterEqual(abs(one["pos"][1] - other["pos"][1]), 100, (one["type"], other["type"]))

    def test_a_node_that_only_hands_on_words_is_left_out(self):
        nodes = [self.node(1, "PrimitiveStringMultiline", ["a tram"], outputs=([1],)), self.node(2, "UnderlightWords", [], inputs=(("words", 1),), outputs=([2, 3],)), self.node(3, "UNETLoader", [], inputs=(("a", 2), ("b", 3)))]
        told = self.swap(nodes, [[1, 1, 0, 2, 0, "STRING"], [2, 2, 0, 3, 0, "STRING"], [3, 2, 0, 3, 1, "STRING"]])["document"]
        self.assertEqual([node["id"] for node in told["nodes"]], [1, 3])
        self.assertEqual((told["links"], told["nodes"][0]["outputs"][0]["links"]), ([[2, 1, 0, 3, 0, "STRING"], [3, 1, 0, 3, 1, "STRING"]], [2, 3]))

    def test_ours_is_named_as_people_find_it_and_a_plain_picture_needs_nobody(self):
        self.comfy.get.side_effect = lambda path: {"KSampler": {"python_module": "nodes"}, "UnderlightRings": {"python_module": "custom_nodes.some-folder"}}
        needs = lambda *kinds: for_anyone.for_anyone(self.page, {"nodes": [self.node(id, kind, []) for id, kind in enumerate(kinds, 1)], "links": []}).result["packs"]
        self.assertEqual((needs("KSampler"), needs("KSampler", "UnderlightRings")), ([], ["Underlight Sketchiii"]))

    def test_a_node_inside_a_card_is_changed_too(self):
        picture, _ = self.drawn()
        inner = {"id": "s", "nodes": [self.node(4, "UnderlightPicture", [picture.file], outputs=([7], [], [8]))], "links": [{"id": 7, "origin_id": 4, "origin_slot": 0, "target_id": -20, "target_slot": 0}, {"id": 8, "origin_id": 4, "origin_slot": 2, "target_id": -20, "target_slot": 1}], "state": {"lastNodeId": 4, "lastLinkId": 8}}
        told = self.swap([self.node(1, "s", [])], [], definitions={"subgraphs": [inner]})
        load, words = told["document"]["definitions"]["subgraphs"][0]["nodes"]
        self.assertEqual((load["type"], load["widgets_values"][0], words["widgets_values"]), ("LoadImage", "Underlight/a.png [output]", ["a tram in the rain"]))
        self.assertEqual(told["document"]["definitions"]["subgraphs"][0]["links"][1]["origin_id"], words["id"])
        self.assertEqual(told["packs"], [])


class Shape(Shelf):
    def test_an_ai_sees_two_operations_of_ours(self):
        ours = {name for name, op in operations._known.items() if op.function.__module__.startswith("underlight.drawers") and "chat" in op.doors}
        self.assertEqual(ours, {"find_things", "use_thing"})

    def test_the_pack_loads_without_comfyui(self):
        done = subprocess.run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, {str(Path(__file__).parents[2])!r}); import underlight.hub, underlight.drawers; sys.exit(any(name.startswith('comfy') or name == 'torch' for name in sys.modules))"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_seam_is_empty_without_a_wardrobe(self):
        with mock.patch.object(wearing, "_wardrobe", None):
            self.assertEqual(wearing.put_on({"a": 1}, {"styles": [1]}), {"a": 1})
        self.assertIsInstance(wearing._wardrobe, worn.Wardrobe)
