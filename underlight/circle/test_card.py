import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.cards import drawing, from_editor, on_the_canvas, shelf
from underlight.circle import bringing, desk
from underlight.hub import jobs, places, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.models import catalogue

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
        for patch in (folders, mock.patch.object(drawing, "missing", return_value=[])):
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
        answer = drawing.make(self.call, words, card="circle_it", settings={"mark": self.mark, **settings})
        return sheets.read(self.call).version(answer.result["version"])

    def finish(self, version):
        Image.new("RGB", (301, 200)).save(self.root / "output" / f"{version.id}.png")
        return sheets.change(self.call, self.sheet, version.id, state="done", picture=f"{version.id}.png", width=301, height=200)

    def test_the_graph_changes_the_marked_picture_as_much_as_was_said(self):
        self.make(how_much="change", seed=7)
        graph = self.started.call_args.args[1]
        said = [value for node in graph.values() for value in node["inputs"].values()]
        for value in (self.mark, f"underlight/brought-{self.sheet}.png [output]", "change", 7, "safe, a red ball"):
            self.assertIn(value, said)

    def test_the_graph_loads_the_files_that_get_ready_downloads(self):
        bundle = catalogue()["bundles"][CARD.choices[0].model]["files"]
        loaded = {value for node in CARD.graph(CARD.choices[0], {}).values() for value in node["inputs"].values() if isinstance(value, str) and value.endswith(".safetensors")}
        self.assertEqual(loaded, {catalogue()["files"][file]["name"] for file in bundle})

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
