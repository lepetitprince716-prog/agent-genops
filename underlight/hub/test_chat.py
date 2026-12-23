"""The chat door as a program on the other end of the line sees it."""
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import underlight.hub.table  # noqa: F401
from underlight.hub import client, operations, places, sheets, toolbox
from underlight.hub.mcp_door import STATELESS, VERSIONS, McpDoor
from underlight.hub.places import PACK

CLAUDE_CODE = {"protocolVersion": "2025-11-25", "capabilities": {"roots": {"listChanged": True}, "elicitation": {}}, "clientInfo": {"name": "claude-code", "title": "Claude Code", "version": "2.1.263"}}
CODEX = {"protocolVersion": "2025-06-18", "capabilities": {"elicitation": {"form": {}, "url": {}}}, "clientInfo": {"name": "codex-mcp-client", "title": "Codex", "version": "0.146.0"}}
WAIT_FOR_PERSON = {"ok": True, "result": {"asked": "r-1", "question": "Fetch 9 GB?", "for_person": "下载 9 GB 吗？"}, "next": {"do": "wait", "with": {"id": "r-1"}, "say": ""}}


class Desk:
    """A desk whose answers the test decides."""

    def __init__(self):
        self.asked, self.settled, self.go = [], [], threading.Event()

    def do(self, name, given, patience=45):
        self.asked.append((name, given))
        if name == "slow":
            self.go.wait(5)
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

    def test_a_slow_call_does_not_hold_up_the_others(self):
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

    def test_what_a_step_takes_may_be_wrapped_written_as_text_or_stand_beside_it(self):
        self.begin(CLAUDE_CODE)
        for id, given in enumerate(({"with": {"pack": "a"}}, {"with": '{"pack": "a"}'}, {"pack": "a"}), 1):
            self.call(id, "do_more", {"what": "add_pack", **given})
            self.assertIn("did: add_pack", self.reply(id)["result"]["content"][0]["text"])
        self.assertEqual(self.desk.asked, [("add_pack", {"pack": "a"})] * 3)

    def test_two_conversations_at_one_desk_keep_to_their_own_sheets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            its = places.Places(places.PACK, root, root / "user", root / "input", root / "output", {})
            one, other = client.Desk("chat"), client.Desk("chat")
            with mock.patch.object(client.Desk, "running", return_value=None), mock.patch.object(places, "last_start", return_value=None), mock.patch.object(places, "guessed", return_value=its):
                made = [sheets.new(one._call("chat", None), title).id for title in ("a boat", "a fox")]
                for sheet in made:
                    sheets.add(one._call("chat", None), sheet, card="", choice="", state="done")
                one.do("read_sheet", {"sheet": made[0]})
                self.assertEqual(other.do("read_sheet", {})["result"]["sheet"], made[1])
                told = one.do("read_sheet", {})["result"]
                self.assertEqual(told["sheet"], made[0])
                self.assertIn(f"{made[1]} (a fox)", told["newer_sheet"])
                self.assertNotIn("newer_sheet", one.do("read_sheet", {"sheet": made[0]})["result"])

    def test_what_a_single_step_takes_stands_in_the_list(self):
        """The first call of an AI is made from the list alone."""
        about = next(op.about for op in toolbox.tools() if op.name == "do_more")
        for name in ("try_values", "pick_one", "give_back", "bring_picture"):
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

    def test_an_answer_with_a_picture_says_so_and_one_without_does_not(self):
        self.begin(CLAUDE_CODE)
        self.call(1, "look")
        content = self.reply(1)["result"]["content"]
        self.assertIn("PICTURE: A picture is attached", content[0]["text"])
        self.assertEqual(content[1]["type"], "image")
        self.desk.picture = lambda path: open("gone")
        self.call(2, "look")
        content = self.reply(2)["result"]["content"]
        self.assertNotIn("attached", content[0]["text"])
        self.assertIn("could not be fetched", content[1]["text"])

    def test_no_operation_lets_an_ai_say_yes(self):
        for op in operations.offered("chat") + operations.offered("shell"):
            self.assertFalse({"yes", "agreed", "confirm", "confirmed", "force", "approved", "allow"} & set(op.schema["properties"]), op.name)
        self.assertNotIn("answer_request", {op.name for op in operations.offered("chat") + operations.offered("shell")})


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
from {PACK.name}.hub import mcp_door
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
