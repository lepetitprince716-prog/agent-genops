import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

from underlight import words
from underlight.cards import foreign, pretend, shelf, test_wishes
from underlight.cards.pretend import with_cards
from underlight.desk import letter, noted, opening, waiting
from underlight.hub import jobs, operations, places, settings, sheets, tasks, texts
from underlight.hub.call import Call
from underlight.machine import Computer
from underlight.models import choosing, files, folders, told_size

CARD = "text_to_picture"


class Desk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.call = Call("en", "page", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy())
        self.here = mock.patch("underlight.cards.drawing.missing", return_value=[])
        self.here.start()
        self.addCleanup(self.here.stop)
        pretend.one_at_a_time(self.call)

    def do(self, name, **given):
        answer = operations.run(name, given, self.call)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def top(self, sheet):
        return sheets.read(self.call, sheet).version()

    def by_ai(self):
        given = {"idea": "a fox", "prompt": "a fox under a paper lamp", "added": "a lamp", "written_by": "Claude", "settings": {"shape": "tall"}}
        return operations.run("make", given, replace(self.call, door="chat"))["result"]["sheet"]

    def shape(self, sheet):
        return shelf.card(CARD).standing(self.top(sheet).settings, shelf.card(CARD).choice(self.top(sheet).choice)).get("shape")


class Drawing(Desk):
    def test_another_try_keeps_the_words_of_the_ai_and_changes_the_seed(self):
        sheet = self.by_ai()
        first = self.top(sheet)
        self.do("draw", idea="a fox", sheet=sheet)
        second = self.top(sheet)
        self.assertEqual((second.prompt, second.added, second.written_by, self.shape(sheet)), (first.prompt, "a lamp", "Claude", "tall"))
        self.assertNotEqual(second.settings["seed"], first.settings["seed"])
        self.assertEqual(second.touched, ())

    def test_words_for_the_model_can_be_changed_by_hand_and_changed_back(self):
        sheet = self.by_ai()
        self.do("turn_by_hand", sheet=sheet, settings={"prompt": "a fox under a blue lamp"})
        self.do("draw", idea="a fox", sheet=sheet)
        top = self.top(sheet)
        self.assertEqual((top.idea, top.prompt, top.written_by, top.wrote), ("a fox", "a fox under a blue lamp", "Claude", "a fox under a paper lamp"))
        self.do("draw", idea="a fox", sheet=sheet)
        self.assertEqual((self.top(sheet).prompt, self.top(sheet).wrote), (top.prompt, top.wrote))
        self.do("turn_by_hand", sheet=sheet, settings={"prompt": "a fox under a paper lamp"})
        self.do("draw", idea="a fox", sheet=sheet)
        self.assertEqual(self.top(sheet).prompt, "a fox under a paper lamp")

    @with_cards("flat_colours")
    def test_a_drawing_is_coloured_like_another_picture_without_a_word(self):
        self.call.places.output.mkdir()
        laid = []
        for name in ("lines", "boat"):
            picture = Image.new("RGB", (64, 64), "white" if name == "lines" else "red")
            ImageDraw.Draw(picture).rectangle((16, 16, 48, 48), outline="black", width=3)
            picture.save(self.call.places.output / f"{name}.png")
            sheet = sheets.new(self.call, name)
            sheets.add(self.call, sheet.id, card="", choice="", picture=f"{name}.png", state="done", width=64, height=64)
            laid.append(sheet.id)
        with mock.patch.object(jobs, "start") as started, mock.patch("underlight.cards.laying.lay"):
            self.do("draw", idea="", card="flat_colours", model="picture", sheet=laid[0], settings={"like": laid[1], "ground": False})
        started.assert_called_once()

    def test_the_same_picture_again_keeps_the_seed(self):
        sheet = self.by_ai()
        seed = self.top(sheet).settings["seed"]
        self.do("draw", idea="a fox", sheet=sheet, exactly=True)
        self.assertEqual(self.top(sheet).settings["seed"], seed)

    def test_changed_words_drop_the_words_of_the_ai(self):
        sheet = self.by_ai()
        self.do("draw", idea="a red fox", sheet=sheet, settings={"shape": "square"})
        top = self.top(sheet)
        self.assertIn("a red fox", top.prompt)
        self.assertNotIn("paper lamp", top.prompt)
        self.assertEqual((top.written_by, top.added, top.touched, self.shape(sheet)), ("", "", ("width", "height"), "square"))

    def test_changed_words_keep_the_settings_that_the_page_shows(self):
        sheet = self.by_ai()
        self.do("draw", idea="a red fox", sheet=sheet)
        self.assertEqual((self.shape(sheet), self.top(sheet).touched), ("tall", ()))

    def test_a_sentence_put_into_english_stays_in_use_until_a_model_reads_the_sentence_itself(self):
        sheet = self.do("draw", idea="沙滩上的一条狗", model="anima")["sheet"]
        sheets.change(self.call, sheet, "v1", prompt="safe, a dog on a beach", written_by=words.BY)
        self.do("draw", idea="沙滩上的一条狗", sheet=sheet, settings={"steps": 12})
        self.assertEqual((self.top(sheet).prompt, self.top(sheet).written_by), ("safe, a dog on a beach", words.BY))
        self.do("draw", idea="沙滩上的一条狗", sheet=sheet, model="moss")
        self.assertEqual((self.top(sheet).prompt, self.top(sheet).written_by), ("沙滩上的一条狗", ""))

    def test_english_that_the_person_changed_goes_along_to_every_model(self):
        sheet = self.do("draw", idea="沙滩上的一条狗", model="anima")["sheet"]
        sheets.change(self.call, sheet, "v1", prompt="safe, a dog on a beach", written_by=words.BY)
        self.do("turn_by_hand", sheet=sheet, settings={"prompt": "safe, two dogs on a beach"})
        self.do("draw", idea="沙滩上的一条狗", sheet=sheet, model="moss")
        self.assertEqual((self.top(sheet).prompt, self.top(sheet).wrote), ("safe, two dogs on a beach", "safe, a dog on a beach"))

    def test_the_next_picture_starts_from_the_version_on_top(self):
        sheet = self.by_ai()
        self.do("draw", idea="a red fox", sheet=sheet)
        self.do("put_on_top", sheet=sheet, version="v1")
        self.do("draw", idea="a fox", sheet=sheet)
        self.assertEqual((self.top(sheet).source, self.top(sheet).prompt), ("v1", "a fox under a paper lamp"))


    def test_what_the_page_no_longer_holds_stays_as_drawn_and_is_free(self):
        sheet = self.by_ai()
        self.do("draw", idea="a fox", sheet=sheet, settings={"shape": "square", "steps": 12}, model="anima")
        self.assertEqual(self.top(sheet).touched, ("width", "height", "steps", "model"))
        self.do("draw", idea="a fox", sheet=sheet, settings={"steps": 12})
        self.assertEqual((self.top(sheet).touched, self.top(sheet).settings["steps"], self.shape(sheet)), (("steps",), 12, "square"))

    def test_a_dial_the_other_model_does_not_have_is_left_out(self):
        sheet = self.by_ai()
        self.do("draw", idea="a red fox", sheet=sheet, settings={"sampler": "er_sde", "steps": 12}, model="anima")
        self.do("draw", idea="a red fox", sheet=sheet, settings={"sampler": "er_sde", "steps": 12, "height": 1216, "width": 832}, model="moss")
        self.assertEqual((self.top(sheet).touched, {"sampler", "steps"} & {*self.top(sheet).settings}), (("width", "height", "model"), set()))

    def test_the_answer_of_an_ai_does_not_turn_what_is_held(self):
        sheet = self.do("take_answer", answer="PROMPT: a fox\nSHAPE: tall\nBY: Kimi", idea="狐狸", settings={"width": 1024, "height": 1024})["sheet"]
        self.assertEqual((self.shape(sheet), self.top(sheet).touched), ("square", ("width", "height")))


class Waiting(Desk):
    def setUp(self):
        super().setUp()
        for patch in (
            mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 32)),
            mock.patch.object(folders, "model_folders", list), mock.patch.object(folders, "downloads_folder", lambda: None),  # not those of whoever runs this
        ):
            patch.start()
            self.addCleanup(patch.stop)
        with waiting._waiter:  # whoever waited in the test before is gone
            pass

    def test_an_idea_is_drawn_once_when_its_model_arrives(self):
        self.assertIn("a dog on a beach", self.waits("draw").prompt)

    def test_a_model_that_came_in_part_is_waited_for_as_well(self):
        with mock.patch("underlight.cards.drawing.half_there", return_value=(1, 2)):
            self.assertIn("a dog on a beach", self.waits("draw").prompt)

    def test_an_answer_waits_with_its_words(self):
        self.assertEqual(self.waits("take_answer", answer="PROMPT: a wet dog, low sun").prompt, "a wet dog, low sun")

    def test_an_idea_waits_also_for_a_model_that_the_person_wants_against_advice(self):
        with mock.patch("underlight.cards.drawing.fit", return_value="card"), mock.patch("underlight.cards.drawing.arriving", return_value=True):
            self.assertIn("a dog on a beach", self.waits("draw").prompt)

    def test_after_a_restart_an_answer_is_drawn_also_when_a_telephone_opens_the_page_first(self):
        """Another device may not send one, and this one was sent at the computer."""
        settings.change(self.call, "desk", waiting={"do": "take_answer", "given": {"idea": "a dog on a beach", "card": CARD, "answer": "PROMPT: a wet dog, low sun"}})
        operations.run("open_page", {}, replace(self.call, far=True))
        until = time.monotonic() + 5
        while waiting.kept(self.call) and time.monotonic() < until:
            time.sleep(0.02)
        self.assertEqual([paper.version().prompt for paper in sheets.recent(self.call)], ["a wet dog, low sun"])

    def waits(self, do, **more):
        with mock.patch.object(waiting, "_LOOK_AGAIN", 0.02), mock.patch("underlight.cards.drawing.missing", return_value=[{"name": "a file", "bytes": 1}]) as missing:
            self.do("draw_when_ready", do=do, given={"idea": "a dog on a beach", "card": CARD, "model": "", "settings": {}, "sheet": "", **more})
            time.sleep(0.1)
            self.assertEqual(sheets.recent(self.call), [])
            self.assertEqual(self.do("open_page")["waiting"]["given"]["idea"], "a dog on a beach")
            missing.return_value = []
            until = time.monotonic() + 5
            while waiting.kept(self.call) and time.monotonic() < until:
                time.sleep(0.02)
        self.assertEqual([len(paper.versions) for paper in sheets.recent(self.call)], [1])
        self.assertIsNone(waiting.kept(self.call))
        return sheets.recent(self.call)[0].version()


class Opening(Desk):
    def test_the_page_gets_what_it_draws(self):
        sheet = self.by_ai()
        self.do("choose", language="ja", depth="more")
        page = self.do("open_page")
        self.assertEqual((page["language"], page["depth"], page["sheet"]["id"], page["first_start"]), ("ja", "more", sheet, False))
        self.assertEqual(self.do("open_page", language="ko")["language"], "ko")
        self.assertIn(CARD, [card["id"] for card in page["cards"]])

    def test_a_sheet_that_lies_far_below_the_newest_is_on_the_table_when_the_address_names_it(self):
        sheet = self.by_ai()
        os.utime(self.call.places.data / "sheets" / f"{sheet}.json", (1e9, 1e9))
        for number in range(50):
            sheets.new(self.call, str(number))
        page = self.do("open_page", sheet=sheet)
        self.assertNotIn(sheet, [paper["id"] for paper in page["sheets"]])
        self.assertEqual((page["sheet"] or {}).get("id"), sheet)
        self.assertIsNone(self.do("open_page", sheet="gone")["sheet"])

    def test_the_first_start_is_for_those_without_a_model(self):
        with mock.patch.object(opening, "missing", return_value=[{"name": "a file", "bytes": 1}]), mock.patch.object(places, "IS_PIECE", False):
            with mock.patch.object(places, "IS_PIECE", True):
                self.assertFalse(self.do("open_page")["first_start"], "who took one part alone asked for no model")
            self.assertTrue(self.do("open_page")["first_start"])
            with mock.patch.object(opening.tasks, "recent", return_value=[tasks.Task("t-1", "download", {}, "running", 1, 2)]):
                self.assertFalse(self.do("open_page")["first_start"], "a model is on its way already")
            self.do("choose", begun=True)
            self.assertFalse(self.do("open_page")["first_start"])

    def test_the_page_hears_what_was_not_understood_and_which_letters_cannot_be_written(self):
        absent = lambda call, model, known=None: [] if model == "anima-turbo" else [{"name": model, "bytes": 13_000_000_000}]  # noqa: E731

        def about(idea, prompt, by=words.BY, model="anima"):
            sheet = self.do("draw", idea=idea, model=model)["sheet"]
            sheets.change(self.call, sheet, "v1", prompt=prompt, written_by=by)
            with mock.patch.object(noted, "missing", side_effect=absent), mock.patch.object(foreign, "missing", side_effect=absent), mock.patch.object(choosing, "missing", side_effect=absent), \
                    mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)):
                return self.do("about_words", sheet=sheet, version="v1")

        self.assertEqual(about("啊呜咕噜叽里呱啦", "safe, 啊呜咕噜叽里呱啦"), {"unread": True})
        self.assertEqual(about("рыжая лиса", "safe, a red fox"), {"guessed": True})
        self.assertEqual(about("爷爷在吃螺旋藻", "safe, grandfather eating algae"), {"unsure": ["螺旋藻"]})
        self.assertEqual(about("下雨的晚上", "safe, a rainy night"), {})
        self.assertEqual(about("隣で柴犬が寝ている", "safe, A Shiba Inu sleeps beside a gun"), {"unsure": ["gun"]})
        self.assertEqual(about("看板に営業中って書いてある店", "看板に営業中って書いてある店", by="", model="moss-turbo"), {"letters": ["営業中"]})
        self.assertEqual(about("a cat", "safe, a cat", by=""), {})
        sign = about("写着「早安」的牌子", 'safe, a sign with the words "早安"')
        self.assertEqual((sign["letters"], sign["instead"]), (["早安"], {"model": "moss-turbo", "loads": "moss-turbo", "name": "MOSS-Image Turbo", "bytes": 13_000_000_000}))
        self.assertEqual(about("写着「早安」的牌子", "写着「早安」的牌子", by="", model="moss-turbo"), {})
        for model in ("anima", "moss-turbo"):
            self.assertEqual(about("꽃집 간판", 'safe, a sign with the words "꽃집"', by="", model=model), {"letters": ["꽃집"]}, "no model here writes it, so none is offered")

    def test_no_line_of_the_menu_of_base_models_repeats_the_name_above_it(self):
        for language in ("zh-Hans", "zh-Hant", "en", "ja", "ko"):
            for card in opening._cards(replace(self.call, language=language)):
                for one in card["models"]:
                    if line := one.get("good_for"):
                        name = one.get("called", one["name"])
                        self.assertNotIn(name.casefold(), line.casefold(), (language, card["id"], one["id"]))
                        self.assertNotIn(line.casefold(), name.casefold(), (language, card["id"], one["id"]))
        menu = (Path(__file__).parent / "page" / "menus" / "base.js").read_text(encoding="utf-8")
        self.assertIn("line: [one.good_for, one.fetch", menu)

    def test_the_page_knows_which_model_reads_only_english(self):
        card = next(card for card in self.do("open_page")["cards"] if card["id"] == CARD)
        self.assertEqual({model["loads"]: list(model["reads"]) for model in card["models"]}, {"anima-turbo": ["en"], "moss-turbo": [], "moss": [], "krea2-turbo": []})

    def test_every_card_lies_in_its_envelope_in_order(self):
        page = self.do("open_page")
        self.assertEqual([card["id"] for card in page["cards"]], sorted((card["id"] for card in page["cards"]), key=lambda known: next((shelf.ENVELOPES.index(card["envelope"]), card["place"]) for card in page["cards"] if card["id"] == known)))
        self.assertEqual({card["id"] for card in page["cards"]}, {*shelf.cards(), *shelf.entries(), "own"})
        self.assertEqual(page["envelopes"], [envelope for envelope in shelf.ENVELOPES if envelope in {card["envelope"] for card in page["cards"]}])
        for card in page["cards"]:
            self.assertTrue({"name", "line", "takes", "models", "wishes", "pictures"} <= card.keys(), card["id"])

    @with_cards("light")
    def test_a_card_tells_what_is_still_to_download(self):
        def lacks():
            return {model["loads"]: model["lacks"] for card in self.do("open_page")["cards"] for model in card["models"] if card["id"] == "text_to_picture" or not model["loads"]}

        self.assertEqual(lacks()["moss"], sum(file["bytes"] for file in files("moss")))
        self.assertEqual(lacks()[""], 0)
        with mock.patch.object(opening, "missing", side_effect=lambda call, model, known=None: [] if model == "moss" else files(model)[:1]):
            self.assertEqual((lacks()["moss"], lacks()["anima-turbo"]), (0, files("anima-turbo")[0]["bytes"]))

    @with_cards("flat_colours", "circle_it")
    def test_files_that_a_card_never_loads_are_not_told_as_missing_there(self):
        only_these = lambda call, model, known=None: [file for file in files(model) if file["id"] in ("find-hands", "drawn-or-photo")]
        with mock.patch.object(opening, "missing", side_effect=only_these):
            lacks = {(card["id"], model["loads"]): (model["lacks"], model["fetch"]) for card in self.do("open_page")["cards"] for model in card["models"]}
        self.assertEqual(lacks["flat_colours", "klein-4b"], (0, 0))
        self.assertGreater(lacks["circle_it", "klein-4b"][0], 0)

    def test_a_time_is_only_there_when_a_card_like_this_was_measured(self):
        self.assertFalse(any("seconds" in model for card in self.do("open_page")["cards"] for model in card["models"]))
        self.call = replace(self.call, comfy=pretend.comfy("cuda:0 NVIDIA GeForce RTX 5080 : cudaMallocAsync"))
        with mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)):
            self.assertTrue(any("seconds" in model for card in self.do("open_page")["cards"] for model in card["models"]))

    def test_a_choice_leaves_the_others_alone(self):
        self.do("choose", language="ko")
        self.do("choose", depth="more")
        self.assertEqual(settings.read(self.call)["desk"]["language"], "ko")


class Letters(Desk):
    def test_a_letter_holds_the_idea_and_how_to_answer(self):
        text = self.do("write_letter", idea="a {strange} fox")["letter"]
        self.assertTrue(text.startswith("a {strange} fox"))
        for part in ("PROMPT:", "ADDED:", "BY:", "SHAPE:"):
            self.assertIn(part, text)

    @with_cards("make_it_move")
    def test_a_letter_about_a_picture_says_that_the_picture_comes_along(self):
        said = lambda card: "comes along as a picture" in self.do("write_letter", idea="snow falls", card=card)["letter"]
        self.assertEqual((said("make_it_move"), said(CARD)), (True, False))

    def test_answers_as_chats_write_them(self):
        card = shelf.card(CARD)
        plain = letter.parsed("PROMPT: a fox,\nat night: rain\nADDED: 雨\nBY: ChatGPT\nSHAPE: tall", card)
        self.assertEqual(plain, {"prompt": "a fox,\nat night: rain", "added": "雨", "written_by": "ChatGPT", "settings": {"shape": "tall"}})
        self.assertEqual(letter.parsed("Here you go!\n```\n**PROMPT:** a fox\n\n**ADDED:** rain\n```", card)["prompt"], "a fox")
        self.assertEqual(letter.parsed("**Prompt**：a fox\n**By**：豆包", card)["written_by"], "豆包")
        self.assertEqual(letter.parsed("a fox at night", card)["prompt"], "a fox at night")
        self.assertEqual(letter.parsed("PROMPT: a\nSHAPE: round", card)["settings"], {})

    def test_an_answer_without_words_is_a_trouble(self):
        self.assertEqual(operations.run("take_answer", {"answer": "ADDED: rain", "idea": "a fox"}, self.call)["trouble"]["code"], "answer_empty")

    def test_an_ai_that_asks_back_has_not_answered_yet(self):
        for asked, code in (("女孩是同一个人吗？请先告诉我是不是？", "answer_asks"), ("Before I write:\n1. How old is she?\n2. Day or night?", "answer_asks"), ("PROMPT: a sign that asks: why?", ""), ("a sign that says “why?”", "")):
            answer = operations.run("read_answer", {"answer": asked}, self.call)
            self.assertEqual(answer.get("trouble", {}).get("code", ""), code, asked)

    def test_the_letter_itself_is_no_answer(self):
        written = self.do("write_letter", idea="a fox")["letter"]
        for name in ("take_answer", "read_answer"):
            self.assertEqual(operations.run(name, {"answer": written, **({"idea": "a fox"} if name == "take_answer" else {})}, self.call)["trouble"]["code"], "answer_is_the_letter")

    def test_an_answer_without_a_name_is_still_kept_for_another_try(self):
        sheet = self.do("take_answer", answer="PROMPT: a fox under a lamp", idea="狐狸")["sheet"]
        self.do("draw", idea="狐狸", sheet=sheet)
        self.assertEqual((self.top(sheet).prompt, self.top(sheet).written_by), ("a fox under a lamp", "My AI"))

    def test_only_what_the_person_set_is_theirs(self):
        sheet = self.do("take_answer", answer="PROMPT: a fox\nSHAPE: tall\nBY: Kimi", idea="狐狸")["sheet"]
        top = self.top(sheet)
        self.assertEqual((top.touched, self.shape(sheet), top.written_by, top.idea), ((), "tall", "Kimi", "狐狸"))


    def test_another_try_is_the_picture_that_lies_there_and_not_what_was_turned_since(self):
        sheet = self.do("draw", idea="a fox", model="moss-turbo", settings={"cfg": 2.2, "steps": 20})["sheet"]
        before = self.top(sheet).settings
        self.do("give_back", sheet=sheet)
        self.do("draw", idea="a fox", sheet=sheet, once_more=True)
        after = self.top(sheet)
        self.assertEqual({**after.settings, "seed": 0}, {**before, "seed": 0})
        self.assertNotEqual(after.settings["seed"], before["seed"])
        self.assertEqual(after.touched, ())

    @with_cards("draft_wall")
    def test_somebody_without_an_idea_gets_a_wall_of_all_kinds(self):
        sheet = self.do("draw", idea="随便来一墙", card="draft_wall", anything=True)["sheet"]
        top = self.top(sheet)
        said = [line for line in top.prompt.splitlines() if line]
        self.assertEqual((top.idea, len(said), len(set(said)), top.written_by, top.touched), ("随便来一墙", 32, 32, "", ()))

    def test_five_can_be_tried_from_what_was_only_turned(self):
        sheet = self.do("draw", idea="a fox", model="moss-turbo", settings={"cfg": 2.2})["sheet"]
        with mock.patch("underlight.cards.trying.missing", return_value=[]):
            self.do("turn_by_hand", sheet=sheet, settings={"steps": 18})
            self.do("try_values", setting="cfg", sheet=sheet)
            top = self.top(sheet)
            self.assertEqual((top.settings["steps"], top.settings["cfg"], {*top.touched}), (18, 2.2, {"steps", "cfg", "model"}))
            self.do("turn_by_hand", sheet=sheet, settings={"cfg": 1.6})
            self.do("try_values", setting="steps", sheet=sheet)
        self.assertEqual((self.top(sheet).settings["steps"], self.top(sheet).settings["cfg"]), (18, 1.6))


class Page(unittest.TestCase):
    PAGE = Path(opening.__file__).parent / "page"

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_picture_that_is_done_at_once_is_shown(self):
        """The websocket tells of the end while the page still lays the answer that came before it."""
        code = """
            let laid
            globalThis.document = { hidden: false, startViewTransition(change) { laid = change; return { ready: Promise.resolve() } } }
            globalThis.matchMedia = () => ({ matches: false })
            globalThis.location = { pathname: '', search: '' }
            globalThis.history = { replaceState() {} }
            const { desk } = await import('./state.js'), { lay } = await import('./actions.js')
            const paper = state => ({ id: 'a', now: 'v1', versions: [{ id: 'v1', card: 'c', state }] })
            lay(paper('waiting'))
            desk.heard.a = paper('done')
            await laid()
            process.exit(desk.sheet.versions[0].state === 'done' ? 0 : 1)
        """
        with tempfile.TemporaryDirectory() as folder:
            for script in self.PAGE.glob("*.js"):
                shutil.copy(script, folder)
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(code, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_trouble_is_gone_once_somebody_else_got_the_sheet_drawn(self):
        said = self.played("""
            globalThis.document = { hidden: true }
            globalThis.matchMedia = () => ({ matches: true })
            globalThis.location = { pathname: '', search: '' }
            globalThis.history = { replaceState() {} }
            const { desk } = await import('./state.js'), { lay } = await import('./actions.js')
            const paper = (id, ...ids) => ({ id, now: ids.at(-1), versions: ids.map(id => ({ id, card: 'c', state: 'done' })) })
            const after = async sheet => { desk.sheet = paper('a', 'v1'); desk.trouble = { code: 'x', tried: 'draw' }; lay(sheet); return desk.trouble === null }
            console.log(JSON.stringify([await after(paper('a', 'v1')), await after(paper('b', 'v1', 'v2')), await after(paper('a', 'v1', 'v2'))]))
        """)
        self.assertEqual(said, [False, False, True])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_between_two_pictures_the_paper_is_never_empty(self):
        said = self.played("""
            const { staysOver } = await import('./between.js')
            const one = (tagName, given) => ({ tagName, ...given, hears: {}, addEventListener(kind, does) { this.hears[kind] = does }, ...tagName === 'IMG' && { decode: () => given.broken ? Promise.reject(new Error('nothing')) : Promise.resolve() } })
            const sheet = (...inside) => ({ on: [], querySelectorAll: () => inside, append(it) { this.on.push(it) } })
            const old = under => ({ classList: { add() {} }, querySelector: () => null, remove() { under.on.splice(under.on.indexOf(this), 1) } })
            const rest = () => new Promise(done => setTimeout(done, 5))
            const lies = async (inside, ...heard) => {
                const next = sheet(...inside), seen = []
                staysOver(old(next), next)
                for (const [which, kind] of [[], ...heard]) { inside[which]?.hears[kind]?.(); await rest(); seen.push(next.on.length) }
                return seen
            }
            const coming = () => one('IMG', { complete: false })
            console.log(JSON.stringify([
                await lies([coming()], [0, 'load']), await lies([coming(), coming()], [1, 'load'], [0, 'load']), await lies([one('IMG', { complete: false, broken: true })], [0, 'error']),
                await lies([one('VIDEO', { readyState: 0 })], [0, 'loadeddata']), await lies([one('IMG', { complete: true }), one('VIDEO', { readyState: 4 }), one('IMG', { complete: false, hidden: true })])
            ]))
        """)
        self.assertEqual(said, [[1, 0], [1, 1, 0], [1, 0], [1, 0], [0]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_page_of_an_error_in_place_of_an_answer_ends_in_a_sentence(self):
        said = self.played("""
            const classes = new Set(['opening']), body = [], note = () => body.find(one => !one.gone)
            globalThis.document = { documentElement: {}, getElementById: () => note() ?? null, createElement: () => ({ style: {}, remove() { this.gone = true } }), body: { append: one => body.push(one), classList: { remove: name => classes.delete(name) } } }
            globalThis.fetch = async () => ({ json: async () => JSON.parse('<html>502 Bad Gateway') })
            const { offered, speak, unread, UNREAD } = await import('./server.js')
            const heard = [await offered(), await speak('en')]
            unread('zh-TW')
            console.log(JSON.stringify([...heard, note().textContent === UNREAD['zh-Hant'], [...classes], UNREAD]))
        """)
        texts = Path(opening.__file__).parent / "texts"
        self.assertEqual(said[:4], [None, False, True, []])
        self.assertEqual(said[4], {language: json.loads((texts / f"{language}.json").read_text("utf-8"))["desk.answer_broken"] for language in ("en", "zh-Hans", "zh-Hant", "ja", "ko")})

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_neither_page_stays_blank_when_an_answer_is_none(self):
        def opens(script):
            return re.search(r"^async function open\(\) \{.*?^\}", (self.PAGE / script).read_text("utf-8"), re.M | re.S)[0]

        code = """
            const run = async (body, given) => {
                const classes = new Set(['opening'])
                const all = { document: { body: { classList: { remove: name => classes.delete(name) } }, documentElement: {} }, location: { hash: '', search: '' }, navigator: { language: 'en' }, URLSearchParams, addEventListener() {}, show() {}, unread: () => classes.delete('opening'), broken: () => ({ code: 'answer_broken' }), openPage: sheet => ({ page: given.ask('open_page', sheet), offers: null }), ...given }
                await new Function(...Object.keys(all), `let openings = 0; ${body}; return open()`)(...Object.values(all))
                return [...classes]
            }
            const trouble = { ok: false, trouble: { code: 'x' } }, page = { ok: true, result: { language: 'en' } }
            console.log(JSON.stringify([
                await run(DESK, { desk: {}, ask: async () => trouble, spoken: () => 'en', speak: async () => false }),
                await run(DESK, { desk: {}, ask: async () => page, offered: async () => null, spoken: () => 'en', speak: async () => true }),
                await run(DESK, { desk: {}, ask: async () => page, offered: async () => null, spoken: () => '', speak: async () => false }),
                await run(DESK, { desk: {}, openPage: () => ({ page: Promise.resolve(page), offers: Promise.resolve(null) }), spoken: () => 'en', speak: async () => true }),
                await run(SCHOOL, { asked: null, ask: async () => trouble, spoken: () => '', speak: async () => false })
            ]))
        """
        self.assertEqual(self.played(code.replace("DESK", json.dumps(opens("desk.js"))).replace("SCHOOL", json.dumps(opens("training/school.js")))), [[], [], [], [], []])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_first_question_is_asked_ahead_and_its_answer_counts_once(self):
        said = self.played("""
            const asked = []
            globalThis.document = { documentElement: {} }
            globalThis.location = { hash: '#k3m2', search: '?language=ja', href: 'http://127.0.0.1:8188/underlight/?language=ja' }
            globalThis.fetch = async (path, given) => { if (given?.body) asked.push(JSON.parse(given.body)); return { ok: true, status: 200, json: async () => ({ ok: true, result: { nth: asked.length } }) } }
            const { openPage } = await import('./soon.js')
            const ahead = asked.length, wanted = { sheet: 'k3m2', language: 'ja' }
            const answers = [openPage(wanted), openPage(wanted), openPage({ sheet: 'q7wd', language: 'ja' })]
            const nth = await Promise.all(answers.map(async one => (await one.page).result.nth))
            console.log(JSON.stringify([ahead, nth.length, asked, answers.map(one => Boolean(one.offers))]))
        """)
        wanted = {"sheet": "k3m2", "language": "ja"}
        self.assertEqual(said, [1, 3, [wanted, wanted, {**wanted, "sheet": "q7wd"}], [True, False, False]])

    def played(self, code, instead={}):  # noqa: B006
        """What a scene with the page's own scripts says at its end, with other scripts in the place of some."""
        with tempfile.TemporaryDirectory() as folder:
            for script in self.PAGE.glob("*.js"):
                shutil.copy(script, folder)
            for name, script in instead.items():
                Path(folder, name).parent.mkdir(exist_ok=True)
                Path(folder, name).write_text(script, encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(code, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_a_script_of_the_page_is_known_by_one_address(self):
        """They lie under an address with a stamp in it. One that is brought in without it would be there twice, each with a desk of its own."""
        for path in self.PAGE.rglob("*.js"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"""(from|import\(?) ?['"`]/underlight/page/""", path.name)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_no_script_gives_a_colour_of_the_room_another_meaning(self):
        colours = {name for name, value in re.findall(r"(--[\w-]+):\s*([^;}]+)", (self.PAGE / "room.css").read_text(encoding="utf-8")) if re.match(r"#|rgb|hsl|color-mix|var\(", value)}
        self.assertIn("--run", colours)
        for path in self.PAGE.rglob("*.js"):
            given = re.findall(r"setProperty\(\s*['\"`](--[\w-]+)|\[['\"`](--[\w-]+)['\"`],|(?<![\w(-])(--[\w-]+):", path.read_text(encoding="utf-8"))
            self.assertEqual(colours & {name for names in given for name in names}, set(), path.name)

    def test_every_script_can_be_read(self):
        """Two changes that each were fine can meet in a script no browser takes, and then the page stays empty."""
        scripts = [str(path) for folder in (self.PAGE, self.PAGE.parents[1] / "editor") for path in folder.rglob("*.js")]
        self.assertGreater(len(scripts), 100)
        code = "const { SourceTextModule } = require('node:vm'), { readFileSync } = require('node:fs'); for (const file of JSON.parse(readFileSync(0, 'utf8'))) try { new SourceTextModule(readFileSync(file, 'utf8')) } catch (error) { console.log(file, String(error)) }"
        done = subprocess.run(["node", "--experimental-vm-modules", "--no-warnings", "-e", code], input=json.dumps(scripts), capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_every_message_has_one_who_hears_it(self):
        """The page keeps one listener for each kind; a second one would take the word from the first without a sound."""
        heard = re.findall(r"^\s*hear\('(\w+)'", "\n".join(script.read_text(encoding="utf-8") for script in self.PAGE.rglob("*.js") if script.parent.name != "training"), re.M)
        self.assertIn("turned", heard)
        self.assertEqual(len(heard), len(set(heard)), heard)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_card_that_needs_a_figure_asks_for_one_and_never_for_a_picture(self):
        """Also on a paper whose drawing failed, and on an empty table."""
        nothing = {"actions.js": "export const newSheet = 0, sendOrKeep = 0", "alone.js": "export const alone = 0", "wish.js": "export const best = 0", "begun.js": "export const begun = 0", "live.js": "export const afterTurned = () => {}", "colours/drop.js": "export const choosePicture = 0", "stage/mount.js": "export const setUp = 0, stagedOn = () => null, unfinished = 0"}
        first = self.played("""
            globalThis.addEventListener = () => {}
            globalThis.document = { querySelector: () => null }
            globalThis.location = { pathname: '', search: '' }
            const { desk } = await import('./state.js'), { comesFirst } = await import('./taking.js')
            const solid = { id: 'make', gives: 'model', takes: { picture: 'picture' } }, bones = { id: 'bones', gives: 'model', takes: { solid: 'solid' } }, light = { id: 'light', gives: 'picture', takes: { picture: 'picture' } }
            desk.cards = [solid, bones, light]
            const said = version => { desk.sheet = version && { id: 'a', now: 'v1', versions: [{ id: 'v1', settings: {}, pieces: [], ...version }] }; return [bones, light, solid].map(card => comesFirst(card)?.id ?? '') }
            console.log(JSON.stringify([{ state: 'failed' }, null, { state: 'done', picture: 'a.png' }, { state: 'done', picture: 'a.png', pieces: [{ kind: 'model' }] }].map(said)))
            process.exit(0)
        """, nothing)
        self.assertEqual(first, [["make", "", ""]] * 3 + [["", "", ""]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_lines_drawn_once_more_keep_their_own_sentence_and_not_that_of_the_wall_below(self):
        said = self.played("""
            globalThis.document = { querySelector: () => null }
            globalThis.location = { pathname: '', search: '' }
            const { desk, wordsFor } = await import('./state.js')
            const drafts = { id: 'drafts', takes: { idea: 'words' } }, lines = { id: 'lines', takes: { picture: 'picture' } }, light = { id: 'light', takes: { picture: 'picture' } }
            desk.cards = [drafts, lines, light]
            desk.sheet = { id: 'a', title: 'a keeper', now: 'v2', versions: [{ id: 'v1', card: 'drafts', idea: 'eight drafts' }, { id: 'v2', card: 'lines', idea: 'a page to colour', source: 'v1' }] }
            console.log(JSON.stringify([wordsFor(lines), wordsFor(light)]))
            process.exit(0)
        """)
        self.assertEqual(said, ["a page to colour", "eight drafts"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_page_and_chat_say_a_size_alike_and_never_nothing_for_something(self):
        sizes = {0: "0 KB", 1: "1 KB", 232_589: "233 KB", 999_499: "999 KB", 999_500: "1 MB", 63_400_000: "63 MB", 999_499_999: "999 MB", 999_500_000: "1 GB", 1_340_000_000: "1.3 GB", 13_000_000_000: "13 GB"}
        seen = self.played(f"""
            globalThis.document = {{ documentElement: {{ lang: 'en' }} }}
            globalThis.location = {{ search: '' }}
            globalThis.fetch = async () => ({{ json: async () => ({{ language: 'en', texts: {{}} }}) }})
            const {{ size, speak }} = await import('./server.js')
            await speak('en')
            console.log(JSON.stringify({[*sizes]}.map(size)))
            process.exit(0)
        """)
        self.assertEqual(([told_size(one) for one in sizes], seen), ([*sizes.values()], [*sizes.values()]))

    def test_page_and_desk_wait_for_the_same_missing_models(self):
        named = re.search(r"const notHere = trouble => (\[.*?\])", (self.PAGE / "actions.js").read_text(encoding="utf-8"))[1]
        self.assertEqual(tuple(json.loads(named.replace("'", '"'))), waiting.NOT_HERE)

    def test_no_part_rounds_a_size_by_itself(self):
        rounds = re.compile(r"/ ?1e[69]\b[^\n]*(GB|MB)|(GB|MB)[^\n]*/ ?1e[69]\b|unit: '(giga|mega)byte'")
        root, may = self.PAGE.parents[1], {"models/ready.py", "desk/page/server.js", "packs/renew.py"}
        found = [path.relative_to(root).as_posix() for kind in ("*.py", "*.js") for path in root.rglob(kind) if not path.name.startswith("test_") and "practice" not in path.parts and "cwc" not in path.parts and rounds.search(path.read_text(encoding="utf-8"))]
        self.assertEqual([one for one in found if one not in may], [])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_letting_go_keeps_what_was_drawn_and_takes_back_what_was_only_turned(self):
        code = """
            globalThis.document = { documentElement: { lang: 'en' } }
            const asked = []
            globalThis.fetch = async (path, { body }) => { asked.push([path.split('/').pop().split('?')[0], JSON.parse(body)]); return { json: async () => ({ ok: true, result: {} }) } }
            const { desk, followTop } = await import('./state.js'), { giveBack, takeBack, set, valueOf, isTurned, canTry } = await import('./dials.js')
            const cfg = { id: 'cfg', low: 1, high: 8, step: 0.1, tested: 5 }
            desk.cards = [desk.card = { id: 'c', settings: [], takes: { idea: 'words' }, model: 'm', models: [{ id: 'm', dials: [cfg] }] }]
            desk.sheet = { id: 'a', now: 'v1', versions: [{ id: 'v1', card: 'c', choice: 'm', idea: 'a fox', state: 'done', settings: { cfg: 4 }, touched: ['cfg'], given_back: {} }] }
            followTop()
            const now = () => [valueOf('cfg'), 'cfg' in desk.touched, isTurned()], seen = [now()]
            set({ cfg: 8 })
            seen.push([...now(), canTry()])
            await giveBack(['cfg'])
            seen.push(now())
            takeBack()
            seen.push(now())
            console.log(JSON.stringify([seen, asked.filter(([name]) => name === 'give_back')]))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [[[4, True, False], [8, True, True, True], [4, False, False], [8, True, True]], [["give_back", {"sheet": "a", "settings": ["cfg"]}]]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_of_a_repair_only_what_it_changes_becomes_the_persons(self):
        sent = self.played("""
            globalThis.document = { documentElement: { lang: 'en' } }
            const sent = []
            globalThis.fetch = async (path, { body }) => { sent.push(JSON.parse(body)); return { json: async () => ({ ok: false, trouble: { code: 'x', repairs: [] } }) } }
            const { desk } = await import('./state.js'), { repair } = await import('./actions.js')
            desk.sheet = { id: 'a', now: 'v1', versions: [{ id: 'v1', card: 'c', choice: 'anima', state: 'done', settings: { sampler: 'gone', steps: 12 }, touched: [] }] }
            for (const chosen of ['', 'anima', 'moss']) for (const offered of ['anima', 'krea2']) {
              desk.model = chosen
              await repair({}, { do: 'make', with: { card: 'c', model: offered, sheet: 'a', settings: { sampler: 'euler', steps: 12 } } })
            }
            console.log(JSON.stringify(sent.map(({ model, settings }) => [model, settings])))
            process.exit(0)
        """)
        self.assertEqual(sent, [[model, {"sampler": "euler"}] for model in ("", "krea2", "anima", "krea2", "anima", "krea2")])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_word_of_earlier_days_shows_the_numbers_it_stood_for(self):
        code = """
            globalThis.document = { documentElement: { lang: 'en' } }
            const { desk, followTop } = await import('./state.js'), { valueOf } = await import('./dials.js'), { values } = await import('./live.js')
            const steps = { id: 'steps', low: 10, high: 30, step: 1, tested: 20 }
            desk.cards = [desk.card = { id: 'c', settings: [], takes: { idea: 'words' }, model: 'm', models: [{ id: 'm', dials: [steps], once: { pace: { careful: { steps: 15 }, quick: { steps: 10 } } } }] }]
            const seen = []
            for (const [settings, touched] of [[{ pace: 'careful' }, []], [{ pace: 'quick' }, ['pace']], [{ pace: 'quick', steps: 12 }, []], [{}, []]]) {
              desk.sheet = { id: 'a', now: 'v1', versions: [{ id: 'v1', card: 'c', choice: 'm', idea: 'a fox', state: 'done', settings, touched, given_back: {} }] }
              desk.unsent = false
              followTop()
              seen.push([valueOf('steps'), 'steps' in desk.touched, values().steps.turned])
            }
            console.log(JSON.stringify(seen))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [[15, False, False], [10, True, False], [12, False, False], [20, False, False]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_shape_nobody_set_goes_along_to_another_model_in_its_own_size(self):
        """What the page shows before drawing is what `cards/holding.py` draws."""
        code = """
            globalThis.document = { documentElement: { lang: 'en' } }
            const { desk, followTop } = await import('./state.js'), { valueOf } = await import('./dials.js')
            const sides = ['width', 'height'], dials = sides.map(id => ({ id, low: 512, high: 1536, step: 16, tested: 1024 }))
            const shape = (model, wide, tall) => ({ id: 'shape', kind: 'choice', only_for: [model], stands_for: { wide: { width: wide, height: tall }, tall: { width: tall, height: wide } } })
            desk.cards = [desk.card = { id: 'c', settings: [shape('one', 1216, 832), shape('two', 1440, 960)], takes: { idea: 'words' }, model: 'one', models: [{ id: 'one', dials }, { id: 'two', dials }] }]
            const seen = []
            for (const [width, height, touched] of [[832, 1216, []], [832, 1216, ['width', 'height']], [1200, 832, []]]) {
              desk.sheet = { id: 'a', now: 'v1', versions: [{ id: 'v1', card: 'c', choice: 'one', idea: 'a fox', state: 'done', settings: { width, height }, touched, given_back: {} }] }
              Object.assign(desk, { unsent: false, model: '' })
              followTop()
              desk.model = 'two'
              seen.push(sides.map(valueOf))
            }
            console.log(JSON.stringify(seen))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [[960, 1440], [832, 1216], [1200, 832]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_in_a_low_window_the_picture_stands_beside_the_words(self):
        """One rule says when, for the scripts and as the class `low` for the styles."""
        code = """
            const { isLow } = await import('./low.js'), sizes = [[758,482],[844,390],[980,600],[1093,500],[1280,600],[1366,625],[1536,730],[980,1163],[760,1000],[1440,900],[390,844]]
            console.log(JSON.stringify(sizes.map(([width, height]) => [1.5, .68].map(ratio => isLow(ratio, false, width, height)))))
        """
        self.assertEqual(self.played(code), [[True, True]] * 7 + [[False, False]] * 4)
        rulers = "const { isLow } = await import('./low.js'); console.log(JSON.stringify([[980, 1000], [980, 1163], [670, 600]].map(([width, height]) => isLow(1.5, true, width, height))))"
        self.assertEqual(self.played(rulers), [True, False, False])
        table = (self.PAGE / "table.js").read_text(encoding="utf-8")
        for name in ("'low', low", "'upright', low && isUpright"):
            self.assertIn(f"body.toggle({name})", table)
        beside = "@media (min-width: 700px) and (max-height: 560px)"
        for path in ("table.css", "lamp/lamp.css"):
            self.assertIn(beside, (self.PAGE / path).read_text(encoding="utf-8"), "the sheet of the lamp and what lies on it turn at the same height")
        self.assertEqual([path.name for path in self.PAGE.glob("*.js") if re.search(r"innerHeight\s*[-<>]", path.read_text(encoding="utf-8"))], [])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_nothing_is_laid_anew_under_a_number_that_is_being_typed(self):
        code = """
            const heard = {}, field = { type: 'number', value: '77', defaultValue: '720', addEventListener: (name, act) => { heard[name] = act } }
            globalThis.document = { activeElement: field }
            const { fill } = await import('./dom.js')
            let laid = 0
            const place = { contains: one => one === field, replaceChildren: () => { laid++ }, querySelectorAll: () => [] }
            const seen = [fill(place, 1, () => []), laid]
            document.activeElement = null
            heard.blur()
            setTimeout(() => console.log(JSON.stringify([...seen, laid])), 20)
        """
        self.assertEqual(self.played(code), [False, 0, 1])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_what_is_named_in_the_chat_is_held_on_the_page_beside_words_not_sent_yet(self):
        code = """
            const { desk, followTop } = await import('./state.js')
            const version = (id, cfg, touched, given_back = {}) => ({ id, card: 'c', choice: 'm', idea: 'a fox', settings: { cfg, steps: 15 }, touched, given_back })
            const put = (...versions) => { desk.sheet = { id: 'a', now: versions.at(-1).id, versions }; followTop() }
            desk.cards = [desk.card = { id: 'c', settings: [], takes: { idea: 'words' } }]
            const seen = []
            put(version('v1', 3, []))
            Object.assign(desk, { words: 'a fox at night', touched: { steps: 20 }, unsent: true })
            put(version('v1', 3, []), version('v2', 4, ['cfg', 'model']))
            seen.push([desk.words, desk.touched, desk.model])
            put(version('v1', 3, []), version('v2', 4, [], { cfg: 3 }))
            seen.push([desk.words, desk.touched, desk.model])
            desk.unsent = false
            put(version('v3', 3, ['cfg'], { cfg: 5 }))
            seen.push([desk.words, desk.touched, desk.model])
            console.log(JSON.stringify([...seen, desk.unsent]))
        """
        self.assertEqual(self.played(code), [["a fox at night", {"steps": 20, "cfg": 4}, "m"], ["a fox at night", {"steps": 20}, ""], ["a fox", {"cfg": 5}, ""], True])

    ROOM = """
            globalThis.document = { hidden: true, documentElement: { lang: 'zh-Hans' } }
            globalThis.matchMedia = () => ({ matches: false })
            globalThis.location = { pathname: '', search: '' }
            globalThis.history = { replaceState() {} }
            const asked = [], answers = {}
            globalThis.fetch = async (path, { body }) => { const name = path.split('/').pop().split('?')[0]; asked.push([name, JSON.parse(body)]); return { json: async () => answers[name]?.() ?? { ok: true, result: {} } } }
            const { desk, followTop } = await import('./state.js'), actions = await import('./actions.js')
            const paper = (id, more = {}) => ({ id, now: 'v1', versions: [{ id: 'v1', card: 'c', choice: 'm', idea: '猫', prompt: 'safe, a cat', written_by: 'this computer', state: 'done', picture: 'a.png', settings: {}, touched: [], given_back: {}, ...more }] })
            desk.cards = [desk.card = { id: 'c', settings: [], takes: { idea: 'words' }, model: 'm', models: [{ id: 'm', reads: ['en'] }, { id: 'other', reads: [] }] }]
    """

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_touch_on_shading_colours_all_that_lies_under_the_finger_and_an_eye_stays_single(self):
        code = """
            import { Areas } from './colours/areas.js'
            const width = 500, height = 500, numbers = new Uint32Array(width * height).fill(1)
            // Hatching: slivers of 2 x 20 points on the left. An eye of 12 x 12 on the right.
            for (let row = 100; row < 400; row++) for (let column = 50; column < 200; column++) numbers[row * width + column] = 3 + Math.floor((row - 100) / 20) * 75 + Math.floor((column - 50) / 2)
            for (let row = 200; row < 212; row++) for (let column = 400; column < 412; column++) numbers[row * width + column] = 2
            const shares = new Uint32Array(1200)
            for (const one of numbers) shares[one]++
            const areas = Object.assign(Object.create(Areas.prototype), { width, height, numbers, shares })
            console.log(JSON.stringify([areas.around(0.25, 0.5).length, areas.around(0.812, 0.412), areas.around(0.02, 0.02)]))
        """
        slivers, eye, paper = self.played(code, {"colours/areas.js": (self.PAGE / "colours/areas.js").read_text("utf-8")})
        self.assertGreater(slivers, 12)
        self.assertEqual((eye, paper), ([2], [1]))

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_new_picture_moves_onto_the_table_but_never_over_a_tool_in_the_hand(self):
        code = self.ROOM + """
            let moves = 0
            document.hidden = false
            document.startViewTransition = change => { moves++; change(); return { ready: Promise.resolve() } }
            actions.lay(paper('one'))
            const free = moves
            desk.gradeOn = 'one/v1a.png'
            const more = paper('one')
            more.versions.push({ ...more.versions[0], id: 'v2' })
            actions.lay(more)
            console.log(JSON.stringify([free, moves, desk.sheet.versions.length]))
        """
        self.assertEqual(self.played(code), [1, 1, 2])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_tool_lies_on_the_picture_that_was_picked_also_where_that_one_is_still_moving(self):
        code = self.ROOM + """
            const four = paper('one'), picked = paper('one', { pieces: [] })
            picked.versions.push({ ...picked.versions[0], id: 'v2', source: 'v1' })
            picked.now = 'v2'
            Object.assign(answers, { read_sheet: () => ({ ok: true, result: picked }) })
            actions.lay(four)
            document.hidden = false
            document.startViewTransition = change => { const updateCallbackDone = new Promise(done => setTimeout(() => done(change()), 20)); return { ready: updateCallbackDone, updateCallbackDone } }
            await actions.lift('one', { stay: true })
            desk.slipOn = `one/${desk.sheet.now}`
            console.log(JSON.stringify([desk.slipOn, desk.sheet.now]))
            process.exit(0)
        """
        self.assertEqual(self.played(code), ["one/v2", "v2"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_other_words_under_a_wall_are_another_direction_and_not_more_of_the_same(self):
        code = self.ROOM + """
            Object.assign(answers, { draw: () => ({ ok: true, result: { sheet: 'b' } }), read_sheet: () => ({ ok: true, result: paper('b') }) })
            desk.cards.push({ id: 'wall', settings: [], gives: 'drafts', takes: { idea: 'words' }, model: 'm', models: desk.card.models })
            const drafts = paper('a', { card: 'wall', pieces: ['a.png', 'b.png'] })
            actions.lay(drafts)
            Object.assign(desk, { words: '雪地里的狐狸', next: '夜里的灯塔' })
            await actions.goOn()
            console.log(JSON.stringify(asked.find(([name]) => name === 'draw')[1].idea))
            process.exit(0)
        """
        self.assertEqual(self.played(code), "夜里的灯塔")

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_wall_of_drafts_begins_with_the_words_and_the_shape_of_the_picture_that_lies_here(self):
        code = self.ROOM + """
            const wall = { id: 'wall', takes: { idea: 'words' }, model: 'm', models: desk.card.models, settings: [{ id: 'shape', only_for: ['other'], stands_for: { wide: { width: 1 } } }, { id: 'shape', only_for: ['m'], stands_for: { wide: { width: 832, height: 576 } } }] }
            desk.cards.push(wall)
            actions.lay(paper('a', { width: 1216, height: 832 }))
            globalThis.addEventListener = () => {}
            document.querySelector = () => null
            const { take } = await import('./taking.js')
            take('wall')
            const seen = [desk.words, desk.touched]
            actions.lay(paper('a', { width: 1216, height: 832 }))
            take('c')
            console.log(JSON.stringify([...seen, desk.words]))
            process.exit(0)
        """
        self.assertEqual(self.played(code, {"colours/drop.js": "export const choosePicture = () => {}", "stage/mount.js": "export const setUp = () => {}, stagedOn = () => {}, unfinished = () => {}"}), ["猫", {"width": 832, "height": 576}, ""])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_card_that_waited_for_a_picture_is_taken_when_it_is_there(self):
        code = self.ROOM + """
            globalThis.addEventListener = () => {}
            document.querySelector = () => null
            const { show } = await import('./state.js'), { takeWhenDone } = await import('./taking.js')
            desk.cards.push({ id: 'print', takes: { picture: 'picture' }, models: [], settings: [] })
            const seen = async state => { desk.sheet = paper('a', { state }); show(); await new Promise(done => setTimeout(done, 30)); return desk.hand }
            const said = []
            for (const states of [['drawing', 'done'], ['drawing', 'failed', 'done']]) { desk.hand = ''; desk.sheet = paper('a', { state: 'drawing' }); takeWhenDone('print', { sheet: 'a', version: 'v1' }); for (const state of states) said.push(await seen(state)) }
            console.log(JSON.stringify(said))
            process.exit(0)
        """
        self.assertEqual(self.played(code, {"colours/drop.js": "export const choosePicture = () => {}", "stage/mount.js": "export const setUp = () => {}, stagedOn = () => {}, unfinished = () => {}"}), ["", "print", "", "", ""])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_poster_made_larger_is_printed_once_its_letters_stand_on_it(self):
        code = self.ROOM + """
            globalThis.addEventListener = () => {}
            document.querySelector = () => null
            const { show } = await import('./state.js'), { takeWhenDone } = await import('./taking.js')
            desk.lettering = 'lettering'
            desk.cards.push({ id: 'print', takes: { picture: 'picture' }, models: [], settings: [] })
            const said = [], on = [], one = (id, card, state, more = {}) => ({ ...paper('a').versions[0], id, card, state, ...more })
            const poster = one('v2', 'lettering', 'done'), larger = (state, more) => one('v3', 'enlarge', state, { source: 'v1', settings: { picture: 'v2' }, ...more }), worn = state => one('v4', 'lettering', state, { source: 'v3', settings: { picture: 'v3' } })
            const seen = async (now, ...versions) => { desk.sheet = { id: 'a', now, versions: [poster, ...versions] }; show(); await new Promise(done => setTimeout(done, 20)); said.push(desk.hand) }
            desk.sheet = { id: 'a', now: 'v3', versions: [poster, larger('drawing')] }
            takeWhenDone('print', { sheet: 'a', version: 'v3' }, version => on.push(version.id))
            await seen('v3', larger('drawing'))
            await seen('v3', larger('done'))
            await seen('v4', larger('done'), worn('drawing'))
            await seen('v4', larger('done'), worn('done'))
            desk.hand = ''
            desk.sheet = { id: 'a', now: 'v3', versions: [poster, larger('drawing')] }
            takeWhenDone('print', { sheet: 'a', version: 'v3' }, version => on.push(version.id))
            await seen('v3', larger('done', { trouble: { code: 'x' } }))
            console.log(JSON.stringify([said, on]))
            process.exit(0)
        """
        said, on = self.played(code, {"colours/drop.js": "export const choosePicture = () => {}", "stage/mount.js": "export const setUp = () => {}, stagedOn = () => {}, unfinished = () => {}"})
        self.assertEqual((said, on), (["", "", "", "print", ""], ["v4"]))

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_on_the_way_a_poster_has_its_title_and_one_of_four_its_number_and_a_photo_is_offered_what_changes_it(self):
        code = self.ROOM + """
            globalThis.addEventListener = () => {}
            document.querySelector = () => null
            const { isLettered } = await import('./state.js'), { becomes } = await import('./own.js')
            const source = (await (await import('node:fs/promises')).readFile('way.js', 'utf8')).replace(/^import .*$/gm, '')
            const { picturesOf } = await import('./brothers.js')
            const did = new Function('desk', 'isLettered', 'filmOf', 'isWall', 'say', 'picturesOf', source.replace(/^export /gm, '') + '; return did')(desk, isLettered, () => null, () => false, (key, given) => given ? `${key} ${given.number}` : key, picturesOf)
            desk.lettering = 'lettering'
            desk.cards = ['picture_to_lines:line', 'flat_colours:colour', 'colours_from:colour', 'change_by_words:change', 'light:change', 'grade:change'].map(one => one.split(':')).map(([id, envelope]) => ({ id, envelope, name: id, takes: { picture: 'picture' }, pictures: { to: 'x' }, models: [], settings: [] }))
            const offered = file => { desk.sheet = paper('a', { card: '', pieces: [{ file, kind: 'picture' }] }); return becomes().map(({ id }) => id) }
            const poster = { id: 'v2', card: 'lettering', settings: { poster: { shown: [{ blocks: [{ role: 'where', words: 'Busan' }, { role: 'title', words: '밤바다' }] }] } } }
            const four = { id: 'v1', card: 'c', settings: {}, prompt: 'a cat', picture: '1.png', pieces: ['1.png', '2.png', '3.png'].map(file => ({ file, kind: 'picture' })) }
            const third = { id: 'v2', card: 'c', settings: {}, prompt: 'a cat from above', picture: '3.png', pieces: [{ file: '3.png', kind: 'picture' }] }
            console.log(JSON.stringify([did(poster, { id: 'v1', card: 'c', settings: {} }), did(third, four), offered('photo.png'), offered('house.clear.png')]))
            process.exit(0)
        """
        said = self.played(code, {"colours/drop.js": "export const choosePicture = () => {}", "stage/mount.js": "export const setUp = () => {}, stagedOn = () => {}, unfinished = () => {}"})
        self.assertEqual(said, ["밤바다", "card.draft_wall.number 3", ["change_by_words", "light", "grade"], ["picture_to_lines", "flat_colours", "colours_from"]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_an_empty_table_is_offered_no_card_that_changes_a_picture(self):
        code = self.ROOM + """
            const { canServe } = await import('./state.js')
            const cards = [{ id: 'light', takes: { picture: 'picture' } }, { id: 'clip', takes: { idea: 'words' } }, { id: 'own', takes: { picture: 'picture' } }]
            console.log(JSON.stringify([undefined, { picture: 'a.png' }].map(version => cards.map(card => canServe(card, version)))))
        """
        self.assertEqual(self.played(code), [[False, True, True], [True, True, True]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_an_envelope_that_opens_puts_the_window_for_saving_away(self):
        code = """
            const any = new Proxy(function () {}, { get: (_, name) => name === Symbol.toPrimitive ? () => '' : any, apply: () => any, set: () => true })
        """ + self.ROOM + """
            globalThis.addEventListener = () => {}
            globalThis.matchMedia = () => ({ matches: false, addEventListener() {} })
            Object.assign(document, { getElementById: () => any, querySelector: () => null, createElement: () => any })
            globalThis.ResizeObserver = class { observe() {} }
            const { openEnvelope } = await import('./envelopes.js'), { toolOn } = await import('./hand.js'), { nameOf } = await import('./state.js')
            desk.sheet = paper('a')
            const on = []
            for (const tool of ['savingOn', 'slipOn']) {
              desk.open = ''
              desk[tool] = nameOf('a', 'v1') + 'a.png'
              openEnvelope('use')
              on.push(toolOn(), desk.open)
            }
            console.log(JSON.stringify(on))
            process.exit(0)
        """
        self.assertEqual(self.played(code, {"colours/drop.js": "export const choosePicture = () => {}", "stage/mount.js": "export const setUp = () => {}, stagedOn = () => {}, unfinished = () => {}", "wall/wall.js": "export const numbersOf = () => []"}), ["", "use", "slipOn", "use"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_solid_thing_that_cannot_be_turned_says_so(self):
        turntable = (self.PAGE / "turntable" / "turntable.js").read_text("utf-8")
        code = """
            const some = () => ({ dataset: {}, style: {}, classList: { add() {} }, append() {}, setAttribute() {}, addEventListener() {}, getContext: () => null })
            globalThis.document = { createElement: some, body: {} }
            globalThis.Image = class {}
            globalThis.ResizeObserver = globalThis.MutationObserver = class { observe() {} }
            const { turntable } = await import('./turntable.js'), told = []
            for (const file of ['gone', 'here']) turntable({ file, cover: '', about: '', still: true, failed: () => told.push(file) })
            await new Promise(done => setTimeout(done, 20))
            console.log(JSON.stringify(told))
        """
        given = {"turntable.js": re.sub(r"from '\.\./stage/(\w+)\.js'", r"from './stage_\1.js'", turntable), "glb.js": "export const fetchSolid = file => file === 'gone' ? Promise.reject(new Error('gone')) : Promise.resolve({ size: [1, 1, 1] }), between = 0, inSize = solid => solid, posed = 0"}
        given |= {"stage_draw.js": "export const drawer = 0", "stage_setting.js": "export class Setting {}", "stage_math.js": "export const clamp = value => value, radians = value => value, round = value => value"}
        self.assertEqual(sorted(self.played(code, given)), ["gone", "here"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_lora_put_on_and_taken_off_leaves_no_trace_and_one_that_goes_is_named(self):
        code = self.ROOM + """
            const { differs } = await import('./dials.js'), { undrawnValues } = await import('./controls.js')
            desk.sheet = paper('a')
            Object.assign(desk, { words: '猫', touched: { styles: [] } })
            const trace = differs()
            desk.sheet = paper('a', { settings: { styles: [{ name: 'mine/ink.safetensors', strength: 0.8 }] }, turned: { styles: { was: [{ name: 'mine/ink.safetensors', strength: 0.8 }], to: [], by: 'person' } } })
            console.log(JSON.stringify([trace, differs(), undrawnValues().map(({ name, was, to }) => [name, was, to])]))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [False, True, [["LoRA", "ink 0.8", "desk.none"]]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_what_draws_now_is_named_and_only_what_the_person_chose_counts_as_theirs(self):
        code = self.ROOM + """
            globalThis.addEventListener = () => {}
            const { drawsWith } = await import('./wearing.js'), told = []
            const say = () => told.push(drawsWith().map(({ on, name, mine, by }) => [on, name, mine, by]))
            Object.assign(desk, { offers: new Set(['open_drawer']), model: '', touched: {} })
            Object.assign(desk.card, { page: '', models: [{ id: 'a', called: 'Anima Turbo' }, { id: 'b', called: 'Krea 2 Turbo' }] })
            desk.sheet = paper('a', { card: desk.card.id, choice: 'a', settings: {} })
            say()
            desk.sheet = paper('a', { card: desk.card.id, choice: 'a', settings: {}, turned: { styles: { was: [], to: [{ name: 'mine/ink.safetensors', strength: 0.8 }], by: 'Claude' } } })
            say()
            Object.assign(desk, { model: 'b', touched: { styles: [] } })
            say()
            console.log(JSON.stringify(told))
            process.exit(0)
        """
        instead = {"drawers/drawers.js": "export const openDrawers = () => {}, lookAgain = () => {}", "shelves/shelves.js": "export const pages = {}", "colours/drop.js": "export const choosePicture = 0", "stage/mount.js": "export const setUp = 0, stagedOn = 0, unfinished = 0"}
        self.assertEqual(self.played(code, instead), [
            [["base", "Anima Turbo", False, ""], ["style", "desk.no_style", False, ""]],
            [["base", "Anima Turbo", False, ""], ["style", "ink", False, "Claude"]],
            [["base", "Krea 2 Turbo", True, ""], ["style", "desk.no_style", True, ""]],
        ])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_value_only_one_card_has_is_called_as_on_that_card_and_never_by_its_key(self):
        code = self.ROOM + """
            const { nameOfDial } = await import('./dials.js')
            desk.sheet = paper('a', { card: 'grade' })
            console.log(JSON.stringify([nameOfDial('exposure'), nameOfDial('nothing')]))
            process.exit(0)
        """
        said = (self.PAGE / "server.js").read_text("utf-8") + "\ntexts = { 'card.grade.knob.exposure': '曝光' }\n"
        self.assertEqual(self.played(code, {"server.js": said}), ["曝光", ""])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_broken_picture_offers_to_be_drawn_again_in_one_place(self):
        code = self.ROOM + """
            const { leftToSay } = await import('./state.js'), trouble = { say: 'x', repairs: [{ do: 'draw_again' }, { do: 'check_computer' }] }
            console.log(JSON.stringify(['c', 'gone'].map(card => leftToSay({ card }, trouble).repairs.map(repair => repair.do))))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [["check_computer"], ["draw_again", "check_computer"]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_small_words_on_a_dark_sky_stay_light_where_a_star_lies_under_them(self):
        code = """
            import { Ground } from './ground.js'
            const columns = 100, rows = 100, sky = value => Array.from({ length: columns * rows }, (_, cell) => cell % 5 ? value : value + .9)
            const flat = () => new Array(columns * rows).fill(0), scene = { tall: 1000, inks: { light: '#f5f0e6', dark: '#10131a', own: [] }, grid: { columns, rows, low: sky(.02), high: sky(.03), rough: flat(), figure: flat() } }
            const block = (role, top) => ({ role, voice: 'one', boxes: [[100, top, 900, top + 100]] }), blocks = [block('title', 100), block('line', 400)]
            new Ground(scene).ink(blocks)
            console.log(JSON.stringify(blocks.map(({ ink }) => ink)))
        """
        self.assertEqual(self.played(code, {"ground.js": (self.PAGE / "lettering" / "ground.js").read_text("utf-8")}), ["#f5f0e6", "#f5f0e6"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_tool_is_seen_once_its_sheets_are_there_or_have_failed(self):
        code = """
            globalThis.document = { addEventListener() {}, body: { insertAdjacentHTML() {} } }
            globalThis.ResizeObserver = class { observe() {} }
            const { dressed } = await import('./pens.js')
            const link = sheet => Object.assign(new EventTarget(), { sheet }), links = [link(null), link({}), link(null)], host = { style: {} }, seen = []
            dressed({ host, querySelectorAll: () => links })
            seen.push(host.style.opacity)
            links[0].dispatchEvent(new Event('load')); seen.push(host.style.opacity)
            links[2].dispatchEvent(new Event('error')); seen.push(host.style.opacity)
            console.log(JSON.stringify(seen))
        """
        self.assertEqual(self.played(code), [0, 0, ""])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_tool_whose_card_is_not_here_yet_has_an_empty_name_and_stops_nothing(self):
        code = self.ROOM + """
            globalThis.addEventListener = () => {}
            document.querySelector = () => null
            const { nameOfTool } = await import('./taking.js')
            console.log(JSON.stringify(['movesOn', 'lampOn', 'lettersOn'].map(nameOfTool)))
            process.exit(0)
        """
        self.assertEqual(self.played(code, {"colours/drop.js": "export const choosePicture = () => {}", "stage/mount.js": "export const setUp = () => {}, stagedOn = () => {}, unfinished = () => {}"}), ["", "", ""])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_nothing_that_scrolls_shows_through_the_button_that_stays_below_it(self):
        lies = re.search(r"\.circling \.before \.key \{([^}]*)\}.*?\.circling \.before \.key:disabled \{([^}]*)\}", (self.PAGE / "table.css").read_text("utf-8"), re.DOTALL)
        self.assertRegex(lies[1], r"position: sticky; z-index: 1")
        self.assertRegex(lies[2], r"opacity: 1")
        panes = (self.PAGE / "grade" / "grade.css").read_text("utf-8").split("@media (min-width: 561px) and (max-width: 1100px) {")[1].split("\n}")[0]
        self.assertRegex(panes, r"\.words:has\(\.grades\) \{ max-height: var\(--room, var\(--h\)\); overflow: hidden auto")
        self.assertRegex(panes, r"\.last-row \{ position: sticky; z-index: 2; bottom: 0")

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_file_that_cannot_be_read_is_not_taken_for_a_closed_comfyui(self):
        code = """
            const { canBeRead } = await import('./server.js')
            console.log(JSON.stringify([await canBeRead(new Blob(['x'])), await canBeRead({ slice: () => ({ arrayBuffer: async () => { throw new Error('gone') } }) })]))
        """
        self.assertEqual(self.played(code), [True, False])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_name_of_the_program_leads_to_a_new_sheet_and_back(self):
        code = self.ROOM + """
            desk.opened = true
            actions.home(); const none = desk.under
            actions.lay(paper('a')); actions.home()
            console.log(JSON.stringify([none ?? '', desk.sheet, desk.under]))
            process.exit(0)
        """
        self.assertEqual(self.played(code), ["", None, "a"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_nothing_is_kept_for_a_model_until_the_question_about_it_is_answered(self):
        code = self.ROOM + """
            answers.get_ready = () => ({ ok: true, result: { asked: 'r-1' } })
            const kept = () => asked.filter(([name]) => name === 'draw_when_ready').length
            await actions.fetchFirst('big', { idea: 'a hen' })
            const seen = [kept()]
            await actions.settled({ id: 'r-2', state: 'yes', answer: { ok: true } }); seen.push(kept())
            await actions.settled({ id: 'r-1', state: 'yes', answer: { ok: true } }); seen.push(kept())
            await actions.fetchFirst('big', { idea: 'a hen' })
            await actions.settled({ id: 'r-1', state: 'no' }); seen.push(kept())
            await actions.fetchFirst('big', { idea: 'a hen' })
            await actions.settled({ id: 'r-1', state: 'yes', answer: { ok: false, trouble: { code: 'model_needs_room' } } }); seen.push(kept(), desk.trouble.code)
            console.log(JSON.stringify(seen))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [0, 0, 1, 1, 1, "model_needs_room"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_once_comfyui_is_gone_nothing_is_being_drawn(self):
        """No bar, no stop and no time left on the picture, on a wall and on a strip, and no AI that draws. Nobody asks the version itself any more."""
        code = self.ROOM + """
            const { isGoing } = await import('./state.js'), { guest } = await import('./guest.js'), seen = []
            desk.guest = { who: 'Claude', doing: { text: 'hub.doing.make' } }
            for (const closed of [false, true]) {
                desk.closed = closed
                seen.push(['waiting', 'drawing', 'done'].map(state => isGoing({ state })), guest())
            }
            console.log(JSON.stringify(seen))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [[True, True, False], "desk.does", [False, False, False], "desk.connected"])
        for script in ("table.js", "work.js", "rulers.js", "wall/place.js"):
            self.assertNotIn("['waiting', 'drawing']", (self.PAGE / script).read_text(encoding="utf-8"), script)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_after_a_full_card_the_same_picture_is_not_offered_beside_the_smaller_one(self):
        code = self.ROOM + """
            const { mayRepeat } = await import('./state.js'), smaller = [{ do: 'make' }]
            console.log(JSON.stringify([['card_full_smaller', smaller], ['card_full_least', []], ['drawing_lost', smaller]].map(([code, repairs]) => mayRepeat({ card: 'c', state: 'failed', trouble: { code, repairs } }))))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [False, True, True])

    def test_a_picture_that_begins_in_view_of_the_feed_is_no_news(self):
        script = (self.PAGE / "desk.js").read_text(encoding="utf-8")
        self.assertLess(script.index("(seesNewest() ||"), script.index("tellOf(nameOf(sheet.id, newest.id))"))
        code = self.ROOM + """
            const { seesNewest } = await import('./at_feed.js')
            const lying = [], seen = []
            document.querySelector = wanted => lying.find(one => wanted.split(', ').includes(one)) ?? null
            Object.assign(desk, { opened: true, sheet: null })
            seen.push(seesNewest())
            desk.atNewest = () => false; seen.push(seesNewest())
            desk.atNewest = () => true; seen.push(seesNewest())
            lying.push('.drawers'); seen.push(seesNewest())
            console.log(JSON.stringify(seen))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [True, False, True, False], "not while it is scrolled away or the gallery lies over it")

    def test_a_key_beside_an_open_menu_is_pressed_before_the_menu_goes(self):
        script = (self.PAGE / "menus/menus.js").read_text(encoding="utf-8")
        self.assertIn("closest?.(`${HOLDS}, ${KEYS}`)) close() }, true)", script)
        self.assertIn("addEventListener('click', event => { if (open && event.target.closest?.(KEYS)) close() })", script)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_sentence_stays_after_the_press_and_takes_the_words_an_ai_wrote_along_until_it_changes(self):
        code = self.ROOM + """
            const { isSaid, likeNow, sent } = await import('./at_feed.js')
            desk.card.models = [{ id: 'm', writing: 'long' }, { id: 'like m', writing: 'long' }, { id: 'other', writing: 'tags' }]
            Object.assign(desk, { words: 'a fox', model: '', like: { name: 's/v2', words: 'a fox', prompt: 'a fox at dusk', who: 'Claude', choice: 'm' } })
            const seen = [actions.wanted().like]
            sent('a fox')
            seen.push(desk.words, isSaid(), actions.wanted().like)
            desk.model = 'like m'; seen.push(actions.wanted().like)
            desk.model = 'other'; seen.push(likeNow())
            Object.assign(desk, { model: '', words: 'two foxes' }); seen.push(isSaid(), likeNow())
            sent('a fox'); seen.push(isSaid(), desk.unsent)
            console.log(JSON.stringify(seen))
            process.exit(0)
        """
        self.assertEqual(self.played(code), ["s/v2", "a fox", True, "s/v2", "s/v2", None, False, None, False, True])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_words_on_an_empty_sheet_are_there_again_on_the_next_one(self):
        code = self.ROOM + """
            answers.read_sheet = () => ({ ok: true, result: paper('a') })
            Object.assign(desk, { words: '雪地里的狐狸', unsent: true })
            await actions.lift('a')
            actions.newSheet()
            const seen = [desk.words]
            actions.newSheet()
            console.log(JSON.stringify([...seen, desk.words]))
            process.exit(0)
        """
        self.assertEqual(self.played(code), ["雪地里的狐狸", ""])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_words_under_a_picture_can_become_a_picture_of_their_own(self):
        code = self.ROOM + """
            Object.assign(answers, { draw: () => ({ ok: true, result: { sheet: 'b' } }), read_sheet: () => ({ ok: true, result: paper('b') }) })
            desk.sheet = paper('a')
            followTop()
            desk.next = ' 雪地里的狐狸 '
            await actions.drawNew()
            console.log(JSON.stringify(asked.filter(([name]) => name === 'draw').map(([, { idea, card, sheet }]) => [idea, card, sheet])))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [["雪地里的狐狸", "c", ""]])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_only_words_the_model_cannot_read_count_as_unread(self):
        code = self.ROOM + """
            const { isUnread, rating } = await import('./english.js')
            const one = more => isUnread(paper('a', { written_by: '', ...more }).versions[0])
            console.log(JSON.stringify([
              one({ prompt: 'safe, 雪地里的狐狸' }), one({ prompt: 'safe, a sign with the words "老王"' }), one({ prompt: '雪地里的狐狸', choice: 'other' }), one({ prompt: '雪地里的狐狸', wrote: true }), one({ prompt: 'safe, рыжая лиса' }), one({ prompt: 'safe, crème brûlée' }),
              rating('safe, a cat'), rating('a safe, a cat')
            ]))
            process.exit(0)
        """
        self.assertEqual(self.played(code), [True, False, False, False, True, False, "safe, ", ""])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_browser_that_keeps_nothing_shows_the_same_page(self):
        code = self.ROOM + """
            document.createElement = tag => ({ tag, append() {}, setAttribute() {} })
            const { under, HERE } = await import('./english.js'), { remember, remembered } = await import('./dom.js')
            const no = () => { throw new Error('no') }, seen = []
            desk.sheet = paper('a')
            for (const keeps of [{ configurable: true, get: no }, { configurable: true, value: { getItem: () => null, setItem: no } }]) {
              Object.defineProperty(globalThis, 'localStorage', keeps)
              remember('light', 'lit')
              seen.push([remembered('light'), under(paper('a').versions[0], HERE).tag])
            }
            console.log(JSON.stringify(seen))
            process.exit(0)
        """
        self.assertEqual(self.played(code, {"sign.js": "export const act = () => 'better'"}), [[None, "div"]] * 2)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_page_finds_the_card_somebody_means(self):
        """The rule in the browser and the one that `cards/test_wishes.py` measures the words with say the same."""
        folders = [*(path.parent for path in sorted((places.PACK / "cards").glob("*/wishes.json"))), self.PAGE.parent / "own"]
        cards = [{"id": folder.name, "wishes": json.loads((folder / "wishes.json").read_text(encoding="utf-8"))} for folder in folders]
        said = [one for folder in folders for words in json.loads((folder / "test_wishes.json").read_text(encoding="utf-8")).values() for one in words]
        said += ["a cup of tea at dusk, lamp on the table", "海边的灯塔，傍晚", "ＰＳＤ", "", "take\nit away"]
        code = f"""
            const {{ best }} = await import('./wish.js')
            console.log(JSON.stringify({json.dumps(said)}.map(one => best(one, {json.dumps(cards)})?.id ?? '')))
        """
        wishes = test_wishes.every()
        self.assertEqual(self.played(code), [test_wishes.best(one, wishes) for one in said])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_a_page_with_few_cards_offers_only_what_they_do(self):
        code = """
            const { desk, hears, isLettered } = await import('./state.js')
            const brought = { id: 'v1', card: '', source: '', picture: 'p' }, card = (id, envelope, takes = { base: 'picture' }) => ({ id, envelope, takes, models: [] })
            const told = (cards, lettering) => { Object.assign(desk, { cards, lettering, sheet: { id: 's', versions: [brought], now: 'v1' } }); return [isLettered(brought), hears(brought)] }
            const words = card('text_to_picture', 'draw', { idea: 'words' })
            const all = [told([words, card('circle_it', 'change')], ''), told([words, card('lettering', 'use')], 'lettering')]
            const drawn = { ...brought, card: 'text_to_picture' }, titled = { ...brought, card: 'lettering' }
            console.log(JSON.stringify([...all, hears(drawn), isLettered(titled)]))
        """
        self.assertEqual(self.played(code), [[False, True], [False, False], True, True])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_way_of_a_picture_has_what_nothing_came_from_at_its_side(self):
        code = """
            const source = await (await import('node:fs/promises')).readFile('way.js', 'utf8')
            const { way } = await import('data:text/javascript,' + encodeURIComponent(source.replace(/^import .*$/gm, '')))
            const version = (id, source = '', picture = 'p') => ({ id, source, picture })
            const told = versions => way(versions).map(({ version, from, off }) => [version.id, from, off])
            console.log(JSON.stringify([
              told([version('words'), version('lines', 'words'), version('flats', 'lines'), version('red', 'words'), version('again', 'red'), version('failed', 'red', ''), version('smile', 'failed')]),
              told([version('v1'), version('v2', 'v1')]), told([])
            ]))
        """
        self.assertEqual(self.played(code), [
            [["words", -1, False], ["lines", 0, True], ["flats", 1, True], ["red", 0, False], ["again", 3, True], ["smile", 3, False]],
            [["v1", -1, False], ["v2", 0, False]], [],
        ])

    def test_every_word_the_page_asks_for_exists(self):
        import re

        known = json.loads((self.PAGE.parent / "texts" / "en.json").read_text(encoding="utf-8"))
        for script in self.PAGE.glob("*.js"):
            for key in re.findall(r"'(desk\.[a-z_.]+)'", script.read_text(encoding="utf-8")):
                self.assertIn(key, known, script.name)

    @unittest.skipIf(places.IS_PIECE, "the words of a part stay with it")
    def test_every_text_a_tool_of_the_page_says_is_there(self):
        """Without its words the name itself is shown, or read out in the place of a picture."""
        known = texts.load("en")
        for script in self.PAGE.rglob("*.js"):
            for said in re.findall(r"\bsay\(([^()]*)", script.read_text(encoding="utf-8")):
                self.assertEqual({*re.findall(r"'([a-z_]+\.[\w.]+)'", said)} - known.keys(), set(), script.name)

    def test_nothing_is_loaded_from_elsewhere(self):
        for path in [*self.PAGE.glob("*.js"), *self.PAGE.glob("*.css"), self.PAGE / "index.html"]:
            text = path.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
            self.assertNotRegex(text, r"https?://", path.name)

    def test_every_name_a_script_imports_is_there(self):
        """A browser that misses one name shows nothing at all."""
        scripts = {path.resolve(): re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S) for folder in (self.PAGE, self.PAGE.parent.parent / "editor") for path in folder.rglob("*.js")}
        gives = {path: {name for made, listed in re.findall(r"^export (?:default )?(?:async )?(?:function\*?|const|let|class) (\w+)|^export \{([^}]*)\}", script, re.M) for name in [made, *re.findall(r"(?:\w+ as )?(\w+)", listed)] if name} for path, script in scripts.items()}
        asked = 0
        for path, script in scripts.items():
            for names, place in re.findall(r"import \{([^}]*)\} from '(\.[^']+)'", script):
                there = (path.parent / place).resolve()
                if there in gives:
                    asked += 1
                    self.assertEqual({name for name in re.findall(r"(\w+)(?: as \w+)?(?:,|\s*$)", names)} - gives[there], set(), f"{path.name} asks {there.name} for it")
                elif "/scripts/" not in place:
                    self.fail(f"{path.name} imports {place}, which is not there")
        self.assertGreater(asked, 60)

    def test_what_is_said_about_a_function_stands_over_it(self):
        """Two descriptions in a row leave one of them over something else."""
        for path in self.PAGE.rglob("*.js"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?m)\*/\n\s*/\*\*", path.name)

    def test_no_part_dresses_what_another_one_lays(self):
        """Every sheet of the page counts for the whole page. A bar once had the name of the picture under a tool, and that picture was 40 pixels high."""
        lent = {
            "asking": "menu-asks menu-why", "batch": "cells grain shot", "feed": "dock which", "finish": "choosing", "menus": "at-hand",
            "moved": "may over what-moved with-words", "placing": "dock", "themes": "lamp picture", "workshop": "yours-sign"
        }
        part = lambda path: path.relative_to(self.PAGE).parts[0]
        scripts = {path: path.read_text(encoding="utf-8") for path in self.PAGE.rglob("*.js")}
        apart, lays = {part(path) for path, script in scripts.items() if "attachShadow" in script} | {"knobs", "skins", "strokes", "tool", "training"}, {}
        for path, script in scripts.items():
            for said in re.findall(r"class: ((?:`[^`]*`|'[^']*'|[^,`'}])*)|classList\.(?:add|toggle)\(([^)]*)\)", script) if part(path) not in apart else ():
                written = [*re.findall(r"'([^']*)'", " ".join(said)), *(re.sub(r"\$\{[^}]*\}", " ", text) for text in re.findall(r"`([^`]*)`", " ".join(said)))]
                for name in re.findall(r"(?<![\w-])[a-z][\w-]*", " ".join(written)):
                    lays.setdefault(name, set()).add(part(path))
        for sheet in self.PAGE.glob("*/*.css"):
            if part(sheet) in apart:
                continue
            over, dressed = [], set()
            for said, sign in re.findall(r"([^{}]*)([{}])", re.sub(r"/\*.*?\*/", "", sheet.read_text(encoding="utf-8"), flags=re.DOTALL)):
                if sign == "}":
                    over.pop()
                    continue
                if all(one.startswith("@") for one in over):
                    dressed |= {name[1] for one in re.split(r",(?![^(]*\))", said.split(";")[-1]) if (name := re.fullmatch(r"\.([\w-]+)(?:::?(?!has)[\w-]+(?:\([^)]*\))?)*", one.strip()))}
                over.append(said.split(";")[-1].strip())
            self.assertEqual({name for name in dressed if lays.get(name, set()) - {part(sheet)}} - {*lent.get(part(sheet), "").split()}, set(), sheet.name)

    def test_words_on_a_slip_can_be_read_while_the_sheet_is_dark(self):
        """A question takes the lamp away from the sheet. So words follow the colour of the sheet, and only what has a light ground of its own keeps dark ink."""
        for name in ("saving", "lettering"):
            rules = re.findall(r"([^{}]+)\{([^{}]*)\}", (self.PAGE / name / f"{name}.css").read_text(encoding="utf-8"))
            self.assertRegex(dict((where.strip(), what) for where, what in rules)[":host"], r"(?<!-)color: var\(--here", name)
            for where, what in rules:
                ground, ink = re.search(r"background: (none|#[C-F]\w[C-F]\w[C-F]\w)", what), re.search(r"(?<!-)\bcolor: ([^;}]+)", what)
                if ground and ground[1] == "none" and re.search(r"\.type button|\.name|input", where):
                    self.assertEqual(ink and ink[1].strip(), "inherit", f"{name}: {where.strip()}")
                elif ground and re.search(r"button|label|input|\.turn", where) and ground[1] != "none" and not where.strip().startswith("button:"):
                    self.assertIn("ink", ink[1] if ink else "", f"{name}: {where.strip()}")

    def test_the_slip_of_an_example_has_room_for_six_letters_in_a_line(self):
        """Three lines at most. Chinese and Japanese examples are 16 letters long, and a line of 75 pixels held four."""
        css = (self.PAGE / "envelopes.css").read_text(encoding="utf-8")
        whole = int(re.search(r"var\(--row, (\d+)px\)", css)[1])
        slip, arrow, picture = map(float, re.search(r":is\(:lang\(zh\), :lang\(ja\)\) \{ grid-template-columns: ([\d.]+)fr (\d+)px ([\d.]+)fr", css).groups())
        self.assertGreaterEqual((whole - arrow) * slip / (slip + picture), 6 * 16)

    def test_what_goes_on_past_an_edge_fades_there(self):
        for file, count, name in (("stage/stage.css", 2, "under-edge"), ("turntable/turntable.css", 1, "more-beside")):
            css = (self.PAGE / file).read_text(encoding="utf-8")
            self.assertEqual(len(re.findall(rf"animation: {name} linear; animation-timeline: scroll\(self", css)), count, file)
            self.assertRegex(css, rf"@keyframes {name} {{ [\d%, ]+ {{ mask-image")

    def test_what_one_script_calls_of_another_is_imported(self):
        """A name that is called and stands nowhere else in a script was neither imported nor made there."""
        scripts = {path: re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S) for path in self.PAGE.rglob("*.js")}
        given = {name for path in self.PAGE.glob("*.js") for name in re.findall(r"^export (?:async )?(?:function|const) (\w+)", scripts[path], re.M)}
        for path, script in scripts.items():
            called = set(re.findall(r"(?<![\w.'-])(?<!function )(\w+)\(", script)) & given
            named = set(re.findall(r"(?<![\w.'-])(\w+)\b(?!\()", script)) | {name for pair in re.findall(r"function (\w+)|^\s+(?:static )?(?:async )?(\w+)\([^()]*\) \{", script, re.M) for name in pair}
            self.assertEqual(called - named, set(), path.name)


if __name__ == "__main__":
    unittest.main()
