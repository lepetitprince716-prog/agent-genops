from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import random
import re
import threading
import time
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

from underlight.hub import nearest
from underlight.hub.places import ForNow
from underlight.models.breaking_server import BreakingServer
from underlight.models.model_list import catalogue, link

BODY = random.Random(11).randbytes(3_000_000)
SHA = hashlib.sha256(BODY).hexdigest()


SOON = mock.patch.dict(nearest.NUMBERS, listen=0.4)


class Places(unittest.TestCase):
    """Every way to misbehave is a host of its own, because what is remembered is remembered by host."""

    def setUp(self):
        room = ForNow()
        self.addCleanup(room.cleanup)
        self.target = Path(room.name) / "file.bin"
        self.servers: dict[str, BreakingServer] = {}
        self.notes: list[tuple[str, str]] = []
        self.seen: list[int] = []
        for patch in (mock.patch.dict(nearest._known, clear=True), mock.patch.dict(nearest._small, clear=True), mock.patch.dict(nearest._compared, clear=True), mock.patch.dict(nearest.NUMBERS, listen=30, hush=30, trial=3, decent=1_000_000, worth=0.1, silence=6, pauses=[0.01], again=30)):
            patch.start()
            self.addCleanup(patch.stop)

    def at(self, way, body=BODY):
        if way not in self.servers:
            self.servers[way] = BreakingServer(body)
            self.addCleanup(self.servers[way].close)
        return self.servers[way].link(way)

    def fetch(self, *ways, proof=SHA, size=len(BODY), body=BODY):
        nearest.fetch([self.at(way, body) for way in ways], self.target, size, proof, self.report, lambda *note: self.notes.append(note))

    def report(self, done, _doing):
        self.seen.append(done)
        if done > 50_000_000 or sum(len(server.log) for server in self.servers.values()) > 30:
            raise AssertionError("this would never end")

    @property
    def moves(self):
        return [host for key, host in self.notes if key == "hub.nearer"]

    def host(self, way):
        return f"127.0.0.1:{self.servers[way].server.server_port}"

    def log(self, way):
        return self.servers[way].log

    def assertRight(self):
        self.assertEqual(hashlib.sha256(self.target.read_bytes()).hexdigest(), SHA)

    @SOON
    def test_a_slow_place_is_left_and_what_it_gave_stays(self):
        self.fetch("crawls", "good")
        self.assertRight()
        self.assertEqual(self.moves, [self.host("good")])
        (asked,) = self.log("good")
        self.assertGreater(int(asked.rsplit(" ", 1)[1]), 0, "the rest was asked for, not the whole")
        self.assertEqual(self.seen, sorted(self.seen), "what is here never becomes less")

    @SOON
    def test_a_place_that_says_nothing_is_not_waited_for(self):
        with mock.patch.object(nearest._Load, "_lost") as lost:
            self.fetch("silent", "good")
        self.assertRight()
        lost.assert_not_called()

    def test_a_place_that_falls_silent_in_the_middle_is_left_while_its_line_is_open(self):
        with mock.patch.dict(nearest.NUMBERS, hush=2), mock.patch.object(nearest._Load, "_lost") as lost:
            self.fetch("falls_silent", "good")
        self.assertRight()
        lost.assert_not_called()
        self.assertEqual(self.log("good"), ["good from 1000"])

    @SOON
    def test_the_fastest_of_the_others_is_taken(self):
        self.fetch("silent", "crawls", "good")
        self.assertEqual(self.moves, [self.host("good")])

    def test_a_good_place_is_not_compared(self):
        self.fetch("good", "whole_again")
        self.assertRight()
        self.assertNotIn("whole_again", [way for way, server in self.servers.items() if server.log])

    @SOON
    def test_nothing_faster_leaves_the_first_in_peace(self):
        body = BODY[:60_000]
        self.fetch("crawls", "silent", body=body, size=len(body), proof=hashlib.sha256(body).hexdigest())
        self.assertEqual((self.moves, len(self.log("crawls"))), ([], 1))

    @mock.patch.dict(nearest.NUMBERS, listen=0.4, trial=0.5)
    def test_a_line_that_is_slow_everywhere_arrives_and_goes_on_the_next_day(self):
        body = BODY[:240_000]
        sha = hashlib.sha256(body).hexdigest()

        def stop_at(done, _doing):
            if nearest._compared and done > 8192:
                raise InterruptedError

        places = [self.at(way, body) for way in ("far", "far_too", "far_as_well")]
        with self.assertRaises(InterruptedError):
            nearest.fetch(places, self.target, len(body), sha, stop_at)
        here = nearest.part_of(self.target).stat().st_size
        with mock.patch.object(nearest, "_Line", side_effect=nearest._Line) as opened:
            nearest.fetch(places, self.target, len(body), sha, lambda done, doing: self.seen.append(done))
        self.assertEqual(self.target.read_bytes(), body)
        self.assertGreaterEqual(min(self.seen[1:]), here - 8192)
        self.assertEqual(opened.call_count, 1, "nobody was faster, so only one is asked again")

    def test_what_worked_comes_first_the_next_time_and_not_for_ever(self):
        self.fetch("gone", "good")
        self.target.unlink()
        self.fetch("gone", "good")
        self.assertEqual(len(self.log("gone")), 1)
        self.target.unlink()
        with mock.patch.dict(nearest.NUMBERS, remember=0):
            self.fetch("gone", "good")
        self.assertEqual(len(self.log("gone")), 2)

    def test_a_page_instead_of_the_file_is_noticed_at_its_first_bytes(self):
        for way in ("page", "login"):
            with self.subTest(way):
                self.fetch(way, "good")
                self.assertRight()
                self.assertEqual(len(self.log(way)), 1)
                self.target.unlink()
                nearest._known.clear()

    def test_one_wrong_byte_at_the_end_is_found_and_another_place_gives_the_whole(self):
        self.fetch("last_byte", "good")
        self.assertRight()
        self.assertEqual({*self.log("good")}, {"good from 0"})

    def test_wrong_bytes_of_one_place_in_the_middle_cost_nobody_the_file(self):
        nearest.part_of(self.target).write_bytes(bytes(1000))
        self.fetch("last_byte", "good")
        self.assertRight()

    def test_wrong_bytes_everywhere_are_not_kept(self):
        with self.assertRaises(nearest.Stopped) as raised:
            self.fetch("wrong_bytes", "last_byte")
        self.assertTrue(raised.exception.damaged)
        self.assertEqual((self.target.exists(), nearest.part_of(self.target).stat().st_size), (False, 0))

    def test_a_place_that_always_begins_again_is_an_end(self):
        body = BODY * 5
        with self.assertRaises(nearest.Stopped) as raised:
            self.fetch("whole_breaks", body=body, size=len(body), proof=hashlib.sha256(body).hexdigest())
        self.assertEqual((len([line for line in self.log("whole_breaks") if "from" in line]), raised.exception.done), (nearest.NUMBERS["tries"], len(body) * 99 // 100))

    @SOON
    def test_after_wrong_bytes_who_gave_none_of_them_is_asked_first(self):
        begin, begun = nearest._Load._begin, []
        with mock.patch.object(nearest._Load, "_begin", lambda load, line: (begun.append(line.address), begin(load, line))[1]):
            self.fetch("crawls", "last_byte", "late")
        self.assertRight()
        self.assertEqual(begun[:3], [self.at("crawls"), self.at("last_byte"), self.at("late")])
        self.assertIn(("hub.again", ""), self.notes, "why the number begins at nothing again is said")

    @SOON
    def test_after_wrong_bytes_the_whole_comes_from_one_place_and_still_the_fastest(self):
        nearest.part_of(self.target).write_bytes(bytes(1000))
        with mock.patch.object(nearest._Load, "_gives_way", return_value=False):
            self.fetch("crawls", "far", "good")
        self.assertRight()
        self.assertEqual(self.log("good")[-1], "good from 0")
        self.assertEqual(len(self.log("crawls")), 2)

    def test_who_gave_wrong_bytes_is_left_alone_with_the_next_file(self):
        self.fetch("last_byte", "good")
        self.target.unlink()
        self.fetch("last_byte", "good")
        self.assertEqual(len(self.log("last_byte")), 1)
        self.target.unlink()
        with SOON, mock.patch.dict(nearest.NUMBERS, trial=0.3), self.assertRaises(InterruptedError):
            nearest.fetch([self.at("last_byte"), self.at("crawls")], self.target, len(BODY), SHA, self.until_compared)
        self.assertEqual(len(self.log("last_byte")), 1, "also when the other is slow")
        nearest.part_of(self.target).unlink()
        with self.assertRaises(nearest.Stopped):
            self.fetch("last_byte", "gone")
        self.assertEqual(len(self.log("last_byte")), 2, "but not when nobody else has it")

    def until_compared(self, done, _doing):
        if done > 60_000:
            raise InterruptedError

    def test_a_few_words_instead_of_the_file_never_become_its_beginning(self):
        self.fetch("quota", "good")
        self.assertRight()
        self.assertEqual({*self.log("good")}, {"good from 0"})
        self.target.unlink()
        with self.assertRaises(nearest.Stopped) as raised:
            self.fetch("quota")
        self.assertEqual(raised.exception.done, 0)

    def test_of_a_line_that_began_earlier_only_the_new_bytes_are_kept(self):
        part = open(self.target, "w+b")
        self.addCleanup(part.close)
        part.write(BODY[:10])
        part.flush()
        load = nearest._Load(["a"], part, 20, lambda *_: None, lambda *_: None)
        load.line = mock.Mock(address="a", at=6, got=0)
        load.mark = (time.monotonic(), 0)
        load._keep(BODY[6:9])
        load._keep(BODY[9:14])
        part.seek(0)
        self.assertEqual((load.done, part.read(), load.line.at), (14, BODY[:14], 14))

    def test_a_circle_and_a_dead_end_are_an_end(self):
        with self.assertRaises(nearest.Stopped) as raised:
            self.fetch("circle", "gone", "another_file")
        self.assertFalse(raised.exception.damaged)

    def test_a_place_that_sends_the_whole_again_loses_nothing(self):
        nearest.part_of(self.target).write_bytes(BODY[:1_000_000])
        self.fetch("whole_again")
        self.assertRight()
        self.assertGreaterEqual(min(self.seen[1:]), 1_000_000)

    def test_a_crawling_only_place_is_an_end_and_not_a_wait_for_ever(self):
        with mock.patch.dict(nearest.NUMBERS, crawl=1_000_000, crawl_for=0.2), self.assertRaises(nearest.Stopped):
            self.fetch("crawls")
        self.assertGreater(nearest.part_of(self.target).stat().st_size, 0)

    def test_a_file_the_person_laid_there_is_taken_under_any_name(self):
        (self.target.parent / "file (1).bin").write_bytes(BODY)
        (self.target.parent / "other.bin").write_bytes(bytes(len(BODY)))
        self.fetch("good")
        self.assertRight()
        self.assertEqual(self.log("good"), [])
        self.assertFalse(nearest.part_of(self.target).exists())

    def test_a_file_beside_it_that_cannot_be_read_is_no_reason_to_stop(self):
        beside = self.target.with_name("still arriving.xltd")
        beside.write_bytes(bytes(len(BODY)))
        real = nearest.hash_of

        def refusing(path, *more):
            if path == beside:
                raise PermissionError(13, "in use", str(path))
            return real(path, *more)

        with mock.patch.object(nearest, "hash_of", refusing):
            self.fetch("good")
        self.assertRight()

    @unittest.skipUnless(os.name == "nt", "only Windows keeps a file that is open")
    def test_the_file_that_is_in_the_way_is_the_one_that_is_named(self):
        self.target.write_bytes(b"old")
        with mock.patch.object(nearest, "SCANNER", (0.01, None)):
            with self.target.open("rb"), self.assertRaises(PermissionError) as raised:
                self.fetch("good")
            self.assertEqual(raised.exception.filename, str(self.target))
            self.fetch("good")
        self.assertRight()
        self.assertEqual(self.log("good"), ["good from 0"], "what arrived was kept")

    def test_two_programs_that_want_the_same_file_both_get_it(self):
        spec = importlib.util.spec_from_file_location("another_program", nearest.__file__)
        other = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(other)
        address = self.at("good").replace("good", "far")
        self.servers["good"].body = body = BODY[:20_000]
        ends = []

        def run(program):
            try:
                program.fetch([address], self.target, len(body), hashlib.sha256(body).hexdigest(), lambda *_: None)
                ends.append("here")
            except Exception as error:
                ends.append(repr(error))

        for _ in range(3):
            self.target.unlink(missing_ok=True)
            both = [threading.Thread(target=run, args=(program,)) for program in (nearest, other)]
            for each in both:
                each.start()
            for each in both:
                each.join(30)
        self.assertEqual(ends, ["here"] * 6)
        self.assertFalse(nearest.part_of(self.target).exists())

    def test_a_part_that_is_renamed_while_it_is_opened_is_begun_anew(self):
        with mock.patch.object(Path, "exists", return_value=True), nearest.held(nearest.part_of(self.target), lambda: None) as part:
            self.assertEqual(part.read(), b"")

    def test_a_part_that_is_there_keeps_what_it_holds(self):
        nearest.part_of(self.target).write_bytes(b"half")
        with nearest.held(nearest.part_of(self.target), lambda: None) as part:
            self.assertEqual(part.read(), b"half")

    def test_a_wrong_file_under_the_right_name_is_not_taken(self):
        self.target.write_bytes(bytes(len(BODY)))
        self.fetch("good")
        self.assertRight()

    def test_a_part_that_a_scanner_reads_is_waited_for(self):
        real, refused = open, [PermissionError(13, "in use"), PermissionError(13, "in use")]

        def opening(*given, **more):
            if refused:
                raise refused.pop()
            return real(*given, **more)

        with mock.patch.object(nearest, "open", opening, create=True):
            self.fetch("good")
        self.assertRight()

    def test_no_place_is_told_who_asks(self):
        asked = []
        answer = BreakingServer._answer
        with mock.patch.object(BreakingServer, "_answer", lambda server, to: (asked.append(dict(to.headers)), answer(server, to))[1]):
            self.fetch("good")
        self.assertEqual({name.lower() for name in asked[0]}, {"host", "user-agent", "accept-encoding", "connection"})
        self.assertNotIn("underlight", str(asked[0]).lower())

    def packed(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as box:
            box.writestr("a", "1" * 5000)
        return packed.getvalue()

    def holds_it(self, path):
        with zipfile.ZipFile(path) as box:
            return box.read("a") == b"1" * 5000

    def test_an_archive_that_was_packed_anew_is_known_by_its_contents(self):
        self.fetch("good", body=self.packed(), size=5, proof=self.holds_it)
        self.assertTrue(self.holds_it(self.target))
        self.target.unlink()
        with self.assertRaises(nearest.Stopped):
            nearest.fetch([self.at("wrong_bytes", self.packed())], self.target, 5, self.holds_it, lambda *_: None)

    def test_an_archive_that_was_packed_anew_arrives_also_when_another_place_does_not_answer(self):
        self.fetch("good", "busy", body=self.packed(), size=5, proof=self.holds_it)
        self.assertTrue(self.holds_it(self.target))

    @mock.patch.dict(nearest.NUMBERS, enough=500_000)
    def test_an_archive_that_was_packed_anew_and_always_breaks_off_is_an_end(self):
        with self.assertRaises(nearest.Stopped):
            self.fetch("whole_breaks", size=len(BODY) - 1, proof=lambda path: path.read_bytes() == BODY)
        self.assertEqual(len([line for line in self.log("whole_breaks") if "from" in line]), 1 + nearest.NUMBERS["tries"])

    def test_an_archive_that_was_packed_anew_can_be_laid_there_by_hand(self):
        self.target.with_name("from the browser.zip").write_bytes(self.packed())
        self.fetch("gone", size=5, proof=self.holds_it)
        self.assertTrue(self.holds_it(self.target))

    def test_a_proof_that_stumbles_over_a_damaged_archive_is_a_no(self):
        body = self.packed()

        def stumbles(path):
            if path.read_bytes() != body:
                raise zlib.error("invalid distance too far back")
            return True

        self.fetch("last_byte", "good", body=body, size=len(body), proof=stumbles)
        self.assertEqual(self.target.read_bytes(), body)

    def test_an_answer_without_an_end_is_not_listened_to_for_ever(self):
        with self.assertRaises(nearest.Stopped):
            self.fetch("endless", size=1000, proof=self.holds_it)
        self.assertLess(max(self.seen), 4_000_000)

    def test_most_of_an_archive_is_kept_when_the_rest_does_not_come(self):
        with self.assertRaises(nearest.Stopped) as raised:
            self.fetch("always_breaks", "gone", proof=lambda path: path.read_bytes() == BODY)
        self.assertEqual(nearest.part_of(self.target).stat().st_size, raised.exception.done)
        self.assertGreater(raised.exception.done, 0)

    def test_a_large_file_rests_while_a_small_one_comes(self):
        large = self.target.with_name("large.bin")
        self.at("good").strip()
        order, small_began = [], threading.Event()

        def told(done, _doing):
            order.append(("large", done, small_began.is_set() and bool(nearest._small)))

        with mock.patch.dict(nearest.NUMBERS, large=1000, small=100):
            nearest._small[0] = time.monotonic()
            small_began.set()
            worker = threading.Thread(target=lambda: nearest.fetch([self.at("good")], large, len(BODY), SHA, told))
            worker.start()
            while len(order) < 4:
                time.sleep(0.05)
            self.assertEqual({done for _, done, _ in order}, {0}, "nothing is taken while the small one comes")
            nearest._small.clear()
            worker.join(20)
        self.assertEqual(hashlib.sha256(large.read_bytes()).hexdigest(), SHA)

    def test_a_small_file_that_hangs_does_not_hold_the_large_one_for_ever(self):
        nearest._small[0] = time.monotonic() - nearest.NUMBERS["give_way"]
        with mock.patch.dict(nearest.NUMBERS, large=1000, small=100):
            self.fetch("good")
        self.assertRight()


class Lists(unittest.TestCase):
    def test_the_same_file_elsewhere(self):
        self.assertEqual(nearest.also("https://raw.githubusercontent.com/a/b/c1/d/e%5B.ttf")[1], "https://cdn.jsdelivr.net/gh/a/b@c1/d/e%5B.ttf")
        self.assertIn("https://mirror.sjtu.edu.cn/pypi-packages/8a/x.whl", nearest.also("https://files.pythonhosted.org/packages/8a/x.whl"))
        self.assertIn("https://gh-proxy.org/https://github.com/a/b/x.7z", nearest.also("https://github.com/a/b/x.7z"))
        self.assertEqual(nearest.also("https://example.org/x"), ["https://example.org/x"])

    def test_the_privacy_page_names_every_place(self):
        root = Path(nearest.__file__).parents[1]
        page = root.parent / "PRIVACY.md"
        if not page.is_file():
            self.skipTest("only in the repository")
        addresses = [each for place in nearest._KNOWN["places"] for each in (place["for"], *place["also"])]
        engine = json.loads((root / "setup/engine.json").read_text(encoding="utf-8"))
        pins = [json.loads(path.read_text(encoding="utf-8")) for path in (root / "training/trainers/pins.json", *(root / "training/trainers").glob("*/about.json"))]
        addresses += [address for part in (engine["archive"], engine["unpacker"]) for address in (part["url"], *part["also"])]
        addresses += [link(source) for file in catalogue()["files"].values() for source in file["sources"]]
        addresses += [offer["url"] for offer in json.loads((root / "packs/offers.json").read_text(encoding="utf-8"))]
        addresses += [found for found in re.findall(r'"(https://[^"]+/resolve/[^"]+)"', json.dumps(pins))]
        named = page.read_text(encoding="utf-8").split("## What Underlight Sketchiii asks")[1].split("## If something leaks")[0]
        self.assertEqual({nearest._host(address) for address in addresses if address and nearest._host(address) not in named}, set())

    def test_all_places_speak_https(self):
        for place in json.loads(Path(nearest.__file__).with_suffix(".json").read_text("utf-8"))["places"]:
            for address in (place["for"], *place["also"]):
                self.assertTrue(address.startswith("https://") and address.endswith("/"), address)


if __name__ == "__main__":
    unittest.main()
