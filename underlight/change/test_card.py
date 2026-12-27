import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight import finish
from underlight.cards import drawing, from_editor, on_the_canvas, shelf
from underlight.cards.pretend import with_cards
from underlight.change import desk
from underlight.circle import bringing
from underlight.finish import test_finish
from underlight.hub import jobs, opening, places, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.keep.test_keep import inked, scene
from underlight.models import catalogue

NODES = json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))
CARD = shelf.card("change_by_words")


class Changing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = lambda path: {kind: NODES[kind]} if (kind := path.removeprefix("/object_info/")) in NODES else {"devices": [{"name": "none"}]}
        self.call = self.at("page")
        for patch in (mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(jobs, "start")):
            self.started = patch.start()
            self.addCleanup(patch.stop)
        for name in ("input", "output"):
            (self.root / name).mkdir()
        Image.new("RGB", (301, 200), "white").save(self.root / "input" / "mine.png")
        self.sheet = bringing.bring_picture(self.call, "mine.png", "our dog").result["sheet"]

    def at(self, door):
        return Call("en", door, places.Places(places.PACK, self.root, self.root / "user", self.root / "input", self.root / "output", {}), self.comfy)

    def make(self, idea, **given):
        answer = drawing.make(self.call, idea, **{"card": "change_by_words", "sheet": self.sheet, **given})
        return sheets.read(self.call).version(answer.result["version"])

    def finish(self, version):
        Image.new("RGB", (301, 200)).save(self.root / "output" / f"{version.id}.png")
        return sheets.change(self.call, self.sheet, version.id, state="done", picture=f"{version.id}.png", width=301, height=200)

    def said(self):
        return [value for node in self.started.call_args.args[1].values() for value in node["inputs"].values()]

    def test_the_graphs_load_what_get_ready_downloads(self):
        for choice in CARD.choices:
            bundle = catalogue()["bundles"][choice.model]["files"]
            loaded = {value for node in CARD.graph(choice, {}).values() for value in node["inputs"].values() if isinstance(value, str) and value.endswith(".safetensors")}
            drawn_with = {its["name"] for file in bundle if (its := catalogue()["files"][file])["folder"] != "detection"}
            self.assertEqual(loaded, drawn_with, choice.id)

    def test_every_model_gets_the_picture_the_words_and_how_much_may_change(self):
        for choice in CARD.choices:
            self.make("make it winter", model=choice.id, settings={"may_change": "all", "seed": 7})
            for value in (f"underlight/brought-{self.sheet}.png [output]", "make it winter", "everything", 7):
                self.assertIn(value, self.said(), choice.id)

    def test_the_reference_has_the_one_name_the_model_listens_to(self):
        """Any other spelling is ignored without an error, and the model draws a picture of its own."""
        graph = CARD.graph(CARD.choice("qwen"), {}) if any(choice.id == "qwen" for choice in CARD.choices) else None
        if graph:
            self.assertEqual([graph["understand"]["inputs"][f"images.image_{number}"] for number in (1, 2)], [["cut", 0], ["example", 0]])

    def test_a_picture_that_was_only_brought_in_opens_in_the_editor_with_the_first_card_that_goes_on_from_one(self):
        laid = on_the_canvas.lay_sheet(self.call, self.sheet).result
        mark = laid["document"]["extra"]["underlight"]
        self.assertEqual((mark["card"], mark.get("shown"), laid["version"], laid["sheet"], laid["title"]), ("change_by_words", None, "", self.sheet, "our dog"))
        ids = {name: id for id, name in mark["parts"].items()}
        bound = mark["recipe"]["bind"]["picture"][0].rpartition(".")
        file = f"underlight/brought-{self.sheet}.png [output]"
        self.assertIn(file, json.dumps(laid["document"]))
        self.assertEqual(len(sheets.read(self.call, self.sheet).versions), 1)
        graph = {ids[bound[0]]: {"class_type": "LoadImage", "inputs": {bound[2]: file}}, ids["words"]: {"class_type": "", "inputs": {"value": "make it winter"}}}
        version, paper = from_editor.keep(self.call, graph, mark)
        self.assertEqual((paper, version.card, version.source, version.idea), (self.sheet, "change_by_words", "v1", "make it winter"))

    def test_what_no_card_goes_on_from_is_not_offered_to_the_editor_and_an_ai_hears_what_to_do(self):
        comfy = mock.Mock(url="http://x")
        chat = self.at("chat")
        with mock.patch.object(opening, "webbrowser"):
            told = opening.open_desk(replace(chat, comfy=comfy), self.sheet)
            self.assertEqual((told.result["as_a_workflow"], told.next), (f"http://x/?underlight={self.sheet}", None))
            still = sheets.read(self.call, self.sheet).version()
            sheets.change(self.call, self.sheet, still.id, pieces=(*still.pieces, sheets.Piece("clip.mp4", "clip")))
            told = opening.open_desk(replace(chat, comfy=comfy), self.sheet)
        self.assertNotIn("as_a_workflow", told.result)
        self.assertEqual((told.next.do, told.next.say), ("list_cards", chat.say("hub.next.only_brought")))
        with self.assertRaises(Trouble) as caught:
            on_the_canvas.lay_sheet(self.call, self.sheet)
        self.assertEqual(caught.exception.code, "only_brought")

    def test_a_second_picture_shows_what_is_meant_and_goes_with_the_next_wish(self):
        Image.new("RGB", (60, 40), "red").save(self.root / "input" / "dusk.png")
        first = self.finish(self.make("in the colours of this one", settings={"example": "dusk.png"}))
        self.assertIn("dusk.png", self.said())
        self.assertIn("Image 2", next(value for value in self.said() if "in the colours" in str(value)))
        self.assertEqual(self.finish(self.make("in the colours of this one")).settings["example"], "dusk.png")
        self.assertNotIn("example", self.finish(self.make("now make it night")).settings)
        self.assertEqual(self.finish(self.make("like the first", settings={"example": f"{self.sheet}/{first.id}"})).settings["example"], f"{first.id}.png [output]")
        for given in ("nowhere.png", str(self.root / "output" / "v2.png")):
            with self.assertRaises(Trouble) as raised:
                self.make("like that", settings={"example": given})
            self.assertEqual(raised.exception.code, "no_example")
        self.call = self.at("terminal")
        self.assertRegex(self.make("like that", prompt="like image 2", settings={"example": str(self.root / "output" / "v2.png")}).settings["example"], r"^underlight/example-\w{12}\.png$")

    def test_a_model_that_mixes_two_pictures_gets_no_second_one(self):
        Image.new("RGB", (60, 40), "red").save(self.root / "input" / "dusk.png")
        with self.assertRaises(Trouble) as raised:
            self.make("in the colours of this one", model="moss", settings={"example": "dusk.png"})
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].given["model"]), ("no_place_for_picture", "klein"))
        self.assertIn("dusk.png", raised.exception.repairs[0].given["settings"].values())
        self.make("in the colours of dusk", model="moss")

    def test_how_much_may_change_is_turned_without_drawing_anew(self):
        """The same seed, words and picture: ComfyUI still has the drawing and only lays it over the old one again."""
        first = self.finish(self.make("make it winter"))
        before = self.started.call_args.args[1]
        second = self.make("make it winter", settings={"may_change": "light"})
        after = self.started.call_args.args[1]
        self.assertEqual((second.source, second.settings["seed"]), (first.source, first.settings["seed"]))
        differs = [node["class_type"] for name, node in after.items() if node["inputs"] != before[name]["inputs"]]
        self.assertEqual(differs, ["UnderlightTakeOver"])

    def test_a_new_wish_goes_on_from_the_picture_on_top_and_another_try_from_the_old_one(self):
        first = self.finish(self.make("move her to the sea"))
        self.assertEqual(first.source, "v1")
        self.assertEqual(self.finish(self.make("move her to the sea")).source, "v1")
        self.assertEqual(self.make("now make it night").source, "v3")

    def test_an_ai_is_told_how_to_write_before_anything_is_drawn(self):
        self.call = self.at("chat")
        answer = drawing.make(self.call, "make it winter", card="change_by_words", sheet=self.sheet)
        self.assertFalse(answer.result["drawn"])
        self.assertIn("picture", answer.result["writing"])

    def test_it_lies_on_the_canvas_as_it_runs(self):
        version = self.finish(self.make("make it winter"))
        document = on_the_canvas.lay_sheet(self.call).result["document"]
        self.assertEqual(document["extra"]["underlight"]["version"], version.id)

    def test_two_grey_pictures_of_sixteen_bits_are_compared_as_grey_as_they_are(self):
        for name, grey in (("mine.png", 60), ("other.png", 200)):
            Image.fromarray(np.full((20, 30), grey * 257, np.uint16)).save(self.root / "output" / name)
        sheets.change(self.call, self.sheet, "v1", picture="mine.png")
        second = sheets.add(self.call, self.sheet, card="change_by_words", choice="klein", idea="lighter", state="done", picture="other.png")
        self.assertEqual([round(float(one.mean()) * 255) for one in desk._opened(self.call, self.sheet, "v1", second.id)], [60, 200])

    def test_an_ai_that_sees_nothing_hears_what_became_of_a_face(self):
        old, hand = inked(*scene(800)), inked(*scene(800, without="hand"))
        Image.fromarray((old * 255).astype("uint8")).save(self.root / "output" / "old.png")
        sheets.change(self.call, self.sheet, "v1", picture="old.png")
        with self.assertRaises(Trouble) as raised:
            desk.what_moved(self.call)
        self.assertEqual(raised.exception.code, "nothing_before")
        made = self.make("take the hand away")
        Image.fromarray((hand * 255).astype("uint8")).save(self.root / "output" / "new.png")
        sheets.change(self.call, self.sheet, made.id, state="done", picture="new.png", width=800, height=800)
        with mock.patch.object(finish, "faces", return_value=[(0.35, 0.28, 0.65, 0.6)]):
            told = desk.what_moved(self.at("chat"), {"face": [0.35, 0.28, 0.65, 0.6], "hand": [0.74, 0.62, 0.88, 0.72]}).result
        self.assertEqual(told["places"]["face"], "its lines stayed")
        self.assertIn("drawn anew", told["places"]["hand"])
        self.assertEqual(told["moved"], "The face stayed as it was. This changed: lower right. The rest stayed.")
        with self.assertRaises(Trouble):
            desk.what_moved(self.call, {"face": [0.5, 0.5, 0.2, 0.6]})


class Larger(unittest.TestCase):
    @with_cards("enlarge")
    def test_an_ai_hears_that_it_is_larger_and_not_that_nothing_happened(self):
        at_work = test_finish.Desk()
        at_work.setUp()
        self.addCleanup(at_work.doCleanups)
        at_work.finish(sheets.read(at_work.page).version("v1"))
        at_work.finish(at_work.make(finish.desk.ENLARGE), (2400, 1600))
        said = desk.what_moved(at_work.chat).result["moved"]
        for size in ("600 x 400", "2400 x 1600"):
            self.assertIn(size, said)


if __name__ == "__main__":
    unittest.main()
