import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.cards import pretend
from underlight.desk import drawn
from underlight.hub import operations, places, sheets
from underlight.hub.call import Call


class Drawn(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.page = Call("en", "page", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy())
        self.now = 0
        clock = mock.patch.object(sheets, "stamp", lambda: f"2026-12-24T16:{self.now:02d}:00+00:00")
        self.addCleanup(clock.stop)
        clock.start()
        self.first, self.second = (sheets.new(self.page, title).id for title in ("a cat", "a tram"))

    def draw(self, sheet, minute, **more):
        self.now = minute
        for name in ("one.png", "two.png", "large.png"):
            (self.page.places.output / name).parent.mkdir(exist_ok=True)
            (self.page.places.output / name).touch()
        pieces = (sheets.Piece("one.png", facts={"seed": 1}), sheets.Piece("two.png", facts={"seed": 2}))
        return sheets.add(self.page, sheet, **{"card": "text_to_picture", "choice": "moss-turbo", "idea": "a cat", "prompt": "A cat.", "state": "done", "picture": "one.png", "width": 832, "height": 1216, "pieces": pieces, **more}).id

    def do(self, name, **given):
        answer = operations.run(name, given, self.page)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def lying(self, **given):
        told = self.do("list_drawn", **given)
        return [f"{group['title']} {group['version']}" for group in told["groups"]], told["below"]

    def test_every_press_is_there_across_the_sheets_newest_first_and_in_portions(self):
        for minute, sheet in enumerate((self.first, self.second, self.first, self.second, self.first)):
            self.draw(sheet, minute)
        first, below = self.lying(count=2)
        self.draw(self.second, 9)
        second, below = self.lying(count=2, before=below)
        third, end = self.lying(count=2, before=below)
        self.assertEqual((first, second, third, end), (["a cat v3", "a tram v2"], ["a cat v2", "a tram v1"], ["a cat v1"], ""), "what is drawn meanwhile moves nothing further down")
        self.assertEqual(self.lying()[0][0], "a tram v3")

    def test_presses_of_one_second_come_once_each(self):
        for _ in range(12):
            self.draw(self.first, 1)
        found, below = [], ""
        while True:
            some, below = self.lying(count=5, before=below)
            found += some
            if not below:
                break
        self.assertEqual(found, [f"a cat v{number}" for number in range(12, 0, -1)])

    def test_what_shows_nothing_and_what_the_person_brought_is_left_out(self):
        self.draw(self.first, 1, card="", idea="")
        self.draw(self.first, 2, state="failed", picture="", pieces=())
        self.draw(self.first, 3, state="stopped", pieces=(sheets.Piece("one.png"), sheets.Piece("")))
        self.draw(self.first, 4, state="drawing", picture="", pieces=(sheets.Piece(""), sheets.Piece("")))
        self.assertEqual(self.lying()[0], ["a cat v4", "a cat v3"])

    def test_one_that_was_only_laid_on_top_comes_once(self):
        four = self.draw(self.first, 1)
        self.draw(self.first, 2, source=four, picture="two.png", pieces=(sheets.Piece("two.png"),))
        self.draw(self.first, 3, source="v2", picture="large.png", pieces=(sheets.Piece("large.png"),))
        self.assertEqual(self.lying()[0], ["a cat v3", "a cat v1"])

    def test_what_was_put_away_leaves_no_hole_and_comes_back_to_its_place(self):
        self.draw(self.first, 1)
        self.draw(self.first, 2, picture="large.png", pieces=(sheets.Piece("large.png"),))
        away = [(self.page.places.output / name, self.page.places.output / f"away-{name}") for name in ("one.png", "large.png")]
        for here, there in away:
            here.rename(there)
        (group,) = self.do("list_drawn")["groups"]
        self.assertEqual([(piece["file"], piece.get("away", False)) for piece in group["pieces"]], [("one.png", True), ("two.png", False)], "the other keeps its number")
        for told in (self.do("read_sheet", sheet=self.first), self.do("open_page", sheet=self.first, language="en")["sheet"], self.do("put_on_top", sheet=self.first, version="v1")):
            self.assertEqual([[piece.get("away", False) for piece in version["pieces"]] for version in told["versions"]], [[True, False], [True]])
        for here, there in away:
            there.rename(here)
        self.assertEqual(self.lying()[0], ["a cat v2", "a cat v1"])

    def test_a_group_brings_what_it_needs_to_lie_there(self):
        self.draw(self.first, 1, settings={"seed": 1, "cfg": 3.0}, touched=("cfg",), written_by="Claude")
        (group,) = self.do("list_drawn")["groups"]
        self.assertEqual((group["sheet"], group["idea"], group["prompt"], group["written_by"], group["choice"]), (self.first, "a cat", "A cat.", "Claude", "moss-turbo"))
        self.assertEqual((group["by_hand"], group["liked"]), ({"cfg": 3.0}, []))
        self.assertEqual([(piece["file"], piece["width"], piece["height"]) for piece in group["pieces"]], [("one.png", 832, 1216), ("two.png", 832, 1216)])

    def test_while_a_picture_is_being_changed_the_one_before_lies_there_in_its_own_shape(self):
        self.draw(self.first, 1)
        self.draw(self.first, 2, card="circle_it", choice="klein", state="drawing", picture="", pieces=(), width=0, height=0, settings={"steps": 4}, source="v1")
        self.draw(self.first, 3, state="drawing", picture="", pieces=(), width=0, height=0, settings={"width": 1216, "height": 832}, source="v1")
        new, changed, _ = self.do("list_drawn")["groups"]
        self.assertEqual((changed["changes"], changed["width"], changed["height"]), ({"version": "v1", "file": "one.png"}, 832, 1216))
        self.assertEqual(("changes" in new, new["width"]), (False, 0))
        sheets.change(self.page, self.first, "v2", state="done", picture="large.png", pieces=[sheets.Piece("large.png")], width=1664, height=2432)
        self.assertEqual(("changes" in self.do("list_drawn")["groups"][1], self.do("list_drawn")["groups"][1]["width"]), (False, 1664))

    def test_a_heart_stays_with_its_picture_and_can_be_looked_for(self):
        self.draw(self.first, 1)
        self.draw(self.second, 2)
        self.assertEqual(self.do("like", sheet=self.first, version="v1", number=2)["liked"], [2])
        self.assertEqual(self.lying(liked=True)[0], ["a cat v1"])
        self.assertFalse(operations.run("like", {"sheet": self.first, "version": "v1", "number": 3}, self.page)["ok"])
        self.assertEqual(self.do("like", sheet=self.first, version="v1", number=2, on=False)["liked"], [])
        self.assertEqual(self.lying(liked=True)[0], [])

    def test_the_gallery_hears_which_files_have_a_heart(self):
        self.draw(self.first, 1)
        self.do("like", sheet=self.first, version="v1", number=2)
        self.assertEqual(self.do("list_hearts"), {"files": ["two.png"]})
        places.write(drawn._file(self.page), '{"gone/v1": [1], "%s/v1": [1, 9], "%s/v7": [1]}' % (self.first, self.first))
        self.assertEqual(self.do("list_hearts"), {"files": ["one.png"]})

    def test_a_sheet_that_did_not_change_is_not_read_again(self):
        self.draw(self.first, 1)
        self.lying()
        with mock.patch.object(sheets, "read", side_effect=AssertionError("read again")):
            self.assertEqual(self.lying()[0], ["a cat v1"])
        self.draw(self.first, 2)
        self.assertEqual(self.lying()[0], ["a cat v2", "a cat v1"])

    def test_the_way_to_the_operation_is_open_for_the_page_alone(self):
        self.assertTrue(drawn.list_drawn.__doc__)
        chat = Call("en", "chat", self.page.places, self.page.comfy, ai="Claude")
        self.assertFalse(operations.run("list_drawn", {}, chat)["ok"])
