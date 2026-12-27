import contextlib
import copy
import hashlib
import io
import json
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from underlight.cards import shelf
from underlight.cards.pretend import with_cards
from underlight.hub import texts
from underlight.models import catalogue, check, exchange, files
from underlight.models.model_list import LIST, link

DATA = json.loads(LIST.read_text("utf-8"))


class TheList(unittest.TestCase):
    def test_is_sound(self):
        self.assertEqual(check.errors(DATA), [])

    def test_every_model_look_and_terms_can_be_read_in_every_language(self):
        keys = [f"models.for.{b['id']}" for b in DATA["bundles"]] + [f"models.for.{s['id']}" for s in DATA["styles"]]
        keys += [f"models.{said}.{b['terms']}" for b in DATA["bundles"] for said in ("terms", "may")]
        keys += [f"models.terms.{t['id']}" for t in DATA["terms"]] + [f"models.like.{like}" for s in DATA["styles"] for like in s["likes"]]
        for language in texts.LANGUAGES:
            self.assertEqual([k for k in keys if k not in texts.load(language)], [], language)

    def test_what_left_the_line_up_stays_out(self):
        names = " ".join(f["name"].lower() for f in DATA["files"])
        for gone in ("z_image", "z-image", "flux3", "slim"):
            self.assertNotIn(gone, names)

    def test_first_card_finds_its_files(self):
        for model, painter, *more in (("moss-turbo", "moss-turbo-int8"), ("moss", "moss-base-int8", "moss_base_guide_r32.safetensors")):
            self.assertEqual([f["name"] for f in files(model)], [catalogue()["files"][painter]["name"], "qwen3.5_9b_w4a8_gptq.safetensors", "flux2-vae_small.safetensors", *more])
        self.assertIn("krea2-turbo", catalogue()["bundles"])


class Mistakes(unittest.TestCase):
    def refused(self, edit, word):
        data = copy.deepcopy(DATA)
        edit(data)
        found = check.errors(data)
        self.assertTrue(any(word in e for e in found), found)

    def test_are_named(self):
        self.refused(lambda d: d["files"].append(d["files"][0]), "listed twice")
        self.refused(lambda d: d["files"][1].update(name=d["files"][0]["name"], folder=d["files"][0]["folder"]), "overwrite")
        self.refused(lambda d: d["files"][0].update(folder="unet_extra"), "unknown folder")
        self.refused(lambda d: d["files"][0].update(name="../x.safetensors"), "plain file name")
        self.refused(lambda d: d["files"][0].update(sha256="*" * 64), "sha256")
        self.refused(lambda d: d["files"][0]["sources"].append({"host": "github", "url": "http://example.org/a"}), "https")
        self.refused(lambda d: d["bundles"][0]["files"].append("nothing"), "unknown file")
        self.refused(lambda d: d["bundles"][0].update(terms="trust me"), "unknown terms")
        self.refused(lambda d: d["bundles"][0].update(instead="nobody"), "to take instead")
        self.refused(lambda d: d["bundles"].pop(0) and d["styles"][0].update(base="nobody"), "no model of the family")
        for size in (0, -1, 1.5):
            self.refused(lambda d: d["files"][0].update(bytes=size), "whole number")

    def test_what_an_entry_leaves_out_is_named(self):
        for part, key in (("files", "id"), ("files", "sources"), ("bundles", "name"), ("bundles", "jobs"), ("styles", "strength"), ("terms", "url")):
            with self.subTest(part, key=key):
                self.refused(lambda d: d[part][0].pop(key), f"no {key} in {part}")
        self.refused(lambda d: d["bundles"][0]["needs"].pop("card_gb"), "no card_gb in needs")
        self.refused(lambda d: d["files"][0]["sources"][0].pop("revision"), "no revision in a source")

    def test_words_that_nobody_wrote_are_named(self):
        self.refused(lambda d: d["bundles"][0].update(id="mine"), "no models.for.mine in texts/ja.json")
        self.refused(lambda d: next(style for style in d["styles"] if style["files"]).pop("name"), "a file needs the name its maker gave it")
        for said in ("terms", "may"):
            self.refused(lambda d: d["terms"].append({"id": "mine", "url": "https://example.org"}) or d["bundles"][0].update(terms="mine"), f"no models.{said}.mine in texts/ko.json")

    def newer(self, **more):
        old = next(f for f in DATA["files"] if f["id"] == "moss-turbo-int8")
        return old, {**{fact: old[fact] for fact in exchange.FACTS}, "name": "moss_base_turbo_v9.safetensors", "sha256": "0" * 64, **more}

    def test_a_newer_version_of_a_file_reaches_every_graph_and_nothing_else(self):
        old, facts = self.newer()
        done = exchange.exchanged("moss-turbo-int8", facts)
        name_it = [graph for graph in exchange.graphs() if old["name"] in graph.read_text("utf-8")]
        self.assertGreater(len(name_it), 5 if shelf.there("set_the_stage") else 1)
        cards = {path for path in done.changed if path.name == "card.json"}
        self.assertEqual({*done.changed} - cards, {LIST, *name_it})
        self.assertEqual((done.kept, done.lacks), ([], []))
        for place, text in done.changed.items():
            self.assertNotIn(old["name"], text)
            if place not in cards:
                self.assertEqual(json.loads(text), json.loads(place.read_text("utf-8").replace(old["name"], facts["name"]).replace(old["sha256"], facts["sha256"])))
        same = {fact: old[fact] for fact in exchange.FACTS}
        self.assertEqual({*exchange.exchanged("moss-turbo-int8", same).changed}, {LIST})
        for file, wrong in (("nobody", facts), ("moss-turbo-int8", {**facts, "bytes": 0}), ("moss-turbo-int8", {"name": "x.safetensors"}), ("moss-turbo-int8", {**facts, "colour": 3}), ("moss-turbo-int8", {**facts, "steps": 2.5}), ("moss-turbo-int8", {**facts, "sampler": "nonsense_sampler"}), ("moss-turbo-int8", {**facts, "scheduler": "eular"}), ("flux2-vae-small", {**facts, "steps": 4})):
            with self.assertRaises(ValueError):
                exchange.exchanged(file, wrong)

    def test_the_facts_of_a_file_are_read_from_it(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "newer.safetensors")
            file.write_bytes(b"newer")
            self.assertEqual(exchange.read_from(file), {"name": "newer.safetensors", "bytes": 5, "sha256": hashlib.sha256(b"newer").hexdigest()})

    def test_seconds_of_the_old_version_go_and_the_drawings_are_named(self):
        done = exchange.exchanged("moss-turbo-int8", self.newer()[1])
        graphs = {path.parents[1] / "card.json" for path in done.changed if path.parent.name == "graphs"}
        timed = {f"{card['id']} {choice['id']}" for path in graphs for card in [json.loads(path.read_text("utf-8"))] for choice in card["choices"] if choice.get("seconds") and path.parent / "graphs" / choice["graph"] in done.changed}
        self.assertEqual({*done.untimed}, timed)
        for path in graphs & {*done.changed}:
            before, now = json.loads(path.read_text("utf-8")), json.loads(done.changed[path])
            for was, choice in zip(before["choices"], now["choices"]):
                self.assertEqual(choice.get("seconds"), {} if f"{before['id']} {was['id']}" in timed else was.get("seconds"))

    @with_cards("words_to_clip")
    def test_what_the_newer_version_wants_is_what_it_draws_with_and_what_the_ruler_shows(self):
        done = exchange.exchanged("moss-turbo-int8", self.newer(steps=4, cfg=1.2, sampler="lcm", shift=3)[1])
        card = self.after(done, "text_to_picture")
        choice = card.choice("moss-turbo")
        tested = card.tested(choice)
        self.assertEqual([tested[name] for name in ("steps", "cfg", "sampler")], [4, 1.2, "lcm"])
        steps, sampler = choice.dial("steps"), choice.dial("sampler")
        self.assertEqual((steps.low, sampler.tried[0]), (4, "lcm"))
        self.assertEqual(json.loads(done.changed[exchange.CARDS / "text_to_picture/graphs/moss_fast.json"])["shift"]["inputs"]["shift"], 3)
        clip = json.loads(done.changed[exchange.CARDS / "words_to_clip/graphs/draft.json"])
        self.assertEqual((clip["first_steps"]["inputs"]["steps"], clip["first_shift"]["inputs"]["shift"], clip["lay"]["inputs"]["steps"], clip["lay"]["inputs"]["cfg"]), (4, 3, 4, 1))
        self.assertEqual(json.loads(done.changed[exchange.CARDS / "words_to_clip/graphs/careful.json"])["lay"]["inputs"]["steps"], 20)
        self.assertEqual(card.tested(card.choice("anima")), shelf.card("text_to_picture").tested(card.choice("anima")))

    @with_cards("draft_wall", "set_the_stage")
    def test_what_a_card_has_on_purpose_is_named_and_left_unless_asked_for(self):
        facts = self.newer(steps=4, scheduler="beta")[1]
        done, all_of_them = (exchange.exchanged("moss-turbo-int8", facts, everywhere) for everywhere in (False, True))
        wall = exchange.CARDS / "draft_wall/graphs/moss_fast.json"
        self.assertEqual([json.loads(each.changed[wall])["steps"]["inputs"]["steps"] for each in (done, all_of_them)], [6, 4])
        self.assertIn("draft_wall/moss_fast.json: steps 6", done.kept)
        self.assertIn("set_the_stage/moss_fast.json: strength 0.5", done.kept)
        self.assertIn("text_to_picture/moss_fast.json: scheduler", done.lacks)

    def after(self, done, card):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        there = Path(folder.name) / card
        shutil.copytree(exchange.CARDS / card, there)
        for path, text in done.changed.items():
            if path.is_relative_to(exchange.CARDS / card):
                (there / path.relative_to(exchange.CARDS / card)).write_text(text, "utf-8")
        return shelf.from_json(json.loads((there / "card.json").read_text("utf-8")), there)

    def test_no_way_round_a_login(self):
        gated = next(i for i, f in enumerate(DATA["files"]) if "login" in f)
        self.refused(lambda d: d["files"][gated]["sources"].append({"host": "modelscope", "repo": "a/b", "path": "c", "revision": "master"}), "behind a login")


class Links(unittest.TestCase):
    def test_are_built_from_the_source(self):
        self.assertEqual(link({"host": "huggingface", "repo": "a/b", "path": "d/e f.bin", "revision": "abc"}), "https://huggingface.co/a/b/resolve/abc/d/e%20f.bin")
        self.assertEqual(link({"host": "civitai", "version": 7}), "https://civitai.com/api/download/models/7")
        self.assertEqual(link({"host": "civitai", "version": 7, "file": 9}), "https://civitai.com/api/download/models/7?fileId=9")
        self.assertEqual(link({"host": "modelscope", "repo": "a/b", "path": "d.bin", "revision": "master"}), "https://modelscope.cn/models/a/b/resolve/master/d.bin")


class AskingASource(unittest.TestCase):
    def test_a_name_that_is_no_file_is_not_passed_over(self):
        told = io.StringIO()
        with mock.patch("sys.argv", ["check", "--online", "moss-turbo", "nobody"]), mock.patch.object(check, "seen_online") as asked, contextlib.redirect_stdout(told):
            self.assertEqual(check.main(), 1)
        asked.assert_not_called()
        for said in ("nobody: no file of the list", "a model with moss-turbo-int8"):
            self.assertIn(said, told.getvalue())

    def test_reads_size_and_hash_without_fetching_the_file(self):
        right = "a" * 64

        class Source(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/file":
                    self.send_response(302)
                    self.send_header("X-Linked-ETag", f'"{right}"')
                    self.send_header("Location", "/bytes")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", "bytes 0-0/1234")
                self.send_header("Content-Length", "1")
                self.end_headers()
                self.wfile.write(b"x")

            def log_message(self, *words):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Source)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        source = {"host": "github", "url": f"http://127.0.0.1:{server.server_port}/file"}
        self.assertEqual(check.seen_online({"bytes": 1234, "sha256": right}, source), "size and hash")
        self.assertIn("WRONG", check.seen_online({"bytes": 1235, "sha256": right}, source))
        self.assertIn("WRONG", check.seen_online({"bytes": 1234, "sha256": "b" * 64}, source))


if __name__ == "__main__":
    unittest.main()
