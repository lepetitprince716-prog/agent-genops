from __future__ import annotations

import errno
import hashlib
import json
import os
import random
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.hub import nearest, operations, requests, table, tasks, texts  # noqa: F401
from underlight.hub.call import Call
from underlight.hub.places import ForNow, Places
from underlight.machine import Computer
from underlight.models import model_list as lists
from underlight.models import fetch as fetching
from underlight.models import as_comfy_names, check_model_files, choosing, first_start, folders, half_there, missing, names_in_comfy, ready, suits, told_part, why
from underlight.models.breaking_server import BreakingServer

BODY = random.Random(7).randbytes(3_000_000)
KINDS = ("vae", "loras", "diffusion_models")


class Bench(unittest.TestCase):
    """A ComfyUI folder of its own, a list with one small model, and a computer that never changes."""

    def setUp(self):
        self.server = BreakingServer(BODY)
        self.addCleanup(self.server.close)
        room = ForNow()
        self.addCleanup(room.cleanup)
        self.top = Path(room.name)
        self.models = self.top / "comfy" / "models"
        self.freed = []
        comfy = SimpleNamespace(post=lambda path, body: self.freed.append(path))
        self.places = Places(self.top, self.top / "comfy", self.top / "user", self.top, self.top, {kind: (self.models / kind,) for kind in KINDS})
        self.call = Call("en", "page", self.places, comfy)
        self.elsewhere: list[Path] = []
        self.downloads = self.top / "Downloads"
        for patch in (
            mock.patch.object(folders, "model_folders", lambda: self.elsewhere),
            mock.patch.object(folders, "downloads_folder", lambda: self.downloads),
            mock.patch.object(choosing, "computer", lambda: self.computer),
            mock.patch.dict(nearest._known, clear=True),
            mock.patch.dict(nearest.NUMBERS, pauses=[0.01], silence=5),  # a busy computer answers late
            mock.patch.object(ready, "SPARE", 0),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.computer = Computer("a card", 16, 32)
        language = mock.patch("underlight.hub.settings.language", lambda call: "en")
        language.start()
        self.addCleanup(language.stop)

    def listing(self, *ways: str, **more):
        file = {"id": "file", "folder": "vae", "name": "small.safetensors", "bytes": len(BODY), "sha256": self.server.sha256,
                "sources": [{"host": way, "url": self.server.link(way)} for way in ways], **more}
        self.use([file], [self.bundle("small", "file")])
        return file

    def bundle(self, id, *files, **more):
        return {"id": id, "name": id, "jobs": ["draw"], "offer": "yes", "terms": "mit", "needs": {"card_gb": 8, "memory_gb": 16, "easy_memory_gb": 16}, "files": list(files), **more}

    def use(self, files, bundles, styles=()):
        path = self.top / "list.json"
        path.write_text(json.dumps({"files": files, "bundles": bundles, "styles": [*styles], "terms": [{"id": "mit", "url": "https://x"}]}), "utf-8")
        patch = mock.patch.object(lists, "LIST", path)
        patch.start()
        lists.catalogue.cache_clear()
        self.addCleanup(lists.catalogue.cache_clear)
        self.addCleanup(patch.stop)

    @property
    def target(self):
        return self.models / "vae" / "small.safetensors"

    def do(self, name, door="page", **given):
        return operations.run(name, given, Call("en", door, self.places, self.call.comfy))

    def get(self, model="small"):
        answer = self.do("get_ready", model=model)
        self.assertTrue(answer["ok"], answer)
        return tasks.wait(answer["result"]["task"], 30) if "task" in answer["result"] else None

    def assertHere(self):
        self.assertEqual(hashlib.sha256(self.target.read_bytes()).hexdigest(), self.server.sha256)
        self.assertEqual(missing(self.call, "small"), [])


class Downloads(Bench):
    def test_goes_on_where_it_broke_off(self):
        self.listing("breaks")
        self.assertEqual(self.get().state, "done")
        self.assertHere()
        third = len(BODY) // 3
        self.assertEqual([line for line in self.server.log if "from" in line], ["breaks from 0", f"breaks from {third}", f"breaks from {2 * third}"])

    def test_a_large_download_teaches_how_long_the_next_one_takes_here(self):
        self.assertEqual(ready.told_download(self.call, 13 * 10**9), "13 GB")
        self.listing("good")
        self.get()
        self.assertEqual(ready.told_download(self.call, 13 * 10**9), "13 GB", "a small file says nothing about it")
        ready._remember_speed(self.call, 60 * 10**6, 6)
        self.assertEqual(texts.worded("en", ready.told_download(self.call, 12 * 10**9)), "12 GB, about 20 min here")

    def test_only_what_came_over_the_line_says_how_fast_it_is(self):
        self.listing("good")
        self.target.parent.mkdir(parents=True)
        nearest.part_of(self.target).write_bytes(BODY[:-1000])
        with mock.patch.object(ready, "_remember_speed") as told:
            self.get()
            self.assertEqual([each.args[1] for each in told.call_args_list], [1000], "the rest was here before")
            self.target.rename(self.target.with_name("small (1).safetensors"))
            self.get()
            self.assertEqual(told.call_count, 1, "a file the person laid there was only read")
        self.assertHere()

    def test_a_part_that_continues_wrongly_is_not_trusted(self):
        self.listing("elsewhere", "good")
        self.target.parent.mkdir(parents=True)
        nearest.part_of(self.target).write_bytes(BODY[:1000])
        self.assertEqual(self.get().state, "done")
        self.assertHere()
        self.assertEqual(self.server.log, ["elsewhere from 1000", "good from 1000"])

    def test_starts_over_when_the_source_cannot_resume(self):
        self.listing("no_resume")
        self.assertEqual(self.get().state, "done")
        self.assertHere()

    def test_second_source_takes_over(self):
        for bad in ("gone", "login", "wrong_bytes", "another_file", "always_breaks", "falls_silent", "longer", "wrong_then_breaks", "elsewhere"):
            with self.subTest(bad), mock.patch.dict(nearest.NUMBERS, silence=3 if bad == "falls_silent" else 15):
                self.listing(bad, "good")
                self.target.parent.mkdir(parents=True, exist_ok=True)
                self.target.unlink(missing_ok=True)
                task = self.get()
                self.assertEqual((task.state, task.trouble), ("done", None))
                self.assertHere()

    def test_wrong_bytes_are_never_kept(self):
        self.listing("wrong_bytes")
        task = self.get()
        self.assertEqual((task.state, task.trouble["code"]), ("failed", "download_damaged"))
        self.assertFalse(self.target.exists())
        self.assertEqual(nearest.part_of(self.target).stat().st_size, 0)

    def test_what_arrived_is_kept_and_used_after_a_restart(self):
        self.listing("always_breaks")
        task = self.get()
        self.assertEqual(task.trouble["code"], "download_stopped")
        self.assertEqual(task.trouble["repairs"][0]["with"], {"model": "small"})
        kept = nearest.part_of(self.target).stat().st_size
        self.assertGreater(kept, 0)
        self.server.log.clear()
        self.listing("good")
        self.assertEqual(self.get().state, "done")
        self.assertEqual(self.server.log, [f"good from {kept}"])
        self.assertHere()

    def test_a_download_that_ended_with_comfyui_is_offered_again(self):
        self.listing("always_breaks")
        self.get()
        self.assertEqual(ready.broken_off(self.call), [], "the task itself still tells it")
        with mock.patch.object(tasks, "_tasks", {}), mock.patch.object(ready, "_going", {}):  # ComfyUI was started again
            left = ready.broken_off(self.call)[0]
            self.assertEqual((left.state, left.trouble["repairs"][0]["do"], left.trouble["repairs"][0]["with"]), ("failed", "get_ready", {"model": "small"}))
            self.assertEqual(left.done, nearest.part_of(self.target).stat().st_size)
            self.listing("good")
            with mock.patch.object(ready._Pace, "at", autospec=True, return_value=0.0) as pace:
                self.get()
            self.assertEqual(pace.call_args_list[0].args[1], left.done, "what was here already is not taken for speed")
        with mock.patch.object(tasks, "_tasks", {}):
            self.assertEqual(ready.broken_off(self.call), [])

    def test_one_that_ended_with_comfyui_still_offers_the_other_source(self):
        file = self.listing("always_breaks")
        self.use([file, {**file, "id": "plain", "name": "plain.safetensors"}], [self.bundle("small", "file", instead="plain"), self.bundle("plain", "plain")])
        self.get()
        with mock.patch.object(tasks, "_tasks", {}), mock.patch.object(ready, "_going", {}):
            ways = ready.broken_off(self.call)[0].trouble["repairs"]
        self.assertEqual([(way["do"], way["with"]) for way in ways], [("get_ready", {"model": "small"}), ("get_instead", {"model": "small"})])

    def test_one_file_is_never_downloaded_twice_at_once(self):
        file = self.listing("good")
        self.use([file], [self.bundle("small", "file"), self.bundle("other", "file")])
        self.server.gate.clear()
        nearest.NUMBERS["silence"] = 10
        first, again, other = (self.do("get_ready", model=name)["result"]["task"] for name in ("small", "small", "other"))
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)
        time.sleep(0.5)
        self.server.gate.set()
        self.assertEqual({tasks.wait(first, 20).state, tasks.wait(other, 20).state}, {"done"})
        self.assertEqual((self.server.open_most, self.server.log), (1, ["good from 0"]))

    def test_another_program_waits_for_the_part(self):
        self.listing("good")
        self.target.parent.mkdir(parents=True)
        with nearest.held(nearest.part_of(self.target), lambda: None):
            answer = self.do("get_ready", model="small")
            self.assertEqual(tasks.wait(answer["result"]["task"], 1).state, "running")
            self.assertEqual(self.server.log, [])
        self.assertEqual(tasks.wait(answer["result"]["task"], 20).state, "done")

    def test_stop_keeps_the_part(self):
        self.listing("good")
        self.server.gate.clear()
        task = self.do("get_ready", model="small")["result"]["task"]
        time.sleep(0.3)
        tasks.stop(task)
        self.server.gate.set()
        self.assertEqual(tasks.wait(task, 10).state, "stopped")
        self.assertFalse(self.target.exists())

    def test_full_disk_is_seen_before_it_starts(self):
        self.listing("good")
        with mock.patch.object(ready, "free", lambda folder: 1_000_000):
            answer = self.do("get_ready", model="small")
        self.assertEqual(answer["trouble"]["code"], "model_needs_room")
        self.assertEqual(self.server.log, [])
        self.assertIn("3 MB", answer["trouble"]["say"])

    def test_the_room_a_running_download_still_needs_is_not_promised_to_another(self):
        file = self.listing("good")
        self.use([file, {**file, "id": "second", "name": "second.safetensors"}], [self.bundle("small", "file"), self.bundle("same", "file"), self.bundle("larger", "second")])
        self.server.gate.clear()
        nearest.NUMBERS["silence"] = 10
        with mock.patch.object(ready, "free", lambda folder: 5_000_000):
            going = [self.do("get_ready", model=name)["result"]["task"] for name in ("small", "same")]
            answer = self.do("get_ready", model="larger")
        self.server.gate.set()
        self.assertEqual({tasks.wait(task, 20).state for task in going}, {"done"})
        self.assertFalse(answer["ok"], answer)
        self.assertEqual(answer["trouble"]["facts"], {"name": "larger", "needed": "3 MB", "free": "5 MB", "coming": "3 MB", "folder": ready.shown(self.target.parent)})
        with mock.patch.object(ready, "free", lambda folder: 5_000_000):
            self.assertEqual(self.get("larger").state, "done")

    def test_after_making_room_it_goes_on_with_the_model_that_was_asked_for(self):
        file = self.listing("good")
        self.use([file, {**file, "id": "second", "name": "second.safetensors"}], [self.bundle("small", "file"), self.bundle("larger", "file", "second")])
        with mock.patch.object(ready, "free", lambda folder: 1_000_000):
            before = self.do("get_ready", model="larger")["trouble"]
        with mock.patch.object(ready, "fetch", side_effect=OSError(errno.ENOSPC, "no room")):
            during = self.get("larger").trouble
        for told in before, during:
            self.assertEqual((told["code"], told["repairs"][0]["with"]), ("model_needs_room", {"model": "larger"}))

    def test_a_damaged_file_is_put_aside_and_replaced(self):
        self.listing("good")
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(BODY[:1000])
        self.assertEqual(len(missing(self.call, "small")), 1)
        self.assertEqual(self.get().state, "done")
        self.assertHere()
        self.assertEqual(self.freed, ["/free"])
        self.assertEqual((self.target.parent / "small.safetensors.damaged").stat().st_size, 1000)

    def test_a_file_that_broke_off_is_told_from_one_that_never_came(self):
        self.listing("good")
        self.assertIsNone(half_there(self.call, "small"))
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(BODY[:1_410_000])
        self.assertEqual(half_there(self.call, "small"), (1_410_000, 3_000_000))
        header = json.dumps({"a": {"dtype": "U8", "shape": [4], "data_offsets": [0, 4]}}).encode()
        self.target.write_bytes(len(header).to_bytes(8, "little") + header + b"abcd")
        self.assertIsNone(half_there(self.call, "small"), "a whole file of another version under the same name")
        self.target.write_bytes(BODY)
        self.assertIsNone(half_there(self.call, "small"))

    def test_the_two_sizes_of_a_broken_download_can_be_told_apart(self):
        for came, whole, told in (
            (13_931_621, 29_641_748, ("14 MB", "30 MB")),
            (29_640_000, 29_641_748, ("29.640 MB", "29.642 MB")),
            (870_000_000, 8_320_000_000, ("0.9 GB", "8.3 GB")),
            (8_310_000_000, 8_320_000_000, ("8.31 GB", "8.32 GB")),
            (400, 9_000, ("0 KB", "9 KB")),
        ):
            self.assertEqual(tuple(told_part(came, whole).values()), told)

    def test_only_the_newest_damaged_file_stays_and_is_named(self):
        self.listing("good")
        self.target.parent.mkdir(parents=True)
        for size in 1000, 1001, 1002:
            self.target.write_bytes(BODY[:size])
            task = self.get()
        (kept,) = [path for path in self.target.parent.iterdir() if "damaged" in path.name]
        self.assertEqual(kept.stat().st_size, 1002)
        self.assertIn(kept.name, task.result["say"])
        told = ready.kept.told(self.call, ready.files("small"))
        self.assertTrue(kept.name in told and str(self.target.parent.name) in told, told)
        away = self.do("list_put_away")["result"]["items"]
        self.assertEqual([one["bytes"] for one in away], [1001, 1000])
        self.assertEqual({path.stat().st_size for path in (self.models / "_put_away" / "vae").iterdir()}, {1000, 1001})
        self.assertTrue(self.do("use_thing", id=away[0]["id"], do="bring_back")["ok"])


class Instead(Bench):
    """One source is not open everywhere, so a model from there names another that does the same work."""

    def setUp(self):
        super().setUp()
        self.file("fast", "always_breaks")

    def file(self, id, way):
        known = getattr(self, "known", {})
        self.known = {**known, id: {"id": id, "folder": "vae", "name": f"{id}.safetensors", "bytes": len(BODY), "sha256": self.server.sha256, "sources": [{"host": way, "url": self.server.link(way)}]}}
        known = {"plain": {**self.known[id], "id": "plain", "name": "plain.safetensors", "sources": [{"host": "good", "url": self.server.link("good")}]}, **self.known}
        self.use([*known.values()], [self.bundle("fast", "fast", instead="plain"), self.bundle("plain", "plain")])

    def chosen(self):
        return suits(self.call, [SimpleNamespace(model=model, smallest_card=8) for model in ("fast", "plain")]).model

    def test_the_other_one_stands_in_until_the_first_arrives(self):
        for start in ({"do": "start_setup", "base": "fast"}, {"do": "get_ready", "model": "fast"}):
            answer = self.do(start.pop("do"), **start)
            stuck = tasks.wait(answer["result"]["task"], 30)
            self.assertEqual((stuck.state, stuck.trouble["code"]), ("failed", "download_stopped"))
            self.assertEqual([(way["do"], way["with"]) for way in stuck.trouble["repairs"]], [("get_ready", {"model": "fast"}), ("get_instead", {"model": "fast"})])
        self.assertEqual(ready.unfinished(self.call), ["fast"])
        came = self.do("get_instead", model="fast")
        self.assertEqual(tasks.wait(came["result"]["task"], 30).state, "done")
        self.assertEqual((self.chosen(), choosing.standing_in(self.call, "fast"), ready.unfinished(self.call)), ("plain", "plain", []))
        self.file("fast", "good")
        self.get("fast")
        self.assertEqual((self.chosen(), choosing.standing_in(self.call, "fast")), ("fast", ""))

    def test_a_style_that_only_the_closed_place_has_is_left_out_and_named(self):
        def style(name, way):
            return {"id": name, "folder": "loras", "name": f"{name}.safetensors", "bytes": len(BODY), "sha256": self.server.sha256, "sources": [{"host": way, "url": self.server.link(way)}]}

        shared = style("reader", "good")
        fast, plain = self.known["fast"], {**self.known["fast"], "id": "plain", "name": "plain.safetensors", "sources": [{"host": "good", "url": self.server.link("good")}]}
        styles = [{"id": name, "name": name, "base": "kin", "likes": [], "terms": "mit", "words": "", "strength": 1, "files": [name]} for name in ("closed", "open")]
        self.use([fast, plain, shared, style("closed", "always_breaks"), style("open", "good")], [self.bundle("fast", "fast", "reader", instead="plain", family="kin"), self.bundle("plain", "plain", "reader", family="kin")], styles)
        tasks.wait(self.do("start_setup", base="fast", styles=["closed", "open"])["result"]["task"], 30)
        with mock.patch.object(ready.events, "tell") as told:
            came = self.do("get_instead", model="fast")["result"]
            self.assertEqual((tasks.wait(came["task"], 30).state, came["left_out"]), ("done", ["closed"]))
        said, = [call.kwargs["trouble"] for call in told.call_args_list if call.args == ("trouble",)]
        self.assertTrue(said["code"] == "styles_left_out" and said["say"].startswith("closed:"), said)
        self.assertEqual((ready.unfinished(self.call), len(missing(self.call, "open")), len(missing(self.call, "closed"))), ([], 0, 1))

    def test_the_person_is_asked_about_the_one_that_comes(self):
        question = self.do("get_instead", door="chat", model="fast")["result"]["question"]
        self.assertTrue("plain" in question and "3 MB" in question, question)
        self.assertEqual(self.do("get_instead", model="plain")["trouble"]["code"], "nothing_instead")


class Asking(Bench):
    def test_the_person_reads_name_size_space_and_folder(self):
        self.listing("good")
        answer = self.do("get_ready", door="chat", model="small")
        question = answer["result"]["question"]
        for fact in ("small", "3 MB", "GB are free", "vae", "You may sell"):
            self.assertIn(fact, question)
        self.assertEqual(self.server.log, [])
        self.assertEqual(requests.read(answer["result"]["asked"]).given, {"model": "small"})

    def test_the_question_speaks_the_persons_language(self):
        with mock.patch.object(ready.settings, "language", lambda call: "zh-Hans"):
            asked = self.do("get_ready", door="chat", model="moss-gouache")["result"]
        self.assertTrue(asked["for_person"].startswith("要备好“Gouache”吗？"), "the name is the same everywhere, the rest is theirs: " + asked["for_person"])

    def test_what_this_computer_cannot_run_is_never_begun_without_a_word(self):
        for computer, said in ((Computer("", 0, 32), "This computer has none"), (Computer("a card", 6, 32), "This one has 6"), (Computer("a card", 16, 8), "This computer has 8")):
            for door in ("page", "chat"):
                with self.subTest(said, door=door):
                    self.listing("good")
                    self.computer = computer
                    asked = self.do("get_ready", door=door, model="small")["result"]
                    self.assertIn(said, asked.get("question", ""), asked)
                    self.assertIn("3 MB", asked["question"])
                    self.assertEqual(self.server.log, [])
        settled = self.do("answer_request", id=asked["asked"], yes=True)["result"]["request"]
        self.assertEqual(tasks.wait(settled["answer"]["result"]["task"], 30).state, "done")
        self.assertHere()

    def test_what_runs_begins_with_the_press_on_the_page_and_the_question_says_nothing_of_the_computer(self):
        self.listing("good")
        self.assertNotIn("Meant for", self.do("get_ready", door="chat", model="small")["result"]["question"])
        self.assertEqual(self.get().state, "done")

    def test_a_login_is_named_before_the_question(self):
        self.listing("good", login="https://example.org/model")
        for door in ("chat", "page"):
            answer = self.do("get_ready", door=door, model="small")
            self.assertEqual(answer["trouble"]["code"], "login_needed")
            self.assertIn("https://example.org/model", answer["trouble"]["say"])
        self.downloads.mkdir()
        (self.downloads / "small (1).safetensors").write_bytes(BODY)
        self.assertEqual(self.get().state, "done")
        self.assertHere()
        self.assertEqual(self.server.log, [])

    def test_nothing_is_asked_when_all_is_here(self):
        self.listing("good")
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(BODY)
        self.assertTrue(self.do("get_ready", door="chat", model="small")["result"]["ready"])

    def test_without_a_model_it_lists_them(self):
        operations_answer = self.do("get_ready", door="chat")
        self.assertIn("moss", [m["id"] for m in operations_answer["result"]["models"]])
        self.assertNotIn("minimax-h3", [m["id"] for m in operations_answer["result"]["models"]])

    def test_unknown_name(self):
        self.assertEqual(self.do("get_ready", door="chat", model="mos")["trouble"]["facts"]["nearest"].split(", ")[0], "moss")


class OtherComfyUI(Bench):
    def setUp(self):
        super().setUp()
        other = self.top / "another" / "models"
        (other / "VAE").mkdir(parents=True)
        self.theirs = other / "VAE" / "renamed.safetensors"
        self.elsewhere = [other]

    def test_its_file_is_used_and_nothing_downloaded(self):
        self.listing("good")
        self.theirs.write_bytes(BODY)
        question = self.do("get_ready", door="chat", model="small")["result"]["question"]
        self.assertIn("Nothing to download: its 3 MB are already on this computer.", question)
        self.assertEqual(self.get().state, "done")
        self.assertHere()
        self.assertEqual(self.server.log, [])
        self.assertTrue(os.path.samefile(self.theirs, self.target))

    def test_where_it_has_only_a_link_the_file_itself_is_taken(self):
        self.listing("good")
        kept = self.top / "another" / "kept" / "real.safetensors"
        kept.parent.mkdir()
        kept.write_bytes(BODY)
        try:
            self.theirs.symlink_to(os.path.join("..", "..", "kept", kept.name))
        except OSError:
            self.skipTest("this computer lets nobody make a link")
        self.assertEqual((self.get().state, missing(self.call, "small")), ("done", []))
        self.assertHere()
        self.assertTrue(os.path.samefile(kept, self.target))

    def test_what_cannot_be_read_among_the_downloads_is_passed_over(self):
        self.listing("good")
        self.downloads.mkdir()
        (self.downloads / "small (1).safetensors").write_bytes(BODY)
        self.assertEqual(ready.size_to_fetch(self.call, "small"), "")
        try:
            (self.downloads / "itself").symlink_to("itself")
        except OSError:
            self.skipTest("this computer lets nobody make a link")
        self.assertEqual(ready.size_to_fetch(self.call, "small"), "")

    def test_two_files_of_one_size_are_told_apart_by_their_names(self):
        self.use([{"id": which, "folder": "vae", "name": f"{which}.safetensors", "bytes": len(BODY), "sha256": self.server.sha256, "sources": []} for which in ("high", "low")], [self.bundle("pair", "high", "low"), self.bundle("one", "low")])
        self.theirs.write_bytes(BODY)
        self.assertEqual(self.do("what_is_missing", model="pair")["result"]["bytes"], 2 * len(BODY))
        for which in ("High", "low"):
            self.theirs.with_name(f"{which}.safetensors").write_bytes(BODY)
        self.assertEqual(self.do("what_is_missing", model="pair")["result"]["bytes"], 0)
        self.assertEqual(folders.to_fetch(self.call, ["pair", "one"], folders.index(self.call, {"vae"})), {"pair": 0, "one": 0})

    def test_is_copied_from_another_drive(self):
        self.listing("good")
        self.theirs.write_bytes(BODY)
        with mock.patch.object(os, "link", side_effect=OSError):
            self.assertEqual(self.get().state, "done")
        self.assertHere()
        self.assertFalse(os.path.samefile(self.theirs, self.target))

    def test_same_size_but_another_file_ends_in_a_question_before_anything_is_downloaded(self):
        self.listing("good")
        self.theirs.write_bytes(bytes(len(BODY)))
        told = self.get().trouble
        self.assertEqual((told["code"], told["repairs"][0]["do"], self.server.log), ("another_file_there", "get_ready", []))
        for part in (self.theirs.name, "3 MB"):
            self.assertIn(part, told["say"])
        self.assertIn("3 MB", self.do("get_ready", door="chat", model="small")["result"]["question"])
        self.assertNotIn("Nothing to download", self.do("get_ready", door="chat", model="small")["result"]["question"])
        self.assertEqual(self.get().state, "done", "whoever says yes gets it")
        self.assertHere()
        self.assertTrue(self.theirs.exists())

    def test_the_right_one_behind_a_wrong_one_is_found(self):
        self.listing("good")
        self.theirs.write_bytes(bytes(len(BODY)))
        self.theirs.with_name("the right one.safetensors").write_bytes(BODY)
        self.assertEqual(self.get().state, "done")
        self.assertEqual(self.server.log, [])


class HowLong(unittest.TestCase):
    def test_a_slow_connection_does_not_become_days(self):
        clock = [100.0]
        with mock.patch.object(ready.time, "monotonic", lambda: clock[0]):
            pace = ready._Pace()
            self.assertEqual(pace.at(0), 0)
            clock[0] += 8  # the server takes its time to answer
            self.assertEqual(pace.at(0), 0)
            clock[0] += 0.1
            self.assertEqual(pace.at(1000), 0)
            clock[0] += 3.9
            self.assertAlmostEqual(pace.at(20_000_000), 5_000_000, delta=100_000)


class Folders(Bench):
    def test_new_files_go_beside_the_persons_models(self):
        first, theirs = self.top / "c" / "models", self.top / "e" / "models"
        (theirs / "checkpoints").mkdir(parents=True)
        (theirs / "checkpoints" / "large.safetensors").write_bytes(bytes(5000))
        (first / "loras").mkdir(parents=True)
        (first / "loras" / "one.safetensors").write_bytes(bytes(100))
        self.places.models.clear()
        self.places.models.update({kind: (first / kind, theirs / kind) for kind in ("loras", "checkpoints", "vae")})
        self.assertEqual(folders.home(self.call, "loras"), theirs / "loras")

    def test_an_empty_comfyui_uses_the_folder_of_that_name(self):
        self.places.models["diffusion_models"] = (self.models / "unet", self.models / "diffusion_models")
        self.assertEqual(folders.home(self.call, "diffusion_models"), self.models / "diffusion_models")

    def test_a_file_in_a_subfolder_is_found_with_its_listed_name(self):
        self.listing("good")
        (self.models / "vae" / "mine").mkdir(parents=True)
        (self.models / "vae" / "mine" / "small.safetensors").write_bytes(BODY)
        self.assertEqual(missing(self.call, "small"), [])
        self.assertEqual(names_in_comfy(self.call, "small"), {"small.safetensors": os.path.join("mine", "small.safetensors")})
        graph = {"vae": {"class_type": "VAELoader", "inputs": {"vae_name": "small.safetensors", "from": ["model", 0]}}}
        self.assertEqual(as_comfy_names(self.call, "small", graph)["vae"]["inputs"], {"vae_name": os.path.join("mine", "small.safetensors"), "from": ["model", 0]})
        self.assertEqual(as_comfy_names(self.call, "", graph), graph)

    def test_a_file_of_another_kind_does_not_count(self):
        self.listing("good")
        (self.models / "loras").mkdir(parents=True)
        (self.models / "loras" / "small.safetensors").write_bytes(BODY)
        self.assertEqual(len(missing(self.call, "small")), 1)


class OneLine(Bench):
    def test_one_model_with_several_tasks_is_one_entry(self):
        told = {model["id"]: model for model in self.do("list_models")["result"]["models"]}
        self.assertEqual({name: model["with"] for name, model in told.items() if "with" in model}, {"into-layers": "circle-it", "redraw-faces": "circle-it", "enlarge": "clear-faces"})
        self.assertNotIn("with", told["moss-to-train"], "the same name on another file")


class Choosing(Bench):
    CHOICES = [SimpleNamespace(model=m, smallest_card=8) for m in ("anima-turbo", "moss", "krea2-turbo")]

    def here(self, *models):
        data = json.loads(lists.LIST.read_text("utf-8"))
        self.use([{**file, "bytes": 10} for file in data["files"]], data["bundles"])
        for file in (file for model in models for file in lists.files(model)):
            folder = self.models / file["folder"]
            self.places.models[file["folder"]] = (folder,)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / file["name"]).write_bytes(bytes(10))

    def test_the_first_that_fits(self):
        self.assertEqual(suits(self.call, self.CHOICES).model, "anima-turbo")
        self.assertEqual(suits(self.call, self.CHOICES[::-1]).model, "krea2-turbo")
        self.computer = Computer("a card", 8, 16)
        self.assertEqual(suits(self.call, self.CHOICES[::-1]).model, "anima-turbo")
        self.assertIn("too large", why(self.call, self.CHOICES[::-1]))

    def test_what_is_here_comes_first_and_the_persons_choice_before_all(self):
        self.here("moss")
        self.assertEqual(suits(self.call, self.CHOICES).model, "moss")
        self.assertIn("already on this computer", why(self.call, self.CHOICES))
        with mock.patch.object(choosing, "chosen_base", lambda call: "krea2-turbo"):
            self.assertEqual(suits(self.call, self.CHOICES).model, "krea2-turbo")
            self.assertIn("you chose it", why(self.call, self.CHOICES))

    def test_the_better_but_larger_one_draws_for_whoever_has_it(self):
        choices = [self.CHOICES[0], SimpleNamespace(model="moss", smallest_card=8, when_here=True)]
        self.assertEqual(suits(self.call, choices).model, "anima-turbo")
        self.here("anima-turbo", "moss")
        self.assertEqual(suits(self.call, choices).model, "moss")
        self.assertEqual(suits(self.call, self.CHOICES).model, "anima-turbo")
        self.computer = Computer("a card", 16, 16)
        self.assertEqual(suits(self.call, choices).model, "anima-turbo", "its memory is tight")

    def test_who_has_the_painter_of_one_of_two_twins_is_not_made_to_load_the_other(self):
        for twins in (("moss-turbo-stage", "moss-stage"), ("wan22-from-words", "wan22-from-words-base")):
            choices = [SimpleNamespace(model=model, smallest_card=8) for model in twins]
            for here, wanted in (("anima-turbo", twins[0]), ("moss", twins[1]), ("moss-turbo", twins[0])):
                with self.subTest(here, twins=twins):
                    self.models = self.top / twins[0] / here
                    self.places.models.clear()
                    self.here(here)
                    self.assertEqual(([one.model for one in choosing.offered(self.call, choices)], suits(self.call, choices).model), ([wanted], wanted))

    def test_a_card_that_cannot_be_read_and_a_card_without_models(self):
        self.computer = Computer()
        self.assertEqual(suits(self.call, self.CHOICES).model, "anima-turbo")
        blank = SimpleNamespace(model="", smallest_card=0)
        self.assertIs(suits(self.call, [blank]), blank)
        self.assertIs(suits(self.call, [blank, *self.CHOICES]), blank, "a card that can begin without a model asks for none")
        self.assertEqual(why(self.call, [blank]), "")


class FirstStart(Bench):
    def setUp(self):
        super().setUp()
        for file in lists.catalogue()["files"].values():
            self.places.models[file["folder"]] = (self.models / file["folder"],)
        for name in ("free",):
            for part in (ready, first_start):
                patch = mock.patch.object(part, name, lambda folder: self.space)
                patch.start()
                self.addCleanup(patch.stop)
        self.space = 500 * 10**9

    def proposed(self, likes, card, memory):
        self.computer = Computer("a card", card, memory)
        answer = self.do("propose_setup", likes=likes)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def test_follows_the_pictures_and_the_computer(self):
        photo, paint = ["photograph", "photograph", "material"], ["painterly", "watercolour"]
        for likes, card, memory, base in (
            (["drawing", "ink"], 8, 16, "anima-turbo"), (["drawing", "ink"], 16, 32, "anima-turbo"),
            (photo, 8, 32, "krea2-turbo"), (photo, 12, 16, "moss-turbo"), (photo, 16, 47, "krea2-turbo"),
            (paint, 12, 32, "moss-turbo"), (paint, 8, 16, "anima-turbo"), ([], 8, 16, "anima-turbo"), (["not a word we know"], 8, 16, "anima-turbo"),
        ):
            with self.subTest(likes=likes, card=card, memory=memory):
                found = self.proposed(likes, card, memory)
                self.assertEqual(found["base"]["id"], base)
                self.assertIn(len(found["styles"]), (2, 3))
                self.assertTrue(found["base"]["why"] and all(style["why"] for style in found["styles"]))
                self.assertFalse(any("login" in style for style in found["styles"]))
                self.assertEqual(found["download_bytes"], found["base"]["bytes"] + sum(style["bytes"] for style in found["styles"]))

    def test_the_page_goes_on_with_all_that_was_agreed(self):
        with mock.patch.object(ready, "unfinished", lambda call: ["anima-turbo", "anima-spot-manga"]), mock.patch.object(ready, "begin", lambda call, wanted, left_out: asked.append(wanted)):
            asked = []
            for door, model in (("page", "anima-turbo"), ("page", "moss")):
                self.do("get_ready", door=door, model=model)
        self.assertEqual(asked, [["anima-turbo", "anima-spot-manga"], ["moss"]])

    def test_who_has_the_plain_moss_already_is_not_made_to_load_the_fast_one(self):
        for file in lists.files("moss"):
            # Windows writes every zero of a file that is made longer, which here would be twelve gigabytes.
            small = mock.patch.dict(file, bytes=10)
            small.start()
            self.addCleanup(small.stop)
            (self.models / file["folder"]).mkdir(parents=True, exist_ok=True)
            (self.models / file["folder"] / file["name"]).write_bytes(bytes(file["bytes"]))
        found = self.proposed(["painterly"], 16, 64)
        self.assertEqual((found["base"]["id"], found["base"]["bytes_to_download"]), ("moss", 0))
        self.assertIn("paintings", found["base"]["why"])

    def test_a_small_disk_gets_the_small_model(self):
        self.space = 10 * 10**9
        base = self.proposed(["painterly"], 16, 64)["base"]
        self.assertEqual(base["id"], "anima-turbo")
        self.assertIn("least space", base["why"])

    def test_a_computer_that_runs_none_is_told_so(self):
        for card, said in ((0, "has none"), (4, "This one has 4")):
            base = self.proposed(["painterly"], card, 16)["base"]
            self.assertFalse(base["runs"])
            self.assertIn(said, base["fits"])
        self.assertTrue(self.proposed(["painterly"], None, 16)["base"]["runs"])

    def test_what_another_comfyui_has_is_no_download(self):
        self.use([{"id": "file", "folder": "vae", "name": "a.safetensors", "bytes": len(BODY), "sha256": self.server.sha256, "sources": []}], [self.bundle("anima-turbo", "file"), self.bundle("moss", "file"), self.bundle("krea2-turbo", "file")])
        base = self.proposed([], 8, 16)["base"]
        self.assertEqual((base["bytes_to_download"], base["bytes_to_write"]), (len(BODY), len(BODY)))
        other = self.top / "another"
        other.mkdir()
        (other / "a.safetensors").write_bytes(BODY)
        self.elsewhere = [other]
        base = self.proposed([], 8, 16)["base"]
        self.assertEqual((base["bytes_to_download"], base["bytes_to_write"]), (0, 0))

    def test_a_style_of_another_model_is_refused(self):
        answer = self.do("start_setup", base="anima-turbo", styles=["moss-gouache"])
        self.assertEqual(answer["trouble"]["code"], "style_of_another_model")

    def test_base_arrives_first_in_one_task(self):
        sizes = {"base": BODY, "style": BODY}
        sources = [{"host": "good", "url": self.server.link("good")}]
        self.use(
            [{"id": id, "folder": "vae", "name": f"{id}.safetensors", "bytes": len(body), "sha256": self.server.sha256, "sources": sources} for id, body in sizes.items()],
            [self.bundle("moss-gouache", "style"), self.bundle("moss", "base", family="f")],
        )
        lists.catalogue()["styles"]["moss-gouache"] = {**lists.catalogue()["bundles"].pop("moss-gouache"), "base": "f"}
        seen, asked = [], threading.Event()
        self.addCleanup(asked.set)

        def fetch_once_asked(*given):
            asked.wait(20)
            return fetching.fetch(*given)

        telling = mock.patch.object(tasks.events, "tell", lambda kind, task=None, **more: seen.append(task) if kind == "task" else None)
        with telling, mock.patch.object(ready, "fetch", fetch_once_asked):
            answer = self.do("start_setup", base="moss", styles=["moss-gouache"])
            self.assertEqual(self.do("list_models")["result"]["unfinished"], ["moss", "moss-gouache"])
            asked.set()
            self.assertEqual(tasks.wait(answer["result"]["task"], 20).state, "done")
        files = [task["facts"]["file"] for task in seen if "file" in task["facts"]]
        self.assertEqual(list(dict.fromkeys(files)), ["base.safetensors", "style.safetensors"])
        self.assertIn(["moss"], [task["facts"].get("arrived") for task in seen])
        self.assertIn("Downloading moss", [task["facts"].get("doing") for task in seen])
        self.assertEqual(self.do("list_models")["result"]["unfinished"], [])


class Damage(Bench):
    def model(self, size=4000):
        header = json.dumps({"w": {"dtype": "U8", "shape": [size], "data_offsets": [0, size]}}).encode()
        return len(header).to_bytes(8, "little") + header + bytes(size)

    def found(self, **more):
        return {(d["file"], d["damage"], d["model"]) for d in check_model_files(self.call, **more)}

    def test_names_what_is_cut_short_or_changed(self):
        self.listing("good")
        loras = self.models / "loras"
        loras.mkdir(parents=True)
        self.target.parent.mkdir(parents=True)
        whole = self.model()
        (loras / "whole.safetensors").write_bytes(whole)
        (loras / "short.safetensors").write_bytes(whole[:-1])
        (loras / "empty.safetensors").write_bytes(b"")
        (loras / "page.safetensors").write_bytes(b"<!doctype html><html>not found</html>")
        (loras / "old.pth").write_bytes(b"PK\x03\x04 and then nothing")
        self.target.write_bytes(BODY[:-5])
        self.assertEqual(self.found(), {
            ("small.safetensors", "cut_short", "small"), ("short.safetensors", "cut_short", None), ("empty.safetensors", "cut_short", None),
            ("page.safetensors", "cut_short", None), ("old.pth", "cut_short", None),
        })

    def test_the_hash_only_when_asked(self):
        body = self.model(len(BODY))[: len(BODY)]
        file = self.listing("good", bytes=len(self.model()), sha256=hashlib.sha256(self.model()).hexdigest())
        self.target.parent.mkdir(parents=True)
        changed = bytearray(self.model())
        changed[-1] = 1
        self.target.write_bytes(changed)
        self.assertEqual(self.found(), set())
        self.assertEqual(self.found(hashes=True), {("small.safetensors", "wrong_hash", "small")})


if __name__ == "__main__":
    unittest.main()
