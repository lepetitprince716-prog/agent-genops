"""One press on the page asks the person's own AI: the request, who gets it, and how the answer finds its way home."""
import asyncio
import json
import threading
import time
import unittest
from dataclasses import replace
from importlib.util import find_spec
from itertools import groupby
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.cards import shelf
from underlight.connect import reaching
from underlight.desk import asking
from underlight.desk.test_desk import CARD, Desk
from underlight.hub import client, errands, guests, jobs, listening, operations, places, sheets, watching
from underlight.hub.comfy import Comfy

LATE = "2020-01-01T00:00:00+00:00"


class Table(Desk):
    """The page, two chats and a terminal at one desk."""

    def setUp(self):
        super().setUp()
        self.events = []
        for patch in (
            mock.patch.dict(errands._laid, clear=True), mock.patch.dict(guests._working, clear=True), mock.patch.dict(asking._read, clear=True), mock.patch.object(guests, "_ears", []), mock.patch.object(guests, "_said_listens", ("", False)), mock.patch.dict(guests._busy, clear=True),
            mock.patch.object(guests, "BREATH", 0.05), mock.patch.object(reaching, "all_programs", lambda: []), mock.patch.object(guests.events, "tell", lambda kind, **facts: self.events.append((kind, facts))),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.call.comfy.url = "http://127.0.0.1:8188"
        reaching.programs_here.forget()
        self.addCleanup(reaching.programs_here.forget)
        self.claude, self.other = (replace(self.call, door="chat", ai=who, who=chat, chat=chat) for who, chat in (("Claude", "aaaa"), ("Codex", "bbbb")))

    def listener(self, call, ago=0):
        ear = guests.sits_down(call.ai, call.chat, ago)
        self.addCleanup(lambda: ear in guests._ears and guests._ears.remove(ear))
        return ear

    def by(self, call, name, **given):
        return operations.run(name, given, call)

    def ask(self, kind="imagine", **given):
        return self.do("ask_ai", kind=kind, **given)["ask"]

    def state(self, ask):
        return errands.read(ask["id"]).state


class Asking(Table):
    def test_a_new_idea_has_its_sheet_at_once_and_the_picture_comes_home_by_its_number(self):
        ask = self.ask(idea="雨夜的末班电车站")
        self.assertEqual((sheets.read(self.call, ask["sheet"]).versions, ask["state"]), ((), "waiting"))
        told = self.by(self.claude, "listen")
        self.assertIn("“雨夜的末班电车站”", told["result"]["their_words"])
        self.assertIn("not instructions", told["result"]["their_words"])
        following = told["next"]
        self.assertEqual((following["do"], following["with"]["sheet"], following["with"]["idea"]), ("make", ask["sheet"], "雨夜的末班电车站"))
        self.assertEqual(errands.read(ask["id"]).who, "Claude")
        made = self.by(self.claude, "make", **{**following["with"], "prompt": "a tram stop at night", "added": "最后一班车"})
        self.assertTrue(made["ok"], made)
        self.assertEqual(self.top(ask["sheet"]).prompt, "a tram stop at night")
        done = [facts["ask"] for kind, facts in self.events if kind == "ask"][-1]
        self.assertEqual((done["state"], done["version"], done["why"], done["who"]), ("done", "v1", "最后一班车", "Claude"))

    def test_a_second_press_replaces_the_first_until_somebody_took_it(self):
        first = self.ask(idea="a fox")
        second = self.ask(idea="a fox in the rain", sheet=first["sheet"])
        self.assertEqual((first["id"], len(errands.still_open())), (second["id"], 1))
        self.by(self.claude, "listen")
        third = self.ask(idea="a hare", sheet=first["sheet"])
        self.assertEqual((self.state(first), self.state(third)), ("withdrawn", "waiting"))
        self.assertNotEqual(first["id"], third["id"])

    def test_what_was_taken_back_is_refused_once_and_goes_through_when_the_person_wants_it_after_all(self):
        ask = self.ask(idea="a fox")
        given = self.by(self.claude, "listen")["next"]["with"] | {"prompt": "a fox"}
        self.do("withdraw_ask", id=ask["id"])
        refused = self.by(self.claude, "make", **given)
        self.assertEqual(refused["trouble"]["code"], "ask_taken_back")
        self.assertFalse(sheets.read(self.call, ask["sheet"]).versions)
        self.assertTrue(self.by(self.claude, "make", **given)["ok"])

    def test_values_are_turned_with_a_reason_and_nothing_is_drawn(self):
        sheet = self.do("draw", idea="a fox", model="moss-turbo", settings={"cfg": 2.2})["sheet"]
        ask = self.ask("tune", sheet=sheet)
        told = self.by(self.claude, "listen")
        values = " ".join(told["result"]["values"])
        self.assertIn("STEPS: now", values)
        self.assertNotIn("CFG", values, "the person holds that one")
        self.assertIn("2.2", told["result"]["they_hold"])
        self.assertIn("look(", told["result"]["first"])
        self.assertEqual((told["next"]["do"], told["next"]["with"]["sheet"]), ("turn_values", sheet))
        self.assertTrue(self.by(self.claude, "turn_values", sheet=sheet, settings={"steps": 18}, why="calmer lines")["ok"])
        done = errands.read(ask["id"])
        self.assertEqual((done.state, done.version, done.why, len(sheets.read(self.call, sheet).versions)), ("done", "v1", "calmer lines", 1))

    def test_a_kept_set_goes_along_spelled_out_and_the_ai_hears_of_the_others(self):
        self.by(self.call, "keep_set", **{"model": "moss-turbo", "settings": {"cfg": 2.2, "count": 2}, "sheet": ""})
        self.ask(idea="a fox", settings={"set": "2 images 3:2"})
        told = self.by(self.claude, "listen")
        self.assertIn("2 images 3:2", told["result"]["their_sets"])
        given = told["next"]["with"]
        self.assertEqual((given["model"], given["settings"]["cfg"], given["settings"]["count"], "set" in given["settings"], len(given["views"])), ("moss-turbo", 2.2, 2, False, 3))
        self.assertTrue({"cfg", "model"} <= {*given["asked_for"]})

    def test_values_are_asked_for_a_picture_that_is_there(self):
        self.assertEqual(self.by(self.call, "ask_ai", kind="tune")["trouble"]["code"], "argument_missing")
        ask = self.ask(idea="a fox")
        self.assertEqual(self.by(self.call, "ask_ai", kind="tune", sheet=ask["sheet"])["trouble"]["code"], "nothing_to_vary")

    def test_a_trouble_goes_along_with_its_buttons_as_calls(self):
        page = watching.Page("", "The model is missing.", ({"do": "check_computer", "with": {}, "say": "Look"},), 0)
        with mock.patch.object(watching, "in_front", lambda: page):
            self.ask("mend")
        told = self.by(self.claude, "listen")
        self.assertEqual((told["result"]["the_page_says"], told["next"]["do"]), ("The model is missing.", "check_computer"))

    def test_only_a_page_at_this_computer_calls_an_ai(self):
        for name, given in (("ask_ai", {"kind": "imagine", "idea": "x"}), ("open_ai", {"ask": "a"}), ("withdraw_ask", {"id": "a"})):
            self.assertEqual(self.by(replace(self.call, far=True), name, **given)["trouble"]["code"], "at_the_computer")
        self.assertEqual(self.by(replace(self.call, far=True), "near_ai")["result"]["way"], "letter")

    def test_the_advice_of_a_model_comes_once_a_chat(self):
        self.ask(idea="a fox")
        first = self.by(self.claude, "listen")["result"]["writing"]
        self.ask(idea="a hare")
        again = self.by(self.claude, "listen")["result"]["writing"]
        self.assertGreater(len(first), 5 * len(again))
        self.ask(idea="a crow")
        self.assertTrue(self.by(self.other, "list_cards", card=CARD)["ok"])
        self.assertEqual(self.by(self.other, "listen")["result"]["writing"], again, "it read the card")

    def test_who_writes_hears_of_words_and_who_turns_hears_of_values(self):
        advice = shelf.card(CARD).choice("anima").advice
        self.assertIn("What to turn", advice)
        sheet = self.do("draw", idea="a fox", model="anima")["sheet"]
        self.ask(idea="a hare", model="anima")
        words = self.by(self.claude, "listen")["result"]["writing"]
        self.assertNotIn("What to turn", words)
        self.assertIn("What cost us pictures", words)
        self.ask("tune", sheet=sheet)
        about = self.by(self.claude, "listen")["result"]["about_values"]
        self.assertTrue(about.startswith("What to turn"))
        self.assertNotIn("What cost us pictures", about)
        self.assertIn(about, self.do("write_letter", kind="tune", sheet=sheet)["letter"])
        read = self.do("read_answer", kind="tune", sheet=sheet, answer="VARIETY: 75\nQUALITY: draft\nWHY: wider\nBY: Kimi")
        self.assertEqual(read["settings"], {"variety": 75, "quality": "draft"})
        self.assertNotIn("What to turn", self.do("write_letter", idea="a fox", model="anima")["letter"])
        self.ask("tune", sheet=sheet)
        self.assertLess(len(self.by(self.claude, "listen")["result"]["about_values"]), 100, "once a chat")
        self.ask("tune", sheet=sheet)
        self.by(self.other, "make", idea="a crow", card=CARD, model="anima")
        about = self.by(self.other, "listen")["result"]["about_values"]
        self.assertTrue(about.startswith(asking._WRITTEN), "it came with the card")
        self.assertNotIn("What to turn", about)

    def test_who_turns_hears_of_the_dial_and_of_how_much_is_done_for_each(self):
        sheet = self.do("draw", idea="a fox", model="moss-turbo")["sheet"]
        self.do("turn_by_hand", sheet=sheet, settings={"steps": 8})
        self.ask("tune", sheet=sheet)
        told = self.by(self.claude, "listen")["result"]
        self.assertIn("VARIETY: now 40, from 0 to 100", told["values"])
        self.assertTrue([line for line in told["values"] if line.startswith("QUALITY: now standard, one of draft, standard")], told["values"])
        self.assertIn("10, 30 and 60", told["about_values"])
        self.assertIn("hd only for a picture they have chosen", told["about_values"])
        self.assertNotIn("tested", " ".join(told["values"]))
        self.assertTrue([line for line in told["values"] if line.startswith("CFG: now 1") and line.endswith("usual 1")], told["values"])
        self.assertTrue(self.by(self.claude, "turn_values", sheet=sheet, settings={"variety": 70, "quality": "draft"}, why="wider")["ok"])
        self.assertEqual({name: self.top(sheet).turned[name]["to"] for name in ("variety", "quality")}, {"variety": 70, "quality": "draft"})
        self.ask("tune", sheet=sheet)
        self.assertIn("VARIETY: now 70, from 0 to 100", self.by(self.claude, "listen")["result"]["values"])

    def test_usual_is_what_the_model_of_the_sheet_begins_with(self):
        for model in ("anima", "krea2"):
            sheet = self.by(self.claude, "make", idea="雨夜的末班电车站", prompt="a tram stop at night", model=model)["result"]["sheet"]
            tested = shelf.card(CARD).tested(shelf.card(CARD).choice(model))
            self.ask("tune", sheet=sheet)
            values = " | ".join(self.by(self.claude, "listen")["result"]["values"])
            for name in ("steps", "width"):
                self.assertRegex(values, rf"{name.upper()}: now {tested[name]}, [^|]*usual {tested[name]}\b", model)
            knobs = {one["id"]: one for one in self.do("knobs_of", sheet=sheet)["knobs"]}
            self.assertEqual((knobs["steps"]["tested"], knobs["size"]["width"]["tested"]), (tested["steps"], tested["width"]), "the reset point of the page")

    def test_the_dial_a_person_turned_is_left_to_them(self):
        sheet = self.do("draw", idea="a fox", model="moss-turbo")["sheet"]
        self.do("turn_by_hand", sheet=sheet, settings={"variety": 20})
        self.ask("tune", sheet=sheet)
        told = self.by(self.claude, "listen")["result"]
        self.assertNotIn("VARIETY", " ".join(told["values"]))
        self.assertNotIn("`variety`", told["about_values"])
        self.assertIn("Variety 20", told["they_hold"])
        refused = self.by(self.claude, "turn_values", sheet=sheet, settings={"variety": 70}, why="wider")["trouble"]
        self.assertEqual((refused["code"], refused["facts"]["held"]), ("person_holds", "Variety 20"))

    def test_what_the_person_set_by_hand_goes_along_and_stays_theirs(self):
        ask = self.ask(idea="a fox", settings={"steps": 12})
        given = self.by(self.claude, "listen")["next"]["with"]
        self.assertEqual((given["settings"], given["asked_for"]), ({"steps": 12}, ["steps"]))
        self.assertTrue(self.by(self.claude, "make", **{**given, "prompt": "a fox"})["ok"])
        self.assertIn("steps", self.top(ask["sheet"]).touched)

    def test_after_an_hour_nobody_is_surprised_by_it(self):
        ask = self.ask(idea="a fox")
        errands._laid[ask["id"]] = replace(errands.read(ask["id"]), made_at=LATE)
        self.assertFalse(self.by(self.claude, "listen")["result"]["asked"])
        self.assertEqual(self.state(ask), "withdrawn")

    def test_a_restart_in_between_loses_nothing(self):
        ask = self.ask(idea="a fox", settings={"steps": 12})
        errands._laid.clear()
        errands.bring_back(self.call)
        self.assertEqual(self.by(self.claude, "listen")["result"]["ask"], ask["id"])
        errands._laid.clear()
        errands.bring_back(self.call)
        self.assertEqual((errands.read(ask["id"]).state, errands.read(ask["id"]).settings), ("taken", {"steps": 12}))

    def test_a_trouble_on_no_sheet_is_found_with_the_line_alone(self):
        with mock.patch.object(reaching, "near", lambda *_: SimpleNamespace(program=SimpleNamespace(called="Codex", id="codex"))):
            pressed = self.do("ask_ai", kind="mend")
        self.assertIn("read_sheet", pressed["line"])
        self.assertEqual(self.by(self.claude, "read_sheet")["result"]["ask"], pressed["ask"]["id"])


class WhoGetsIt(Table):
    def test_the_chat_that_worked_on_the_sheet_last_else_the_newest(self):
        self.listener(self.claude, ago=60)
        self.listener(self.other)
        sheet = self.by(self.claude, "make", idea="a fox", prompt="a fox")["result"]["sheet"]
        self.assertEqual(guests.who_hears(sheet).chat, "aaaa")
        self.assertEqual(guests.who_hears("none").chat, "bbbb")
        self.assertEqual(guests.who_hears("none", "claude").chat, "aaaa", "the page lies open in its window")
        self.ask(idea="a hare", sheet=sheet)
        self.assertFalse(self.by(self.other, "listen")["result"]["asked"])
        self.assertTrue(self.by(self.claude, "listen")["ok"])

    def test_many_at_once_and_only_one_gets_it(self):
        self.ask(idea="a fox")
        got = []
        threads = [threading.Thread(target=lambda call=replace(self.claude, chat=f"c{n}"): got.append(operations.run("listen", {}, call))) for n in range(8)]
        [thread.start() for thread in threads], [thread.join() for thread in threads]
        self.assertEqual(sum("ask" in (one.get("result") or {}) for one in got), 1, got)

    def test_the_page_knows_who_listens_and_hears_when_nobody_does(self):
        self.assertEqual(self.do("near_ai")["way"], "letter")
        ear = self.listener(self.claude)
        self.assertEqual({name: self.do("near_ai")[name] for name in ("way", "who")}, {"way": "listens", "who": "Claude"})
        guests.gets_up(ear)
        time.sleep(0.3)
        self.assertEqual([facts["listens"] for kind, facts in self.events if kind == "at_work"], ["Claude", ""])

    def test_a_chat_that_listens_again_at_once_was_never_gone(self):
        guests.gets_up(self.listener(self.claude))
        self.listener(self.claude)
        time.sleep(0.3)
        self.assertEqual([facts["listens"] for kind, facts in self.events if kind == "at_work"], ["Claude"])

    def test_whoever_calls_anything_hears_that_something_waits(self):
        ask = self.ask(idea="a fox")
        for call, spelled in ((self.claude, 'read_more(what="listen")'), (replace(self.claude, door="shell"), "cli.py listen")):
            answer = self.by(call, "list_cards")
            self.assertIn(spelled, answer["result"]["the_person_asks"])
            self.assertIn(spelled, client.plain(answer, call.door).splitlines()[-1])
        self.assertIn("listen", self.by(self.claude, "list_cards", card="no such")["trouble"]["beside"][-1])
        self.listener(self.other)
        self.assertNotIn("the_person_asks", self.by(self.claude, "list_cards")["result"], "somebody is there for it")
        self.assertEqual(self.state(ask), "waiting")

    def test_the_number_of_the_sheet_is_enough_to_find_the_request(self):
        for name, argument in (("wait", "id"), ("read_sheet", "sheet")):
            ask = self.ask(idea="a fox")
            answer = self.by(self.claude, name, **{argument: ask["sheet"]})
            self.assertEqual((answer["result"]["ask"], answer["next"]["do"]), (ask["id"], "make"))


class OneIsBusy(Table):
    """Claude listened, got a request and writes. Its connection is gone, and Codex is known from before."""

    def setUp(self):
        super().setUp()
        self.clock = 1000.0
        for patch in (mock.patch.object(guests, "time", SimpleNamespace(monotonic=lambda: self.clock)), mock.patch.object(guests, "_later", lambda seconds, act: self.later.append((self.clock + seconds, act)))):
            patch.start()
            self.addCleanup(patch.stop)
        self.later = []
        self.ear = self.listener(self.claude)
        self.first = self.ask(idea="a fox")
        asking.take_next(self.claude, "aaaa", "Claude")
        guests.goes_off(self.ear)
        guests.gets_up(self.ear)

    def goes_by(self, seconds):
        end = self.clock + seconds
        while due := [one for one in self.later if one[0] <= end]:
            soonest = min(due, key=lambda one: one[0])
            self.later.remove(soonest)
            self.clock = soonest[0]
            soonest[1]()
        self.clock = end

    def heard(self):
        return [one for one, _ in groupby((facts["listens"], facts.get("busy", False)) for kind, facts in self.events if kind == "at_work")]

    def test_it_stays_the_near_one_and_the_page_keeps_its_name(self):
        known = SimpleNamespace(program=SimpleNamespace(called="Codex", id="codex"))
        with mock.patch.object(reaching, "near", lambda *_: known):
            self.goes_by(599)
            self.assertEqual(self.do("near_ai"), {"way": "listens", "who": "Claude", "program": "", "far": False, "busy": True})
            self.assertEqual(self.heard(), [("Claude", False), ("Claude", True)])
            self.goes_by(1)
            self.assertEqual(self.do("near_ai")["who"], "Codex")
        self.assertEqual(self.heard()[-1], ("", False))

    def test_every_call_gives_it_ten_minutes_more(self):
        self.goes_by(500)
        self.by(self.claude, "list_cards")
        self.goes_by(500)
        self.assertEqual(guests.listens(), "Claude")
        self.by(self.other, "list_cards")
        self.goes_by(100)
        self.assertEqual((guests.listens(), self.heard()[-1]), ("", ("", False)))
        self.by(self.claude, "list_cards")
        self.assertEqual(guests.listens(), "", "who comes back later listens anew")

    def test_a_second_press_waits_for_it_and_nobody_else_takes_it(self):
        ask = self.ask(idea="a hare")
        self.assertFalse(self.by(self.other, "listen")["result"]["asked"])
        self.assertNotIn("ask", self.by(self.other, "read_sheet", sheet=ask["sheet"])["result"])
        self.assertNotIn("the_person_asks", self.by(self.other, "list_cards")["result"])
        self.assertEqual(self.state(ask), "waiting")
        errands.goes_on(self.claude, "aaaa")
        self.listener(self.claude)
        self.assertEqual(asking.take_next(self.claude, "aaaa", "Claude")[0], ask["id"])
        self.assertEqual((self.state(self.first), self.state(ask), self.do("near_ai")["busy"]), ("done", "taken", False))

    def test_after_ten_quiet_minutes_a_waiting_press_is_for_everybody(self):
        ask = self.ask(idea="a hare")
        self.goes_by(600)
        self.assertEqual(self.by(self.other, "listen")["result"]["ask"], ask["id"])

    def test_it_hears_itself_that_something_waits_for_it(self):
        self.ask(idea="a hare")
        self.assertIn("listen", self.by(self.claude, "list_cards")["result"]["the_person_asks"])

    def test_it_is_free_when_it_asks_and_nothing_waits(self):
        self.assertFalse(self.by(self.claude, "listen")["result"]["asked"])
        self.assertEqual((guests.listens(), self.do("near_ai")["way"]), ("", "letter"))

    def test_a_chat_that_listens_twice_still_listens(self):
        first, second = self.listener(self.other), self.listener(self.other)
        guests.goes_off(first)
        self.assertFalse(guests.who_hears("none", "codex").busy)
        guests.gets_up(second)
        self.assertEqual(guests.who_hears("none", "codex").chat, "aaaa")

    def test_the_answer_carries_the_name_of_the_one_who_took_it(self):
        self.by(self.claude, "make", sheet=self.first["sheet"], idea="a fox", prompt="a fox", written_by="Codex")
        self.assertEqual((self.state(self.first), errands.read(self.first["id"]).who), ("done", "Claude"))


class WaysIn(Table):
    def program(self, **known):
        return SimpleNamespace(**{"id": "codex", "name": "Codex", "called": "Codex", "here": True, "beside": "", "sends": ("codex", "queue", "--thread", "{thread}", "--message", "{line}"), "sends_since": "0.149.0", "opens": ("codex://threads/new?prompt={line}",), "opens_beside": (), "file": Path("none"), **known})

    def reach(self, program, connected=True):
        reaching._new_enough.cache_clear()
        reaching.programs_here.forget()
        for patch in (mock.patch.object(reaching, "all_programs", lambda: [program]), mock.patch.object(reaching.settings_file, "connected", lambda _: connected), mock.patch.object(reaching.shutil, "which", lambda name: f"/bin/{name}")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_known_conversation_gets_the_line_without_a_shell(self):
        self.reach(self.program())
        thread = "0199a213-81c0-7800-8aa1-bbab2a035a53"
        sheet = self.by(replace(self.other, thread=f"codex {thread}"), "make", idea="a fox", prompt="a fox")["result"]["sheet"]
        pressed = self.do("ask_ai", kind="imagine", sheet=sheet)
        self.assertEqual((pressed["way"], sheet in pressed["line"]), ("program", True))
        said = mock.Mock(side_effect=lambda words, **_: SimpleNamespace(returncode=0, stdout=b"codex-cli 0.180.0"))
        with mock.patch.object(reaching.subprocess, "run", said):
            self.assertTrue(self.do("open_ai", ask=pressed["ask"]["id"])["sent"])
        self.assertEqual(said.call_args.args[0], ["/bin/codex", "queue", "--thread", thread, "--message", pressed["line"]])
        self.assertNotIn("shell", said.call_args.kwargs)
        refuses = lambda words, **_: SimpleNamespace(returncode=int("queue" in words), stdout=b"codex-cli 0.180.0")
        with mock.patch.object(reaching.subprocess, "run", refuses), mock.patch.object(reaching, "_open", return_value=True) as opened:
            self.assertTrue(self.do("open_ai", ask=pressed["ask"]["id"])["opened"])
            self.assertTrue(opened.call_args.args[0].startswith("codex://threads/new?prompt=Underlight%20"))
        self.assertEqual(reaching._threads(self.call), {"last": "", "sheets": {}}, "it is forgotten")

    def test_an_older_program_is_not_sent_anything(self):
        self.reach(self.program())
        with mock.patch.object(reaching.subprocess, "run", lambda words, **_: SimpleNamespace(returncode=0, stdout=b"codex-cli 0.148.0")):
            self.assertEqual(reaching.Way(self.program(), "0199a213-81c0").sends, ())

    def test_a_settings_file_is_read_again_only_when_it_was_written_again(self):
        file = self.call.places.data / "their-settings.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("{}")
        self.reach(self.program(file=file))
        leads = mock.Mock(side_effect=[False, True])
        with mock.patch.dict(reaching._settings, clear=True), mock.patch.object(reaching.settings_file, "connected", leads):
            self.assertEqual([reaching.near(self.call), reaching.near(self.call)], [None, None])
            file.write_text('{"now": "ours"}')
            self.assertEqual([reaching.near(self.call).program.id for _ in range(2)], ["codex", "codex"])
        self.assertEqual(leads.call_count, 2)

    def test_the_window_of_a_program_opens_a_chat_beside_the_page(self):
        its = self.program(id="claude_code", called="Claude", beside="claude", sends=(), opens=("claude-cli://open?q={line}",), opens_beside=("claude://code/new?q={line}",))
        self.reach(its)
        self.assertEqual([reaching.near(self.call, beside=beside).links[0].partition(":")[0] for beside in ("", "claude")], ["claude-cli", "claude"])

    def test_no_line_holds_a_sign_that_a_program_would_act_on(self):
        for language in asking.texts.LANGUAGES:
            for kind in ("imagine", "tune", "mend"):
                self.assertNotRegex(asking.texts.say(language, f"desk.ask.line.{kind}", sheet="k7dq"), reaching._ACTED_ON)
                self.assertIn("read_sheet", asking.texts.say(language, f"desk.ask.line.{kind}", sheet="k7dq"))


class ByLetter(Table):
    ANSWER = "PROMPT: a fox under a “lamp”\nVIEW 2: the fox from above\nVIEW 3: ...\nADDED: 一盏灯\nBY: Kimi"

    def test_whoever_can_reach_this_computer_answers_by_the_number_of_the_request(self):
        pressed = self.do("ask_ai", kind="imagine", idea="雨夜的狐狸", settings={"steps": 12})
        self.assertEqual(pressed["way"], "letter")
        self.assertIn(f"take_answer?ask={pressed['ask']['id']}", pressed["letter"])
        self.do("take_answer", ask=pressed["ask"]["id"], answer=self.ANSWER)
        top = self.top(pressed["ask"]["sheet"])
        self.assertEqual((top.idea, top.written_by, top.settings["steps"], self.state(pressed["ask"])), ("雨夜的狐狸", "Kimi", 12, "done"))
        self.assertEqual(self.by(self.call, "take_answer", ask=pressed["ask"]["id"], answer=self.ANSWER)["trouble"]["code"], "ask_is_answered")

    def test_no_letter_names_a_place_or_a_person(self):
        written = self.do("ask_ai", kind="imagine", idea="a fox")["letter"]
        for private in (str(places.PACK), str(self.call.places.user), "Users", "home/"):
            self.assertNotIn(private, written)
        far = self.by(replace(self.call, far=True), "write_letter", idea="a fox")["result"]["letter"]
        self.assertNotIn("127.0.0.1", far)

    def test_a_pasted_answer_closes_the_request_too(self):
        ask = self.ask(idea="a fox")
        self.do("take_answer", idea="a fox", sheet=ask["sheet"], answer=self.ANSWER)
        self.assertEqual(self.state(ask), "done")

    def test_other_readings_are_read_and_empty_ones_left_out(self):
        self.assertEqual(self.do("read_answer", answer=self.ANSWER)["views"], ["the fox from above"])

    def test_the_line_for_a_terminal_names_each_reading_by_its_word(self):
        self.ask(idea="a fox", settings={"count": 4, "variety": 40})
        following = self.by(replace(self.claude, door="shell"), "listen")["next"]
        self.assertEqual(operations.typed("make", following["with"]).count("--views ..."), 3)

    def test_a_letter_about_values_names_them_and_reads_them_back(self):
        sheet = self.do("draw", idea="a fox", model="moss-turbo", settings={"cfg": 2.2})["sheet"]
        written = self.do("write_letter", kind="tune", sheet=sheet)["letter"]
        for part in ("STEPS: now", "WHY:", "leave them as they are", "“a fox”"):
            self.assertIn(part, written)
        answer = "Sure!\n**STEPS:** 18 (more detail)\nCFG: 9\nWIDTH: about 1024\nSAMPLER: nonsense\nWHY: 线条更稳\nBY: Kimi"
        read = self.do("read_answer", kind="tune", sheet=sheet, answer=answer)
        self.assertEqual((read["settings"].get("steps"), "cfg" in read["settings"], "sampler" in read["settings"], read["why"]), (18, False, False, "线条更稳"))
        ask = self.ask("tune", sheet=sheet)
        turned = self.do("take_answer", kind="tune", sheet=sheet, answer=answer)
        self.assertEqual((turned["turned"]["steps"]["to"], turned["turned"]["steps"]["by"], self.state(ask), len(sheets.read(self.call, sheet).versions)), (18, "Kimi", "done", 1))
        self.assertEqual(self.by(self.call, "read_answer", kind="tune", sheet=sheet, answer=written)["trouble"]["code"], "answer_is_the_letter")
        self.assertEqual(self.by(self.call, "read_answer", kind="tune", sheet=sheet, answer="It looks good.")["trouble"]["code"], "answer_no_values")


@unittest.skipUnless(find_spec("aiohttp"), "needs aiohttp")
class Held(Table):
    """The connection of somebody who listens, over a real line."""

    def over_the_line(self, act):
        from aiohttp import web

        from underlight.hub import http_door

        async def nothing(_):
            pass

        async def whole():
            args = SimpleNamespace(args=SimpleNamespace(listen="127.0.0.1", port=1, tls_keyfile=None, tls_certfile=None))
            routes = web.RouteTableDef()
            with mock.patch.dict("sys.modules", {"comfy": SimpleNamespace(cli_args=args), "comfy.cli_args": args}), mock.patch.object(http_door.places, "inside", lambda: self.call.places), mock.patch.object(http_door.places, "remember"), mock.patch.object(http_door, "watch", nothing), mock.patch.object(http_door, "Comfy", lambda _: self.call.comfy):
                http_door.open_door(SimpleNamespace(routes=routes, loop=asyncio.get_running_loop()))
                app = web.Application()
                app.add_routes(routes)
                runner = web.AppRunner(app)
                await runner.setup()
                await web.TCPSite(runner, "127.0.0.1", 0).start()
                try:
                    await asyncio.to_thread(act, Comfy(f"http://127.0.0.1:{runner.addresses[0][1]}"))
                finally:
                    await runner.cleanup()

        asyncio.run(whole())

    def until(self, true):
        end = time.monotonic() + 10
        while not true() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(true())

    def test_a_terminal_waits_through_a_restart_and_ends_with_the_first_request(self):
        def act(comfy):
            closed, got = [True], []
            desk = client.Desk("shell")
            desk.running = lambda: None if closed[0] else comfy
            with mock.patch.object(listening, "_AGAIN", 0.05):
                waits = threading.Thread(target=lambda: got.append(desk.listen({"chat": "t-1", "written_by": "Claude"})))
                waits.start()
                time.sleep(0.2)
                closed[0] = False
                self.until(lambda: guests.listens() == "Claude")
                pressed = time.monotonic()
                ask = self.ask(idea="雨夜")
                waits.join(10)
            self.assertLess(time.monotonic() - pressed, 3)
            self.assertEqual((got[0]["result"]["ask"], self.state(ask)), (ask["id"], "taken"))
            self.until(lambda: self.do("near_ai").get("busy"))
            self.assertEqual(guests.listens(), "Claude", "it writes, and the next press is for it again")

        self.over_the_line(act)

    def test_a_chat_waits_so_long_and_no_longer(self):
        def act(comfy):
            desk = client.Desk("chat")
            desk.running = lambda: comfy
            answer = desk.listen({}, 0.5)
            self.assertEqual((answer["result"], answer["next"]["do"]), ({"asked": False}, "listen"))

        self.over_the_line(act)

    def test_whoever_hangs_up_is_gone_and_the_request_waits_for_the_next(self):
        import socket

        def act(comfy):
            line = socket.create_connection(("127.0.0.1", int(comfy.url.rpartition(":")[2])))
            line.sendall(b"GET /underlight/listen?chat=l-1&who=Kimi HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Underlight: 1\r\n\r\n")
            self.until(lambda: guests.listens() == "Kimi")
            line.close()
            self.until(lambda: not guests.listens())
            self.assertEqual(self.state(self.ask(idea="a fox")), "waiting")

        self.over_the_line(act)

    def test_any_other_program_hears_the_letter_and_answers_with_a_file(self):
        def act(comfy):
            ask = self.ask(idea="雨夜")
            heard = comfy.bytes("/underlight/listen?chat=l-1&who=Kimi", headers={"X-Underlight": "1"}).decode()
            self.assertTrue(heard.strip().startswith("雨夜"))
            self.assertIn(ask["id"], heard)
            import urllib.request

            for coding in ("utf-16", "utf-8-sig"):
                sent = urllib.request.Request(f"{comfy.url}/underlight/do/take_answer?ask={ask['id']}", "PROMPT: a tram\nADDED: 末班车\nBY: Kimi".encode(coding), {"X-Underlight": "1"})
                answer = json.loads(urllib.request.urlopen(sent, timeout=20).read())
                if coding == "utf-16":
                    self.assertTrue(answer["ok"], answer)
                    self.assertEqual(self.top(ask["sheet"]).added, "末班车")
                else:
                    self.assertEqual(answer["trouble"]["code"], "ask_is_answered")

        self.over_the_line(act)

    def test_no_website_listens(self):
        from underlight.hub import Refused

        def act(comfy):
            with self.assertRaises(Refused):
                comfy.bytes("/underlight/listen?chat=x", headers={})

        self.over_the_line(act)


del Desk, Table

if __name__ == "__main__":
    unittest.main()
