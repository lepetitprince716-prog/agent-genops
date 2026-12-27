import json
import logging
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

from underlight.addons import loading, trying
from underlight.cards import shelf
from underlight.hub import jobs, operations, requests, sheets, toolbox
from underlight.hub.mcp_door import McpDoor

HERE = Path(__file__).parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from pretend_service import KEY, Pretend  # noqa: E402

WORDS = "no humans, a paper boat on a flooded platform, evening"
PAID = [("v4_5", 1024, 29, 21), ("v4_5", 1088, 28, 23), ("v4_5", 1088, 50, 38), ("v4_5", 1472, 28, 42), ("v4_5", 1472, 50, 69), ("v5", 1088, 28, 35), ("v5", 1472, 28, 63), ("v4_5", 1024, 28, 0), ("v5", 1024, 28, 0)]
"""Prices somebody paid with the plan that has free pictures: model, side of a square, steps, Anlas. Source in prices.json."""


class NovelAI(trying.Desk):
    addon = "novelai"

    def setUp(self):
        super().setUp()
        self.service = Pretend().begin()
        self.addCleanup(self.service.server_close)
        self.addCleanup(self.service.shutdown)
        there = mock.patch.dict(os.environ, {"UNDERLIGHT_NOVELAI_AT": self.service.at})
        there.start()
        self.addCleanup(there.stop)
        self.addCleanup(self._quiet)

    def lay(self, door="page", **more):
        return self.do("make", door, **{"card": "novelai", "idea": "a paper boat", "prompt": WORDS, "written_by": "Claude", **more})

    def with_key(self):
        self.do("novelai_keep_key", typed=KEY)
        self.service.asked.clear()

    def press(self, laid, told=0):
        return self.do("novelai_draw", sheet=laid["sheet"], version=laid["version"], told=told)

    def pictures_asked(self):
        return [path for path in self.service.asked if path == "/ai/generate-image"]


class TheClick(NovelAI):
    def test_nothing_goes_out_until_the_person_presses(self):
        self.with_key()
        laid = self.lay()
        sheet = laid["sheet"]
        self.do("read_sheet", sheet=sheet)
        self.do("novelai_says", sheet=sheet, settings={"steps": 40})
        self.do("draw", idea="a paper boat", card="novelai", sheet=sheet, once_more=True)
        self.do("draw", idea="a paper boat", card="novelai", sheet=sheet, exactly=True)
        self.do("turn_by_hand", sheet=sheet, settings={"steps": 12})
        self.do("turn_values", "chat", sheet=sheet, settings={"cfg": 6}, written_by="Claude")
        self.do("draw_at_once", on=True)
        self.do("turn_by_hand", sheet=sheet, settings={"steps": 14})
        self.lay("chat", sheet=sheet, prompt=WORDS + ", rain", asked_for=["steps"])
        self.assertEqual(self.trouble("try_values", "chat", sheet=sheet, setting="steps", values=["10", "20"])["code"], "only_by_hand")
        self.assertEqual(self.trouble("try_values", sheet=sheet, setting="seed")["code"], "only_by_hand")
        self.assertEqual(self.trouble("draw_again", "chat", sheet=sheet)["code"], "nothing_to_repeat")
        self.do("draw", idea="a paper boat", card="novelai", sheet=sheet, once_more=True)
        threading.Event().wait(0.5)
        self.assertEqual(self.service.asked, [])

    def test_one_press_is_one_picture(self):
        self.with_key()
        laid = self.lay(settings={"shape": "tall", "steps": 20})
        self.service.slow = 0.3
        self.press(laid)
        self.assertEqual(self.trouble("novelai_draw", sheet=laid["sheet"], version=laid["version"], told=0)["code"], "novelai_already")
        other = self.lay(idea="another")
        self.assertEqual(self.trouble("novelai_draw", sheet=other["sheet"], version=other["version"], told=0)["code"], "novelai_one_at_a_time")
        self.assertFalse(jobs.stop(laid["sheet"]))
        its = self.finished(laid["sheet"])
        self.assertEqual((its.state, its.width, its.height, its.settings["steps"], its.settings["anlas"]), ("done", 832, 1216, 20, 0))
        self.assertEqual(self.trouble("novelai_draw", sheet=laid["sheet"], version=laid["version"], told=0)["code"], "novelai_already")
        self.assertEqual(len(self.pictures_asked()), 1)

    def test_an_ai_asks_and_the_yes_counts_for_that_picture_only(self):
        self.with_key()
        laid = self.lay("chat")
        self.assertIn("costs no Anlas", laid["question"])
        self.assertEqual(self.do("wait", "chat", id=laid["asked"])["asked"], laid["asked"])
        for name in ("novelai_draw", "novelai_says", "novelai_keep_key", "answer_request", "switch_addon", "list_addons"):
            for door in ("chat", "shell"):
                self.assertEqual(self.trouble(name, door)["code"], "unknown_operation")
        self.assertEqual(self.service.asked, [])
        self.do("answer_request", id=laid["asked"], yes=True)
        self.assertEqual(self.finished(laid["sheet"]).state, "done")
        self.assertEqual(self.do("wait", "chat", id=laid["asked"])["person_said"], "yes")
        self.assertEqual(self.trouble("answer_request", id=laid["asked"], yes=True)["code"], "already_answered")
        more = self.lay("chat", sheet=laid["sheet"])
        self.assertNotEqual((more["version"], more["asked"]), (laid["version"], laid["asked"]))
        self.assertEqual(len(self.pictures_asked()), 1)

    def test_a_no_sends_nothing_and_the_sheet_stays(self):
        self.with_key()
        laid = self.lay("chat")
        self.do("answer_request", id=laid["asked"], yes=False)
        self.assertEqual(self.do("wait", "chat", id=laid["asked"])["person_said"], "no")
        self.assertEqual((self.service.asked, self.top(laid["sheet"]).state), ([], "yours"))

    def test_an_ai_that_changes_its_mind_asks_anew_and_the_old_yes_is_worth_nothing(self):
        self.with_key()
        first = self.lay("chat")
        second = self.lay("chat", sheet=first["sheet"], prompt=WORDS + ", snow")
        self.assertEqual(first["version"], second["version"])
        self.assertEqual([request.id for request in requests.waiting()], [second["asked"]])
        its = sheets.read(self.call(), first["sheet"]).version()
        answer = self.trouble("novelai_draw", sheet=first["sheet"], version=its.id, told=0, about="0123456789abcdef")
        self.assertEqual((answer["code"], self.service.asked), ("novelai_changed", []))

    def test_the_button_on_the_sheet_answers_the_question_too(self):
        self.with_key()
        laid = self.lay("chat")
        self.press(laid)
        self.assertEqual(requests.waiting(), [])
        self.assertEqual(self.do("wait", "chat", id=laid["asked"])["person_said"], "yes")

    def test_the_window_of_a_chat_program_is_a_place_to_say_yes(self):
        self.with_key()
        sent, heard = [], threading.Event()

        class Here:
            ai = "Claude"

            def do(_, name, given, patience=0):
                return operations.run(name, given, self.call("chat", ai="Claude"))

            def settle(_, request, yes):
                return operations.run("answer_request", {"id": request, "yes": yes}, self.call())

        def write(line):
            sent.append(json.loads(line))
            heard.set()

        door = McpDoor(Here(), write)
        door.hear(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {"elicitation": {}}, "clientInfo": {"name": "claude-code"}}}).encode())
        door.hear(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "make", "arguments": {"card": "novelai", "idea": "a boat", "prompt": WORDS}}}).encode())
        for _ in range(100):
            if window := next((one for one in sent if one.get("method") == "elicitation/create"), None):
                break
            threading.Event().wait(0.05)
        self.assertIn("NovelAI", window["params"]["message"])
        self.assertEqual(self.service.asked, [])
        door.hear(json.dumps({"jsonrpc": "2.0", "id": window["id"], "result": {"action": "accept"}}).encode())
        for _ in range(100):
            if self.pictures_asked():
                break
            threading.Event().wait(0.05)
        self.assertEqual(len(self.pictures_asked()), 1)
        door.finish(5)


class Money(NovelAI):
    def test_prices_that_were_paid_come_out_the_same(self):
        self.with_key()
        for model, side, steps, anlas in PAID:
            self.assertEqual(self.do("novelai_says", model=model, settings={"width": side, "height": side, "steps": steps})["cost"], anlas, (model, side, steps))

    def test_another_plan_pays_for_every_picture_and_is_told_so(self):
        self.service.tier = 1
        self.with_key()
        self.assertEqual(self.do("novelai_says", model="v4_5", settings={"width": 1024, "height": 1024})["cost"], 20)
        self.assertIn("about 20 Anlas", self.lay("chat", model="v4_5", settings={"shape": "square"})["question"])

    def test_nothing_is_sent_when_it_costs_more_than_was_said(self):
        self.with_key()
        laid = self.lay()
        self.service.negative = True
        told = self.trouble("novelai_draw", sheet=laid["sheet"], version=laid["version"], told=0)
        self.assertEqual((told["code"], told["facts"]["anlas"]), ("novelai_costs_more", 26))
        self.assertEqual((self.pictures_asked(), self.top(laid["sheet"]).state), ([], "yours"))
        self.service.takes = 26
        self.press(laid, told=26)
        self.assertEqual(self.finished(laid["sheet"]).settings["anlas"], 26)
        self.assertEqual(self.do("novelai_says")["account"]["anlas"], 8205)

    def test_too_few_anlas_are_said_before_anything_is_sent(self):
        self.service.anlas = 5
        self.with_key()
        laid = self.lay(settings={"width": 1536, "height": 1024})
        self.assertTrue(self.do("novelai_says", sheet=laid["sheet"], settings={"width": 1536, "height": 1024})["short"])
        self.assertEqual(self.trouble("novelai_draw", sheet=laid["sheet"], version=laid["version"], told=99)["code"], "novelai_no_anlas")
        self.assertEqual(self.pictures_asked(), [])

    def test_a_price_that_changed_is_learnt_from_the_first_picture(self):
        self.with_key()
        big = {"width": 1088, "height": 1088, "steps": 28}
        laid = self.lay(model="v4_5", settings=big)
        self.service.takes = 46
        self.press(laid, told=23)
        self.finished(laid["sheet"])
        self.assertEqual(self.do("novelai_says", model="v4_5", settings=big)["cost"], 46)
        small = self.lay(idea="small", model="v4_5")
        self.service.takes = 20
        self.press(small)
        self.finished(small["sheet"])
        self.assertGreater(self.do("novelai_says", model="v4_5")["cost"], 0)


class TheKey(NovelAI):
    def test_it_is_nowhere_in_clear_and_in_no_answer(self):
        with self.assertNoLogs(level=logging.WARNING):
            answers = [self.do("novelai_keep_key", typed=f"  {KEY}\n")]
            laid = self.lay("chat")
            self.service.wrong = "400"
            answers += [laid, self.press(laid)]
            its = self.finished(laid["sheet"])
            self.assertEqual((its.state, its.trouble["code"]), ("yours", "novelai_refused"))
            self.assertIn(b"no picture for Bearer ...", self.everything_on_disk())
            self.service.wrong = ""
            self.press(laid)
            self.finished(laid["sheet"])
            answers += [self.do("read_sheet", sheet=laid["sheet"]), self.do("novelai_says"), self.do("list_addons"), self.do("list_requests"), *({"at": path} for path in self.service.asked)]
        for piece in (KEY, KEY[:14], KEY[-14:]):
            self.assertNotIn(piece.encode(), self.everything_on_disk())
            self.assertNotIn(piece.encode("utf-16-le"), self.everything_on_disk())
            self.assertNotIn(piece, json.dumps(answers))

    @unittest.skipUnless(sys.platform == "win32", "Windows locks it")
    def test_it_outlives_a_restart_locked_and_goes_with_one_click(self):
        self.with_key()
        locked = next(self.root.rglob("key.locked"))
        self.do("switch_addon", addon="novelai", on=False)
        self.do("switch_addon", addon="novelai", on=True)
        self.assertTrue(self.do("novelai_says")["key"])
        self.do("novelai_forget_key")
        self.assertFalse(locked.exists() or [*locked.parent.iterdir()])
        self.assertFalse(self.do("novelai_says")["key"])

    @unittest.skipUnless(sys.platform == "win32", "Windows locks it")
    def test_it_can_be_taken_out_while_the_add_on_is_off(self):
        self.with_key()
        off = self.do("switch_addon", addon="novelai", on=False)
        self.assertIn("still locked away", off["keeps"])
        self.assertEqual(self.do("forget_addon", addon="novelai")["keeps"], "")
        self.assertEqual([*self.root.rglob("key.locked")], [])

    def test_where_nothing_locks_it_it_is_never_written_down(self):
        from underlight.addons.novelai import key

        with mock.patch.object(key, "CAN_LOCK", False):
            self.with_key()
            self.assertTrue(self.do("novelai_says")["key"])
            self.assertFalse(self.do("novelai_says")["locked"])
            self.assertEqual([*self.root.rglob("key*")], [])
            self.do("novelai_forget_key")
            self.assertFalse(self.do("novelai_says")["key"])

    def test_what_is_no_key_is_not_sent_and_a_wrong_one_is_not_kept(self):
        self.assertEqual(self.trouble("novelai_keep_key", typed="my password")["code"], "novelai_not_a_key")
        self.assertEqual(self.service.asked, [])
        self.assertEqual(self.trouble("novelai_keep_key", typed="pst-" + "x" * 40)["code"], "novelai_wrong_key")
        self.assertFalse(self.do("novelai_says")["key"])

    def test_without_a_key_an_ai_is_told_whose_turn_it_is(self):
        laid = self.lay("chat")
        self.assertIn("you never see it", laid["whose_turn"])
        self.assertEqual((requests.waiting(), self.top(laid["sheet"]).state), ([], "yours"))
        self.assertEqual(self.trouble("novelai_draw", sheet=laid["sheet"], version=laid["version"], told=0)["code"], "novelai_no_key")

    def test_it_goes_to_the_service_and_nowhere_else(self):
        from underlight.addons.novelai import service

        for other in ("https://example.com", "http://192.0.2.7:80", "http://127.0.0.1.example.com"):
            with mock.patch.dict(os.environ, {"UNDERLIGHT_NOVELAI_AT": other}):
                self.assertEqual(service._at(), "https://image.novelai.net")


class WhatGoesWrong(NovelAI):
    def after(self, wrong, takes=0, told=0):
        self.with_key()
        laid = self.lay()
        self.service.wrong, self.service.takes = wrong, takes
        self.press(laid, told)
        its = self.finished(laid["sheet"])
        self.assertEqual((its.state, its.prompt, its.settings["steps"]), ("yours", WORDS, 23))
        return its.trouble

    def test_every_refusal_has_plain_words_and_keeps_the_sheet(self):
        for wrong, code in {"401": "novelai_wrong_key", "402": "novelai_no_anlas", "429": "novelai_busy", "400": "novelai_refused", "500": "novelai_line_broke_free"}.items():
            with self.subTest(wrong):
                self.assertEqual(self.after(wrong)["code"], code)

    def test_a_broken_line_says_what_it_cost(self):
        self.assertEqual(self.after("break")["code"], "novelai_line_broke_free")
        told = self.after("break", takes=12)
        self.assertEqual((told["code"], told["facts"]["anlas"]), ("novelai_line_broke_paid", 12))

    def test_a_service_that_is_away_costs_nothing(self):
        self.with_key()
        laid = self.lay()
        with mock.patch.dict(os.environ, {"UNDERLIGHT_NOVELAI_AT": "http://127.0.0.1:9"}):
            self.assertEqual(self.trouble("novelai_draw", sheet=laid["sheet"], version=laid["version"], told=0)["code"], "novelai_away")
        self.assertEqual(self.top(laid["sheet"]).state, "yours")

    def test_a_picture_in_a_box_is_taken_out(self):
        self.with_key()
        laid = self.lay()
        self.service.wrong = "zip"
        self.press(laid)
        self.assertEqual(self.finished(laid["sheet"]).state, "done")

    def test_comfyui_closed_in_the_middle(self):
        self.with_key()
        laid = self.lay()
        sheets.change(self.call(), laid["sheet"], laid["version"], state="drawing")
        (self.root / "user" / "underlight" / "drawing.json").write_text(json.dumps([[laid["sheet"], laid["version"]]]), encoding="utf-8")
        jobs.recover(self.call())
        its = self.top(laid["sheet"])
        self.assertEqual((its.state, its.trouble["code"]), ("yours", "lost_elsewhere"))

    def test_a_sheet_whose_add_on_is_off_still_opens(self):
        its_trouble = self.after("402")
        sheet = sheets.recent(self.call())[0].id
        self.do("switch_addon", addon="novelai", on=False)
        told = self.do("read_sheet", sheet=sheet)["versions"][-1]["trouble"]
        self.assertEqual((told["say"], told["repairs"]), (its_trouble["say"], []))
        self.assertEqual(self.trouble("wait", "chat", id=sheet)["say"], its_trouble["say"])
        self.do("open_page", sheet=sheet)


class TheWish(NovelAI):
    def test_what_stands_on_the_sheet_is_what_is_asked_for(self):
        self.with_key()
        prompt = "2girls, on a platform | girl, red coat, source#hug | girl, yellow boots, target#hug"
        laid = self.lay(prompt=prompt, model="v5", settings={"shape": "tall", "steps": 26, "cfg": 5.5, "sampler": "k_dpmpp_2m", "seed": 2**40 + 7, "undesired": "blurry"})
        self.press(laid)
        its = self.finished(laid["sheet"])
        (wish,) = self.service.wishes
        sent = wish["parameters"]
        self.assertEqual((wish["model"], wish["action"], wish["input"]), ("nai-diffusion-5-full", "generate", "2girls, on a platform"))
        self.assertEqual((sent["width"], sent["height"], sent["steps"], sent["scale"], sent["sampler"], sent["n_samples"], sent["negative_prompt"]), (832, 1216, 26, 5.5, "k_dpmpp_2m", 1, "blurry"))
        self.assertEqual([one["char_caption"] for one in sent["v4_prompt"]["caption"]["char_captions"]], ["girl, red coat, source#hug", "girl, yellow boots, target#hug"])
        self.assertEqual((its.settings["seed"], its.prompt, its.settings["undesired"]), (7, prompt, "blurry"))

    def test_an_ai_gets_the_writing_card_before_anything_is_laid_out(self):
        answer = self.do("make", "chat", card="novelai", idea="两姐妹折纸船")
        self.assertIn("NovelAI Diffusion V5", answer["writing"])
        self.assertEqual(sheets.recent(self.call()), [])

    def test_a_sentence_it_cannot_read_goes_to_the_persons_ai_first(self):
        told = self.trouble("draw", card="novelai", idea="两姐妹在站台上折纸船")
        self.assertEqual((told["code"], told["repairs"][0]["do"]), ("words_need_ai", "write_letter"))
        self.assertIn("NovelAI Diffusion V5", self.do("write_letter", **told["repairs"][0]["with"])["letter"])
        self.assertEqual(self.try_to("draw", language="ja", card="novelai", idea="駅で紙の舟を折る姉妹")["ok"], True)

    def test_its_texts(self):
        trying.check_words(self, HERE)
        self.assertEqual(shelf.card("novelai").page, "/underlight/addon/novelai/page.js")
        self.assertNotIn("novelai", json.dumps([[tool.about, tool.schema] for tool in toolbox.tools()]).lower())
        self.assertTrue(loading.is_on("novelai"))


if __name__ == "__main__":
    unittest.main()
