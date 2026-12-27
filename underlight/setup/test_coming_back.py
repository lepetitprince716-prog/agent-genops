"""A person's yes that closes ComfyUI, as the chat and the terminal live through it."""
from __future__ import annotations

import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import underlight.hub.table  # noqa: F401
from underlight.hub import operations, places, requests
from underlight.hub.call import Call
from underlight.hub.client import Desk
from underlight.setup import coming_back, starting

ALIVE = starting.Started("http://127.0.0.1:1", 1, 1.0)


class ComingBack(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        home = Path(holder.name)
        self.here = places.Places(home, home, home / "user", home / "input", home / "output", {})
        self.last = places.LastStart("http://127.0.0.1:1", 1, "python", (), str(home), self.here)
        self.page = Call("en", "page", self.here, mock.Mock())
        self.chat = replace(self.page, door="chat")
        self.ours, self.up = ALIVE, True
        self.addCleanup(requests._asked.clear)
        for what in (
            mock.patch.object(starting, "ours", lambda: self.ours),
            mock.patch.object(starting, "start_again"),
            mock.patch.object(places, "last_start", lambda: self.last),
            mock.patch("underlight.setup.operations._leave", self.close),
            mock.patch.object(Desk, "running", lambda desk: self if self.up else None),
        ):
            what.start()
            self.addCleanup(what.stop)

    def post(self, path: str, given: dict, **_) -> dict:
        """The running ComfyUI."""
        return operations.run(path.split("/")[-1].split("?")[0], given, replace(self.chat, patience=0))

    def close(self) -> None:
        self.up = False

    def start(self) -> None:
        requests._asked.clear()
        requests.bring_back(self.here)
        self.up = True

    def asked(self, name: str) -> str:
        return operations.run(name, {}, self.chat)["result"]["asked"]

    def yes(self, request: str) -> None:
        self.assertTrue(operations.run("answer_request", {"id": request, "yes": True}, self.page)["ok"])

    def test_the_answer_of_a_restart_is_there_when_comfyui_is_back(self):
        request = self.asked("restart_comfyui")
        self.yes(request)
        going = Desk("chat").do("wait", {"id": request}, 0)
        self.assertEqual((going["result"], going["next"]["with"]), ({"restarting": True}, {"id": request}))
        self.start()
        back = Desk("chat").do("wait", {"id": request}, 0)
        self.assertEqual((back["result"]["person_said"], back["result"]["restarted"], back["next"]), ("yes", True, None))

    def test_the_old_comfyui_is_not_taken_for_the_new_one(self):
        request = self.asked("restart_comfyui")
        self.yes(request)
        self.up = True
        self.assertEqual({"restarting": True}, Desk("chat").do("wait", {"id": request}, 0)["result"])

    def test_one_that_does_not_come_back_is_told(self):
        request = self.asked("restart_comfyui")
        self.yes(request)
        self.ours = None
        with mock.patch.object(coming_back, "time", mock.Mock(monotonic=time.monotonic)) as clock:
            self.assertEqual("comfy_did_not_start", Desk("chat").do("wait", {"id": request}, 30)["trouble"]["code"])
        clock.sleep.assert_not_called()

    def test_what_a_yes_to_closing_did_is_known_while_it_is_closed(self):
        request = self.asked("close_comfyui")
        self.yes(request)
        answer = Desk("chat").do("wait", {"id": request}, 0)
        self.assertEqual((answer["result"], answer["next"]["do"]), ({"person_said": "yes", "closed": True}, "open_desk"))

    def test_a_question_nobody_answered_is_gone_with_comfyui(self):
        request = self.asked("restart_comfyui")
        self.close()
        requests._asked.clear()
        self.assertEqual("comfy_not_running", Desk("chat").do("wait", {"id": request}, 0)["trouble"]["code"])

    def test_the_same_question_is_asked_once(self):
        self.assertEqual(self.asked("restart_comfyui"), self.asked("restart_comfyui"))
        self.assertEqual(1, len(requests.waiting()))

    def test_nobody_is_asked_about_a_comfyui_that_underlight_did_not_start(self):
        self.ours = None
        told = operations.run("restart_comfyui", {}, self.chat)["trouble"]
        self.assertEqual(("restart_by_hand", True), (told["code"], told["say"].startswith("A restart makes no picture better")))
        self.assertEqual([], requests.waiting())


if __name__ == "__main__":
    unittest.main()
