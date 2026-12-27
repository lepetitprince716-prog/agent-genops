import json
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from underlight import canvas
from underlight.cards import drawing, from_editor, holding, laying, on_the_canvas, pretend, shelf, takes, timing, turning
from underlight.cards.pretend import with_cards
from underlight.desk import drawing as _  # noqa: F401  the page draws with it
from underlight.hub import jobs, operations, places, settings, sheets, texts
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.machine import Computer, Unknown
from underlight.models import catalogue, choosing, files

CAPTURED = Path(__file__).parent / "captured"
CARD = shelf.card("text_to_picture")
TURNED = {
    "anima": {"width", "height", "cfg", "steps", "sampler", "scheduler", "shift"}, "moss-turbo": {"width", "height", "cfg", "steps", "sampler"},
    "moss": {"width", "height"}, "krea2": {"width", "height", "steps"},
}
MODEL_FILES = ("unet_name", "clip_name", "vae_name", "lora_name")


class Graphs(unittest.TestCase):
    def every(self):
        return [(choice.id, choice) for choice in CARD.choices]

    def test_every_value_a_person_sets_reaches_the_graph(self):
        for name, step in self.every():
            graph = CARD.graph(step, {"prompt": "a red kite", "seed": 7, "shape": "tall"})
            said = [value for node in graph.values() for value in node["inputs"].values() if not isinstance(value, list)]
            for value in ("a red kite", 7, *CARD.settings({"shape": "tall", "seed": 7}, step).values()):
                self.assertIn(value, said, name)

    def test_the_sheet_one_writes_on_is_the_one_that_draws(self):
        for name, step in self.every():
            recipe = CARD.recipe(step)
            (writes,) = [card for card in recipe["cards"].values() if any(shown["control"] == "prompt" for shown in card.get("show", ()))]
            self.assertEqual(writes["show"][0]["control"], "prompt", name)
            self.assertIn(recipe["bind"]["seed"][0].split(".")[0], writes["parts"], name)

    def test_the_graph_loads_the_files_that_get_ready_downloads(self):
        for name, step in self.every():
            files = {catalogue()["files"][file]["name"] for file in catalogue()["bundles"][step.model]["files"]}
            loaded = {value for node in CARD.graph(step, {}).values() for port, value in node["inputs"].items() if port in MODEL_FILES}
            self.assertEqual(loaded, files, name)

    def test_a_card_has_five_controls_at_most_with_the_words_and_the_kind(self):
        for name, step in self.every():
            self.assertLessEqual(len([control for control in CARD.controls if control.is_for(step)]) + 2, 5, name)

    def test_a_word_of_earlier_days_still_means_its_values_where_it_had_any(self):
        card = pretend.moss_with_dials()
        old = replace(card.choice("moss"), once={"pace": {"quick": {"steps": 10}, "careful": {"steps": 15}}})
        self.assertEqual([card.settings({"pace": pace}, old)["steps"] for pace in ("quick", "careful")], [10, 15])
        for model in ("anima", "moss-turbo", "moss"):
            self.assertEqual(CARD.settings({"pace": "quick"}, CARD.choice(model)), CARD.settings({}, CARD.choice(model)))

    def test_what_should_not_be_there_is_asked_for_only_where_it_is_read(self):
        step = CARD.choice("moss-turbo")
        for cfg, shown in ((1, False), (1.5, True)):
            settings = CARD.settings({"cfg": cfg, "negative": "hats"}, step)
            self.assertEqual(CARD.graph(step, settings)["nothing"]["inputs"]["text"], "hats")
            show = laying._laid_out(CARD, step, None, settings)["cards"]["draw"]["show"]
            self.assertEqual("negative" in [each["control"] for each in show], shown, cfg)
        self.assertNotIn("negative", CARD.settings({"negative": ""}, step))
        for name in ("anima", "moss", "krea2"):
            with self.assertRaises(Trouble) as caught:
                CARD.settings({"negative": "hats"}, CARD.choice(name))
            self.assertEqual(caught.exception.code, "dial_not_here")


class Names(unittest.TestCase):
    def test_every_setting_of_our_nodes_on_a_sheet_has_a_word_in_the_language_of_the_reader(self):
        pack = Path(shelf.__file__).parents[1]
        known = {kind: entry for path in pack.glob("*/captured/object_info.json") for kind, entry in json.loads(path.read_text(encoding="utf-8")).items()}
        locales = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in pack.glob("locales/*/nodeDefs.json")}
        self.assertEqual(set(locales), {"zh", "zh-TW", "ja", "ko"})
        for path in sorted(pack.glob("cards/*/graphs/*.json")):
            graph = json.loads(path.read_text(encoding="utf-8"))
            if not {node["class_type"] for name, node in graph.items() if name != "_sheet"} <= known.keys():
                continue
            document = canvas.sheet(graph, known, str)
            for node in [*document["nodes"], *(node for each in document["definitions"]["subgraphs"] for node in each["nodes"])]:
                bare = [slot["name"] for slot in node["inputs"] if "widget" in slot and "label" not in slot] if node["type"].startswith("Underlight") else []
                for language, words in locales.items():
                    self.assertEqual([name for name in bare if name not in words.get(node["type"], {}).get("inputs", {})], [], (path.stem, node["type"], language))


class Shelf(unittest.TestCase):
    OURS = [card for card in shelf.lying() if card.folder.parent == Path(shelf.__file__).parent]

    def test_a_value_that_is_not_here_stands_in_quotation_marks(self):
        """A value may be several words, such as "what changed", and would read as part of the sentence."""
        for file in sorted((Path(__file__).parent / "texts").glob("*.json")):
            self.assertRegex(json.loads(file.read_text(encoding="utf-8"))["cards.not_here"], "[“‘「]{given}[”’」]", file.name)

    def test_every_card_has_a_name_and_a_sentence_in_every_language(self):
        for card in self.OURS:
            for language in texts.LANGUAGES:
                known = texts.load(language)
                name, line = known[f"card.{card.id}.name"], known.get(f"card.{card.id}.line", "")
                self.assertTrue(name and line, f"{card.id} {language}")
                self.assertLessEqual(len(name), 16, f"{card.id} {language}")
                self.assertLessEqual(len(line), 70, f"{card.id} {language}")
                if language != "en":
                    self.assertNotEqual(line, texts.load("en")[f"card.{card.id}.line"], f"{card.id} {language}")

    NOT_DRAWN_YET: set[str] = set()
    """Cards that wait for a picture of their own. A name leaves this list with its picture."""

    def test_every_value_that_can_be_turned_has_a_name_in_every_language(self):
        """The page looks in these places, and the heading over five pictures of one value is such a name."""
        for language in texts.LANGUAGES:
            known = texts.load(language)
            for card in (card for card in self.OURS if getattr(card, "choices", ())):
                for name in {*(dial.id for choice in card.choices for dial in choice.dials), *(control.id for control in card.controls)}:
                    keys = (f"cards.dial.{name}", f"card.{card.id}.knob.{name}", f"card.{card.id}.{name}")
                    self.assertTrue(any(key in known for key in keys), (language, card.id, name))

    def test_every_card_shows_what_it_made_and_of_what(self):
        own = self.OURS[0].folder.parents[1] / "desk" / "own"
        self.assertEqual({card.id for card in self.OURS if "to" not in card.pictures()}, {id for id in self.NOT_DRAWN_YET if shelf.there(id)})
        for folder in [*(card.folder for card in self.OURS if card.id not in self.NOT_DRAWN_YET), own]:
            card = next((card for card in self.OURS if card.id == folder.name), None)
            self.assertTrue((folder / "from.webp").is_file() or f"card.{card.id}.example" in texts.load("en"), folder.name)
            chosen = next((len(control.options) for control in card.own_controls() if control.kind == "choice"), len(card.choices)) if isinstance(card, shelf.Card) else 0
            for path in folder.glob("*.webp"):
                with Image.open(path) as image:
                    which, _, language = path.stem.partition(".")
                    self.assertEqual((image.format, image.size, getattr(image, "n_frames", 1) > 1), ("WEBP", {"moves": (480, 360), "samples": (240 * chosen, 240)}.get(which, (720, 540)), which == "moves"), path)
                self.assertIn(which, shelf.PICTURES, path)
                self.assertIn(language, ("", *texts.LANGUAGES), path)

    def test_no_two_cards_have_one_name_or_one_place(self):
        for language in texts.LANGUAGES:
            names = [texts.load(language)[f"card.{card.id}.name"] for card in self.OURS]
            self.assertEqual(len({*names}), len(names), language)
        self.assertEqual(len({(card.envelope, card.place) for card in self.OURS}), len(self.OURS))

    def test_a_card_from_before_the_seven_envelopes_lies_with_the_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "card.json")
            path.write_text(json.dumps({"id": "old", "envelope": "edit", "takes": {}, "gives": "picture", "controls": [], "choices": []}), encoding="utf-8")
            card = shelf._read(path)
        self.assertEqual((card.envelope, card.wishes, card.pictures()), ("change", {}, []))


class GoingOn(unittest.TestCase):
    def test_a_model_that_only_one_card_of_the_sheet_has_means_that_card(self):
        first = sheets.Version("v1", "text_to_picture", "anima")
        paper = sheets.Sheet("s", "a fox", "v2", (first, replace(first, id="v2", card="change_by_words", choice="klein-4b", source="v1")))
        its = next(choice.id for choice in shelf.cards()["change_by_words"].choices if all(choice.id != other.id for other in shelf.cards()["text_to_picture"].choices))
        self.assertEqual(holding.card_of(paper, True), "text_to_picture")
        self.assertEqual(holding.card_of(paper, True, its), "change_by_words")
        self.assertEqual(holding.card_of(paper, True, "anima"), "text_to_picture")


class Writing(unittest.TestCase):
    def test_every_choice_tells_how_to_write_for_it_shortly(self):
        for choice in CARD.choices:
            self.assertTrue(12 <= len(choice.advice.splitlines()) <= 30, f"{choice.id}: {len(choice.advice.splitlines())} lines")


def hands_off():
    """A turned value draws a little later. What still waits or works would write into a folder that is going."""
    while turning._soon:
        _, timer = turning._soon.popitem()
        timer.cancel()
        timer.join()
    for late in [one for one in threading.enumerate() if one.name == "underlight at once"]:
        late.join()


class Desk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(hands_off)
        self.root = Path(folder.name)
        self.comfy = pretend.comfy("cuda:0 NVIDIA GeForce RTX 5080 : cudaMallocAsync")
        started = mock.patch.object(jobs, "start")
        self.started = started.start()
        self.addCleanup(started.stop)
        for look, seen in (("missing", []), ("elsewhere", {})):  # never at the models of the computer that runs the tests
            there = mock.patch.object(drawing, look, return_value=seen)
            there.start()
            self.addCleanup(there.stop)
        pretend.one_at_a_time(self.call("page"))

    def call(self, door):
        root = self.root
        return Call("en", door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)


class Listing(Desk):
    @with_cards("light", "lettering")
    def test_only_a_card_that_has_words_for_a_model_asks_for_them(self):
        said = {card: drawing.list_cards(self.call("chat"), card).next.say for card in ("text_to_picture", "light", "lettering")}
        self.assertIn("Write the words", said["text_to_picture"])
        self.assertEqual({"Write the words" in said[card] for card in ("light", "lettering")}, {False})

    def test_a_short_list_names_what_each_card_gives(self):
        found = drawing.list_cards(self.call("chat")).result["cards"]
        self.assertEqual(found[0], {"id": "text_to_picture", "envelope": "draw", "name": "Text to image", "line": "Write a line, get the picture."})


class Making(Desk):
    def test_an_ai_that_sends_no_words_gets_the_writing_card_and_nothing_is_drawn(self):
        for door in ("chat", "shell"):
            answer = drawing.make(self.call(door), "a cat", model="moss")
            self.assertIn("MOSS-Image", answer.result["writing"])
            self.assertEqual((answer.next.do, answer.next.given["idea"], answer.next.given["model"]), ("make", "a cat", "moss"))
        self.started.assert_not_called()
        self.assertEqual(sheets.recent(self.call("chat")), [])

    def test_an_ai_writes_the_english_itself(self):
        with self.assertRaises(Trouble) as caught:
            drawing.make(self.call("chat"), "雨夜的橘猫", prompt="雨夜的橘猫", model="anima")
        self.assertEqual((caught.exception.code, caught.exception.repairs), ("words_not_read", ()))
        self.started.assert_not_called()

    def test_foreign_letters_to_be_drawn_on_a_sign_are_no_foreign_words(self):
        drawing.make(self.call("chat"), "x", prompt='a bookshop, the sign reads "夜航书店"', model="anima")
        self.started.assert_called_once()

    def test_a_drawing_and_a_photograph_run_different_graphs(self):
        for model in ("anima", "moss-turbo", "moss", "krea2"):
            drawing.make(self.call("page"), "a cat", model=model)
        loaded = {next(n["inputs"]["unet_name"] for n in c.args[1].values() if "unet_name" in n["inputs"]) for c in self.started.call_args_list}
        self.assertEqual(len(loaded), 4)

    def test_a_model_kept_in_a_subfolder_is_loaded_from_there(self):
        name = "anima-turbo-v1.2b.safetensors"
        with mock.patch("underlight.models.folders.names_in_comfy", return_value={name: f"mine/{name}"}):
            drawing.make(self.call("page"), "a cat", model="anima")
        self.assertIn(f"mine/{name}", [value for node in self.started.call_args.args[1].values() for value in node["inputs"].values()])

    def test_a_chinese_idea_goes_to_a_model_that_is_here_and_reads_it(self):
        made = drawing.make(self.call("page"), "雨夜的橘猫").result
        self.assertEqual(sheets.read(self.call("page"), made["sheet"]).version().choice, "moss-turbo")
        with mock.patch.object(drawing, "missing", side_effect=lambda call, model: [{"name": "big", "bytes": 1}] if model == "moss-turbo" else []):
            made = drawing.make(self.call("page"), "雨夜的橘猫").result
        self.assertEqual(sheets.read(self.call("page"), made["sheet"]).version().choice, "moss", "nobody loads the fast one who has the other")
        with mock.patch.object(drawing, "missing", side_effect=lambda call, model: [] if model == "anima-turbo" else [{"name": "big", "bytes": 1}]):
            made = drawing.make(self.call("page"), "雨夜的橘猫").result
        self.assertEqual(sheets.read(self.call("page"), made["sheet"]).version().choice, "anima")

    def test_nobody_is_asked_to_download_what_does_not_run_here(self):
        absent = [max(files("krea2-turbo"), key=lambda file: file["bytes"])]
        for size, code, repairs in ((8, "model_too_large", ["make"]), (0, "model_too_large", []), (16, "model_missing", ["get_ready"]), (None, "model_missing", ["get_ready"])):
            with mock.patch.object(drawing, "missing", return_value=absent), mock.patch.object(drawing, "elsewhere", return_value={}), mock.patch("underlight.models.choosing.computer", lambda: Computer("a card", size, 16 if size == 8 else 64)), self.assertRaises(Trouble) as caught:
                drawing.make(self.call("page"), "a cat", model="krea2")
            self.assertEqual((caught.exception.code, [repair.do for repair in caught.exception.repairs]), (code, repairs), size)
        self.assertEqual(sheets.recent(self.call("page")), [])

    def test_a_model_that_came_in_part_is_not_called_missing(self):
        absent = [{"name": "big", "bytes": 26_000_000_000}]
        with mock.patch.object(drawing, "missing", return_value=absent), mock.patch.object(drawing, "half_there", return_value=(12_000_000_000, 26_000_000_000)), mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)), self.assertRaises(Trouble) as caught:
            drawing.make(self.call("page"), "a cat", model="krea2")
        told = caught.exception.told("en")
        self.assertEqual((told["code"], told["repairs"][0]["do"], told["repairs"][0]["with"]), ("model_half_here", "get_ready", {"model": "krea2-turbo"}))
        self.assertIn("12.0 GB of 26.0 GB", told["say"])
        self.assertNotIn("arrived", told["say"], "it may have been whole yesterday")

    def test_who_has_only_one_of_the_two_moss_models_is_never_stuck(self):
        call = self.call("page")

        def with_only(here):
            only = lambda call, model, known=None: [] if model == here else [{"name": model, "bytes": 1}]
            return mock.patch.object(drawing, "missing", side_effect=only), mock.patch.object(choosing, "missing", side_effect=only)

        for patch in (*with_only("moss"), mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64))):
            patch.start()
            self.addCleanup(patch.stop)
        self.assertEqual(sheets.read(call, drawing.make(call, "a cat", model="moss").result["sheet"]).version().choice, "moss")
        with self.assertRaises(Trouble) as caught:
            drawing.make(call, "a cat", model="moss-turbo", settings={"sampler": "er_sde", "cfg": 1.5, "negative": "hats"})
        self.assertEqual([repair.do for repair in caught.exception.repairs], ["get_ready", "make"])
        made = drawing.make(call, **caught.exception.repairs[1].given).result
        self.assertEqual(sheets.read(call, made["sheet"]).version().choice, "moss")
        settings.change(call, "models", standing_in={"moss-turbo": "moss"})
        made = drawing.make(call, "a cat", model="moss-turbo", settings={"sampler": "er_sde"}).result
        self.assertEqual((sheets.read(call, made["sheet"]).version().choice, made["drawn_with"]), ("moss", "moss, because moss-turbo is not on this computer"))

    def test_the_other_moss_is_offered_when_it_only_lacks_a_small_file(self):
        lacks = {"moss-turbo": 2, "moss": 1}
        with mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)), mock.patch.object(drawing, "missing", side_effect=lambda call, model: [{"name": "a", "bytes": 1}] * lacks[model]), self.assertRaises(Trouble) as caught:
            drawing.make(self.call("page"), "a cat", model="moss-turbo")
        self.assertEqual([(repair.do, repair.given["model"]) for repair in caught.exception.repairs], [("get_ready", "moss-turbo"), ("make", "moss")])

    def test_whole_numbers_stay_whole(self):
        number = shelf.Control("seed", "number", low=0, high=16777215, step=1)
        self.assertEqual([repr(shelf._fitting(number, given)) for given in (4343871, "4343871", 4343871.0, 99999999, 0.5)], ["4343871", "4343871", "4343871", "16777215", "0.5"])

    @with_cards("circle_it")
    def test_a_changed_place_is_not_lost_without_a_word(self):
        page, chat = self.call("page"), self.call("chat")
        for written in ({}, {"prompt": "1girl, a cat, red coat", "written_by": "Claude"}):
            paper = drawing.make(page, "a cat", model="anima", **written).result["sheet"]
            sheets.change(page, paper, "v1", state="done", picture="a.png", width=64, height=64)
            sheets.add(page, paper, card="circle_it", choice="klein", idea="a yellow umbrella", prompt="a yellow umbrella", settings={"steps": 4}, source="v1", state="done", picture="b.png", width=64, height=64)
            begun = self.started.call_count
            for call, do in ((page, "draw"), (chat, "make")):
                given = {"card": "text_to_picture", "sheet": paper, "settings": {"cfg": 2}, **({"idea": "a cat"} if do == "draw" else {})}
                answer = operations.run(do, given, call)
                self.assertEqual((answer.get("trouble", {}).get("code"), self.started.call_count), ("change_would_go", begun))
            again = answer["trouble"]["repairs"][0]
            made = drawing.make(chat, **again["with"]).result
            self.assertEqual((again["do"], sheets.read(page, paper).version(made["version"]).settings["cfg"]), ("make", 2))
            sheets.change(page, paper, made["version"], state="done", picture="c.png", width=64, height=64)

    def test_a_bare_idea_is_led_in_and_the_words_of_an_ai_are_not(self):
        for prompt, sent in {"": "safe, a cat, no humans", "1girl, a cat": "1girl, a cat"}.items():
            made = drawing.make(self.call("page"), "a cat", prompt=prompt, model="anima").result
            self.assertEqual(sheets.read(self.call("page"), made["sheet"]).version().prompt, sent)


class Older(Desk):
    def test_a_comfyui_without_a_node_of_the_card_says_so_and_nothing_is_begun(self):
        call = self.call("page")
        known = call.running().get.side_effect
        (self.root / "comfyui_version.py").write_text('__version__ = "0.45.0"')
        call.running().get.side_effect = lambda path: {} if path.endswith("/ConditioningZeroOut") else known(path)
        with mock.patch.object(drawing, "missing", return_value=[]), self.assertRaises(Trouble) as caught:
            drawing.make(call, "a cat", model="krea2")
        self.assertEqual((caught.exception.code, caught.exception.facts), ("comfyui_lacks", {"node": "ConditioningZeroOut", "version": "0.45.0"}))
        self.assertEqual(sheets.recent(call), [])

    @with_cards("give_it_bones")
    def test_a_step_that_needs_a_pack_says_which_and_how_large_before_it_is_fetched(self):
        call = self.call("page")
        known = call.running().get.side_effect
        call.running().get.side_effect = lambda path: {} if path.endswith("/SkinTokensGenerator") else known(path)
        graph = json.loads((Path(drawing.__file__).parent / "give_it_bones" / "graphs" / "skintokens.json").read_text("utf-8"))
        with self.assertRaises(Trouble) as caught:
            laying._definitions(call, graph)
        self.assertEqual((caught.exception.code, caught.exception.facts), ("pack_missing", {"pack": "SkinTokens", "size": "19 MB"}))

    def test_every_card_is_laid_by_each_comfyui_since_the_oldest_we_promise(self):
        """`captured/older.json` holds what changed since 0.46.0 of the nodes on our cards: how the last version before each change described them, the newest first."""
        pack = Path(shelf.__file__).parents[1]
        known = {kind: entry for path in pack.glob("*/captured/object_info.json") for kind, entry in json.loads(path.read_text(encoding="utf-8")).items()}
        graphs = {path: json.loads(path.read_text(encoding="utf-8")) for path in sorted(pack.glob("cards/*/graphs/*.json"))}
        for version, older in json.loads((CAPTURED / "older.json").read_text(encoding="utf-8")).items():
            known |= older
            for path, graph in graphs.items():
                nodes = [node for name, node in graph.items() if name != "_sheet"]
                if {node["class_type"] for node in nodes} <= known.keys():
                    with self.subTest(path.stem, comfyui=version):
                        canvas.sheet(graph, known, str)
                        listed = [(value, shelf._listed(older[node["class_type"]], port)) for node in nodes if node["class_type"] in older for port, value in node["inputs"].items()]
                        self.assertEqual([value for value, values in listed if values and value not in values], [])


class Canvas(Desk):
    def setUp(self):
        super().setUp()
        self.page = self.call("page")

    def draw(self, **given):
        made = drawing.make(self.page, "a cat", **given).result
        return made["sheet"], self.started.call_args.args[1], self.started.call_args.args[5]

    def as_sent(self, document, graph):
        """The editor sends the graph with its document; the values are changed as a person would."""
        return json.loads(json.dumps(graph)), json.loads(json.dumps(document))["extra"]["underlight"]

    def test_the_document_says_the_same_as_the_graph_that_runs(self):
        for model in ("anima", "moss-turbo", "moss", "krea2"):
            sheet, graph, document = self.draw(model=model, settings={"shape": "tall", "seed": 7})
            again = on_the_canvas.lay_sheet(self.page, sheet).result
            self.assertEqual(again["document"], document)
            mark = document["extra"]["underlight"]
            self.assertEqual(set(mark["parts"]), set(graph))
            self.assertEqual(from_editor.read_back(CARD, graph, mark), (graph_words(graph, mark), {**mark["settings"]}))
            values = {name: value for node in document["nodes"] for name, value in zip([i["name"] for i in node["inputs"] if "widget" in i], node.get("widgets_values", []))}
            self.assertEqual((values["width"], values["height"], values["seed"]), (960, 1440, 7) if model == "moss-turbo" else (832, 1216, 7))

    def test_the_same_sheet_is_the_same_bytes_from_the_editor_the_page_and_the_chat(self):
        sent = json.loads((CAPTURED / "sent_by_the_editor.json").read_text(encoding="utf-8"))
        for name, graph in sent.items():
            model = name
            words = next(node for node in graph.values() if node["class_type"] == "PrimitiveStringMultiline")["inputs"]["value"]
            mark = self.lay(model)
            settings = from_editor.read_back(CARD, graph, mark)[1]
            self.assertEqual({dial.id for dial in CARD.choice(model).dials if settings[dial.id] != CARD.tested(CARD.choice(model))[dial.id]}, TURNED[name])
            ran = {"editor": self.through_the_handler(graph)}
            for door in ("page", "chat"):
                call = replace(self.call(door), language="zh-Hans")
                drawing.make(call, "x", prompt=words, model=model, settings=settings)
                ran[door] = self.started.call_args.args[1]
                document = self.started.call_args.args[5]
            # A node without a title of ours is called what ComfyUI calls it, and only its page knows that name in the reader's language.
            cards = {each["id"] for each in document["definitions"]["subgraphs"]}
            ours = {node["properties"]["underlight"] for level in [document, *document["definitions"]["subgraphs"]] for node in level["nodes"] if node.get("title") and node["type"] not in cards}
            self.assertTrue(ours)
            for graph in ran.values():
                for id, node in graph.items():
                    if document["extra"]["underlight"]["parts"][id] not in ours:
                        self.assertTrue(node["_meta"].pop("title"), id)
            for door, graph in ran.items():
                self.assertEqual(json.dumps(graph, ensure_ascii=False), json.dumps(ran["page"], ensure_ascii=False), f"{name} {door}")

    def lay(self, model):
        return self.draw(model=model)[2]["extra"]["underlight"]

    def through_the_handler(self, graph):
        server = mock.Mock()
        with mock.patch.dict("sys.modules", {"server": server}), mock.patch.object(from_editor.threading, "Thread"):
            from_editor.listen(self.page)
            (seen,) = server.PromptServer.instance.add_on_prompt_handler.call_args.args
            mark = {"card": "text_to_picture"}
            return seen({"prompt": graph, "extra_data": {"extra_pnginfo": {"workflow": {"extra": {"underlight": mark}}}}})["prompt"]

    def test_what_nobody_chose_or_wrote_is_said_before_anything_is_loaded(self):
        choose, words = {"class_type": "LoadImage", "inputs": {"image": ""}}, {"class_type": "UnderlightWords", "inputs": {"words": ["2", 0]}}
        for typed in ("", " \n", "safe, "):
            seen = self.through_the_handler({"1": choose, "2": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": typed}}, "3": words})
            self.assertEqual((seen["1"]["inputs"], seen["3"]["inputs"]), ({"image": self.page.say("cards.choose.image")}, {"words": f"\0{self.page.say('cards.nothing_written')}"}))
        given = {"1": {**choose, "inputs": {"image": "a.png"}}, "2": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": "a cat"}}, "3": words}
        self.assertEqual(from_editor._with_what_lacks(self.page, given), given)

    def test_the_editor_is_told_what_stands_for_something_else_in_the_graph(self):
        sheet, _, _ = self.draw(model="anima")
        (self.root / "output").mkdir(exist_ok=True)
        Image.new("RGB", (64, 64)).save(self.root / "output" / "a.png")
        sheets.change(self.page, sheet, "v1", state="done", picture="a.png", width=64, height=64)
        self.assertEqual(on_the_canvas.lay_sheet(self.page, sheet).result["stands_for"], [])
        taken = takes.take(self.page, {"idea": "words", "picture": "picture"}, sheets.read(self.page, sheet), {"picture": "v1"})
        self.assertEqual((taken.values["picture"], taken.stands_for), ("a.png [output]", ["picture"]))

    def test_the_editor_is_told_what_the_words_of_a_choice_are_called(self):
        card = shelf.card("change_by_words")
        called = on_the_canvas._called(self.page, card, card.choice("klein"))["may_change"]
        self.assertEqual(set(called), {"what changed", "light and colour", "everything"})
        self.assertEqual(called["everything"], self.page.say("card.change_by_words.may_change.all"))

    def test_a_clip_lies_on_its_sheet_as_the_clip_and_not_as_its_first_picture(self):
        sheet, _, _ = self.draw(model="anima")
        folder = self.root / "output" / "underlight"
        folder.mkdir(parents=True, exist_ok=True)
        pieces = [sheets.Piece(f"underlight/run{end}", kind, {}) for end, kind in ((".png", "picture"), (".mp4", "clip"))]
        for piece in pieces:
            (self.root / "output" / piece.file).write_bytes(b"")
        sheets.change(self.page, sheet, "v1", state="done", picture=pieces[0].file, pieces=tuple(pieces))
        shown = lambda: on_the_canvas.lay_sheet(self.page, sheet).result["document"]["extra"]["underlight"]["shown"]
        self.assertEqual(shown(), {"filename": "run.mp4", "subfolder": "underlight", "type": "output"})
        (folder / "run.mp4").unlink()
        self.assertEqual(shown()["filename"], "run.png")

    def test_an_old_picture_opens_with_its_model_where_it_lies_now(self):
        sheet, graph, document = self.draw(model="anima")
        name = "anima-turbo-v1.2b.safetensors"
        rebuilt = json.loads(json.dumps({**graph, "99": {"class_type": "Note", "inputs": {}}}))
        folder = self.root / "output"
        folder.mkdir(exist_ok=True)
        about = PngInfo()
        about.add_text("prompt", json.dumps(rebuilt))
        about.add_text("workflow", json.dumps(document))
        Image.new("RGB", (8, 8)).save(folder / "a.png", pnginfo=about)
        sheets.change(self.page, sheet, "v1", state="done", picture="a.png")
        with mock.patch("underlight.models.folders.names_in_comfy", return_value={name: f"mine\\{name}"}):
            kept = on_the_canvas.lay_sheet(self.page, sheet).result["document"]
        said = json.dumps(kept)
        self.assertEqual(said.count(json.dumps(f"mine\\{name}")), said.count(name))

    def test_drawn_again_the_model_is_loaded_from_where_it_lies_now(self):
        name = "anima-turbo-v1.2b.safetensors"
        with mock.patch("underlight.models.folders.names_in_comfy", return_value={name: f"before\\{name}"}):
            sheet, graph, document = self.draw(model="anima")
        jobs.keep(self.page, graph, sheet, "v1", canvas=document)
        with mock.patch("underlight.models.folders.names_in_comfy", return_value={name: f"now\\{name}"}), mock.patch.object(jobs, "_submit") as sent:
            jobs.again(self.page, sheet, "v1")
        job, canvas = sent.call_args.args
        for said in (json.dumps(job.graph), json.dumps(canvas)):
            self.assertNotIn("before", said)
            self.assertIn(json.dumps(f"now\\{name}"), said)

    def test_a_run_from_the_editor_becomes_the_next_version(self):
        sheet, graph, document = self.draw(model="anima", prompt="1girl, a cat", written_by="Someone")
        graph, mark = self.as_sent(document, graph)
        ids = {name: id for id, name in mark["parts"].items()}
        graph[ids["paper"]]["inputs"] |= {"width": 1024, "height": 1024}
        graph[ids["draw"]]["inputs"]["seed"] = 99
        version, paper = from_editor.keep(self.page, graph, mark)
        self.assertEqual((paper, version.id, version.source, version.written_by), (sheet, "v2", "v1", "Someone"))
        self.assertEqual((version.settings, version.touched), ({"width": 1024, "height": 1024, "cfg": 1, "steps": 8, "sampler": "euler", "scheduler": "simple", "shift": 3, "seed": 99}, ("model", "width", "height")))
        graph[ids["words"]]["inputs"]["value"] = "a dog"
        version, _ = from_editor.keep(self.page, graph, mark)
        self.assertEqual((version.idea, version.prompt, version.written_by), ("a dog", "a dog", ""))

    def test_a_run_from_the_editor_tells_the_sentence_from_the_prompt(self):
        sheet, graph, document = self.draw(model="anima", prompt="1girl, cat ears, red hair", written_by="Someone")
        graph, mark = self.as_sent(document, graph)
        self.assertEqual((mark["idea"], mark["written_by"], mark["wrote"]), ("a cat", "Someone", ""))
        words = next(id for id, name in mark["parts"].items() if name == "words")
        graph[words]["inputs"]["value"] = changed = "1girl, cat ears, blue hair"
        version, _ = from_editor.keep(self.page, graph, {**mark, "prompt": changed, "wrote": "1girl, cat ears, red hair"})
        self.assertEqual((version.idea, version.prompt, version.written_by, version.wrote), ("a cat", changed, "Someone", "1girl, cat ears, red hair"))
        again = on_the_canvas.lay_sheet(self.page, sheet).result["document"]["extra"]["underlight"]
        self.assertEqual((again["idea"], again["prompt"], again["wrote"]), ("a cat", changed, "1girl, cat ears, red hair"))

    def test_what_somebody_typed_into_an_empty_field_of_the_editor_is_theirs(self):
        sheet, graph, document = self.draw(model="moss-turbo", prompt="a street", settings={"cfg": 2})
        graph, mark = self.as_sent(document, graph)
        node = next(id for id, name in mark["parts"].items() if name == mark["recipe"]["bind"]["negative"][0].split(".")[0])
        version, _ = from_editor.keep(self.page, graph, mark)
        self.assertNotIn("negative", version.touched)
        graph[node]["inputs"]["text"] = "people"
        version, _ = from_editor.keep(self.page, graph, mark)
        self.assertEqual((version.settings["negative"], "negative" in version.touched), ("people", True))
        with self.assertRaises(Trouble) as caught:
            drawing.make(self.call("chat"), sheet=sheet, settings={"negative": "rain"})
        self.assertEqual(caught.exception.code, "person_holds")

    def test_an_empty_sheet_is_written_down_with_its_first_run(self):
        laid = on_the_canvas.lay_sheet(self.page, "new").result
        self.assertEqual((sheets.recent(self.page), laid["version"], laid["words"]), ([], "", ""))
        self.assertEqual(on_the_canvas.lay_sheet(self.page, laid["sheet"]).result["sheet"], laid["sheet"])
        mark = {**laid["document"]["extra"]["underlight"], "idea": "a cat", "prompt": "safe, a cat"}
        graph = {id: {"class_type": "", "inputs": {"value": "safe, a cat"} if name == "words" else {}} for id, name in mark["parts"].items()}
        version, paper = from_editor.keep(self.page, graph, mark)
        self.assertEqual((paper, version.id, version.idea, version.prompt), (laid["sheet"], "v1", "a cat", "safe, a cat"))
        version, paper = from_editor.keep(self.page, graph, mark)
        self.assertEqual((paper, version.id), (laid["sheet"], "v2"))

    def test_a_sheet_from_another_computer_starts_a_new_one(self):
        _, graph, document = self.draw(model="moss")
        graph, mark = self.as_sent(document, graph)
        version, paper = from_editor.keep(self.page, graph, {**mark, "sheet": "zzzz"})
        self.assertEqual((version.id, version.prompt), ("v1", "a cat"))
        self.assertEqual(sheets.read(self.page, paper).title, "a cat")

    def test_a_setting_replaced_by_a_wire_keeps_its_last_value(self):
        _, graph, document = self.draw(model="anima", settings={"seed": 7})
        graph, mark = self.as_sent(document, graph)
        graph[next(id for id, name in mark["parts"].items() if name == "draw")]["inputs"]["seed"] = ["50", 0]
        self.assertEqual(from_editor.read_back(CARD, graph, mark)[1]["seed"], 7)

    def test_another_kind_of_picture_keeps_the_words(self):
        sheet, _, _ = self.draw(model="moss-turbo", settings={"steps": 12, "shape": "tall"})
        laid = on_the_canvas.lay_sheet(self.page, sheet, model="krea2", words="a dog").result
        mark = laid["document"]["extra"]["underlight"]
        self.assertEqual((mark["choice"], mark["settings"]["width"], mark["settings"]["steps"], "cfg" in mark["settings"]), ("krea2", 960, 12, False))
        self.assertIn("a dog", json.dumps(laid["document"]["nodes"]))
        self.assertEqual(laid["touched"], ["prompt", "width", "height", "steps", "model"])


class Advice(Desk):
    def test_the_same_advice_is_told_to_an_ai_once(self):
        told = {model["id"]: model["writing"] for model in shelf.told(self.call("chat"), CARD)["models"]}
        self.assertEqual(told["moss"], "the same as moss-turbo")
        self.assertEqual((told["moss-turbo"], told["krea2"]), (CARD.choice("moss-turbo").advice, CARD.choice("krea2").advice))


def graph_words(graph, mark):
    return next(graph[id]["inputs"]["value"] for id, name in mark["parts"].items() if name == "words")


class Times(Desk):
    def setUp(self):
        """The servers that run these tests have no graphics card, and a computer without one is told that instead of a time."""
        super().setUp()
        for part in (choosing, timing):
            patch = mock.patch.object(part, "computer", lambda: Computer("a card", 16, 64))
            patch.start()
            self.addCleanup(patch.stop)

    def model(self, name):
        return next(m for m in shelf.told(self.call("page"), CARD)["models"] if m["id"] == name)

    def test_a_time_is_told_only_for_a_card_that_was_measured(self):
        self.assertEqual(self.model("moss")["seconds"], CARD.choice("moss").seconds["RTX 5080"])
        for other in ("RTX 5080 Laptop GPU", "RTX 4060 Ti", "cpu"):
            self.comfy = pretend.comfy(other)
            self.assertNotIn("seconds", self.model("moss"), other)
            self.assertIn("8 GB", self.model("moss")["time"])

    def test_a_size_nobody_tried_is_never_said_to_fit(self):
        self.comfy, claims = pretend.comfy("cpu"), texts.load("en")["cards.time.unknown"].split("{size}")[0]
        said = lambda **known: timing.told(self.call("page"), CARD, replace(CARD.choice("moss"), seconds={}, **known))["time"]
        self.assertNotIn("GB", said(smallest_card=0))
        self.assertTrue(said(smallest_card=12).startswith(claims))
        only_here = said(smallest_card=16, took_gb=9.6)
        self.assertNotIn(claims, only_here)
        for number in ("16 GB", "9.6 GB"):
            self.assertIn(number, only_here)
        self.assertNotIn("0 GB", said(smallest_card=16))
        self.assertNotIn("memory", timing.told(self.call("page"), CARD, replace(CARD.choice("moss"), model="", seconds={}, smallest_card=0))["time"])

    def test_a_card_is_said_to_fit_only_where_it_does_on_this_computer(self):
        self.comfy, claims = pretend.comfy("cpu"), texts.load("en")["cards.time.unknown"].split("{size}")[0]
        for card, memory, model, missing in ((8, 64, "moss-turbo", ""), (0, 64, "anima", "This computer has none"), (6, 64, "moss-turbo", "This one has 6"), (8, 16, "krea2", "This computer has 16"), (None, 64, "anima", "could not be read")):
            with self.subTest(card=card, memory=memory), mock.patch.object(choosing, "computer", lambda card=card, memory=memory: Computer("a card", card, memory)), mock.patch.object(timing, "computer", lambda card=card, memory=memory: Computer("a card", card, memory)):
                said = self.model(model)["time"]
                self.assertIn(missing, said)
                self.assertEqual(claims in said, not missing or card is None)
        with mock.patch.object(timing, "computer", lambda: Computer("a card", 8, 64)), mock.patch.object(choosing, "computer", lambda: Computer("a card", 8, 64)):
            said = timing.told(self.call("page"), CARD, replace(CARD.choice("moss"), seconds={}, smallest_card=12))["time"]
        self.assertNotIn(claims, said)
        self.assertIn("12 GB", said)

    def test_no_card_claims_more_than_its_runs(self):
        for card in shelf.cards().values():
            for choice in card.choices:
                with self.subTest(card=card.id, choice=choice.id):
                    self.assertTrue(choice.smallest_card or not (choice.seconds or choice.took_gb), "what was measured was measured on a card")
                    self.assertTrue(choice.model or not choice.smallest_card, "nothing without a model asks for graphics memory")
                    self.assertLessEqual(choice.took_gb, 16)

    @with_cards("flat_colours")
    def test_the_value_an_ai_is_told_is_the_one_the_card_begins_with(self):
        default = next(control.default for control in shelf.card("flat_colours").controls if control.id == "strength")
        for language in texts.LANGUAGES:
            told = texts.load(language)["card.flat_colours.how"].partition("settings.strength")[2].partition("settings.")[0]
            self.assertIn(f". {default:g} is where", told, language)

    def test_seconds_measured_with_two_places_are_not_told_as_those_of_one(self):
        self.comfy = pretend.comfy("RTX 5080")
        two = replace(CARD.choice("moss"), seconds={"RTX 5080": 4.8}, measured_with={"places": 2})
        call = self.call("page")
        self.assertEqual([timing.told(call, CARD, two, *each)["seconds"] for each in ((), ({},))], [4.8, 4.8])
        self.assertEqual([timing.expected(call, CARD, two, {"places": [{}] * count}) for count in (1, 2, 4)], [2.4, 4.8, 9.6])

    def test_the_second_picture_here_replaces_the_measured_time(self):
        call = self.call("page")
        for told in (CARD.choice("moss").seconds["RTX 5080"], 12.4):
            made = drawing.make(call, "a cat", model="moss").result
            sheets.change(call, made["sheet"], made["version"], state="done", seconds=12.4)
            self.assertEqual(self.model("moss")["seconds"], told)
        drawing.make(call, "a dog", model="moss")
        self.assertEqual(self.started.call_args.args[4], 12.4)

    def drawn_in(self, *seconds):
        """The time told after pictures that took so long here, the first one with loading the model."""
        for took in seconds:
            made = drawing.make(self.call("page"), "a cat", model="moss-turbo").result
            sheets.change(self.call("page"), made["sheet"], made["version"], state="done", seconds=took)
        return timing.told(self.call("page"), CARD, CARD.choice("moss-turbo"))

    def test_the_loading_of_a_model_is_not_told_as_the_time_of_a_picture(self):
        self.comfy = pretend.comfy("RTX 5080")
        measured = CARD.choice("moss-turbo").seconds["RTX 5080"]
        self.assertEqual(self.drawn_in(22.6)["seconds"], measured)
        self.assertEqual(self.drawn_in(2.8)["seconds"], 2.8, "one with loading and one without")

    def test_one_picture_on_a_card_nobody_measured_says_what_its_time_may_hold(self):
        self.comfy = pretend.comfy("cpu")
        told = self.drawn_in(22.6)
        self.assertEqual(told["seconds"], 22.6)
        self.assertIn("loading", told["time"])
        self.assertNotIn("loading", self.drawn_in(3)["time"])

    def test_a_picture_goes_on_from_an_older_version_named_in_either_way(self):
        call = self.call("chat")
        paper = drawing.make(call, "a cat", prompt="a cat", model="anima", settings={"cfg": 2}).result["sheet"]
        drawing.make(call, prompt="a dog", idea="a dog", sheet=paper, settings={"cfg": 1.5})
        for given in ({"sheet": f"{paper}/v1"}, {"sheet": paper, "version": "v1"}, {"version": "v1"}):
            with self.subTest(given=given):
                answer = operations.run("make", given, call)
                self.assertTrue(answer["ok"], answer)
                made = sheets.read(call, paper).version()
                self.assertEqual((made.prompt, made.settings["cfg"]), ("a cat", 2))
                sheets.update(call, f"{paper}/v2", lambda its: its)

    def test_the_card_says_what_nobody_tried_and_a_picture_that_is_drawn_does_not(self):
        told = timing.told(self.call("chat"), CARD, replace(CARD.choice("moss-turbo"), smallest_card=16, seconds={}))
        self.assertIn("16 GB", told["time"])
        self.assertNotIn("tell_the_person", drawing.make(self.call("chat"), "a cat", prompt="a cat", model="moss-turbo").result)

    def test_a_card_and_the_list_of_models_say_the_same_of_a_small_card(self):
        for model, card, said in (("moss-edit", 8, "good"), ("moss-turbo", 8, "partly"), ("klein-4b", 8, "partly"), ("klein-4b", 16, "good"), ("wan22-picture", 12, "smaller"), ("wan22-5b", 8, "untried"), ("wan22-picture", 8, "card")):
            if not any(choice.model == model for one in shelf.cards().values() for choice in one.choices):
                continue
            with self.subTest(model=model, card=card), mock.patch.object(choosing, "computer", lambda card=card: Computer("a card", card, 64)), mock.patch.object(choosing, "comfyui_version", return_value=Unknown("")):
                self.assertEqual(choosing.fit_told(self.call("chat"), model)["text"], f"models.fits.{said}")

    def test_only_a_few_small_files_away_is_not_the_whole_model_away(self):
        painter, *small = [{"name": name, "bytes": size, "id": name} for name, size in (("painter", 4_000_000_000), ("eyes", 44_000_000), ("hands", 62_000_000))]
        for absent, lying, code, said in ((small, False, "model_incomplete", "106 MB"), (small, True, "model_elsewhere", "Nothing to download"), ([painter, *small], False, "model_missing", "4.1 GB"), ([painter, *small], True, "model_elsewhere", "Nothing to download")):
            with self.subTest(code=code, lying=lying), mock.patch.object(drawing, "half_there", return_value=None), mock.patch.object(drawing, "files", return_value=[painter, *small]), mock.patch.object(drawing, "elsewhere", return_value={file["id"]: "there" for file in absent} if lying else {}):
                told = drawing.not_here(self.call("chat"), CARD.choice("moss"), absent).told("en")
                self.assertEqual(told["code"], code)
                self.assertIn(said, told["say"])
                self.assertEqual("You may sell the pictures" in told["say"], code == "model_missing")

    def test_more_steps_and_more_pixels_take_longer_and_five_take_less_than_five_times_one(self):
        call, card = self.call("page"), pretend.moss_with_dials()
        moss = card.choice("moss")
        one = timing.expected(call, card, moss, {})
        self.assertAlmostEqual(timing.expected(call, card, moss, {"steps": 10}) / one, 0.56, delta=0.01)
        self.assertGreater(timing.expected(call, card, moss, {"width": 1536, "height": 1088}), 1.4 * one)
        self.assertTrue(4 * one < timing.expected(call, card, moss, *[{}] * 5) < 5 * one)

    def test_reading_every_step_twice_is_told_before(self):
        measured = [choice for choice in map(CARD.choice, ("anima", "moss-turbo")) if choice.seconds]  # a newer version of a model has no seconds until somebody measured it
        self.assertTrue(measured)
        for choice in measured:
            model = choice.id
            one, twice, more = (timing.expected(self.call("page"), CARD, choice, {"cfg": cfg}) for cfg in (1, 1.1, 2))
            self.assertEqual(one, choice.seconds["RTX 5080"])
            self.assertGreater(twice, 1.7 * one, model)
            self.assertEqual(twice, more, model)


if __name__ == "__main__":
    unittest.main()
