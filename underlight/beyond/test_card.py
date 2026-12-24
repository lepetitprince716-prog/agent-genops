import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.beyond import desk
from underlight.cards import drawing, from_editor, on_the_canvas, pretend, shelf
from underlight.circle import area, bringing  # noqa: F401  `area` brings scipy, which cannot be loaded a second time after `sys.modules` was put back
from underlight.hub import jobs, operations, places, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble

CARD = shelf.card("draw_beyond")
SIDES = ("left", "top", "right", "bottom")


class Beyond(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = pretend.comfy()
        folders = mock.patch.dict("sys.modules", {"folder_paths": mock.Mock(get_temp_directory=lambda: str(self.root / "temp"))})
        started = mock.patch.object(jobs, "start")
        for patch in (folders, mock.patch.object(drawing, "missing", return_value=[])):
            patch.start()
            self.addCleanup(patch.stop)
        self.started = started.start()
        self.addCleanup(started.stop)
        for name in ("input", "output"):
            (self.root / name).mkdir()
        self.sheet = self.bring(Image.fromarray(np.full((800, 600, 3), 90, np.uint8)))
        self.call = self.at("page")

    def bring(self, picture):
        picture.save(self.root / "input" / "mine.png")
        return bringing.bring_picture(self.at("page"), "mine.png", "our dog").result["sheet"]

    def at(self, door):
        root = self.root
        return Call("en", door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)

    def make(self, paper, words="a beach", door="page", **more):
        answer = operations.run("draw" if door == "page" else "make", {"idea": words, "card": "draw_beyond", "sheet": self.sheet, "settings": {"paper": paper, "seed": 3}, **more}, self.at(door))
        self.assertTrue(answer["ok"], answer)
        return sheets.read(self.call, self.sheet).version(answer["result"]["version"])

    def finish(self, version):
        size = sheets.read(self.call, self.sheet).version(version.id)
        Image.new("RGB", (900, 800)).save(self.root / "output" / f"{size.id}.png")
        return sheets.change(self.call, self.sheet, size.id, state="done", picture=f"{size.id}.png", width=900, height=800)

    def graph(self):
        return self.started.call_args.args[1]

    def sides(self):
        node = next(node for node in self.graph().values() if node["class_type"] == "UnderlightMorePaper")
        return tuple(node["inputs"][side] for side in SIDES)

    def test_the_page_and_the_chat_lay_the_same_job(self):
        self.make({"left": 0, "top": 400, "right": 0, "bottom": 0}, "more sky")
        page = self.graph()
        self.make({"top": 0.5, "of": "v1"}, "more sky", "chat", prompt="more sky")
        self.assertEqual(self.sides(), (0, 400, 0, 0))
        same = lambda graph: json.dumps(graph, sort_keys=True).replace("safe, ", "")
        self.assertEqual(same(self.graph()), same(page))

    def test_an_empty_field_goes_on_with_words_the_model_reads(self):
        version = self.make({"right": 0.5}, "往外画", gone=True)
        self.assertEqual((version.idea, version.prompt), ("往外画", CARD.choice("anima").gone))

    def test_a_picture_with_a_title_grows_without_it(self):
        lies = sheets.read(self.call, self.sheet).version("")
        lettered = sheets.add(self.call, self.sheet, card="lettering", choice="", source=lies.id, state="done", picture=lies.picture, pieces=lies.pieces, width=lies.width, height=lies.height)
        self.assertEqual(self.make({"right": 200}).source, lies.id)
        told = operations.run("lay_paper", {"sheet": self.sheet, "version": lettered.id, "paper": {"right": 200}}, self.at("chat"))
        self.assertEqual(told["result"]["paper"]["of"], lies.id)

    def test_the_same_paper_starts_from_the_same_picture_and_new_paper_from_the_top(self):
        first = self.finish(self.make({"right": 300}))
        again = self.finish(self.make(first.settings["paper"], "a forest"))
        self.assertEqual((first.source, again.source), ("v1", "v1"))
        self.assertEqual(self.make({"right": 100}).source, again.id)

    def test_a_shape_ordered_a_second_time_is_another_try_on_the_same_picture(self):
        shape = {"shape": "phone", "at": [0.5, 0.7]}
        first = self.make(shape, door="chat", prompt="a beach")
        wide, high = first.settings["paper"]["left"] + 600 + first.settings["paper"]["right"], first.settings["paper"]["top"] + 800 + first.settings["paper"]["bottom"]
        Image.new("RGB", (wide, high)).save(self.root / "output" / "tall.png")
        sheets.change(self.call, self.sheet, first.id, state="done", picture="tall.png", width=wide, height=high)
        again = self.make(shape, door="chat", prompt="a beach")
        self.assertEqual((again.source, again.settings["paper"]), (first.source, first.settings["paper"]))
        shown = operations.run("lay_paper", {"sheet": self.sheet, "paper": shape}, self.at("chat"))
        self.assertEqual(shown["result"]["paper"], first.settings["paper"])

    def test_it_can_be_drawn_once_more_by_another_door_without_saying_the_paper_again(self):
        first = self.finish(self.make({"right": 300}))
        answer = operations.run("make", {"idea": "a forest", "prompt": "a forest", "card": "draw_beyond", "sheet": self.sheet}, self.at("chat"))
        self.assertTrue(answer["ok"], answer)
        self.assertEqual((self.sides(), sheets.read(self.call, self.sheet).version(answer["result"]["version"]).source), ((0, 0, 300, 0), first.source))

    def test_an_ai_sees_the_paper_and_is_told_the_next_call(self):
        self.call = self.at("chat")
        answer = desk.lay_paper(self.call, {"shape": "phone", "at": [0.5, 1]})
        self.assertEqual((answer.result["paper"], answer.result["shape"], answer.next.do), ({"left": 0, "top": 500, "right": 0, "bottom": 0, "of": "v1"}, "phone", "make"))
        with Image.open(next((self.root / "temp").glob("*.jpg"))) as shown:
            self.assertGreater(shown.getpixel((shown.width // 2, 10))[0], 240)
            self.assertLess(shown.getpixel((shown.width // 2, shown.height - 10))[0], 100)
        made = operations.run(answer.next.do, {**answer.next.given, "idea": "wallpaper", "prompt": "calm sky above"}, self.call)
        self.assertTrue(made["ok"], made)
        self.assertEqual(self.sides(), (0, 500, 0, 0))

    def test_a_grey_picture_of_sixteen_bits_lies_on_the_paper_as_grey_as_it_is(self):
        Image.fromarray(np.full((800, 600), 90 * 257, np.uint16)).save(self.root / "output" / "deep.png")
        sheets.change(self.call, self.sheet, "v1", picture="deep.png")
        desk.lay_paper(self.at("chat"), {"shape": "phone", "at": [0.5, 1]}, sheet=self.sheet)
        with Image.open(next((self.root / "temp").glob("*.jpg"))) as shown:
            self.assertLess(abs(shown.getpixel((shown.width // 2, shown.height - 10))[0] - 90), 3)

    def test_a_shape_a_few_pixels_away_is_drawn_as_it_was_shown_and_again_with_other_words(self):
        self.sheet = self.bring(Image.new("RGB", (800, 796)))
        shown = operations.run("lay_paper", {"sheet": self.sheet, "paper": {"shape": "square"}}, self.at("chat"))
        made = operations.run(shown["next"]["do"], {**shown["next"]["with"], "idea": "a beach", "prompt": "a beach"}, self.at("chat"))
        self.assertTrue(made["ok"], made)
        self.assertEqual(self.sides(), (0, 2, 0, 2))
        operations.run("make", {"idea": "a forest", "prompt": "a forest", "card": "draw_beyond", "sheet": self.sheet}, self.at("chat"))
        self.assertEqual(self.sides(), (0, 2, 0, 2))

    def test_what_cannot_be_drawn_is_said_before_the_press_with_a_way_on_that_works(self):
        for paper, code in (({"top": 0, "left": 0}, "no_paper"), ({"all": 3}, "paper_too_large"), ({"shape": "round"}, "wrong_paper"), ({"above": 1}, "wrong_paper")):
            with self.assertRaises(Trouble, msg=paper) as raised:
                desk.lay_paper(self.at("chat"), paper)
            self.assertEqual(raised.exception.code, code)
            for repair in raised.exception.repairs:
                self.assertTrue(operations.run(repair.do, repair.given, self.at("chat"))["ok"])
        self.started.assert_not_called()

    def test_see_through_places_are_told(self):
        clear = Image.new("RGBA", (300, 200), (10, 200, 30, 255))
        self.assertFalse(desk.lay_paper(self.call, sheet=self.bring(clear)).result["clear"], "solid all over")
        clear.putpixel((3, 3), (0, 0, 0, 0))
        self.assertTrue(desk.lay_paper(self.call, sheet=self.bring(clear)).result["clear"])

    def test_sides_changed_in_the_editor_come_back(self):
        version = self.finish(self.make({"right": 300}))
        document = on_the_canvas.lay_sheet(self.call).result["document"]
        graph, mark = json.loads(json.dumps(self.graph())), document["extra"]["underlight"]
        graph[next(id for id, name in mark["parts"].items() if name == "paper")]["inputs"]["top"] = 120
        kept, sheet = from_editor.keep(self.call, graph, mark)
        self.assertEqual((sheet, {side: kept.settings["paper"][side] for side in SIDES}, kept.source), (self.sheet, {"left": 0, "top": 120, "right": 300, "bottom": 0}, version.source))


if __name__ == "__main__":
    unittest.main()
