import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.cards import giving, on_the_canvas, pretend, shelf
from underlight.hub import places
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble


class Given(unittest.TestCase):
    """What every piece with a page can do, also one that has no cards of the person's own."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        nodes = {name: node for path in places.PACK.glob("*/captured/object_info.json") for name, node in json.loads(path.read_text(encoding="utf-8")).items()}
        there = mock.patch.dict(pretend.NODES, nodes)
        there.start()
        self.addCleanup(there.stop)
        self.call = Call("en", "page", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy())
        alone = mock.patch.object(giving, "own", None)
        alone.start()
        self.addCleanup(alone.stop)

    def give(self, card, **given):
        answer = giving.give_card(self.call, card, **given).result
        document = json.loads(Path(answer["file"]).read_text(encoding="utf-8"))
        return answer, next(node for node in document["nodes"] if node["type"] == "MarkdownNote")["widgets_values"][0]

    @pretend.with_cards("colours_from", "pose_first")
    def test_a_card_that_begins_another_is_given_under_the_name_it_was_asked_by(self):
        for id, model in (("colours_from", "picture"), ("pose_first", shelf.card("pose_first").choices[0].id)):
            entry, name = shelf.entries()[id], self.call.say(f"card.{id}.name")
            answer, note = self.give(id)
            self.assertEqual(answer["name"], f"{name} {self.call.say(f'card.{entry.opens}.model.{model}')}")
            self.assertIn(f"**{name}**", note)

    def test_the_desk_knows_every_card_that_was_handed_out_though_no_sheet_of_it_lies_there(self):
        for card in (card for card in shelf.lying() if isinstance(card, shelf.Card) and card.choices):
            for choice in card.choices:
                with self.subTest(card=card.id, choice=choice.id):
                    document = giving.one_of_ours(self.call, card, choice, "a card")
                    laid = on_the_canvas.lay_sheet(self.call, "new", empty_for=card.id, model=choice.id, standing=document["extra"]["underlight"]["settings"]).result
                    self.assertEqual([kind["id"] for kind in laid["kinds"]], [other.id for other in card.choices])
                    self.assertEqual(laid["document"]["extra"]["underlight"]["card"], card.id)

    def test_no_field_on_a_card_that_was_handed_out_is_called_as_in_the_code(self):
        for card in (card for card in shelf.lying() if isinstance(card, shelf.Card) and card.choices):
            for choice in card.choices:
                document = giving.one_of_ours(self.call, card, choice, "a card")
                for node in document["nodes"]:
                    if not node["type"].startswith(("Load", "UnderlightExample")):
                        bare = [slot["name"] for slot in node["inputs"] if "widget" in slot and slot["name"] != "filename_prefix" and slot.get("label", slot["name"]) == slot["name"]]
                        self.assertEqual(bare, [], f"{card.id} {choice.id} {node['type']}")

    def test_every_place_and_font_for_a_title_has_a_name(self):
        given = pretend.NODES["UnderlightLetters"]["input"]["required"]
        called = on_the_canvas.lay_sheet(self.call, "new", empty_for="lettering").result["called"]
        for name in ("look", "voice"):
            self.assertEqual([word for word in given[name][1]["options"] if word not in called[name]], [], name)

    def test_the_note_of_a_card_lies_well_beside_its_sheets(self):
        document = json.loads(Path(giving.give_card(self.call, "draft_wall").result["file"]).read_text(encoding="utf-8"))
        note, *_ = (node for node in document["nodes"] if node["type"] == "MarkdownNote")
        self.assertGreaterEqual(min(node["pos"][0] for node in document["nodes"] if node is not note) - note["pos"][0] - note["size"][0], 400)

    @pretend.with_cards("to_print")
    def test_a_card_that_draws_nothing_says_so(self):
        with self.assertRaises(Trouble) as told:
            self.give("to_print")
        self.assertEqual(told.exception.code, "card_draws_nothing")

    def test_a_file_that_was_changed_since_is_not_written_over(self):
        first, second = (giving.written(self.call, "Rain", {"a": 1}) for _ in range(2))
        first.write_text("mine", encoding="utf-8")
        third = giving.written(self.call, "Rain", {"a": 1})
        self.assertEqual((first, first.read_text(encoding="utf-8"), third.name, json.loads(third.read_text(encoding="utf-8"))), (second, "mine", "Rain 2.json", {"a": 1}))

    def test_who_has_no_cards_of_their_own_names_one_of_ours(self):
        with self.assertRaises(Trouble) as told:
            self.give("")
        self.assertEqual(told.exception.code, "argument_missing")


if __name__ == "__main__":
    unittest.main()
