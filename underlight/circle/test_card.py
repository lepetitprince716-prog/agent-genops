import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.cards import drawing, from_editor, on_the_canvas, shelf
from underlight.circle import bringing, desk
from underlight.hub import jobs, operations, places, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.machine.this_computer import Computer
from underlight.models import catalogue, choosing

NODES = json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))
CARD = shelf.card("circle_it")


class Circling(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = lambda path: {kind: NODES[kind]} if (kind := path.removeprefix("/object_info/")) in NODES else {"devices": [{"name": "none"}]}
        self.call = self.at("page")
        folders = mock.patch.dict("sys.modules", {"folder_paths": mock.Mock(get_temp_directory=lambda: str(self.root / "temp"))})
        for patch in (folders, mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64))):
            patch.start()
            self.addCleanup(patch.stop)
        started = mock.patch.object(jobs, "start")
        self.started = started.start()
        self.addCleanup(started.stop)
        for name in ("input", "output"):
            (self.root / name).mkdir()
        Image.fromarray(np.arange(301 * 200 * 4, dtype=np.uint8).reshape(200, 301, 4), "RGBA").save(self.root / "input" / "mine.png")
        self.sheet = bringing.bring_picture(self.call, "mine.png", "our dog").result["sheet"]
        self.mark = desk.mark_place(self.call, [[0.2, 0.2, 0.6, 0.6]]).result["mark"]

    def at(self, door):
        root = self.root
        return Call("en", door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)

    def make(self, words="a red ball", **settings):
        answer = drawing.make(self.call, words, card="circle_it", model="anima", settings={"mark": self.mark, **settings})
        return sheets.read(self.call).version(answer.result["version"])

    def finish(self, version):
        Image.new("RGB", (301, 200)).save(self.root / "output" / f"{version.id}.png")
        return sheets.change(self.call, self.sheet, version.id, state="done", picture=f"{version.id}.png", width=301, height=200)

    def test_the_graph_changes_the_marked_picture_as_much_as_was_said(self):
        self.make(denoise=0.8, seed=7)
        graph = self.started.call_args.args[1]
        said = [value for node in graph.values() for value in node["inputs"].values()]
        for value in (self.mark, f"underlight/brought-{self.sheet}.png [output]", 0.8, 7, "safe, a red ball"):
            self.assertIn(value, said)

    def test_the_graph_loads_the_files_that_get_ready_downloads(self):
        for choice in CARD.choices:
            bundle = catalogue()["bundles"][choice.model]["files"]
            loaded = {value for node in CARD.graph(choice, {}).values() for value in node["inputs"].values() if isinstance(value, str) and value.endswith(".safetensors")}
            self.assertEqual(loaded, {its["name"] for file in bundle if (its := catalogue()["files"][file])["folder"] != "detection"}, choice.id)

    def test_the_edit_model_gets_the_words_as_they_are_in_any_language(self):
        drawing.make(self.call, "把毛衣改成红色", card="circle_it", settings={"mark": self.mark, "seed": 7})
        said = [value for node in self.started.call_args.args[1].values() for value in node["inputs"].values()]
        for value in (self.mark, f"underlight/brought-{self.sheet}.png [output]", 7, "把毛衣改成红色"):
            self.assertIn(value, said)

    def test_a_model_that_sees_a_line_around_the_mark_is_told_what_it_is_for_and_to_take_it_away(self):
        for choice in CARD.choices:
            graph = CARD.graph(choice, {})
            drawn = any(node["inputs"].get("outline") for node in graph.values() if node["class_type"] == "UnderlightCutOut")
            told = [node["inputs"]["string"].partition("{}") for node in graph.values() if node["class_type"] == "StringReplace"]
            self.assertEqual([("Inside the magenta ring" in before, "remove the magenta ring" in after) for before, _, after in told], [(True, True)] * drawn, choice.id)

    def test_a_person_sees_which_models_can_change_the_place_and_what_each_costs(self):
        lora = {"name": "edit.safetensors", "bytes": 1.3e9}
        with mock.patch.object(desk, "missing", side_effect=lambda call, model: [lora] if model == "circle-it" else []), mock.patch.object(desk, "size_to_fetch", return_value="1.3 GB"):
            edits, fills = desk.ways_to_change(self.call).result["ways"]
        self.assertEqual((edits["id"], edits["here"], edits["denoise"], edits["stands"]), ("klein", True, False, True))
        self.assertEqual((fills["id"], fills["here"], fills["denoise"], fills["stands"]), ("anima", False, True, False))
        self.assertEqual((edits["fetch"], fills["fetch"], fills["time"]), ("", "1.3 GB", ""))

    def test_an_ai_hears_which_model_suits_which_wish_before_it_writes(self):
        self.call = self.at("chat")
        with mock.patch.object(desk, "missing", return_value=[]):
            answer = desk.mark_place(self.call, [[0.2, 0.2, 0.6, 0.6]])
        self.assertEqual([way["id"] for way in answer.result["models"]], [choice.id for choice in CARD.choices])
        for choice in CARD.choices:
            self.assertIn(choice.id, answer.result["which_model"])

    def test_a_picture_changed_by_one_model_is_changed_by_it_again(self):
        version = self.finish(self.make())
        with mock.patch.object(desk, "missing", return_value=[]):
            stands = [way["id"] for way in desk.ways_to_change(self.call, version=version.id).result["ways"] if way["stands"]]
        self.assertEqual(stands, ["anima"])

    def test_what_is_marked_is_taken_away_in_words_the_model_reads(self):
        for model in ("", "klein", "anima"):
            made = operations.run("draw", {"idea": "去掉圈里的", "card": "circle_it", "model": model, "settings": {"mark": self.mark}, "sheet": self.sheet, "gone": True}, self.at("page"))
            self.assertTrue(made["ok"], made)
            version = sheets.read(self.call).version(made["result"]["version"])
            self.assertEqual((version.idea, version.prompt, version.choice, "model" in version.touched), ("去掉圈里的", CARD.choice(version.choice).gone, model or "klein", bool(model)))

    def test_a_model_that_cannot_take_away_is_not_asked_to(self):
        able, not_able = CARD.choices[0], dataclasses.replace(CARD.choices[1], gone="")
        with mock.patch.object(shelf, "card", return_value=dataclasses.replace(CARD, choices=(able, not_able))):
            made = operations.run("draw", {"idea": "x", "card": "circle_it", "model": not_able.id, "settings": {"mark": self.mark}, "sheet": self.sheet, "gone": True}, self.at("page"))
        version = sheets.read(self.call).version(made["result"]["version"])
        self.assertEqual((version.choice, version.prompt), (able.id, able.gone))

    def test_the_same_mark_again_starts_from_the_same_picture_and_a_new_one_from_the_top(self):
        first = self.finish(self.make())
        again = self.finish(self.make("a blue ball"))
        self.assertEqual((first.source, again.source), ("v1", "v1"))
        self.mark = desk.mark_place(self.call, [[0.7, 0.7, 0.9, 0.9]]).result["mark"]
        self.assertEqual(self.make("a stone").source, again.id)

    def test_a_mark_changed_in_the_editor_comes_back_with_its_picture(self):
        version = self.finish(self.make())
        document = on_the_canvas.lay_sheet(self.call).result["document"]
        graph, mark = json.loads(json.dumps(self.started.call_args.args[1])), document["extra"]["underlight"]
        painted = "clipspace/painted.png [input]"
        (self.root / "input" / "clipspace").mkdir()
        (self.root / "input" / "clipspace" / "painted.png").write_bytes((self.root / "input" / self.mark).read_bytes())
        graph[next(id for id, name in mark["parts"].items() if name == "mark")]["inputs"]["image"] = painted
        kept, paper = from_editor.keep(self.call, graph, mark)
        self.assertEqual((paper, kept.settings["mark"], kept.source), (self.sheet, painted, version.source))
        self.finish(kept)
        self.mark = painted
        self.assertEqual(self.make().source, "v1")

    def test_a_picture_from_outside_keeps_every_value_and_its_transparency(self):
        with Image.open(self.root / "output" / f"underlight/brought-{self.sheet}.png") as kept, Image.open(self.root / "input" / "mine.png") as given:
            np.testing.assert_array_equal(np.asarray(kept), np.asarray(given))

    def test_the_page_cannot_name_files_outside_the_input_folder(self):
        secret = self.root / "secret.png"
        Image.new("RGB", (8, 8)).save(secret)
        self.assertTrue(bringing.bring_picture(self.at("chat"), str(secret)).result["sheet"])
        for file in (str(secret), "../secret.png"):
            with self.assertRaises(Trouble):
                bringing.bring_picture(self.at("page"), file)

    def test_what_is_no_picture_says_so_and_leaves_no_sheet(self):
        (self.root / "input" / "notes.txt").write_text("hello")
        before = len(sheets.recent(self.call))
        with self.assertRaises(Trouble) as raised:
            bringing.bring_picture(self.call, "notes.txt")
        self.assertEqual((raised.exception.code, len(sheets.recent(self.call))), ("not_a_picture", before))


if __name__ == "__main__":
    unittest.main()
