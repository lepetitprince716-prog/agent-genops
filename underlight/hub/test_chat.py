"""The chat door as a program on the other end of the line sees it."""
import io
import itertools
import json
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Annotated
from unittest import mock

import underlight.hub.table  # noqa: F401
from underlight.hub import client, mcp_door, operations, sheets, texts, toolbox
from underlight.hub.call import Answer, Call, Missed, Next, Talk
from underlight.hub.client import Desk as Client, plain
from underlight.hub.mcp_door import STATELESS, VERSIONS, McpDoor
from underlight.hub.places import PACK
from underlight.hub.test_hub import Bench
from underlight.hub.troubles import Trouble

CLAUDE_CODE = {"protocolVersion": "2025-11-25", "capabilities": {"roots": {"listChanged": True}, "elicitation": {}}, "clientInfo": {"name": "claude-code", "title": "Claude Code", "version": "2.1.263"}}
CODEX = {"protocolVersion": "2025-06-18", "capabilities": {"elicitation": {"form": {}, "url": {}}}, "clientInfo": {"name": "codex-mcp-client", "title": "Codex", "version": "0.146.0"}}
WAIT_FOR_PERSON = {"ok": True, "result": {"asked": "r-1", "question": "Fetch 9 GB?", "for_person": "下载 9 GB 吗？"}, "next": {"do": "wait", "with": {"id": "r-1"}, "say": ""}}

ODD = (None, True, 7, "x", [1], {"_meta": 7}, {"_meta": "x", "requestId": [1], "name": "get_ready", "requestState": 5, "inputResponses": {"yes": "accept"}}, {"_meta": {"progressToken": []}, "name": "do_more", "arguments": {"what": "x", "with": 7}})


class Desk:
    """A desk whose answers the test decides."""

    def __init__(self):
        self.asked, self.settled, self.go = [], [], threading.Event()
        self.chat = ""

    def do(self, name, given, patience=45):
        self.asked.append((name, given))
        if name == "slow":
            self.go.wait(20)
        if name == "wait" and given == {"id": "r-1"}:
            if not self.settled:
                time.sleep(0.02)
                return WAIT_FOR_PERSON
            return {"ok": True, "result": {"person_said": self.settled[0]}, "next": None}
        if name == "get_ready":
            return WAIT_FOR_PERSON
        if name == "wait" and given == {"id": "r-2"}:
            return {"ok": True, "result": {"person_said": "yes"}, "next": {"do": "wait", "with": {"id": "t-1"}, "say": ""}}
        if name == "wait":
            time.sleep(0.02)
            return {"ok": True, "result": {"share_done": 0.5}, "next": {"do": "wait", "with": given, "say": ""}}
        if name == "look":
            return {"ok": True, "result": {"sheet": "bbbb", "pictures": [{"path": "/p"}]}, "next": None}
        return {"ok": True, "result": {"did": name}, "next": None}

    def settle(self, request, yes):
        self.settled.append("yes" if yes else "no")

    def picture(self, path):
        return b"\xff\xd8", "image/jpeg"


class Chat(unittest.TestCase):
    def setUp(self):
        self.desk, self.lines, self.arrived = Desk(), [], threading.Condition()
        self.door = McpDoor(self.desk, self.write)

    def write(self, line):
        with self.arrived:
            self.lines.append(json.loads(line))
            self.arrived.notify_all()

    def say(self, method=None, id=None, **more):
        message = {"jsonrpc": "2.0", **({"method": method} if method else {}), **({"id": id} if id is not None else {}), **more}
        self.door.hear(json.dumps(message).encode())

    def answer(self, wanted):
        with self.arrived:
            found = lambda: next((line for line in self.lines if wanted(line)), None)
            self.assertTrue(self.arrived.wait_for(found, 5), self.lines)
            return found()

    def reply(self, id):
        return self.answer(lambda line: line.get("id") == id and "method" not in line)

    def call(self, id, name, given=None, **more):
        self.say("tools/call", id, params={"name": name, "arguments": given or {}, **more})

    def begin(self, who):
        self.say("initialize", 0, params=who)
        return self.reply(0)["result"]

    def test_every_version_with_a_handshake_is_kept_and_an_unknown_one_gets_the_newest(self):
        for version in VERSIONS:
            self.lines.clear()
            self.assertEqual(self.begin({**CODEX, "protocolVersion": version})["protocolVersion"], version)
        self.lines.clear()
        self.assertEqual(self.begin({"protocolVersion": "1999-01-01"})["protocolVersion"], VERSIONS[0])

    def test_what_clients_ask_for_besides_tools(self):
        self.begin(CLAUDE_CODE)
        for id, (method, key) in enumerate((("resources/list", "resources"), ("resources/templates/list", "resourceTemplates"), ("prompts/list", "prompts")), 1):
            self.say(method, id, params={"_meta": {"progressToken": id}})
            self.assertEqual(self.reply(id)["result"], {key: []})
        self.say("logging/setLevel", 8, params={"level": "debug"})
        self.say("ping", 9)
        self.assertEqual((self.reply(8)["result"], self.reply(9)["result"]), ({}, {}))
        self.say("completion/complete", 10)
        self.assertEqual(self.reply(10)["error"]["code"], -32601)

    def test_notices_get_no_answer(self):
        self.begin(CLAUDE_CODE)
        self.lines.clear()
        for method in ("notifications/initialized", "notifications/roots/list_changed", "notifications/cancelled", "nonsense"):
            self.say(method)
        self.say("ping", 1)
        self.reply(1)
        self.assertEqual(len(self.lines), 1)

    def test_nonsense_does_not_end_the_conversation(self):
        for line in (b"{", b"\xff\xfe\x00", b"[]", b"7", b'{"id": {}, "method": "ping"}', b'{"id": 1, "method": 5}', b'{"id": 2, "method": "tools/call", "params": []}', b'{"id": 3, "method": "tools/call", "params": {"name": "x", "arguments": 4}}'):
            self.door.hear(line)
        self.say("ping", 9)
        self.reply(9)
        self.assertEqual(self.reply(3)["error"]["code"], -32602)

    def test_no_kind_of_value_in_a_message_ends_the_conversation(self):
        self.begin(CLAUDE_CODE)
        self.call(1, "get_ready")
        window = self.answer(lambda line: line.get("method") == "elicitation/create")["id"]
        asked = [{"method": method, "params": params, "id": id} for id, (method, params) in enumerate(itertools.product(("ping", "tools/call"), ODD), 10)]
        for message in (*asked, *({"method": "notifications/cancelled", "params": params} for params in ODD), *({"id": id, "result": result} for id in ([], {}, 7) for result in ODD), [7] * 1000):
            self.door.hear(json.dumps(message).encode())
        for message in asked:
            self.assertNotEqual(self.reply(message["id"]).get("error", {}).get("code"), -32603, message)
        self.say(id=window, result="accept")
        self.assertIn('NEXT: wait(id="r-1")', self.reply(1)["result"]["content"][0]["text"], "what cannot be read is no yes")

    def test_one_wrong_message_does_not_take_its_batch_away(self):
        batch = [7, {"id": [], "result": 7}, {"method": "notifications/cancelled", "params": {"requestId": []}}, {"id": {}, "method": "ping"}, {"id": 1, "method": "ping"}]
        self.door.hear(json.dumps(batch).encode())
        with self.arrived:
            self.assertTrue(self.arrived.wait_for(lambda: self.lines, 5))
        self.assertEqual([(answer["id"], answer.get("error", {}).get("code")) for answer in self.lines[0]], [(None, -32600), (None, -32600), (1, None)])

    def test_a_line_that_is_too_long_is_refused_and_the_next_one_heard(self):
        ping = b'{"id": 1, "method": "ping"}\n'
        with mock.patch.object(mcp_door, "LARGEST", len(ping)):
            lines = [*mcp_door._lines(io.BytesIO(ping + b"[" * 1000 + b"\n" + ping + b"[" * 1000))]
        self.assertEqual(lines, [ping, b"[" * len(ping), ping, b"[" * len(ping)])

    def test_a_slow_call_does_not_hold_up_the_others(self):
        self.addCleanup(self.desk.go.set)
        self.begin(CLAUDE_CODE)
        self.call(1, "slow")
        self.call(2, "stop")
        self.reply(2)
        self.assertFalse([line for line in self.lines if line.get("id") == 1])
        self.desk.go.set()
        self.reply(1)

    def test_a_cancelled_call_is_never_answered(self):
        self.begin(CLAUDE_CODE)
        self.call(1, "wait", {"id": "bbbb"})
        self.say("notifications/cancelled", params={"requestId": 1, "reason": "the person pressed escape"})
        self.door.finish(5)
        self.assertFalse([line for line in self.lines if line.get("id") == 1])

    def test_waiting_tells_how_far_it_is_and_only_forwards(self):
        self.begin(CODEX)
        self.call(1, "wait", {"id": "bbbb"}, _meta={"progressToken": 7})
        with self.arrived:
            self.arrived.wait_for(lambda: len(self.lines) > 4, 5)
        self.say("notifications/cancelled", params={"requestId": 1})
        self.door.finish(5)
        told = [line["params"] for line in self.lines if line.get("method") == "notifications/progress"]
        self.assertEqual({t["progressToken"] for t in told}, {7})
        self.assertTrue(all(one["progress"] < other["progress"] for one, other in zip(told, told[1:])))

    def test_waiting_for_the_last_one_stays_with_the_sheet_it_began_with(self):
        """The person may take another one in hand meanwhile."""
        def do(name, given, patience=45):
            sheet = given.get("id") or ("cccc" if self.desk.asked else "bbbb")
            self.desk.asked.append(sheet)
            going = len(self.desk.asked) < 3
            return {"ok": True, "result": {"sheet": sheet, "state": "drawing" if going else "done"}, "next": {"do": "wait", "with": {"id": sheet}, "say": ""} if going else None}

        self.begin(CLAUDE_CODE)
        self.desk.do = do
        self.call(1, "wait")
        self.assertIn("sheet: bbbb", self.reply(1)["result"]["content"][0]["text"])
        self.assertEqual(self.desk.asked, ["bbbb"] * 3)

    def test_a_yes_that_began_a_download_is_told_at_once(self):
        self.begin(CODEX)
        self.call(1, "wait", {"id": "r-2"})
        self.reply(1)
        self.assertEqual(self.desk.asked.count(("wait", {"id": "r-2"})), 1)

    def test_waiting_for_what_failed_tells_the_trouble_and_its_repair(self):
        self.begin(CLAUDE_CODE)
        self.desk.do = lambda name, given, patience=45: {"ok": False, "trouble": {"code": "drawing_lost", "say": "It closed.", "repairs": [{"do": "draw_again", "with": {"sheet": "bbbb"}, "say": "Draw it again"}]}}
        self.call(1, "wait", {"id": "bbbb"})
        told = self.reply(1)["result"]
        self.assertTrue(told["isError"])
        self.assertIn('REPAIR: do_more(what="draw_again", with={"sheet": "bbbb"}) - Draw it again', told["content"][0]["text"])

    def test_the_client_names_the_writer_unless_the_ai_did(self):
        self.begin(CLAUDE_CODE)
        self.call(1, "make", {"idea": "a"})
        self.reply(1)
        self.call(2, "make", {"idea": "a", "written_by": "Opus"})
        self.reply(2)
        self.assertEqual([given["written_by"] for _, given in self.desk.asked], ["Claude", "Opus"])

    def test_the_person_answers_in_the_clients_own_window(self):
        for action, said in (("accept", "yes"), ("decline", "no")):
            self.setUp()
            self.begin(CODEX)
            self.call(1, "get_ready")
            window = self.answer(lambda line: line.get("method") == "elicitation/create")
            self.assertEqual(window["params"], {"message": "下载 9 GB 吗？", "requestedSchema": {"type": "object", "properties": {}}})
            self.say(id=window["id"], result={"action": action, "content": {}})
            self.assertIn(f"person_said: {said}", self.reply(1)["result"]["content"][0]["text"])
            self.assertEqual(self.desk.settled, [said])

    def test_a_closed_window_leaves_the_question_on_the_desk(self):
        self.begin(CODEX)
        self.call(1, "get_ready")
        window = self.answer(lambda line: line.get("method") == "elicitation/create")
        self.say(id=window["id"], result={"action": "cancel"})
        self.assertIn('NEXT: wait(id="r-1")', self.reply(1)["result"]["content"][0]["text"])
        self.assertEqual(self.desk.settled, [])

    def test_an_answer_on_the_desk_closes_the_window(self):
        self.begin(CODEX)
        self.call(1, "get_ready")
        window = self.answer(lambda line: line.get("method") == "elicitation/create")
        self.desk.settle("r-1", True)
        self.reply(1)
        self.assertEqual(self.answer(lambda line: line.get("method") == "notifications/cancelled")["params"]["requestId"], window["id"])

    def test_a_client_without_a_window_is_told_to_ask_the_person(self):
        self.begin({**CODEX, "capabilities": {"elicitation": {"url": {}}}})
        self.call(1, "get_ready")
        self.assertIn("asked: r-1", self.reply(1)["result"]["content"][0]["text"])

    def test_a_question_with_choices_is_asked_on_the_desk_and_in_no_window(self):
        self.begin(CLAUDE_CODE)
        self.desk.do = lambda name, given, patience=45: {"ok": True, "result": {"asked": "r-9"}, "next": {"do": "wait", "with": {"id": "r-9"}, "say": ""}}
        self.call(1, "do_more", {"what": "ask_person", "with": {"question": "Which?", "choices": [{"words": "a"}]}})
        self.assertIn('NEXT: wait(id="r-9")', self.reply(1)["result"]["content"][0]["text"])
        self.assertFalse([line for line in self.lines if line.get("method") == "elicitation/create"])
        self.assertEqual(self.desk.ai, "Claude")

    def test_a_stateless_client(self):
        meta = {"io.modelcontextprotocol/protocolVersion": STATELESS[0], "io.modelcontextprotocol/clientInfo": {"name": "new"}, "io.modelcontextprotocol/clientCapabilities": {"elicitation": {}}}
        self.say("server/discover", "d", params={"_meta": meta})
        found = self.reply("d")["result"]
        self.assertEqual((found["supportedVersions"], found["resultType"], found["ttlMs"] > 0), (list(STATELESS), "complete", True))
        self.say("tools/list", 1, params={"_meta": {**meta, "io.modelcontextprotocol/protocolVersion": "2099-01-01"}})
        self.assertEqual(self.reply(1)["error"]["code"], -32022)
        self.assertIn(STATELESS[0], self.reply(1)["error"]["data"]["supported"])
        self.say("tools/list", 2, params={"_meta": {"io.modelcontextprotocol/protocolVersion": STATELESS[0]}})
        self.assertEqual(self.reply(2)["error"]["code"], -32602)
        self.call(3, "get_ready", _meta=meta)
        asked = self.reply(3)["result"]
        self.assertEqual(asked["resultType"], "input_required")
        self.assertEqual(asked["inputRequests"]["yes"]["method"], "elicitation/create")
        self.call(4, "get_ready", _meta=meta, requestState=asked["requestState"], inputResponses={"yes": {"action": "accept", "content": {}}})
        self.assertIn("person_said: yes", self.reply(4)["result"]["content"][0]["text"])
        self.assertFalse([line for line in self.lines if "method" in line and "id" in line])

    def test_a_batch_is_answered_as_one(self):
        self.door.hear(json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "ping"}]).encode())
        with self.arrived:
            self.arrived.wait_for(lambda: self.lines, 5)
        self.assertEqual([answer["id"] for answer in self.lines[0]], [1, 2])

    def test_a_word_beside_the_picture_is_explained_in_one_plain_sentence(self):
        for word in ("CFG", "sampler", "LoRA"):
            for language in texts.LANGUAGES:
                said = texts.say(language, f"hub.word.{word.lower()}")
                self.assertTrue(20 < len(said) < 170 and said != f"hub.word.{word.lower()}", (language, said))
            answer, _ = toolbox.read(word, {}, lambda name, given: {"ok": True, "result": (name, given)})
            self.assertEqual(answer["result"], ("explain", {"word": word.lower()}))

    @unittest.skipUnless((PACK / "desk").is_dir(), "not in this piece: desk")
    def test_the_button_is_named_as_it_stands_on_the_persons_page(self):
        with mock.patch.object(operations.settings, "language", return_value="ko"):
            self.assertIn("“네”", operations.person_decides(mock.Mock(say=lambda key, **facts: texts.say("en", key, **facts)), "make"))

    def test_a_reading_step_nobody_knows_is_no_order(self):
        """An order that no part knows counts as refused, and the next look at the sheet would tell of it."""
        done = mock.Mock()
        answer, _ = toolbox.read("CFG, sampler, LoRA", {}, done)
        self.assertEqual(answer["trouble"]["code"], "unknown_operation")
        done.assert_not_called()

    @unittest.skipUnless((PACK / "cards").is_dir(), "not in this piece: cards")
    def test_a_question_in_words_and_the_name_of_a_card_find_their_answer(self):
        def asked(tool, what):
            name, given = toolbox.meant(tool, {"what": what})
            return toolbox.read(name, given, lambda name, given: (name, given))[0] if tool == "read_more" else (name, given)

        for what in ("licence", "license", "terms", "can I sell these", "commercial use", "may I print it", "可以卖吗", "商用"):
            self.assertEqual(asked("read_more", what), ("may_sell", {}), what)
        for what in ("remove", "uninstall", "delete Underlight", "how to take Underlight away", "take_away", "卸载", "删除"):
            self.assertEqual(asked("read_more", what)[0], "how_to_remove", what)
        for tool in ("read_more", "do_more"):
            self.assertEqual(asked(tool, "text_to_picture"), ("list_cards", {"card": "text_to_picture"}))
        self.assertFalse({job for job in toolbox.JOBS if operations.is_card(job)})

    def test_the_list_of_tools_stays_small(self):
        self.say("tools/list", 1)
        tools = self.reply(1)["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools][:4], ["list_cards", "make", "wait", "look"])
        self.assertLessEqual(len(tools), 12)
        size = sum(len(json.dumps({key: tool[key] for key in ("name", "description", "inputSchema")}, separators=(",", ":"))) for tool in tools)
        self.assertLess(size, 8700, "4.35 characters of this list are one token, and 2000 tokens is what it may cost")

    def test_all_the_chat_may_do_is_reached_through_the_list(self):
        told = next(tool for tool in toolbox.tools() if tool.name == "do_more").schema["properties"]["what"]["description"]
        for job in toolbox.JOBS:
            self.assertIn(job, told)
            told += toolbox._steps(toolbox.JOBS[job][0])
        alone, named = {tool.name for tool in toolbox.tools()}, set(re.findall(r"[a-z_]+", told))
        for op in operations.offered("chat"):
            self.assertTrue(op.name in alone or not op.writes or op.name in named, op.name)
            called = toolbox.spelled("chat", op.name, {"a": 1})
            self.assertTrue(called.startswith(f"{op.name}(" if op.name in alone else ("do_more(" if op.writes else "read_more(")), called)

    def test_a_terminal_is_told_a_line_that_runs_as_it_stands(self):
        said = plain({"ok": True, "result": {}, "next": {"do": "wait", "with": {"id": "r-1"}, "say": "Only the person can say yes."}}).splitlines()
        self.assertEqual("Only the person can say yes.", said[1])
        words = shlex.split(said[0].removeprefix("NEXT: "))
        self.assertEqual(["wait", "--id", "r-1"], words[3:])
        self.assertTrue(Path(words[0]).is_file() and Path(words[2]).is_file(), words)
        help = subprocess.run([*words[:4], "--help"], capture_output=True, encoding="utf-8")
        self.assertIn("--id", help.stdout, help.stderr)

    def test_what_a_step_takes_may_be_wrapped_written_as_text_or_stand_beside_it(self):
        self.begin(CLAUDE_CODE)
        for id, given in enumerate(({"with": {"pack": "a"}}, {"with": '{"pack": "a"}'}, {"pack": "a"}), 1):
            self.call(id, "do_more", {"what": "add_pack", **given})
            self.assertIn("did: add_pack", self.reply(id)["result"]["content"][0]["text"])
        self.assertEqual(self.desk.asked, [("add_pack", {"pack": "a"})] * 3)

    def test_what_is_no_group_of_values_is_refused_with_how_the_step_is_called(self):
        self.begin(CLAUDE_CODE)
        self.desk.do = lambda name, given, patience=45: operations.run(name, given, Call("en", "chat", None, None))
        for id, inside in enumerate(([1], 7, "a word", "[" * 100_000), 1):
            self.call(id, "read_more", {"what": "explain", "with": inside})
            told = self.reply(id)["result"]["content"][0]["text"]
            self.assertRegex(told, r"^unknown_argument: explain takes nothing called with(?s:.*)\nHOW explain: ")

    def test_what_a_single_step_takes_stands_in_the_list(self):
        """The first call of an AI is made from the list alone."""
        about = next(op.about for op in toolbox.tools() if op.name == "do_more")
        self.assertEqual("bring_picture" in about, "bring_picture" in {op.name for op in operations.offered("chat")})
        for name in ("try_values", "pick_one", "give_back", *(["bring_picture"] if "bring_picture" in about else [])):
            taken = re.search(rf"{name}\(([^)]*)\)", about)[1].split(", ")
            its = {op.name: op for op in operations.offered("chat")}[name].schema
            self.assertTrue({*its["required"]} <= {*taken} <= its["properties"].keys(), name)

    def test_the_question_of_a_step_opens_the_clients_window(self):
        self.begin(CODEX)
        self.desk.do = lambda name, given, patience=45, do=self.desk.do: do("get_ready" if name == "add_pack" else name, given, patience)
        self.call(1, "do_more", {"what": "add_pack", "with": {"pack": "a"}})
        window = self.answer(lambda line: line.get("method") == "elicitation/create")
        self.say(id=window["id"], result={"action": "decline"})
        self.assertIn("person_said: no", self.reply(1)["result"]["content"][0]["text"])

    @unittest.skipUnless((PACK / "training").is_dir(), "not in this piece: training")
    def test_the_next_step_is_told_the_way_the_chat_calls_it_and_with_what_it_takes(self):
        self.begin(CLAUDE_CODE)
        answers = {
            "bring_picture": {"ok": True, "result": {}, "next": {"do": "train_check", "with": {"training": "a"}, "say": "Look."}},
            "stop": {"ok": True, "result": {}, "next": {"do": "remove_underlight", "with": {}, "say": "Take it out."}},
            "repair": {"ok": False, "trouble": {"code": "argument_missing", "say": "It needs id.", "repairs": []}},
        }
        self.desk.do = lambda name, given, patience=45: answers[name]
        said = {}
        for id, name in enumerate(answers, 1):
            self.call(id, "do_more", {"what": name})
            said[name] = self.reply(id)["result"]["content"][0]["text"]
        self.assertIn('NEXT: do_more(what="train_check", with={"training": "a"}) - Look.\nHOW train_check: ', said["bring_picture"])
        self.assertIn("- leave_out (list of integers): ", said["bring_picture"])
        self.assertEqual(said["stop"], "FOR THE PERSON, on the desk: Take it out.")
        self.assertIn("HOW repair: ", said["repair"])

    @unittest.skipUnless((PACK / "training").is_dir(), "not in this piece: training")
    def test_how_a_training_stands_is_one_call_that_changes_nothing(self):
        self.begin(CLAUDE_CODE)
        self.assertFalse(next(tool for tool in toolbox.tools() if tool.name == "read_more").writes)
        self.desk.do = lambda name, given, patience=45: {
            "list_trainings": {"ok": True, "result": {"trainings": [{"name": "Ink"}]}, "next": {"do": "train_status", "with": {"training": "a"}, "say": ""}},
            "train_status": {"ok": True, "result": {"step": 40, "of": 100}, "next": {"do": "train_status", "with": {"training": "a", "wait": True}, "say": ""}},
        }[name]
        self.call(1, "read_more", {"what": "training"})
        said = self.reply(1)["result"]["content"][0]["text"]
        for part in ("step: 40", 'NEXT: read_more(what="train_status"', "- train_run("):
            self.assertIn(part, said)
        self.assertLess(said.index("- train_pictures("), said.index("- train_keep("))

    def test_what_is_for_the_person_stands_last_before_the_next_step(self):
        said = plain({"ok": True, "result": {"tell_the_person": "It is there.", "file": "a.png"}, "next": {"do": "look", "with": {}, "say": ""}}, "chat")
        self.assertEqual(said.splitlines(), ["file: a.png", "tell_the_person: It is there.", "NEXT: look()"])

    def test_an_answer_with_a_picture_says_so_and_one_without_does_not(self):
        self.begin(CLAUDE_CODE)
        self.call(1, "look")
        content = self.reply(1)["result"]["content"]
        self.assertIn("PICTURE: A picture is attached", content[0]["text"])
        self.assertEqual(content[1]["type"], "image")
        self.desk.picture = lambda path: open("gone", encoding="utf-8")
        self.call(2, "look")
        content = self.reply(2)["result"]["content"]
        self.assertNotIn("attached", content[0]["text"])
        self.assertIn("could not be fetched", content[1]["text"])

    def test_an_answer_that_only_counts_its_pictures_tells_the_number(self):
        with mock.patch.object(self.desk, "do", lambda *_: {"ok": True, "result": {"training": "abcd", "pictures": 40}, "next": None}):
            self.say("tools/call", 1, params={"name": "do_more", "arguments": {"what": "train_recipe"}})
            told = self.answer(lambda line: line.get("id") == 1)
        self.assertEqual([piece["type"] for piece in told["result"]["content"]], ["text"], told)
        self.assertIn("pictures: 40", told["result"]["content"][0]["text"])

    def test_no_operation_lets_an_ai_say_yes(self):
        for op in operations.offered("chat") + operations.offered("shell"):
            self.assertFalse({"yes", "agreed", "confirm", "confirmed", "force", "approved", "allow"} & set(op.schema["properties"]), op.name)
        self.assertNotIn("answer_request", {op.name for op in operations.offered("chat") + operations.offered("shell")})


class AfterAnOrder(Bench):
    """What `wait` says of the order before it, and never of an older picture instead."""

    def setUp(self):
        super().setUp()
        self.during(mock.patch.dict(operations._known))
        operations._known.pop("make", None)

        @operations.operation(writes=True, draws=True, anew=("idea",))
        def make(call, idea: Annotated[str, ""] = "", sheet: Annotated[str, ""] = "", settings: Annotated[dict, ""] = {}):
            """Draw."""
            if settings.get("held"):
                raise Trouble("our_fault", operation="make", detail="a value is held")
            if settings.get("wordless"):
                return Answer({"drawn": False, "writing": "how to write"}, Next("make", {"prompt": "..."}, ""))
            paper = sheets.read(call, sheet) if sheet or not idea else sheets.new(call, idea)
            version = sheets.add(call, paper.id, card="c", choice="m", state="done", picture=f"{idea or 'more'}.png")
            return Answer({"sheet": paper.id, "version": version.id}, Next("wait", {"id": paper.id}, ""))

        self.call = replace(self.call, door="chat", who=self.id(), patience=0.1)

    def do(self, name, **given):
        said = operations.run(name, given, self.call)
        if said["ok"] and (sheet := said["result"].get("sheet")):
            self.call = replace(self.call, talk=Talk(sheet, time.monotonic()))
        return said

    def ready(self, said, version):
        self.assertEqual((said["result"]["version"], said["next"]["do"], said["next"]["say"]), (version, "look", texts.load("en")["hub.next.look"]))

    def refused(self, said):
        self.assertTrue(said["ok"])
        self.assertIs(said["result"]["begun"], False)
        self.assertIn("a value is held", said["result"]["say"])
        self.assertIsNone(said["next"])
        self.assertNotIn(texts.load("en")["hub.next.look"], json.dumps(said))

    def test_a_refused_order_is_not_followed_by_the_older_picture(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.ready(self.do("wait"), "v1")
        self.assertFalse(self.do("make", sheet=sheet, settings={"held": 1})["ok"])
        for given in ({}, {"id": sheet}, {}):
            said = self.do("wait", **given)
            self.refused(said)
            self.assertIn("v1", said["result"]["lies_on_top"])

    def test_a_finished_picture_is_told_as_before(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.ready(self.do("wait"), "v1")
        self.assertEqual(self.do("wait", id=sheet)["next"]["say"], texts.load("en")["hub.next.no_hand"])
        self.do("make", sheet=sheet, settings={"held": 1})
        self.do("make", sheet=sheet)
        self.ready(self.do("wait"), "v2")

    def test_a_refused_order_for_a_new_picture_is_told_without_a_name_too(self):
        self.assertFalse(self.do("make", idea="an owl", settings={"held": 1})["ok"])
        self.refused(self.do("wait"))
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.do("wait")
        self.do("make", idea="an owl", settings={"held": 1})
        self.refused(self.do("wait"))
        named = self.do("wait", id=sheet)["result"]
        self.assertEqual(named["version"], "v1")
        self.assertIn("a value is held", named["last_order"])

    def test_what_was_begun_before_the_refusal_is_told_once_with_it(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.do("make", sheet=sheet, settings={"held": 1})
        said = self.do("wait")
        self.ready(said, "v1")
        self.assertIn("a value is held", said["result"]["last_order"])
        self.refused(self.do("wait"))

    def test_a_picture_somebody_else_drew_since_is_told(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.do("wait")
        self.do("make", sheet=sheet, settings={"held": 1})
        sheets.add(replace(self.call, door="page", who=""), sheet, card="c", choice="m", state="done", picture="b.png")
        self.ready(self.do("wait"), "v2")

    def test_one_conversation_knows_nothing_of_the_refusals_of_another(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.do("make", sheet=sheet, settings={"held": 1})
        self.ready(operations.run("wait", {"id": sheet}, replace(self.call, who="another")), "v1")

    def test_an_order_that_only_brought_the_writing_card_began_nothing(self):
        self.do("make", idea="a fox")
        self.do("wait")
        self.do("make", settings={"wordless": 1})
        said = self.do("wait")
        self.assertIs(said["result"]["begun"], False)
        self.assertIsNone(said["next"])

    def test_after_a_refused_new_picture_the_next_order_says_which_one_it_means(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.do("make", idea="an owl", settings={"held": 1})
        self.assertEqual(self.do("make", settings={"seed": 1})["trouble"]["code"], "which_sheet")
        self.assertEqual(self.do("make", settings={"seed": 1})["trouble"]["code"], "which_sheet")
        self.assertEqual(self.do("make", sheet=sheet)["result"]["version"], "v2")
        self.assertEqual(self.do("make")["result"]["version"], "v3")

    def test_whoever_ordered_nothing_is_not_told_that_a_picture_is_ready(self):
        self.do("make", idea="a fox")
        fresh = replace(self.call, who="fresh", talk=Talk())
        said = operations.run("wait", {}, fresh)
        self.assertIs(said["result"]["begun"], False)
        self.assertIn("a fox", said["result"]["last_picture"])
        self.assertIsNone(said["next"])

    def test_a_picture_from_a_file_that_is_not_there_and_a_step_nobody_knows_are_orders_too(self):
        @operations.operation(writes=True, draws=True, anew=("file",))
        def bring(call, file: Annotated[str, ""], sheet: Annotated[str, ""] = ""):
            """Bring."""
            if file == "gone.png":
                raise Trouble("our_fault", operation="bring", detail="no such file")
            return Answer({"sheet": sheets.new(call, file).id, "version": "v1"})

        self.do("make", idea="a fox")
        self.do("wait")
        self.do("make", settings={"held": 1})
        for step, given, why in (("bring", {"file": "gone.png"}, "no such file"), ("make_i", {"idea": "an owl"}, "make_i")):
            self.assertFalse(self.do(step, **given)["ok"])
            said = self.do("wait")["result"]
            self.assertIs(said["begun"], False)
            self.assertIn(f"({step})", said["say"])
            self.assertIn(why, said["say"])
            self.assertEqual(self.do("make", settings={"seed": 1})["trouble"]["code"], "which_sheet")
        self.assertTrue(self.do("bring", file="here.png")["ok"], "it has a sheet of its own")

    def failed(self, idea="a fox"):
        """A sheet with a good picture under one that failed."""
        sheet = self.do("make", idea=idea)["result"]["sheet"]
        self.do("wait")
        self.do("make", sheet=sheet)
        sheets.change(self.call, sheet, "v2", state="failed", picture="", trouble=Trouble("our_fault", operation="make", detail="the lens cracked").told("en"))
        return sheet

    def test_what_failed_is_neither_a_picture_that_lies_there_nor_one_that_got_lost(self):
        sheet = self.failed()
        for step in ("look", "wait"):
            trouble = self.do(step, sheet=sheet)["trouble"] if step == "look" else self.do(step, id=sheet)["trouble"]
            told = json.dumps(trouble)
            self.assertNotIn("output folder", told)
            for part in ("the lens cracked", "a fox", "v2"):
                self.assertIn(part, told)
        self.do("make", sheet=sheet, settings={"held": 1})
        said = self.do("wait", id=sheet)["result"]
        self.refused({"ok": True, "result": said, "next": None})
        self.assertNotIn("lies_on_top", said)
        self.assertIn("the lens cracked", said["failed_before"])
        self.assertIn("v1", said["last_picture"])

    def test_a_picture_that_was_stopped_before_it_was_there_is_not_called_lost(self):
        sheet = self.failed()
        sheets.change(self.call, sheet, "v2", state="stopped", trouble=None)
        self.assertEqual(self.do("look", sheet=sheet)["trouble"]["code"], "nothing_drawn")

    def test_an_old_failure_says_whose_it_is_and_what_became_of_the_order_after_it(self):
        sheet = self.do("make", idea="a red kite")["result"]["sheet"]
        sheets.change(self.call, sheet, "v1", state="failed", picture="", trouble=Trouble("our_fault", operation="make", detail="the lens cracked").told("en"))
        self.do("make", idea="an owl", settings={"held": 1})
        said = plain(self.do("wait"), "chat")
        for part in ("the lens cracked", "a red kite", "v1", "a value is held"):
            self.assertIn(part, said)

    def test_whoever_looks_instead_of_waiting_hears_of_the_refusal_too(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        self.do("wait")
        self.assertNotIn("last_order", self.do("read_sheet", sheet=sheet)["result"])
        self.do("make", sheet=sheet, settings={"held": 1})
        with mock.patch("underlight.hub.pictures.path_of", return_value="fox.png"), mock.patch("underlight.hub.pictures.facts", return_value={}):
            for step in ("look", "read_sheet"):
                self.assertIn("a value is held", self.do(step, sheet=sheet)["result"]["last_order"], step)

    def test_an_order_that_never_reached_comfyui_is_told_as_not_begun(self):
        sheet = self.do("make", idea="a fox")["result"]["sheet"]
        for words, given in (({"idea": "a boat"}, {}), ({}, {"sheet": sheet})):
            desk = Client("chat")
            with mock.patch.object(Client, "running", side_effect=Trouble("comfy_is_busy")):
                said = desk.do("make", {**words, **given, "settings": {"seed": 1}})
                self.assertEqual(desk.do("read_sheet", {})["trouble"]["code"], "comfy_is_busy", "a question loses nothing")
            self.assertEqual(said["trouble"]["code"], "not_reached")
            home = mock.Mock(places=self.call.places)
            home.post.side_effect = lambda path, given, timeout, headers: operations.run(path.split("/")[-1].split("?")[0], given, replace(self.call, who=headers["X-Underlight-Who"], talk=Talk.heard(headers.get("X-Underlight-Talk", "")), missed=Missed.heard(headers.get("X-Underlight-Missed", ""))))
            with mock.patch.object(Client, "running", return_value=home):
                for _ in range(2):
                    answer = desk.do("wait", given and {"id": sheet}, 0.1)
                    self.assertIs(answer["result"]["begun"], False)
                    self.assertIn("(make)", answer["result"]["say"])
                    self.assertIsNone(answer["next"])

    def test_an_order_that_comfyui_took_without_an_answer_is_not_to_be_sent_twice(self):
        desk, home = Client("chat"), mock.Mock()
        home.post.side_effect = TimeoutError
        with mock.patch.object(Client, "running", return_value=home):
            trouble = desk.do("make", {"idea": "a boat"})["trouble"]
        self.assertEqual((trouble["code"], [one["do"] for one in trouble["repairs"]]), ("no_answer_yet", ["wait"]))

    def test_a_refused_order_on_a_named_sheet_makes_it_the_last_one(self):
        first, second = (sheets.new(self.call, name).id for name in ("one", "two"))
        desk = Client("chat")
        answers = iter([{"ok": True, "result": {"sheet": second}, "next": None}, {"ok": False, "trouble": {"code": "person_holds"}}, {"ok": False, "trouble": {"code": "unknown_sheet"}}])
        with mock.patch.object(Client, "_do", side_effect=lambda *_: next(answers)):
            for given in ({}, {"sheet": first}, {"sheet": "gone"}):
                desk.do("make", given)
        self.assertEqual(desk._talk.sheet, first)


class TheLastThingBegun(unittest.TestCase):
    """`wait` without an id, after something that is no drawing."""

    ASKED = WAIT_FOR_PERSON
    GOING = {"ok": True, "result": {"task": "t-1", "share_done": 0.4}, "next": {"do": "wait", "with": {"id": "t-1"}, "say": "about 9 minutes more"}}
    DRAWN = {"ok": True, "result": {"sheet": "bbbb", "version": "v1"}, "next": {"do": "wait", "with": {"id": "bbbb"}, "say": ""}}
    NOBODY = {"ok": False, "trouble": {"code": "desk_is_empty", "say": "", "repairs": []}}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.answers = {"get_ready": self.ASKED, "make": self.DRAWN, "r-1": self.ASKED, "t-1": self.GOING, "": self.NOBODY, "look": {"ok": True, "result": {}, "next": None}}
        for patch in (mock.patch.object(client, "_BEGUN", Path(folder.name, "begun")), mock.patch.object(Client, "_done", lambda _, name, given, patience: self.answers[given.get("id", "") if name == "wait" else name])):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_two_lines_of_the_guide_work_as_they_stand(self):
        desk = lambda: Client("shell")  # each line in a terminal is a program of its own
        desk().do("get_ready", {"model": "anima-turbo"})
        self.assertEqual(desk().do("wait", {}), self.ASKED)
        self.answers["r-1"] = {"ok": True, "result": {"person_said": "yes", "size": "5.6 GB"}, "next": {"do": "wait", "with": {"id": "t-1"}, "say": ""}}
        for _ in range(2):
            told = desk().do("wait", {})
            self.assertIn("9 minutes", told["next"]["say"])
        self.assertEqual(told["result"]["task"], "t-1")

    def test_a_chat_hears_of_its_newest_job_and_after_a_drawing_of_the_drawing(self):
        desk, other = Client("chat"), Client("chat")
        desk.do("get_ready", {"model": "anima-turbo"})
        desk.do("look", {})
        self.assertEqual(desk.do("wait", {}), self.ASKED)
        self.assertEqual(other.do("wait", {}), self.NOBODY)
        desk.do("make", {"idea": "a hen"})
        self.assertEqual(desk.do("wait", {}), self.NOBODY, "the desk itself knows the sheet")

    def test_a_job_that_went_with_comfyui_is_not_asked_for_again(self):
        desk = Client("chat")
        desk.do("get_ready", {"model": "anima-turbo"})
        self.answers |= {"r-1": {"ok": False, "trouble": {"code": "unknown_request", "say": "", "repairs": []}}, "": self.DRAWN}
        self.assertEqual(desk.do("wait", {}), self.DRAWN)


class Program(unittest.TestCase):
    """`cli.py` as a process of its own."""

    def run_cli(self, *words, said=b""):
        with tempfile.TemporaryDirectory() as away:
            return subprocess.run([sys.executable, "-B", str(PACK / "cli.py"), *words], input=said, capture_output=True, cwd=away, timeout=60)

    def test_the_terminal_lists_what_it_can_do(self):
        listed = self.run_cli()
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn(b"make [--idea]", listed.stdout)
        self.assertIn("wants", self.run_cli("make", "wants").stderr.decode())

    def test_only_answers_come_out_and_the_line_may_close_at_once(self):
        said = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": CODEX}, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "do_more", "arguments": {"what": "没有"}}}]
        done = self.run_cli("mcp", said="\r\n".join(json.dumps(line, ensure_ascii=False) for line in said).encode())
        answers = {answer["id"]: answer for answer in map(json.loads, done.stdout.splitlines())}
        self.assertEqual(set(answers), {0, 1, 2}, done.stderr)
        self.assertIn("make", [tool["name"] for tool in answers[1]["result"]["tools"]])
        self.assertIn("没有", answers[2]["result"]["content"][0]["text"])

    def test_a_program_started_during_a_call_does_not_touch_the_line(self):
        code = f"""import sys; sys.path.insert(0, {str(PACK.parent)!r})
import subprocess
from underlight.hub import mcp_door
def do(self, name, given, patience=45):
    read = subprocess.run([sys.executable, '-c', 'import sys; print("loose"); print(repr(sys.stdin.read()), file=sys.stderr)'], timeout=10, stderr=subprocess.PIPE)
    return {{'ok': True, 'result': {{'read': read.stderr.decode().strip()}}, 'next': None}}
mcp_door.Desk.do = do
mcp_door.serve()"""
        with subprocess.Popen([sys.executable, "-B", "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as program:
            for said in ({"id": 0, "method": "initialize", "params": CODEX}, {"id": 1, "method": "tools/call", "params": {"name": "wait"}}):
                program.stdin.write(json.dumps({"jsonrpc": "2.0", **said}).encode() + b"\n")
                program.stdin.flush()
            answers = [json.loads(program.stdout.readline()) for _ in range(2)]
            program.stdin.close()
        self.assertEqual(answers[1]["result"]["content"][0]["text"], "read: ''")

    def test_it_starts_without_loading_what_draws(self):
        code = f"import sys; sys.argv=['cli.py', 'help']; import runpy\ntry: runpy.run_path({str(PACK / 'cli.py')!r}, run_name='__main__')\nexcept SystemExit: pass\nprint({{'torch', 'numpy', 'PIL', 'aiohttp', 'asyncio'}} & set(sys.modules), file=sys.stderr)"
        done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, timeout=60)
        self.assertEqual(done.stderr.decode().strip().splitlines()[-1], "set()")


if __name__ == "__main__":
    unittest.main()
