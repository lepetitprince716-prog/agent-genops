from __future__ import annotations

import hashlib
import io
import json
import random
import re
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from underlight.hub import nearest
from underlight.models.breaking_server import BreakingServer
from underlight.models.model_list import catalogue, link

BODY = random.Random(11).randbytes(3_000_000)
SHA = hashlib.sha256(BODY).hexdigest()


SOON = mock.patch.dict(nearest.NUMBERS, listen=0.4)


class Places(unittest.TestCase):
    """Every way to misbehave is a host of its own, because what is remembered is remembered by host."""

    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        self.target = Path(room.name) / "file.bin"
        self.servers: dict[str, BreakingServer] = {}
        self.moves: list[str] = []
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
        nearest.fetch([self.at(way, body) for way in ways], self.target, size, proof, lambda done, doing: self.seen.append(done), self.moves.append)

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
        self.assertEqual(self.log("good"), ["good from 0"])

    def test_wrong_bytes_of_one_place_in_the_middle_cost_nobody_the_file(self):
        nearest.part_of(self.target).write_bytes(bytes(1000))
        self.fetch("last_byte", "good")
        self.assertRight()

    def test_wrong_bytes_everywhere_are_not_kept(self):
        with self.assertRaises(nearest.Stopped) as raised:
            self.fetch("wrong_bytes", "last_byte")
        self.assertTrue(raised.exception.damaged)
        self.assertEqual((self.target.exists(), nearest.part_of(self.target).stat().st_size), (False, 0))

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

    def test_a_wrong_file_under_the_right_name_is_not_taken(self):
        self.target.write_bytes(bytes(len(BODY)))
        self.fetch("good")
        self.assertRight()

    def test_a_part_that_a_scanner_reads_is_waited_for(self):
        real, refused = open, [PermissionError(13, "in use"), PermissionError(13, "in use")]

        def opening(*given):
            if refused:
                raise refused.pop()
            return real(*given)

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

    def test_an_archive_that_was_packed_anew_is_known_by_its_contents(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as box:
            box.writestr("a", "1")

        def proof(path):
            try:
                with zipfile.ZipFile(path) as box:
                    return box.read("a") == b"1"
            except zipfile.BadZipFile:
                return False

        self.fetch("good", body=packed.getvalue(), size=5, proof=proof)
        self.assertTrue(proof(self.target))
        self.target.unlink()
        with self.assertRaises(nearest.Stopped):
            nearest.fetch([self.at("wrong_bytes", packed.getvalue())], self.target, 5, proof, lambda *_: None)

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
        engine, pins = (json.loads((root / name).read_text(encoding="utf-8")) for name in ("setup/engine.json", "training/trainers/pins.json"))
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
