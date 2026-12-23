import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.cards import drawing, from_editor, on_the_canvas
from underlight.circle import bringing
from underlight.hub import jobs, places, sheets, tasks
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.models import DownloadStopped
from underlight.poster import compositions, faces, getting, script_of, setting

NODES = json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))
WORDS = "title: Night Concert\nwhen: Friday, 8 pm"


def poster(look="wall", voice="loud"):
    line = {"role": "title", "words": "Night Concert", "voice": voice, "way": "across", "align": "left", "loud": False, "ink": "#ffffff", "rows": [{"text": "Night Concert", "size": 90, "x": 40, "y": 200}]}
    return {"look": look, "voice": voice, "script": "latin", "canvas": [1000, 664.45], "at": [0, 0], "tall": 664.45, "paper": "", "blocks": [line]}


class Card(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = lambda path: {kind: NODES[kind]} if (kind := path.removeprefix("/object_info/")) in NODES else {"devices": [{"name": "none"}]}
        root = self.root
        self.call = Call("en", "chat", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)
        self.started = self.patch(jobs, "start")
        self.fonts = self.patch(getting, "here")
        self.proposed = self.patch(setting, "propose", return_value=[poster("wall"), poster("tower", "tin"), poster("open", "book")])
        for name in ("input", "output"):
            (root / name).mkdir()
        Image.new("RGB", (301, 200), "#203050").save(root / "input" / "mine.png")
        self.sheet = bringing.bring_picture(self.call, "mine.png", "our dog").result["sheet"]

    def patch(self, *where, **how):
        patch = mock.patch.object(*where, **how)
        self.addCleanup(patch.stop)
        return patch.start()

    def make(self, **given):
        answer = drawing.make(self.call, "a concert", card="lettering", settings={"poster": given})
        return sheets.read(self.call).version(answer.result["version"])

    def finish(self, version):
        Image.new("RGB", (301, 200)).save(self.root / "output" / f"{version.id}.png")
        return sheets.change(self.call, self.sheet, version.id, state="done", picture=f"{version.id}.png", width=301, height=200)

    def refused(self, **given):
        with self.assertRaises(Trouble) as raised:
            self.make(**given)
        return raised.exception

    def test_three_are_proposed_one_is_kept_and_words_never_lie_on_words(self):
        three = self.finish(self.make(words=WORDS, keep_clear=[[0.2, 0.2, 0.6, 0.6]]))
        self.assertEqual([one["look"] for one in three.settings["poster"]["shown"]], ["wall", "tower", "open"])
        self.assertEqual(self.proposed.call_args.kwargs["keep_clear"], [(0.2, 0.2, 0.6, 0.6)])
        kept = self.finish(self.make(pick=2))
        self.assertEqual([one["look"] for one in kept.settings["poster"]["shown"]], ["tower"])
        self.assertEqual((three.source, kept.source), ("v1", "v1"))
        graph = self.started.call_args.args[1]
        letters = next(node["inputs"] for node in graph.values() if node["class_type"] == "UnderlightLetters")
        self.assertEqual((letters["words"], json.loads(letters["poster"])["shown"][0]["voice"]), (WORDS, "tin"))
        self.assertEqual(next(node["inputs"]["image"] for node in graph.values() if node["class_type"] == "LoadImage"), f"underlight/brought-{self.sheet}.png [output]")

    def test_what_cannot_be_done_is_told_with_a_way_out(self):
        self.assertEqual(self.refused().repairs[0].do, "list_cards")
        self.finish(self.make(words=WORDS))
        self.assertEqual(self.refused(pick=4).code, "unknown_poster")
        self.assertEqual(self.refused(words=WORDS, voice="fancy").code, "not_a_choice")
        self.assertEqual(self.refused(words=WORDS, keep_clear=[[0, 0, 200, 90]]).code, "poster_unclear")
        self.assertEqual(self.refused(words=WORDS, font="Arial").code, "poster_unclear")
        self.proposed.return_value = []
        self.assertEqual(self.refused(words=WORDS).code, "words_too_long")

    def test_words_changed_in_the_editor_are_set_anew(self):
        self.finish(self.make(words=WORDS))
        mark = on_the_canvas.lay_sheet(self.call).result["document"]["extra"]["underlight"]
        graph = json.loads(json.dumps(self.started.call_args.args[1]))
        letters = next(node["inputs"] for node in graph.values() if node["class_type"] == "UnderlightLetters")
        self.assertEqual(len(from_editor.keep(self.call, copy.deepcopy(graph), mark)[0].settings["poster"]["shown"]), 3)
        letters["words"] = "Late Concert"
        kept, paper = from_editor.keep(self.call, graph, mark)
        self.assertEqual((paper, kept.settings["poster"], kept.source), (self.sheet, {"words": "Late Concert", "shown": []}, "v1"))


class Reading(unittest.TestCase):
    def test_only_what_the_drawing_needs_gets_through(self):
        given = poster()
        given["blocks"][0]["onclick"] = given["url"] = "x"
        self.assertEqual(compositions.read([given]), compositions.read([poster()]))
        for wrong in ({"paper": "url(x)"}, {"look": "best"}, {"canvas": [1e9, 5]}, {"tall": True}, {"blocks": [{}]}):
            with self.assertRaises(Trouble):
                compositions.read([{**poster(), **wrong}])

    def test_the_script_is_told_from_the_words(self):
        for words, language, script in (("Concert", "ja", "latin"), ("山上見", "en", "hant"), ("还有三页", "en", "hans"), ("山上", "ja", "ja"), ("鯖まつり", "en", "ja"), ("악어", "en", "ko"), ("山上", "zh-Hant", "hant")):
            self.assertEqual(script_of(words, language), script, words)


class Getting(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.call = Call("en", "chat", places.Places(places.PACK, self.root, self.root / "user", self.root, self.root, {}), None, patience=15)

    def test_the_typefaces_of_one_script_are_fetched_and_no_others(self):
        def fetch(file, target, report, moved):
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("wb") as out:
                out.truncate(file["bytes"])

        with mock.patch.object(getting, "fetch_file", side_effect=fetch) as fetched:
            getting.here(self.call, "ko")
            getting.here(self.call, "ko")
        self.assertEqual(getting.absent(self.call, "ko"), [])
        self.assertTrue(getting.absent(self.call, "ja"))
        names = [call.args[0]["name"] for call in fetched.call_args_list]
        self.assertEqual(sorted(names), sorted({face.file for face in faces() if {"ko", "latin"} & {*face.scripts}}))

    def test_no_connection_is_told_and_can_be_tried_again(self):
        with mock.patch.object(getting, "fetch_file", side_effect=DownloadStopped(0, False)), self.assertRaises(Trouble) as raised:
            getting.here(self.call, "latin")
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].do), ("fonts_unreachable", "get_fonts"))


if __name__ == "__main__":
    unittest.main()
