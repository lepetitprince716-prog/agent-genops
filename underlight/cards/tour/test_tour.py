import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

from underlight.cards import shelf
from underlight.cards.tour import browser, chat, given, notes, report, same, seen, walk
from underlight.cards.tour.page import PageDoor, would_run
from underlight.cards.tour.desk import Desk, PersonDraws
from underlight.hub import Comfy, jobs, operations, places
from underlight.hub.talking import facts, following, trouble


class WhatTheyGet(unittest.TestCase):
    def test_every_card_of_ours_is_on_the_tour(self):
        ours = {*shelf.ours(), *shelf.entries()}
        self.assertEqual({card for card in ours if given.has(card)}, ours)

    def test_what_is_brought_lies_in_the_repository_and_is_small(self):
        files = {file for card in {*shelf.ours(), *shelf.entries()} for file in given.of(card).brings}
        self.assertLess(sum((given.CARDS / file).stat().st_size for file in files), 900_000)

    def test_steps_and_settings_are_ones_the_chat_and_the_card_know(self):
        steps = {op.name: op.schema["properties"] for op in operations.offered("chat")}
        for card in {*shelf.ours(), *shelf.entries()}:
            its = given.of(card)
            for step, asked in (*its.first, *([its.do] if its.do else ())):
                self.assertLessEqual({*asked}, {*steps[step]}, (card, step))
            self.assertTrue(its.page and its.page[-1][0] == "press", card)
            if its.do:
                continue
            draws = shelf.card(card)
            entry = shelf.entries().get(card)
            choice = draws.choice(entry.first["with"].get("model", "")) if entry and entry.first["with"].get("model") else draws.choices[0]
            known = {*draws.takes, *(control.id for control in draws.controls), *(dial.id for dial in choice.dials), "like", "exposure", "contrast", "warmth", "saturation"}
            self.assertLessEqual({*its.make.get("settings", ())}, known, card)
            self.assertTrue(its.make.get("prompt") or not choice.writing, f"{card} needs words")

    def test_holes_are_filled_and_settings_laid_over_each_other(self):
        self.assertEqual(given.filled({"cast": ["{sheet}"], "n": 2}, {"sheet": "abcd"}), {"cast": ["abcd"], "n": 2})
        self.assertEqual(given.over({"sheet": "a", "settings": {"mark": "m"}}, {"settings": {"seed": 1}}), {"sheet": "a", "settings": {"mark": "m", "seed": 1}})


class WhatTheChatSays(unittest.TestCase):
    def test_the_next_step_is_read_with_all_it_holds(self):
        said = 'sheet: abcd\nNEXT: make(card="circle_it", settings={"mark": "m (1), x"}) - Draw it\nREPAIR: open_desk()'
        self.assertEqual(following(said), ("make", {"card": "circle_it", "settings": {"mark": "m (1), x"}}))
        self.assertEqual(facts(said)["sheet"], "abcd")
        self.assertEqual(following("sheet: abcd"), ("", {}))

    def test_a_mistake_is_read_with_its_ways_out(self):
        said = 'pack_missing: It needs one: a pack.\nREPAIR: do_more(what="add_pack", with={"pack": "x"}) - Add it'
        self.assertEqual(trouble(said), {"code": "pack_missing", "say": "It needs one: a pack.", "repairs": [{"do": "add_pack", "with": {"pack": "x"}}]})


    def test_what_is_cut_for_its_place_is_seen_first_and_then_saved(self):
        door = chat.ChatDoor.__new__(chat.ChatDoor)
        door.desk = mock.Mock(sheet=lambda id: {"now": "v1", "versions": [{"id": "v1"}]})
        said = iter(['sheet: abcd\nlook: preview.png\nNEXT: save_as(sheet="abcd", cut_is_right=true) - Save it', "file: a.png"])
        with mock.patch.object(chat.settings, "read", return_value={}), mock.patch.object(chat.settings, "change"), mock.patch.object(chat.ChatDoor, "do", side_effect=lambda *_, **asked: next(said)) as do:
            its = door.save(given.Given(do=("save_as", {"sheet": "{sheet}", "place": "a3"})), {"sheet": "abcd"})
        self.assertEqual((its.file, "cut_is_right" in do.call_args_list[0].kwargs, do.call_args.kwargs["cut_is_right"]), ("a.png", False, True))


class Beginning(unittest.TestCase):
    def test_without_a_running_comfyui_it_says_what_to_start(self):
        where = places.Places(*[Path("nowhere")] * 5, {})
        with mock.patch.object(places, "last_start", return_value=places.LastStart("http://127.0.0.1:1", 1, "", (), "", where)), mock.patch.object(Comfy, "_ask", side_effect=ConnectionRefusedError), \
                mock.patch("sys.argv", ["tour"]), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(walk.main(), 2)
        self.assertIn("Start ComfyUI first", said.getvalue())

    def test_a_browser_that_does_not_come_up_is_ended_and_leaves_no_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            program, let_go = mock.Mock(**{"poll.return_value": 1}), mock.Mock()
            with mock.patch.object(tempfile, "tempdir", folder), mock.patch("underlight.poster.browser.start_quiet", return_value=(program, let_go)), self.assertRaises(browser.PageFailed):
                browser.Browser("a browser")
            self.assertEqual([*Path(folder).iterdir()], [])
        program.kill.assert_called_once()
        let_go.assert_called_once()


class WhatIsSeen(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def drawn(self, name, *, line=True, size=(64, 48)):
        picture = Image.new("RGB", size, "white")
        if line:
            ImageDraw.Draw(picture).line((0, 0, *size), fill="red", width=6)
        picture.save(self.folder / name)
        return self.folder / name

    def test_an_empty_picture_and_an_unchanged_one_are_told_apart_from_a_good_one(self):
        before, blank = self.drawn("a.png"), self.drawn("b.png", line=False)
        self.assertEqual(seen.facts(blank, before), {"size": [64, 48], "empty": True, "same_as_input": False})
        self.assertEqual(seen.facts(self.drawn("c.png", size=(128, 96)), blank), {"size": [128, 96], "empty": False, "same_as_input": False})
        self.assertTrue(seen.facts(self.drawn("d.png"), before)["same_as_input"])

    def test_black_lines_on_nothing_are_no_empty_picture(self):
        clear = Image.new("RGBA", (64, 48), (0, 0, 0, 0))
        ImageDraw.Draw(clear).line((0, 0, 64, 48), fill=(0, 0, 0, 255), width=4)
        clear.save(self.folder / "lines.png")
        self.assertFalse(seen.facts(self.folder / "lines.png", None)["empty"])

    def test_a_line_that_was_cut_off_is_visited_again(self):
        notes.write(self.folder, {"card": "a", "choice": "", "door": "chat", "state": "done"})
        with (self.folder / notes.FILE).open("a", encoding="utf-8") as file:
            file.write('{"card": "b", "cho')
        self.assertEqual([*notes.read(self.folder)], [("a", "", "chat")])
        notes.write(self.folder, {"card": "b", "choice": "", "door": "chat", "state": "done"})
        self.assertEqual({key[0] for key in notes.read(self.folder)}, {"a", "b"})

    def test_only_what_a_real_card_drew_becomes_seconds(self):
        one = {"card": "enlarge", "draws": "enlarge", "choice": "photo", "door": "chat", "state": "done", "next": 4.2, "on": "NVIDIA GeForce RTX 5080", "on_gb": 16}
        self.assertEqual(notes.for_cards([one, {**one, "choice": "quick", "stood_in": True}, {**one, "choice": "drawing", "state": "failed"}]), {"enlarge": {"photo": {"seconds": {"RTX 5080": 4.2}, "smallest_card": 16}}})

    def test_the_page_shows_input_and_result_and_the_trouble_in_full(self):
        known = {
            ("enlarge", "photo", "chat"): {"card": "enlarge", "choice": "photo", "door": "chat", "draws": "enlarge", "state": "done", "on": "a card", "on_gb": 16, "first": 3, "next": 2, "brought": ["enlarge/from.webp"], "pictures": ["pictures/enlarge.png"], "seen": [{"size": [4, 4]}], "wrong": ["same_as_input"]},
            ("light", "lamp", "chat"): {"card": "light", "choice": "lamp", "door": "chat", "draws": "light", "state": "failed", "on": "", "on_gb": 0, "trouble": {"code": "x", "say": "It <broke>", "detail": "line 7"}},
        }
        told = report.write(self.folder, [{"id": "enlarge", "name": "Enlarge", "models": []}, {"id": "light", "name": "Light", "models": []}], known).read_text("utf-8")
        for words in ("1 drawn, 1 failed", "pictures/enlarge.png", "given-enlarge-from.webp", "unchanged", "It &lt;broke&gt;", "line 7"):
            self.assertIn(words, told)

    def desk(self, queue):
        where = places.Places(places.PACK, self.folder, self.folder / "user", self.folder / "input", self.folder / "output", {})
        running = mock.Mock()
        running.get.side_effect = lambda path, **_: queue if path == "/queue" else {"devices": [{"type": "cuda", "name": "cuda:0 NVIDIA GeForce RTX 5080 : native", "vram_total": 16 * 2**30}]}
        running.post.return_value = {"ok": True, "result": {}}
        with mock.patch("underlight.cards.tour.desk.Comfy", return_value=running):
            return Desk(places.LastStart("http://127.0.0.1:1", 1, "", (), "", where), self.folder)

    def test_a_twin_holds_the_same_and_goes_away_too(self):
        desk = self.desk({})
        folder = self.folder / "user" / "underlight" / "sheets"
        folder.mkdir(parents=True)
        (folder / "aaaa.json").write_text(json.dumps({"id": "aaaa", "title": "a boat", "versions": []}))
        twin = desk.twin("aaaa")
        self.assertEqual(json.loads((folder / f"{twin}.json").read_text("utf-8")), {"id": twin, "title": "a boat", "versions": []})
        self.assertIn(twin, desk.mine)

    def test_an_order_from_the_page_ends_before_the_queue(self):
        desk = self.desk({})

        def draws(name, asked, call):
            self.assertEqual((name, call.door, asked["settings"]), ("draw", "page", {"picture": "v1", "scale": 2}))
            jobs.start(call, {"1": {}}, "aaaa", "v2", 3)
            return {"ok": True, "result": {}}

        with mock.patch.object(jobs, "start") as queue, mock.patch.object(operations, "run", side_effect=draws):
            job = would_run(desk, {"card": "enlarge", "settings": {"picture": "v1", "scale": 4}}, {"settings": {"scale": 2}}, "")
            self.assertIs(jobs.start, queue)
        queue.assert_not_called()
        self.assertEqual(job, {"graph": {"1": {}}, "sheet": "aaaa", "version": "v2"})
        self.assertIn("aaaa", desk.mine)

    def test_a_sheet_the_page_made_by_itself_goes_away_too_and_the_button_is_answered(self):
        desk, browser, answers = self.desk({}), mock.Mock(said=[]), {}
        folder = self.folder / "user" / "underlight" / "sheets"
        folder.mkdir(parents=True)
        (folder / "hers.json").write_text("{}")
        browser.answers.side_effect = lambda **by_name: answers.update(by_name)
        browser.js.side_effect = lambda body, *_: "made" if "hash" in body else False

        def press(selector, **_):
            if selector == "#draw":
                self.assertFalse(answers["draw"]({"idea": "a dancer", "sheet": "hers"})["ok"])

        browser.press.side_effect = press
        gets = given.Given(make={"idea": "a dancer"}, page=(["type", "#words"], ["press", "#draw"]))
        found = PageDoor(desk, browser).visit({"id": "pose_first", "envelope": "draw"}, gets, {}, "pose_first")
        self.assertEqual((found["step"], found["sent"]["idea"]), ("draw", "a dancer"))
        self.assertEqual(desk.mine, {"made"})

    def test_two_jobs_are_the_same_but_for_the_lots_the_sheet_and_the_words_around(self):
        desk = self.desk({})
        desk._definitions = {"Draw": {"input": {"required": {}}}}

        def graph(seed, words, file, steps=8):
            return {"1": {"class_type": "Draw", "inputs": {"seed": seed, "text": words, "name": file, "steps": steps}}}

        words = "a small red boat in the harbour"
        mine = {"graph": graph(1, words, "sheet-aaaa"), "sheet": "aaaa"}
        self.assertEqual(same.told(desk, mine, {"graph": graph(2, f"safe, {words}, ink", "sheet-bbbb"), "sheet": "bbbb"}), {"same": True, "differs": []})
        self.assertEqual(same.told(desk, mine, {"graph": graph(2, "from", "sheet-aaaa", 9)})["differs"], ["1.steps: 8 became 9", f"1.text: {words!r} became 'from'"])

    @staticmethod
    def job(client, sheet=""):
        return [0, "p", {}, {"client_id": client, "extra_pnginfo": {"workflow": {"extra": {"underlight": {"sheet": sheet}}}}}, []]

    def test_it_stops_when_somebody_else_draws_and_not_for_its_own(self):
        desk = self.desk({"queue_running": [self.job("underlight", "mine")], "queue_pending": []})
        self.assertEqual((desk.card, desk.card_gb), ("NVIDIA GeForce RTX 5080", 16))
        with self.assertRaises(PersonDraws):
            desk.heed()
        desk.keep_apart("mine")
        desk.heed()
        with self.assertRaises(PersonDraws):
            self.desk({"queue_running": [], "queue_pending": [self.job("a browser")]}).heed()

    def test_its_sheets_leave_the_desk_and_the_persons_stay(self):
        data, output = self.folder / "user" / "underlight", self.folder / "output"
        (data / "sheets").mkdir(parents=True)
        output.mkdir()
        for sheet in ("mine", "hers"):
            (output / f"{sheet}.png").write_bytes(b"x")
            (data / "sheets" / f"{sheet}.json").write_text(json.dumps({"versions": [{"pieces": [{"file": f"{sheet}.png"}]}]}))
        self.desk({}).keep_apart("mine")
        self.desk({}).put_away()  # another run of the tour, after one that was ended hard
        self.assertEqual([path.name for path in (data / "sheets").iterdir()], ["hers.json"])
        self.assertEqual([path.name for path in output.iterdir()], ["hers.png"])
        self.assertTrue((self.folder / "put away" / "sheets" / "mine.json").is_file())


if __name__ == "__main__":
    unittest.main()
