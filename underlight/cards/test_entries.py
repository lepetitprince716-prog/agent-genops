"""Cards that open what another card or an operation does already."""
import json
import tempfile
import unittest
from pathlib import Path

import underlight.hub.table  # noqa: F401
from underlight.cards import pretend, shelf
from underlight.hub import operations, places, texts
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble

ENTRIES = shelf.entries()
KNOWN = {operation.name: operation for operation in operations.offered("chat")}


class Entries(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.call = Call("en", "chat", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy())

    def told(self, **given):
        answer = operations.run("list_cards", given, self.call)
        self.assertTrue(answer["ok"], answer)
        return answer

    def test_no_entry_keeps_a_graph_or_a_model_of_its_own(self):
        for entry in ENTRIES.values():
            self.assertEqual({path.name for path in entry.folder.iterdir()} - {"from.webp", "to.webp"}, {"entry.json", "texts", "wishes.json", "test_wishes.json", "tour.json"}, entry.id)

    def test_each_leads_to_a_card_or_an_operation_that_is_there(self):
        for entry in ENTRIES.values():
            self.assertTrue(entry.opens in shelf.ours() or entry.opens in KNOWN, entry.opens)
            self.assertIn(entry.first["do"], KNOWN, entry.id)
            self.assertLessEqual(entry.first["with"].keys(), KNOWN[entry.first["do"]].schema["properties"].keys(), entry.id)
            if (wanted := entry.first["with"].get("model")):
                self.assertEqual(shelf.card(entry.id).choice(wanted).id, wanted)

    def test_an_ai_sees_each_among_the_cards_and_is_told_how_to_begin(self):
        listed = json.dumps(self.told()["result"])
        for entry in ENTRIES.values():
            self.assertIn(f'"{entry.id}"', listed)
            answer = self.told(card=entry.id)
            self.assertEqual((answer["next"]["do"], answer["next"]["with"]), (entry.first["do"], entry.first["with"]), entry.id)

    def test_to_draw_with_one_is_to_draw_with_the_card_it_opens(self):
        for entry in ENTRIES.values():
            if entry.opens in shelf.ours():
                self.assertIs(shelf.card(entry.id), shelf.card(entry.opens))
                continue
            with self.assertRaises(Trouble) as raised:
                shelf.card(entry.id)
            self.assertEqual((raised.exception.code, raised.exception.repairs[0].do, raised.exception.repairs[0].given), ("card_draws_nothing", "list_cards", {"card": entry.id}))

    def test_each_says_in_every_language_what_it_needs(self):
        for entry in ENTRIES.values():
            for language in texts.LANGUAGES:
                for part in ("name", "line", "example", "doing", "next", "how"):
                    self.assertIn(f"card.{entry.id}.{part}", texts.load(language), f"{entry.id} {language}")


if __name__ == "__main__":
    unittest.main()
