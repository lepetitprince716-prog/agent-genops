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


if __name__ == "__main__":
    unittest.main()
