import unittest
from dataclasses import replace
from unittest import mock

from underlight.cards import pretend, selling
from underlight.hub import operations, sheets
from underlight.hub.test_hub import Bench
from underlight.models import catalogue


class Selling(Bench):
    def setUp(self):
        super().setUp()
        self.call = replace(self.call, comfy=pretend.comfy())
        self.paper = sheets.new(self.call, "a fox").id

    def lay(self, choice, card="text_to_picture", **known):
        sheets.add(self.call, self.paper, card=card, choice=choice, state="done", picture="a.png", **known)
        paper = sheets.read(self.call, self.paper)
        return selling.of(self.call, paper, paper.version())

    def test_a_picture_tells_the_terms_of_its_model_and_of_a_style_that_came_with_the_pack(self):
        (said,) = self.lay("anima")
        self.assertTrue(said.startswith("Anima"), said)
        self.assertIn("You may sell the pictures", said)
        self.assertIn("https://", said)
        style = next(style for style in catalogue()["styles"].values() if style["terms"] == "civitai-credit" and style.get("page"))
        file = catalogue()["files"][style["files"][0]]["name"]
        _, credit = self.lay("moss", settings={"styles": [{"name": f"sub\\{file}", "strength": 1}]})
        self.assertIn(style["page"], credit)
        self.assertIn("name the maker", credit)

    def test_a_style_or_a_file_of_unknown_terms_is_not_said_to_be_free(self):
        self.assertIn("ink_7 did not come with Underlight", self.lay("anima", settings={"styles": [{"name": "ink_7.safetensors", "strength": 1}]})[1])
        self.assertIn("brought in", self.lay("", card="")[0])

    def test_what_a_picture_was_made_from_counts_and_what_only_lay_there_does_not(self):
        self.lay("anima")
        self.assertEqual(len(self.lay("moss", source="v1")), 1, "words alone make a new picture")
        self.assertEqual(len(self.lay("klein-4b", card="change_by_words", source="v1")), 2)

    def test_which_of_these_is_answered_for_all_sheets_at_once(self):
        with mock.patch.object(selling, "missing", return_value=[]):
            empty = operations.run("may_sell", {"sheet": ""}, self.call)
            self.assertNotIn("last_sheets", empty["result"])
            self.lay("anima")
            other = sheets.new(self.call, "a gull").id
            sheets.add(self.call, other, card="text_to_picture", choice="moss", state="done", picture="a.png")
            answer = operations.run("may_sell", {}, self.call)["result"]
            one = operations.run("may_sell", {"sheet": other}, self.call)["result"]
        self.assertEqual(sorted(line.split(" v1")[0] for line in answer["last_sheets"]), sorted([self.paper, other]))
        self.assertEqual(len(answer["their_terms"]), 2)
        self.assertLess(sum(map(len, answer["others_on_this_computer"])), 7000)
        self.assertEqual((one["this_sheet"], len(one["made_with"])), ("a gull", 1))


if __name__ == "__main__":
    unittest.main()
