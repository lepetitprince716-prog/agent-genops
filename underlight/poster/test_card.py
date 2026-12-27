import copy
import hashlib
import http.server
import json
import sys
import tempfile
import threading
import unittest
import zlib
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.cards import drawing, from_editor, on_the_canvas
from underlight.circle import bringing
from underlight.hub import jobs, operations, places, sheets, tasks
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.models import DownloadStopped
from underlight.poster import Face, compositions, desk, faces, getting, script_of, setting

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

    def test_one_of_three_is_picked_like_any_other_of_several_pictures(self):
        three = self.finish(self.make(words=WORDS))
        told = operations.run("pick_one", {"number": 2}, self.call)
        self.assertTrue(told["ok"], told)
        kept = self.finish(sheets.read(self.call, self.sheet).version())
        self.assertEqual([one["look"] for one in kept.settings["poster"]["shown"]], ["tower"])
        for number in (0, 4):
            self.assertFalse(operations.run("pick_one", {"number": number, "version": three.id}, self.call)["ok"])
        self.assertTrue(operations.run("pick_one", {"number": 3}, self.call)["ok"], "the three still lie below the one")
        self.assertEqual(self.proposed.call_count, 1)

    def test_other_words_on_the_poster_that_was_kept_change_nothing_else(self):
        later = WORDS.replace("Friday", "Saturday")
        said = {**poster("tower", "tin"), "paper": "#4350a6"}
        reword = self.patch(setting, "reword", return_value=said)
        three = self.finish(self.make(words=WORDS))
        self.proposed.reset_mock()
        with self.subTest("one of three, with other words at once"):
            made = self.make(pick=2, words=later)
            self.assertEqual((made.settings["poster"]["words"], len(made.settings["poster"]["shown"])), (later, 1))
            self.assertEqual(reword.call_args.args[1]["look"], "tower")
        self.finish(self.make(pick=2, version=three.id))
        for day, more in (("Saturday", {}), ("Sunday", {"look": "tower"}), ("Monday", {"look": "tower", "voice": "tin"})):
            with self.subTest(more):
                made = self.make(words=WORDS.replace("Friday", day), **more)
                self.assertEqual((made.settings["poster"]["shown"], made.source), (compositions.read([said]), "v1"))
        self.assertEqual(self.proposed.call_count, 0)
        with self.subTest("three stay when the same words come in another script, until new ones are asked for"):
            three = self.finish(self.make(words=WORDS, anew=True))
            self.proposed.reset_mock()
            self.assertEqual(self.make(words="title: 夜场", version=three.id).settings["poster"]["shown"], compositions.read([said] * 3))
            self.assertEqual(self.proposed.call_count, 0)
        for more in ({"anew": True}, {"look": "open"}):
            with self.subTest(more):
                self.assertEqual(len(self.make(words=later, **more).settings["poster"]["shown"]), 3)

    def test_a_picture_that_changed_since_gets_the_words_it_wore(self):
        self.finish(self.make(words=WORDS))
        lies = sheets.read(self.call).version("v1")
        later = sheets.add(self.call, self.sheet, card="draw_beyond", choice="", source="v1", state="done", picture=lies.picture, pieces=lies.pieces, width=301, height=200)
        told = desk.take_letters(replace(self.call, door="page"), self.sheet, later.id).result
        self.assertEqual((told["poster"], told["wrote"]), (None, WORDS))

    def test_the_voice_a_poster_tells_can_be_named(self):
        self.make(words=WORDS, voice="here")
        self.assertEqual(self.proposed.call_args.kwargs["voice"], "here")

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
        band = sheets.Version("v9", "lettering", "letters", settings={"poster": {"words": "x", "shown": [{**poster("tower", "tin"), "canvas": [1000, 800]}]}})
        self.assertEqual([*desk._larger_with_a_band(mock.Mock(), band)], ["why_larger"])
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
        self.at = lambda door, **more: Call("en", door, places.Places(places.PACK, self.root, self.root / "user", self.root / "input", self.root / "output", {}), mock.Mock(), patience=15, **more)
        self.call = self.at("chat")
        getting._going.clear()
        patch = mock.patch.object(getting, "fetch_file", side_effect=self.fetch)
        self.fetched = patch.start()
        self.addCleanup(patch.stop)

    def fetch(self, file, target, report, note):
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as out:
            out.truncate(file["bytes"])

    def after(self, answer):
        """Let what was begun come to its end."""
        return tasks.wait(answer["result"]["task"], 20)

    def test_the_typefaces_of_one_script_are_fetched_after_a_yes_and_no_others(self):
        asked = operations.run("get_fonts", {"script": "ko"}, self.call)
        self.assertEqual(self.fetched.call_count, 0, asked)
        self.assertIn(getting.size_of(self.call, "ko"), json.dumps(asked))
        for script in ("hans", "hant", "ja", "ko"):
            files = [face.file for face in getting.absent(self.call, script)]
            self.assertEqual(len(files), len({*files}), f"{script}: a file that speaks with two voices comes once")
        self.assertEqual(self.after(operations.run("get_fonts", {"script": "ko"}, self.at("page"))).state, "done")
        getting.here(self.call, "ko", ["loud"])
        self.assertEqual(getting.absent(self.call, "ko"), [])
        self.assertTrue(getting.absent(self.call, "ja"))
        names = [call.args[0]["name"] for call in self.fetched.call_args_list]
        self.assertEqual(sorted(names), sorted({face.file for face in faces() if "ko" in face.scripts}))
        self.assertEqual(getting.absent(self.call, "latin"), [], "Latin letters come along")

    def test_a_poster_from_a_chat_asks_for_no_byte(self):
        """Also with a voice that is named, and with a poster that was set elsewhere."""
        self.call.comfy.get.side_effect = lambda path: {kind: NODES[kind]} if (kind := path.removeprefix("/object_info/")) in NODES else {"devices": [{"name": "none"}]}
        for name in ("input", "output"):
            (self.root / name).mkdir()
        Image.new("RGB", (301, 200), "#203050").save(self.root / "input" / "mine.png")
        sheet = bringing.bring_picture(self.call, "mine.png", "our dog").result["sheet"]
        here = {**poster(voice="here"), "script": "hans"}
        here["blocks"][0]["voice"] = "here"
        make = lambda **given: operations.run("make", {"idea": "a market", "card": "lettering", "sheet": sheet, "settings": {"poster": given}}, self.call)
        with mock.patch.object(jobs, "start"), mock.patch.object(setting, "propose", return_value=[here]) as proposed:
            made = make(words="夜市")
            self.assertTrue(made["ok"], made)
            self.assertNotIn("tell_the_person", made["result"], "the AI goes on working here and tells nobody")
            told = desk._more_typefaces(self.call, mock.Mock(card=desk.CARD, settings={"poster": {"shown": [here]}}))
            self.assertIn(getting.size_of(self.call, "hans"), told["tell_the_person"])
            for given in ({"words": "夜市", "voice": "loud"}, {"words": "夜市", "shown": [{**poster(), "script": "hans"}]}):
                told = make(**given)["trouble"]
                self.assertEqual((told["code"], told["facts"]["size"], told["repairs"][0]["do"]), ("fonts_wanted", getting.size_of(self.call, "hans"), "get_fonts"))
            proposed.side_effect = setting.NoTypeface
            self.assertEqual(make(words="夜市")["trouble"]["code"], "fonts_wanted")
        self.assertEqual(self.fetched.call_count, 0)

    def test_who_comes_while_they_are_on_their_way_waits_for_them(self):
        go = threading.Event()
        self.fetched.side_effect = lambda *given: (go.wait(20), self.fetch(*given))
        begun = operations.run("get_fonts", {"script": "ko"}, self.at("page"))
        with self.assertRaises(Trouble) as raised:
            getting.here(replace(self.call, patience=5.1), "ko", ["loud"])
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].do), ("fonts_on_the_way", "wait"))
        go.set()
        self.after(begun)
        getting.here(self.call, "ko", ["loud"])

    def test_one_typeface_out_of_a_large_archive_asks_for_its_own_bytes_only(self):
        letters, packer = b"letters" * 5000, zlib.compressobj(wbits=-zlib.MAX_WBITS)
        packed = packer.compress(letters) + packer.flush()
        archive, asked = b"other fonts" * 300 + packed + b"and more" * 900, []

        class Answers(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                first, last = map(int, self.headers["Range"].removeprefix("bytes=").split("-"))
                asked.append(last - first + 1)
                part = archive[first:last + 1]
                self.send_response(206)
                self.send_header("Content-Length", str(len(part)))
                self.end_headers()
                self.wfile.write(part)

            def log_message(self, *_):
                pass

        with http.server.HTTPServer(("127.0.0.1", 0), Answers) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            face = Face("x", "loud", ("hans",), "x.otf", "X", len(letters), hashlib.sha256(letters).hexdigest(), ({"host": "here", "url": f"http://127.0.0.1:{server.server_port}/a.zip"},), packed=(3300, len(packed)))
            getting._from_an_archive(face, face.path(self.root), lambda done, doing: None)
            self.assertEqual((face.path(self.root).read_bytes(), asked), (letters, [len(packed)]))
            with self.assertRaises(DownloadStopped):
                getting._from_an_archive(replace(face, file="y.otf", sha256="0" * 64), self.root / "y.otf", lambda done, doing: None)
            self.assertFalse((self.root / "y.otf").exists())
            server.shutdown()

    def test_no_connection_is_told_and_can_be_tried_again(self):
        self.fetched.side_effect = DownloadStopped(0, False)
        task = self.after(operations.run("get_fonts", {"script": "ko"}, self.at("page")))
        self.assertEqual((task.trouble["code"], task.trouble["repairs"][0]["do"]), ("fonts_unreachable", "get_fonts"))


if __name__ == "__main__":
    unittest.main()
