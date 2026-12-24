from __future__ import annotations

import base64
import itertools
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, BinaryIO

from . import listening, operations, toolbox, whose
from .client import LONGEST, Desk, attached, plain
from .parsing import LARGEST, parsed

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
"""Protocol versions that begin with a handshake."""
STATELESS = ("2026-07-28",)
"""Protocol versions in which every request says who asks and what they can do."""
_STEP = 5
_MOST = 100
"""Messages in one line."""
_NAMES = {"claude-ai": "Claude", "claude-code": "Claude", "codex-mcp-client": "Codex"}
_PROGRAMS = {"claude-code": "claude_code", "codex-mcp-client": "codex"}
_LONGEST_NAME = 40
_numbers = itertools.count(1)
_META = "io.modelcontextprotocol/"
_WHO = {"name": "underlight", "title": "Underlight Sketchiii", "version": "0.1.0"}
_MANNERS = (
    "Underlight draws, changes and keeps pictures with ComfyUI on the person's own computer. Use these tools when they speak of Underlight, ComfyUI, or pictures, styles and models on this computer, not a picture service of your own. "
    "The person has the idea; you imagine the picture and write the words for the model. Start with list_cards, read the card you want, then make, wait and look. "
    "Do what NEXT says. A line that starts with REPAIR fixes the trouble above it. What no tool is named for begins with read_more: training a style, node packs, what may be sold, taking Underlight away. "
    "Answer the person in their own language, and call the page \"the Underlight page\"."
)
_ATTACHED = "PICTURE: {what} attached to this answer. If you cannot see it, say so, describe nothing, and ask the person to look at the Underlight page. Tell what is seen, not what was asked for; where a number was named, count it. When something is missing, draw once more at most, then tell the person what came and ask."
_LISTEN_AGAIN = 'AFTER THAT: read_more(what="listen") waits for the next one, while the person works on the page.'
_EMPTY = {"resources/list": "resources", "resources/templates/list": "resourceTemplates", "prompts/list": "prompts"}

Message = dict[str, Any]


class Wrong(Exception):
    def __init__(self, code: int, message: str, **data: Any) -> None:
        super().__init__(message)
        self.told = {"code": code, "message": message, **({"data": data} if data else {})}


@dataclass(frozen=True)
class Client:
    """The program at the other end. `stateless` ones get a question for the person as the result of a call, the others as a request."""

    name: str = ""
    shows_questions: bool = False
    stateless: bool = False
    program: str = ""


@dataclass
class Going:
    """A tool call that has not been answered yet."""

    progress_token: Any = None
    cancelled: threading.Event = field(default_factory=threading.Event)


class McpDoor:
    """One chat program, over lines of JSON. Every tool call has a thread of its own, so that a slow one never holds up `stop`."""

    def __init__(self, desk: Desk, write: Callable[[bytes], None]) -> None:
        self._desk, self._write = desk, write
        self._client = Client()
        self._writing = threading.Lock()
        self._going: dict[Any, Going] = {}
        self._questions: dict[str, Question] = {}

    def hear(self, line: bytes) -> None:
        try:
            message = parsed(line)
        except ValueError:
            return self._send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}})
        if isinstance(message, list) and 0 < len(message) <= _MOST:
            threading.Thread(target=self._take_batch, args=(message,), daemon=True).start()
        elif isinstance(message, dict) and message.get("method") == "tools/call" and _is_id(message.get("id")):
            going = self._going[message["id"]] = Going(_group(_group(message.get("params")).get("_meta")).get("progressToken"))
            threading.Thread(target=self._take, args=(message, going), daemon=True).start()
        else:
            self._take(message)

    def finish(self, seconds: float) -> None:
        """The client left. What is nearly done may still be answered."""
        until = time.monotonic() + seconds
        while self._going and time.monotonic() < until:
            time.sleep(0.02)

    def _take(self, message: Any, going: Going | None = None) -> None:
        answer = self._answered(message, going or Going())
        if going:
            self._going.pop(message["id"], None)
        if answer is not None and not (going and going.cancelled.is_set()):
            self._send(answer)

    def _take_batch(self, messages: list[Any]) -> None:
        if answers := [answer for message in messages if (answer := self._answered(message, Going())) is not None]:
            self._send(answers)

    def _answered(self, message: Any, going: Going) -> Message | None:
        if not isinstance(message, dict) or not isinstance(message.get("method", ""), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a request"}}
        if "method" not in message:
            return self._hear_answer(message)
        params = _group(message.get("params"))
        if "id" not in message:
            return self._hear_notice(message["method"], params)
        if not _is_id(message["id"]):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "an id is a string or a whole number"}}
        answer: Message = {"jsonrpc": "2.0", "id": message["id"]}
        try:
            client = self._who_asks(params)
            result = self._result(message["method"], params, client, going)
            return {**answer, "result": {"resultType": "complete", **result, "_meta": {_META + "serverInfo": _WHO}} if client.stateless else result}
        except Wrong as wrong:
            return {**answer, "error": wrong.told}
        except Exception as error:
            return {**answer, "error": {"code": -32603, "message": f"{type(error).__name__}: {error}"}}

    def _who_asks(self, params: Message) -> Client:
        meta = _group(params.get("_meta"))
        version = meta.get(_META + "protocolVersion")
        if version is None:
            return self._client
        if version not in STATELESS:
            raise Wrong(-32022, "Unsupported protocol version", supported=[*STATELESS, *VERSIONS], requested=version)
        if not isinstance(meta.get(_META + "clientCapabilities"), dict):
            raise Wrong(-32602, f"_meta lacks {_META}clientCapabilities")
        return _client(meta.get(_META + "clientInfo"), meta[_META + "clientCapabilities"], stateless=True)

    def _result(self, method: str, params: Message, client: Client, going: Going) -> Message:
        if method == "tools/call":
            return self._call(params, client, going)
        if method == "tools/list":
            return {"tools": [_tool(op) for op in toolbox.tools()], **({"ttlMs": 300_000, "cacheScope": "private"} if client.stateless else {})}
        if method == "initialize":
            self._client = _client(params.get("clientInfo"), params.get("capabilities"))
            wanted = params.get("protocolVersion")
            return {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}}, "serverInfo": _WHO, "instructions": _MANNERS}
        if method == "server/discover":
            return {"supportedVersions": list(STATELESS), "capabilities": {"tools": {}}, "instructions": _MANNERS, "ttlMs": 300_000, "cacheScope": "private"}
        if method in _EMPTY:
            return {_EMPTY[method]: [], **({"ttlMs": 300_000, "cacheScope": "private"} if client.stateless else {})}
        if method in ("ping", "logging/setLevel"):
            return {}
        raise Wrong(-32601, f"no method {method}")

    def _call(self, params: Message, client: Client, going: Going) -> Message:
        name, given = params.get("name"), params.get("arguments") or {}
        if not isinstance(name, str) or not isinstance(given, dict):
            raise Wrong(-32602, "tools/call needs a name and its arguments")
        if state := params.get("requestState"):
            return self._told(name, name, self._after_question(str(state), params.get("inputResponses"), going))
        tool, (name, given) = name, toolbox.meant(name, given)
        self._desk.ai, self._desk.can_ask = client.name, client.shows_questions
        self._desk.wakes = client.program in whose.WAKES
        if client.program == "codex" and isinstance(thread := _group(params.get("_meta")).get("threadId"), str):
            self._desk.thread = f"codex {thread}"
        if operations.takes(name, "written_by") and not given.get("written_by"):
            given = {**given, "written_by": client.name}
        if tool == "read_more" and name != "listen":
            answer, more = toolbox.read(name, given, self._desk.do)
        else:
            answer, more = self._patiently(name, given, going), ""
            if client.shows_questions and answer["ok"] and "for_person" in answer["result"]:
                if client.stateless:
                    asked = answer["result"]
                    return {"resultType": "input_required", "inputRequests": {"yes": {"method": "elicitation/create", "params": _window(asked["for_person"])}}, "requestState": asked["asked"]}
                answer = self._ask_person(answer, going)
        return self._told(tool, name, answer, more)

    def _patiently(self, name: str, given: dict[str, Any], going: Going, until: Callable[[], bool] = lambda: False) -> Message:
        """Do an operation. Waiting is done in short steps, so that it can be cancelled and tells how far things are."""
        if name == "listen":
            return self._desk.do(name, given, LONGEST)
        if name != "wait":
            return self._desk.do(name, given)
        began, told = time.monotonic(), 0.0
        while True:
            left = began + LONGEST - time.monotonic()
            answer = self._desk.do(name, given, min(_STEP, max(left, 0)))
            following = answer.get("next") or {}
            still = answer["ok"] and following.get("do") == "wait" and following["with"].get("id") == (given.get("id") or following["with"].get("id"))
            if not still or "the_person_asks" in answer["result"] or left <= _STEP or going.cancelled.is_set() or until():
                return answer
            given = {**given, **following["with"]}  # an empty id may mean another sheet by the next step
            if going.progress_token is not None:
                told = max(told + 0.001, float(answer["result"].get("share_done") or 0))
                self._send({"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": going.progress_token, "progress": told, "total": max(1.0, told)}})

    def _ask_person(self, answer: Message, going: Going) -> Message:
        """Show the question in the client's own window. The desk page shows it as well; whichever is answered first counts."""
        request = answer["result"]["asked"]
        question = Question(request)
        self._questions[question.id] = question
        self._send({"jsonrpc": "2.0", "id": question.id, "method": "elicitation/create", "params": _window(answer["result"]["for_person"])})
        settled = self._patiently("wait", {"id": request}, going, until=question.dismissed.is_set)
        if settled["ok"] and (settled["next"] or {}).get("with") == {"id": request}:
            return answer
        if self._questions.pop(question.id, None):
            self._send({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": question.id, "reason": "answered on the desk"}})
        return settled

    def _hear_answer(self, message: Message) -> None:
        """The person answered in the client's window, perhaps long after the call that asked was over."""
        question = self._questions.pop(message["id"], None) if _is_id(message.get("id")) else None
        if question is None:
            return
        action = _group(message.get("result")).get("action")
        if action in ("accept", "decline"):
            threading.Thread(target=self._desk.settle, args=(question.request, action == "accept"), daemon=True).start()
        else:
            question.dismissed.set()

    def _after_question(self, request: str, responses: Any, going: Going) -> Message:
        action = _group(_group(responses).get("yes")).get("action")
        if action in ("accept", "decline"):
            self._desk.settle(request, action == "accept")
            return self._patiently("wait", {"id": request}, going)
        return self._desk.do("wait", {"id": request}, 0)

    def _hear_notice(self, method: str, params: Message) -> None:
        if method == "notifications/cancelled" and _is_id(id := params.get("requestId")) and (going := self._going.get(id)):
            going.cancelled.set()

    def _told(self, tool: str, did: str, answer: Message, more: str = "") -> Message:
        shown: list[Message] = []
        for picture in attached(answer.get("result")):
            try:
                body, kind = self._desk.picture(picture["path"])
                shown.append({"type": "image", "data": base64.b64encode(body).decode(), "mimeType": kind})
            except Exception as error:
                shown.append({"type": "text", "text": f"The picture could not be fetched ({type(error).__name__}). Do not describe it; open it by its file or ask the person."})
        came = sum(piece["type"] == "image" for piece in shown)
        said = [plain(answer, "chat"), came and _ATTACHED.format(what="A picture is" if came == 1 else f"{came} pictures are"), more, toolbox.after(tool, did, answer), listening.invitation(self._desk, did, answer), _LISTEN_AGAIN if answer["ok"] and "ask" in answer["result"] and not self._desk.wakes else ""]
        return {"content": [{"type": "text", "text": "\n".join(filter(None, said))}, *shown], "isError": not answer["ok"]}

    def _send(self, message: Any) -> None:
        with self._writing:
            self._write(json.dumps(message, ensure_ascii=False).encode("utf-8", "replace") + b"\n")


class Question:
    def __init__(self, request: str) -> None:
        self.id, self.request, self.dismissed = f"question-{request}-{next(_numbers)}", request, threading.Event()


def serve() -> int:
    # The line belongs to us alone. A stray print among the answers would end the conversation, and on Windows a program we start hangs
    # when it finds the same pipe that we are reading as its own input.
    questions = os.fdopen(os.dup(sys.stdin.fileno()), "rb")
    with open(os.devnull, "rb") as nothing:
        os.dup2(nothing.fileno(), sys.stdin.fileno())
    answers = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr

    def write(line: bytes) -> None:
        try:
            view = memoryview(line)
            while view:
                view = view[answers.write(view):]
        except OSError:
            os._exit(0)

    door = McpDoor(Desk("chat"), write)
    for line in _lines(questions):
        if line.strip():
            door.hear(line)
    door.finish(3)
    return 0


def _lines(questions: BinaryIO) -> Iterator[bytes]:
    """Of a line longer than anything we are asked only the beginning, which is refused as no JSON."""
    while line := questions.readline(LARGEST):
        yield line
        while len(line) == LARGEST and not line.endswith(b"\n"):
            line = questions.readline(LARGEST)


def _is_id(value: Any) -> bool:
    return isinstance(value, (str, int)) and not isinstance(value, bool)


def _group(value: Any) -> Message:
    """What should be named values, or none of them."""
    return value if isinstance(value, dict) else {}


def _client(info: Any, abilities: Any, stateless: bool = False) -> Client:
    info, window = _group(info), _group(abilities).get("elicitation")
    name = str(info.get("name") or "")
    return Client((_NAMES.get(name) or str(info.get("title") or name))[:_LONGEST_NAME], isinstance(window, dict) and (not window or "form" in window), stateless, _PROGRAMS.get(name, ""))


def _tool(op: operations.Operation) -> Message:
    return {
        "name": op.name, "description": op.about, "inputSchema": {name: value for name, value in op.schema.items() if value != []},
        "annotations": {"readOnlyHint": not op.writes, "destructiveHint": False, "openWorldHint": False},
    }


def _window(question: str) -> Message:
    return {"message": question, "requestedSchema": {"type": "object", "properties": {}}}
