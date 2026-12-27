import asyncio
import threading
import time
import unittest
from dataclasses import replace
from unittest import mock

import underlight.hub.table  # noqa: F401
from underlight.cards.pretend import with_cards
from underlight.hub import jobs, operations, sheets, turned, watcher
from underlight.hub.comfy import Refused
from underlight.hub.test_hub import Bench
from underlight.hub.troubles import Repair, Trouble

GRAPH = {
    "paper": {"class_type": "EmptyImage", "inputs": {"width": 1216, "height": 832, "batch_size": 1, "color": 4343871}},
    "save": {"class_type": "SaveImage", "inputs": {"images": ["paper", 0], "filename_prefix": "underlight/sheet"}},
}


class Comfy:
    """Answers the way ComfyUI 0.49 does, captured from a running one."""

    def __init__(self):
        self.running, self.waiting, self.history, self.posted = [], [], {}, []

    def post(self, path, body, **_):
        self.posted.append((path, body))
        if path == "/prompt":
            self.waiting.append(body["prompt_id"])
            return {"prompt_id": body["prompt_id"], "number": 1, "node_errors": {}}
        wanted = path.split("/")[-2]
        if wanted in self.waiting:
            self.waiting.remove(wanted)
        elif wanted in self.running:
            self.end(wanted, ["execution_interrupted", {"node_type": "EmptyImage"}])
        return {"cancelled": True}

    def get(self, path, **_):
        if path == "/queue":
            return {"queue_running": [[0, p, {}, {}, []] for p in self.running], "queue_pending": [[0, p, {}, {}, []] for p in self.waiting]}
        prompt = path.split("/")[-1]
        return {prompt: self.history[prompt]} if prompt in self.history else {}

    def begin(self, prompt):
        self.waiting.remove(prompt)
        self.running.append(prompt)

    def end(self, prompt, last, outputs=None):
        for line in (self.running, self.waiting):
            if prompt in line:
                line.remove(prompt)
        messages = [["execution_start", {"timestamp": 1000}], ["execution_cached", {"nodes": [], "timestamp": 1001}], [last[0], {**last[1], "timestamp": 4500}]]
        self.history[prompt] = {"outputs": outputs or {}, "status": {"status_str": "success", "completed": True, "messages": messages}, "meta": {}}


def saved(*names):
    return {"save": {"images": [{"filename": name, "subfolder": "underlight", "type": "output"} for name in names]}}


class Jobs(Bench):
    def setUp(self):
        super().setUp()
        self.comfy = Comfy()
        self.call = replace(self.call, comfy=self.comfy)
        self.during(mock.patch.dict(jobs._running, clear=True))
        self.during(mock.patch.object(jobs, "_explainers", []))
        self.paper = sheets.new(self.call, "a fox")
        sheets.add(self.call, self.paper.id, card="c", choice="m")
        jobs.start(self.call, GRAPH, self.paper.id, "v1")
        self.prompt = jobs.of(self.paper.id).prompt

    def tell(self, kind, **data):
        jobs.hear({"type": kind, "data": {"prompt_id": self.prompt, **data}})

    def over(self):
        jobs.hear({"type": "executing", "data": {"node": None, "prompt_id": self.prompt}})

    def version(self):
        return sheets.read(self.call, self.paper.id).version("v1")

    def test_a_finished_picture_lands_on_its_sheet(self):
        self.comfy.begin(self.prompt)
        self.tell("execution_start")
        self.assertEqual(self.version().state, "drawing")
        self.tell("progress_state", nodes={"draw": {"value": 4, "max": 8}, "save": {"value": 1, "max": 1}})
        self.assertEqual(jobs.of(self.paper.id).share, 0.5)
        self.comfy.end(self.prompt, ["execution_success", {}], saved("a.png"))
        self.over()
        version = self.version()
        self.assertEqual((version.state, version.picture, version.seconds), ("done", "underlight/a.png", 3.5))
        self.assertIsNone(jobs.of(self.paper.id))

    def test_every_version_saves_under_a_name_of_its_own_and_a_card_with_its_own_name_keeps_it(self):
        sheets.add(self.call, self.paper.id, card="c", choice="m")
        jobs.start(self.call, {**GRAPH, "mine": {"class_type": "SaveImage", "inputs": {"images": ["paper", 0], "filename_prefix": "my/foxes"}}}, self.paper.id, "v2")
        names = [{name: node["inputs"]["filename_prefix"] for name, node in body["prompt"].items() if "filename_prefix" in node["inputs"]} for path, body in self.comfy.posted if path == "/prompt"]
        self.assertEqual(names, [{"save": f"underlight/{self.paper.id}-v1"}, {"save": f"underlight/{self.paper.id}-v2", "mine": "my/foxes"}])

    def test_whoever_has_read_the_sheet_meanwhile_is_told_of_the_finished_picture_at_once(self):
        chat = replace(self.call, door="chat", who="one", patience=30)
        operations.run("read_sheet", {"sheet": self.paper.id}, chat)

        def ends(sheet, seconds):
            self.comfy.end(self.prompt, ["execution_success", {}], saved("a.png"))
            self.over()

        with mock.patch.object(jobs, "wait", ends), mock.patch.object(turned, "wait_for_hand") as hand:
            answer = operations.run("wait", {"id": self.paper.id}, chat)
        self.assertEqual((answer["result"]["state"], answer["next"]["do"]), ("done", "look"))
        hand.assert_not_called()

    def test_a_page_hears_how_long_it_should_take_and_how_long_it_has(self):
        self.tell("execution_start")
        with mock.patch.dict(jobs._running, {self.prompt: replace(jobs._running[self.prompt], expected=12, began=time.monotonic() - 3)}), mock.patch.object(jobs.events, "tell") as told:
            self.tell("progress_state", nodes={"draw": {"value": 4, "max": 8}})
        self.assertEqual((told.call_args.kwargs["expected"], told.call_args.kwargs["passed"]), (12, 3))

    def test_progress_never_runs_backwards(self):
        shares = []
        for nodes in ({"load": {"value": 9, "max": 10}}, {"load": {"value": 10, "max": 10}, "draw": {"value": 0, "max": 40}}, {"draw": {"value": 40, "max": 40}}):
            self.tell("progress_state", nodes=nodes)
            shares.append(jobs.of(self.paper.id).share)
        self.assertEqual(shares, sorted(shares))
        self.assertEqual(shares[-1], 1)

    def test_a_job_that_is_over_before_its_request_returns_is_not_missed(self):
        def quick(path, body, **_):
            if path == "/prompt":
                self.comfy.end(body["prompt_id"], ["execution_success", {}], saved("quick.png"))
                jobs.hear({"type": "executing", "data": {"node": None, "prompt_id": body["prompt_id"]}})
            return {"prompt_id": body["prompt_id"]}

        sheets.add(self.call, self.paper.id, card="c", choice="m")
        with mock.patch.object(self.comfy, "post", quick):
            jobs.start(self.call, GRAPH, self.paper.id, "v2")
        self.assertEqual(sheets.read(self.call, self.paper.id).version("v2").picture, "underlight/quick.png")

    def test_what_ended_while_nobody_listened_is_found(self):
        self.comfy.end(self.prompt, ["execution_success", {}], saved("a.png"))
        jobs.reconcile()
        self.assertEqual(self.version().picture, "underlight/a.png")

    def test_what_somebody_took_out_of_the_queue_is_stopped(self):
        self.comfy.waiting.clear()
        jobs.hear({"type": "status", "data": {"status": {"exec_info": {"queue_remaining": 0}}}})
        self.assertEqual(self.version().state, "stopped")

    def test_a_silent_comfyui_changes_nothing(self):
        with mock.patch.object(self.comfy, "get", side_effect=TimeoutError):
            jobs.reconcile()
        self.assertEqual(self.version().state, "waiting")

    def test_an_explanation_that_cannot_be_said_does_not_leave_the_picture_waiting(self):
        jobs.explains(lambda call, failure: Trouble("model_missing", model="x"))
        with self.assertLogs("underlight", "ERROR"):
            self.assertEqual(jobs.explained(self.call, jobs.Failure("ValueError", "no")).code, "drawing_failed")

    def test_an_error_arrives_whole_and_wakes_the_waiting(self):
        heard = []
        jobs.explains(lambda call, failure: 1 / 0)
        jobs.explains(lambda call, failure: heard.append(failure) or Trouble("model_missing", Repair("get_ready", {"model": "x"}), model="x", files="y", size="1.0 GB", terms="z"))
        said = {"exception_type": "torch.OutOfMemoryError", "exception_message": "out of memory\n", "node_type": "KSampler", "node_id": "draw", "traceback": ["one\n", "two\n"]}

        def fail():
            self.comfy.end(self.prompt, ["execution_error", said])
            self.over()

        failing, really, woken = threading.Thread(target=fail), jobs._changed.wait, []

        def asleep(seconds):
            if not failing.ident:
                failing.start()
            woken.append(really(seconds))

        with self.assertLogs("underlight", "ERROR"), mock.patch.object(jobs._changed, "wait", asleep):
            self.assertIsNone(jobs.wait(self.paper.id, 20))
            failing.join()
        self.assertTrue(all(woken), "the news woke it, not the end of its time")
        self.assertEqual(heard, [jobs.Failure("torch.OutOfMemoryError", "out of memory", "KSampler", "one\ntwo\n", GRAPH, "draw")])
        self.assertEqual((self.version().state, self.version().trouble["code"]), ("failed", "model_missing"))

    def test_a_refusal_arrives_whole(self):
        refusals = [
            ({"error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation", "details": "", "extra_info": {}},
              "node_errors": {"paper": {"errors": [{"type": "value_bigger_than_max", "message": "Value 99999 bigger than max of 16384", "details": "width"}], "dependent_outputs": ["save"], "class_type": "EmptyImage"}}},
             "EmptyImage: Value 99999 bigger than max of 16384 width"),
            ({"error": {"type": "missing_node_type", "message": "Node 'Gone' not found.", "details": "Node ID '#paper'", "extra_info": {"node_id": "paper", "class_type": "Gone"}}, "node_errors": {}}, "Node 'Gone' not found."),
        ]
        for body, words in refusals:
            heard = []
            jobs._explainers[:] = [lambda call, failure: heard.append(failure)]
            sheets.add(self.call, self.paper.id, card="c", choice="m")
            with mock.patch.object(self.comfy, "post", side_effect=Refused(400, body)), self.assertRaises(Trouble) as caught:
                jobs.start(self.call, GRAPH, self.paper.id, (now := sheets.read(self.call, self.paper.id).now))
            self.assertEqual(heard, [jobs.Failure("refused", words, "EmptyImage", "", GRAPH, "paper")])
            self.assertEqual(caught.exception.code, "graph_refused")
            self.assertEqual(sheets.read(self.call, self.paper.id).version(now).state, "failed")

    def test_a_drawing_of_several_whose_sheet_cannot_be_read_ends_all_the_same(self):
        sheets.add(self.call, self.paper.id, card="c", choice="m")
        jobs.start(self.call, GRAPH, self.paper.id, "v2", facts=[{"cfg": 2}, {"cfg": 3}], saves=("save", "save"))
        job = next(job for job in jobs.on(self.paper.id) if job.version == "v2")
        with mock.patch.object(jobs.sheets, "read", side_effect=PermissionError(13, "in use")), self.assertRaises(PermissionError):
            jobs._end(job, state="failed")
        self.assertEqual([job.version for job in jobs.on(self.paper.id)], ["v1"])

    def test_a_drawing_that_cannot_be_noted_down_fails_and_is_not_waited_for_for_ever(self):
        held, write = [PermissionError(13, "in use")], jobs.places.write

        def refusing(path, text):
            if path.name == "drawing.json" and held:
                raise held.pop()
            write(path, text)

        sheets.add(self.call, self.paper.id, card="c", choice="m")
        with mock.patch.object(jobs.places, "write", refusing), self.assertLogs("underlight", "ERROR"), self.assertRaises(Trouble):
            jobs.start(self.call, GRAPH, self.paper.id, "v2")
        self.assertEqual([job.version for job in jobs.on(self.paper.id)], ["v1"])
        self.assertEqual(sheets.read(self.call, self.paper.id).version("v2").state, "failed")

    def test_a_drawing_without_a_file_is_a_trouble(self):
        self.tell("execution_error", exception_type="ExecutionBlocked", exception_message="Execution Blocked: nothing to do", node_type="Gate", traceback=[])
        self.comfy.end(self.prompt, ["execution_success", {}])
        self.over()
        self.assertEqual(self.version().state, "failed")
        self.assertIn("nothing to do", self.version().trouble["say"])

    def test_a_version_keeps_everything_a_card_made(self):
        sheets.add(self.call, self.paper.id, card="c", choice="m")
        jobs.start(self.call, GRAPH, self.paper.id, "v2", facts=[{"seed": 1}, {"seed": 2}])
        outputs = {**saved("1.png", "2.png"), "clip": {"images": [{"filename": "a.mp4", "subfolder": "", "type": "output"}], "animated": [True]},
                   "model": {"3d": [{"filename": "a.glb", "subfolder": "3d", "type": "output"}]}, "look": {"images": [{"filename": "t.png", "subfolder": "", "type": "temp"}]}}
        self.comfy.end(jobs.of(self.paper.id).prompt, ["execution_success", {}], outputs)
        jobs.reconcile()
        version = sheets.read(self.call, self.paper.id).version("v2")
        self.assertEqual([(p.file, p.kind, p.facts) for p in version.pieces],
                         [("underlight/1.png", "picture", {"seed": 1}), ("underlight/2.png", "picture", {"seed": 2}), ("a.mp4", "clip", {}), ("3d/a.glb", "model", {})])
        self.assertEqual(version.picture, "underlight/1.png")

    @with_cards("circle_it")
    def test_what_a_node_found_out_is_kept_with_its_picture(self):
        sheets.add(self.call, self.paper.id, card="c", choice="m")
        jobs.start(self.call, GRAPH, self.paper.id, "v2", facts=[{"seed": 1}, {"seed": 2}])
        found = {"underlight_facts": [{"reach": {"text": "circle.reach.inside"}}, {"reach": {"text": "circle.reach.beyond", "percent": 40}}]}
        self.comfy.end(jobs.of(self.paper.id).prompt, ["execution_success", {}], {"back": found, **saved("1.png", "2.png")})
        jobs.reconcile()
        paper = sheets.read(self.call, self.paper.id)
        self.assertEqual(paper.version("v2").pieces[1].facts, {"seed": 2, "reach": found["underlight_facts"][1]["reach"]})
        told = paper.told("en")["versions"][1]["pieces"]
        self.assertIn("40%", told[1]["facts"]["reach"])
        self.assertNotIn("%", told[0]["facts"]["reach"])

    def several(self):
        sheets.add(self.call, self.paper.id, card="c", choice="m", settings={"cfg": 3, "seed": 1}, touched=("cfg",))
        jobs.start(self.call, GRAPH, self.paper.id, sheets.read(self.call, self.paper.id).now, facts=[{"cfg": 2}, {"cfg": 3}, {"cfg": 4}], saves=("save_1", "save_2", "save_3"))
        self.prompt = jobs.of(self.paper.id).prompt
        self.comfy.begin(self.prompt)
        self.tell("execution_start")

    def there(self):
        return [(piece.file, piece.facts["cfg"]) for piece in sheets.read(self.call, self.paper.id).version().pieces]

    def test_several_pictures_arrive_one_after_the_other_each_in_its_place(self):
        self.several()
        self.assertEqual(self.there(), [("", 2), ("", 3), ("", 4)])
        self.tell("executed", node="save_2", output=saved("b.png")["save"])
        self.assertEqual(self.there(), [("", 2), ("underlight/b.png", 3), ("", 4)])
        self.assertEqual(sheets.read(self.call, self.paper.id).version("v2").state, "drawing")
        self.comfy.end(self.prompt, ["execution_success", {}], {f"save_{number}": saved(name)["save"] for number, name in ((3, "c.png"), (1, "a.png"), (2, "b.png"))})
        self.over()
        self.assertEqual(self.there(), [("underlight/a.png", 2), ("underlight/b.png", 3), ("underlight/c.png", 4)])
        self.assertEqual(sheets.settings_of(sheets.read(self.call, self.paper.id).version("v2")), "cfg 3, seed 1. Picture 1: cfg 2; 2: cfg 3; 3: cfg 4. The person holds cfg")

    def test_what_is_there_before_its_last_part_lies_in_its_place_until_that_comes_and_after_a_stop(self):
        def version():
            return sheets.read(self.call, self.paper.id).version()

        for stopped in (False, True):
            sheets.add(self.call, self.paper.id, card="c", choice="m")
            jobs.start(self.call, GRAPH, self.paper.id, version().id, facts=[{"seed": 1}, {"seed": 2}], saves=("late_1", "late_2"), early=("save_1", "save_2"))
            self.prompt = jobs.of(self.paper.id).prompt
            self.comfy.begin(self.prompt)
            self.tell("execution_start")
            self.tell("executed", node="save_1", output=saved("small.png")["save"])
            self.assertEqual([(piece.file, piece.facts) for piece in version().pieces], [("underlight/small.png", {"seed": 1, "unfinished": True}), ("", {"seed": 2})])
            if stopped:
                self.comfy.end(self.prompt, ["execution_interrupted", {"node_type": "EmptyImage"}])
            else:
                self.tell("executed", node="late_1", output=saved("large.png")["save"])
                self.assertEqual((version().pieces[0].file, version().pieces[0].facts), ("underlight/large.png", {"seed": 1}))
                self.comfy.end(self.prompt, ["execution_success", {}], {name: saved(f"{name}.png")["save"] for name in ("save_1", "save_2", "late_1", "late_2")})
            self.over()
            self.assertEqual([piece.file for piece in version().pieces], ["underlight/small.png", ""] if stopped else ["underlight/late_1.png", "underlight/late_2.png"])

    def test_while_several_are_drawn_a_page_hears_which_one_and_how_far_it_is(self):
        version = sheets.add(self.call, self.paper.id, card="c", choice="m")
        graph = {"model": {"class_type": "Model", "inputs": {}}}
        for number in (1, 2, 3, 4, 5):
            graph |= {f"draw_{number}": {"class_type": "KSampler", "inputs": {"model": ["model", 0]}}, f"save_{number}": {"class_type": "SaveImage", "inputs": {"images": [f"draw_{number}", 0]}}}
        jobs.start(self.call, graph, self.paper.id, version.id, facts=[{"cfg": number} for number in range(5)], saves=[f"save_{number}" for number in (1, 2, 3, 4, 5)])
        self.prompt = jobs.of(self.paper.id).prompt
        self.tell("execution_start")
        told = []
        self.during(mock.patch.object(jobs.events, "tell", side_effect=lambda kind, **facts: told.append((kind, facts))))
        done = {"model": {"value": 5, "max": 5, "state": "finished"}}
        self.tell("progress_state", nodes={"model": {"value": 2, "max": 5, "state": "running"}})
        self.assertNotIn("place", told[-1][1])
        self.tell("progress_state", nodes={**done, "draw_4": {"value": 4, "max": 8, "state": "running"}})
        self.assertEqual({name: told[-1][1][name] for name in ("place", "of_place", "share")}, {"place": 4, "of_place": 0.5, "share": 0.1})
        self.assertEqual(told[-1][1]["at"], "draw_4")
        jobs.see(self.prompt, b"x", "image/jpeg")
        self.assertEqual((told[-1][0], told[-1][1]["place"]), ("preview", 4))
        self.tell("executed", node="save_4", output=saved("d.png")["save"])
        self.tell("progress_state", nodes={**done, "draw_4": {"value": 8, "max": 8, "state": "finished"}, "draw_1": {"value": 2, "max": 8, "state": "running"}})
        self.assertEqual({name: told[-1][1][name] for name in ("place", "of_place", "share")}, {"place": 1, "of_place": 0.25, "share": 0.25})

    def test_what_arrived_before_a_stop_stays(self):
        self.several()
        self.tell("executed", node="save_1", output=saved("a.png")["save"])
        self.comfy.end(self.prompt, ["execution_interrupted", {"node_type": "EmptyImage"}])
        self.over()
        self.assertEqual((self.there(), sheets.read(self.call, self.paper.id).version("v2").state), ([("underlight/a.png", 2), ("", 3), ("", 4)], "stopped"))

    def test_what_ends_early_is_stood_for_by_what_is_there_and_keeps_its_numbers(self):
        for end in ("stop", "restart"):
            self.several()
            sheet, version = self.paper.id, sheets.read(self.call, self.paper.id).now
            self.tell("executed", node="save_3", output=saved("c.png")["save"])
            if end == "stop":
                self.comfy.end(self.prompt, ["execution_interrupted", {"node_type": "EmptyImage"}])
                self.over()
            else:
                jobs._running.clear()
                jobs.recover(self.call)
            its = sheets.read(self.call, sheet).version(version)
            self.assertEqual((its.picture, [piece.file for piece in its.pieces]), ("underlight/c.png", ["", "", "underlight/c.png"]), end)
            self.assertIn("Picture 3: cfg 4. ", sheets.settings_of(its))
            self.assertNotIn("cfg 2", sheets.settings_of(its))

    def test_nothing_is_said_of_several_when_none_arrived(self):
        self.several()
        self.comfy.end(self.prompt, ["execution_interrupted", {"node_type": "EmptyImage"}])
        self.over()
        self.assertEqual(self.there(), [])

    def test_stop_takes_a_waiting_job_out_and_interrupts_a_running_one(self):
        sheets.add(self.call, self.paper.id, card="c", choice="m")
        jobs.start(self.call, GRAPH, self.paper.id, "v2")
        self.comfy.begin(self.prompt)
        self.comfy.running.append("somebody else")
        answer = operations.run("stop", {"id": self.paper.id}, self.call)
        self.assertEqual(answer["result"]["stopped"], True)
        self.assertEqual([v.state for v in sheets.read(self.call, self.paper.id).versions], ["stopped", "stopped"])
        self.assertEqual(self.comfy.running, ["somebody else"])
        self.assertEqual(operations.run("wait", {"id": self.paper.id}, self.call)["next"]["do"], "draw_again")

    def test_stop_does_not_hang_on_a_step_that_cannot_be_interrupted(self):
        self.comfy.begin(self.prompt)
        with mock.patch.object(self.comfy, "post"):
            self.assertFalse(jobs.stop(self.paper.id, 0.6))

    def test_after_a_restart_a_lost_drawing_says_so_and_can_be_drawn_again(self):
        with mock.patch.dict(jobs._running, clear=True):
            self.assertEqual(operations.run("wait", {"id": self.paper.id}, self.call)["trouble"]["code"], "drawing_lost")
        jobs._running.clear()
        jobs.recover(self.call)
        self.assertEqual(self.version().state, "failed")
        trouble = operations.run("wait", {"id": self.paper.id}, self.call)["trouble"]
        self.assertEqual(trouble["code"], "drawing_lost")
        repair = trouble["repairs"][0]
        self.assertTrue(operations.run(repair["do"], repair["with"], self.call)["ok"])
        again = self.comfy.posted[-1][1]["prompt"]
        self.assertEqual(again["paper"], GRAPH["paper"])
        self.assertEqual(again["save"]["inputs"] | GRAPH["save"]["inputs"] | {"filename_prefix": f"underlight/{self.paper.id}-v1"}, again["save"]["inputs"])
        self.comfy.end(jobs.of(self.paper.id).prompt, ["execution_success", {}], saved("b.png"))
        jobs.reconcile()
        self.assertEqual((self.version().state, self.version().picture, self.version().trouble), ("done", "underlight/b.png", None))
        jobs.recover(self.call)
        self.assertEqual(self.version().state, "done")

    def test_other_peoples_jobs_are_not_ours(self):
        jobs.hear({"type": "execution_error", "data": {"prompt_id": "somebody", "node_type": "X"}})
        self.assertEqual(self.version().state, "waiting")

    def test_a_preview_finds_its_sheet_and_goes_with_the_job(self):
        about = f'{{"prompt_id": "{self.prompt}", "image_type": "image/jpeg"}}'.encode()
        raw = b"\0\0\0\4" + len(about).to_bytes(4, "big") + about + b"\xff\xd8picture"
        jobs.see(*watcher.preview(raw))
        self.assertEqual(jobs.preview(self.paper.id), (1, b"\xff\xd8picture", "image/jpeg"))
        self.assertIsNone(watcher.preview(b"\0\0\0\1\0\0\0\1\xff\xd8"))
        self.comfy.waiting.clear()
        jobs.reconcile()
        self.assertIsNone(jobs.preview(self.paper.id))

    def test_the_ear_stays_open_whatever_other_packs_send_over_the_line(self):
        from aiohttp import web
        from aiohttp.test_utils import TestServer

        async def line(request):
            socket = web.WebSocketResponse()
            await socket.prepare(request)
            for said in ("7", "[1]", "{", "[" * 100_000, '{"data": [1]}', '{"data": {"prompt_id": [1]}}'):
                await socket.send_str(said)
                await socket.send_bytes(b"\0\0\0\4" + len(said).to_bytes(4, "big") + said.encode() + b"\xff\xd8")
            await socket.send_json({"type": "execution_start", "data": {"prompt_id": self.prompt}})
            await socket.receive()
            await socket.receive()
            return socket

        async def listen():
            app = web.Application()
            app.router.add_get("/ws", line)
            async with TestServer(app) as server:
                self.comfy.url = f"http://{server.host}:{server.port}"
                ear = asyncio.create_task(watcher.watch(self.call))
                until = time.monotonic() + 5
                while self.version().state != "drawing" and not ear.done() and time.monotonic() < until:
                    await asyncio.sleep(0.01)
                ear.cancel()
                await asyncio.gather(ear, return_exceptions=True)

        with mock.patch.object(jobs, "recover"), self.assertNoLogs("underlight", "ERROR"):
            asyncio.run(listen())
        self.assertEqual(self.version().state, "drawing")


if __name__ == "__main__":
    unittest.main()
