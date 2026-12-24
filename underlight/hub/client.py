from __future__ import annotations

import http.client
import json
import time
import uuid
from contextlib import suppress
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from . import listening, operations, pictures, places, texts, whose
from .call import Call, Door, Missed, Talk
from .comfy import Comfy, Refused
from .handed import Handed
from .toolbox import spelled
from .troubles import Repair, Trouble

LONGEST = 45
_SOON = 2.4
_NEEDS_THIS_PROCESS = ("open_desk",)
_BEGUN = places.PACK / ".state" / "begun"
"""What a terminal began last. Each of its lines is a program of its own."""
_FOR_THE_PERSON = ("for_the_person", "tell_the_person", "the_person_asks")
_NOT_SEEN = "YOU HAVE NOT SEEN IT: this is only its file. Open it if you can see pictures, and tell what is in it, not what was asked for. If you cannot, say so and describe nothing."

starting, coming_back = Handed("setup"), Handed("setup")


class Desk:
    """The desk as seen from another process: through ComfyUI while it runs, on our own while it is closed."""

    def __init__(self, door: Door, language: str = "en") -> None:
        self.door, self.language, self.who = door, texts.nearest(language), uuid.uuid4().hex if door == "chat" else ""
        its = whose.terminal() if door == "shell" else whose.Whose(chat=self.who)
        self.ai, self.chat, self.thread, self.can_ask = its.who, its.chat, its.thread, False
        self.wakes = its.program in whose.WAKES
        self._talk, self._missed, self._begun = Talk(), Missed(), ""

    def do(self, name: str, given: dict[str, Any], patience: float = LONGEST) -> dict[str, Any]:
        if name == "listen":
            return self.listen(given, patience)
        try:
            answer = self._wait_for_last(given, patience) if name == "wait" and not given.get("id") else self._done(name, given, patience)
            self._note(name, given, answer)
        except Trouble as trouble:
            # Only a busy ComfyUI comes here. What was waited for is asked for again under its own number.
            if operations.draws(name):
                self._missed = Missed(name, str(given.get("sheet") or ""), operations.begins_anew(name, given))
                trouble = Trouble("not_reached", *trouble.repairs)
            answer = {"ok": False, "trouble": (Trouble(trouble.code, Repair("wait", given)) if name == "wait" else trouble).told(self.language)}
        sheet = answer["result"].get("sheet") if answer["ok"] else given.get("sheet") if answer["trouble"]["code"] != "unknown_sheet" else None
        if self.door == "chat" and sheet and isinstance(sheet, str):
            self._talk = Talk(sheet.partition("/")[0] or self._talk.sheet, time.monotonic())
        return answer

    def listen(self, given: dict[str, Any], patience: float | None = None) -> dict[str, Any]:
        """What the person asks next on the page. A terminal waits without a word for as long as it takes."""
        chat, who = str(given.get("chat") or self.chat), str(given.get("written_by") or self.ai)
        return listening.listen(self, chat, who, patience) or {"ok": True, "result": {"asked": False}, "next": {"do": "listen", "with": {}, "say": ""}}

    def is_outside(self, given: dict[str, Any]) -> bool:
        """Whether the chat behind this terminal types its calls, because it has no tools of ours."""
        return not given.get("chat") or str(given["chat"]).startswith(whose.OUTSIDE)

    def _wait_for_last(self, given: dict[str, Any], patience: float) -> dict[str, Any]:
        """Without an id: a download, a repair or a question that was begun after the last drawing. The desk itself only knows of drawings."""
        until, id = time.monotonic() + patience, self._last_begun()
        answer = self._done("wait", {"id": id}, patience) if id else None
        if answer is None or not answer["ok"] and answer["trouble"]["code"] in ("unknown_task", "unknown_request"):
            self._keep("")
            return self._done("wait", given, patience)
        following = _waits_for(answer)
        if not following.startswith("t-") or following == id:
            return answer
        # the person said yes, and what they allowed goes on
        later = self._done("wait", {"id": following}, max(until - time.monotonic(), 0))
        return {**later, "result": {**answer["result"], **later["result"]}} if later["ok"] else later

    def _note(self, name: str, given: dict[str, Any], answer: dict[str, Any]) -> None:
        following = _waits_for(answer)
        if name == "ask_person" or following and following == given.get("id"):
            return
        if following or operations.draws(name):
            self._keep(following if following.startswith(("t-", "r-")) else "")

    def _last_begun(self) -> str:
        if self.door != "shell":
            return self._begun
        try:
            return _BEGUN.read_text(encoding="utf-8")
        except (OSError, ValueError):
            return ""

    def _keep(self, id: str) -> None:
        if id == self._last_begun():
            return
        self._begun = id
        if self.door == "shell":
            with suppress(OSError):
                places.write(_BEGUN, id)

    def _done(self, name: str, given: dict[str, Any], patience: float) -> dict[str, Any]:
        if name == "wait" and str(given.get("id") or "").startswith("r-"):
            return coming_back.wait(self, str(given["id"]), patience, lambda left: self._do(self.door, name, given, left))
        return self._do(self.door, name, given, patience)

    def settle(self, request: str, yes: bool) -> dict[str, Any]:
        """Pass on what the person answered in a window or at the keyboard. Nothing an AI can call leads here."""
        until = time.monotonic() + LONGEST
        while True:
            try:
                return self._do("page", "answer_request", {"id": request, "yes": yes}, LONGEST)
            except Trouble as busy:
                if time.monotonic() > until:
                    return {"ok": False, "trouble": busy.told(self.language)}
                time.sleep(1)

    def running(self) -> Comfy | None:
        """The ComfyUI that takes our calls. Raises `comfy_is_busy` for one that has its hands full, and nobody waits for that in silence."""
        last = places.last_start()
        comfy = Comfy(last.url) if last else None
        state = comfy.state(_SOON) if comfy else "closed"
        silent = state == "busy" and not (starting and starting.is_gone(last)) or state == "closed" and last and starting and starting.keeps_its_door(last)
        if silent and not (starting and starting.broken_down(last)):
            raise Trouble("comfy_is_busy", Repair("check_computer"))
        return comfy if state == "open" else None

    def picture(self, path: str) -> tuple[bytes, str]:
        comfy = self.running()
        if comfy:
            return comfy.bytes(path), "image/jpeg"
        parts = urlsplit(path)
        sheet, version = parts.path.split("/")[-2:]
        given = dict(parse_qsl(parts.query))
        given.pop("for", None)
        return pictures.for_ai(self._call("chat", None), sheet, version, **given)

    def _do(self, door: Door, name: str, given: dict[str, Any], patience: float) -> dict[str, Any]:
        comfy = self.running()
        call = self._call(door, comfy, patience)
        if door == "chat":
            self._missed = Missed()
        if comfy is None or name in _NEEDS_THIS_PROCESS:
            return operations.run(name, given, call)
        try:
            return comfy.post(
                f"/underlight/do/{quote(name, safe='')}?{urlencode({'language': self.language})}", given, timeout=90,
                headers={"X-Underlight-Door": door, "X-Underlight-Patience": str(patience), "X-Underlight-Ai": quote(self.ai), "X-Underlight-Who": self.who, **({"X-Underlight-Chat": self.chat} if self.chat else {}), **({"X-Underlight-Thread": quote(self.thread)} if self.thread else {}), **({"X-Underlight-Talk": self._talk.told()} if self._talk.sheet else {}), **({"X-Underlight-Missed": call.missed.told()} if call.missed.order else {})},
            )
        except TimeoutError:
            trouble = Trouble("no_answer_yet", Repair("wait", {"id": given["sheet"]} if given.get("sheet") else {})) if operations.draws(name) else Trouble("comfy_is_busy", Repair("check_computer"))
        except (OSError, http.client.HTTPException, ValueError):
            trouble = Trouble("comfy_went_away", Repair("open_desk"))
        except Refused as refused:
            trouble = Trouble("our_fault", operation=name, detail=f"{refused.status} {str(refused.body)[:200]}")
        return {"ok": False, "trouble": trouble.told(self.language)}

    def _call(self, door: Door, comfy: Comfy | None, patience: float = LONGEST) -> Call:
        last = places.last_start()
        return Call(self.language, door, last.places if last else places.guessed(), comfy, patience=patience, ai=self.ai, chat=self.chat, thread=self.thread, talk=self._talk, can_ask=self.can_ask, missed=self._missed if door == "chat" else Missed())


def _waits_for(answer: dict[str, Any]) -> str:
    following = answer.get("next") or {}
    return str(following["with"].get("id") or "") if answer["ok"] and following.get("do") == "wait" else ""


def attached(result: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The pictures that come with an answer. Some answers only count theirs under the same name, and that is a fact like any other."""
    found = (result or {}).get("pictures")
    return found if isinstance(found, list) else []


def plain(answer: dict[str, Any], door: Door = "shell") -> str:
    """An answer as an AI reads it: one fact a line, then the one next step."""
    if not answer["ok"]:
        trouble = answer["trouble"]
        lines = [f"{trouble['code']}: {_held(trouble['say'])}", *map(_held, filter(None, [trouble.get("details"), *trouble.get("beside", ())]))]
        lines += [_step("REPAIR", door, r) for r in trouble["repairs"]]
        return "\n".join(lines)
    # what is meant for the person stands where a reader stops
    facts = sorted(answer["result"].items(), key=lambda fact: fact[0] in _FOR_THE_PERSON)
    lines = [f"{'it_shows' if door == 'shell' and name == 'you_see' else _held(name)}: {_short(value)}" for name, value in facts if value not in ("", None, [], {}, ()) and name != "for_person" and not (name == "pictures" and isinstance(value, list))]
    # the chat gets the pictures themselves, a terminal the files to open
    if door == "shell" and (files := [f"{picture['number']}: {picture['file']}" if "number" in picture else picture["file"] for picture in attached(answer["result"]) if picture.get("file")]):
        lines += [f"look_at: {_short(files)}", _NOT_SEEN]
    if following := answer["next"]:
        lines.append(_step("NEXT", door, following))
    return "\n".join(lines)


def _held(text: str) -> str:
    """Words out of a file may hold a line of their own that reads like a next step from us, so only the first line stands at the edge."""
    return "\n  ".join(text.splitlines())


def _short(value: Any) -> str:
    if isinstance(value, str):
        return _held(value)
    if isinstance(value, list) and value:
        items = [_held(item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)) for item in value]
        return items[0] if len(items) == 1 else "".join(f"\n- {item}" for item in items)
    return _held(json.dumps(value, ensure_ascii=False))


def _step(kind: str, door: Door, step: dict[str, Any]) -> str:
    called = " ".join(spelled(door, step["do"], step["with"]).splitlines())
    if not called:
        return f"FOR THE PERSON, on the desk: {_held(step['say'])}"
    # in a terminal the words would be typed along with the command
    return f"{kind}: {called}" + (f"{chr(10) if door == 'shell' else ' - '}{_held(step['say'])}" if step["say"] else "")
