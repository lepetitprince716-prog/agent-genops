import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.cards import drawing, shelf
from underlight.hub import jobs, places, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.models import catalogue

CARD = shelf.card("text_to_picture")
MODEL_FILES = ("unet_name", "clip_name", "vae_name")


class Graphs(unittest.TestCase):
    def every(self):
        return [(choice.id, step) for choice in CARD.choices for step in ([choice, choice.at("quick")] if choice.quick else [choice])]

    def test_every_value_a_person_sets_reaches_the_graph(self):
        for name, step in self.every():
            graph = CARD.graph(step, {"prompt": "a red kite", "seed": 7, "shape": "tall"})
            said = [value for node in graph.values() for value in node["inputs"].values() if not isinstance(value, list)]
            for value in ("a red kite", 7, "tall"):
                self.assertIn(value, said, name)

    def test_the_graph_loads_the_files_that_get_ready_downloads(self):
        for name, step in self.every():
            files = {catalogue()["files"][file]["name"] for file in catalogue()["bundles"][step.model]["files"]}
            loaded = {value for node in CARD.graph(step, {}).values() for port, value in node["inputs"].items() if port in MODEL_FILES}
            self.assertEqual(loaded, files, name)

    def test_quick_is_another_graph_and_faster(self):
        moss = CARD.choice("moss")
        self.assertNotEqual(CARD.graph(moss, {}), CARD.graph(moss.at("quick"), {}))
        for card_size, seconds in moss.at("quick").seconds.items():
            self.assertLess(seconds, moss.seconds[card_size])

    def test_a_card_has_five_controls_at_most_with_the_words_and_the_kind(self):
        self.assertLessEqual(len(CARD.controls) + 2, 5)

    def test_pace_belongs_only_to_the_models_that_have_two(self):
        self.assertEqual(CARD.settings({"pace": "quick"}, CARD.choice("moss"))["pace"], "quick")
        self.assertNotIn("pace", CARD.settings({"pace": "quick"}, CARD.choice("anima")))


class Writing(unittest.TestCase):
    def test_every_choice_tells_how_to_write_for_it_shortly(self):
        for choice in CARD.choices:
            self.assertTrue(12 <= len(choice.advice.splitlines()) <= 30, f"{choice.id}: {len(choice.advice.splitlines())} lines")


class Desk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = mock.Mock()
        self.comfy.get.return_value = {"devices": [{"name": "cuda:0 NVIDIA GeForce RTX 5080 : cudaMallocAsync"}]}
        started = mock.patch.object(jobs, "start")
        self.started = started.start()
        self.addCleanup(started.stop)
        there = mock.patch.object(drawing, "missing", return_value=[])
        there.start()
        self.addCleanup(there.stop)

    def call(self, door):
        root = self.root
        return Call("en", door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)


class Making(Desk):
    def test_an_ai_that_sends_no_words_gets_the_writing_card_and_nothing_is_drawn(self):
        answer = drawing.make(self.call("chat"), "a cat", model="moss")
        self.assertIn("MOSS-Image", answer.result["writing"])
        self.assertEqual((answer.next.do, answer.next.given["idea"], answer.next.given["model"]), ("make", "a cat", "moss"))
        self.started.assert_not_called()
        self.assertEqual(sheets.recent(self.call("chat")), [])

    def test_words_the_model_cannot_read_are_not_drawn(self):
        for door, repairs in {"page": ["write_letter", "make"], "shell": ["make"], "chat": []}.items():
            with self.assertRaises(Trouble) as caught:
                drawing.make(self.call(door), "雨夜的橘猫", prompt="雨夜的橘猫", model="anima")
            self.assertEqual([repair.do for repair in caught.exception.repairs], repairs)
        self.started.assert_not_called()

    def test_the_repair_draws_the_same_words_with_a_model_that_reads_them(self):
        with self.assertRaises(Trouble) as caught:
            drawing.make(self.call("page"), "雨夜的橘猫", model="anima", settings={"shape": "tall"})
        answer = drawing.make(self.call("page"), **caught.exception.repairs[1].given)
        version = sheets.read(self.call("page"), answer.result["sheet"]).version()
        self.assertEqual((version.choice, version.prompt, version.settings["shape"]), ("moss", "雨夜的橘猫", "tall"))

    def test_foreign_letters_to_be_drawn_on_a_sign_are_no_foreign_words(self):
        drawing.make(self.call("chat"), "x", prompt='a bookshop, the sign reads "夜航书店"', model="anima")
        self.started.assert_called_once()

    def test_a_drawing_and_a_photograph_run_different_graphs(self):
        for model in ("anima", "moss", "krea2"):
            drawing.make(self.call("page"), "a cat", model=model)
        loaded = {next(n["inputs"]["unet_name"] for n in c.args[1].values() if "unet_name" in n["inputs"]) for c in self.started.call_args_list}
        self.assertEqual(len(loaded), 3)


class Times(Desk):
    def model(self, name):
        return next(m for m in shelf.told(self.call("page"), CARD)["models"] if m["id"] == name)

    def test_a_time_is_told_only_for_a_card_that_was_measured(self):
        self.assertEqual(self.model("moss")["seconds"], 4.1)
        for other in ("RTX 5080 Laptop GPU", "RTX 4060 Ti", "cpu"):
            self.comfy = mock.Mock()
            self.comfy.get.return_value = {"devices": [{"name": other}]}
            self.assertNotIn("seconds", self.model("moss"), other)
            self.assertIn("8 GB", self.model("moss")["time"])

    def test_the_first_picture_here_replaces_the_measured_time(self):
        call = self.call("page")
        made = drawing.make(call, "a cat", model="moss").result
        sheets.change(call, made["sheet"], made["version"], state="done", seconds=12.4)
        self.assertEqual(self.model("moss")["seconds"], 12.4)
        self.assertEqual(self.model("moss")["quick"]["seconds"], 2.9)
        drawing.make(call, "a dog", model="moss")
        self.assertEqual(self.started.call_args.args[4], 12.4)


if __name__ == "__main__":
    unittest.main()
