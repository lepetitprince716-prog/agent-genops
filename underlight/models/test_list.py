import copy
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from underlight.hub import texts
from underlight.models import catalogue, check, exchange, files
from underlight.models.model_list import LIST, link

DATA = json.loads(LIST.read_text("utf-8"))


class TheList(unittest.TestCase):
    def test_is_sound(self):
        self.assertEqual(check.errors(DATA), [])

    def test_every_model_look_and_terms_can_be_read_in_every_language(self):
        keys = [f"models.for.{b['id']}" for b in DATA["bundles"]] + [f"models.for.{s['id']}" for s in DATA["styles"]]
        keys += [f"models.terms.{t['id']}" for t in DATA["terms"]] + [f"models.like.{like}" for s in DATA["styles"] for like in s["likes"]]
        for language in texts.LANGUAGES:
            self.assertEqual([k for k in keys if k not in texts.load(language)], [], language)

    def test_what_left_the_line_up_stays_out(self):
        names = " ".join(f["name"].lower() for f in DATA["files"])
        for gone in ("z_image", "z-image", "flux3", "slim"):
            self.assertNotIn(gone, names)

    def test_first_card_finds_its_files(self):
        for model, painter in (("moss-turbo", "moss-turbo-int8"), ("moss", "moss-base-int8")):
            self.assertEqual([f["name"] for f in files(model)], [catalogue()["files"][painter]["name"], "qwen3.5_9b_w4a8_gptq.safetensors", "flux2-vae_small.safetensors"])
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

    def test_a_newer_version_of_a_file_reaches_every_graph_and_nothing_else(self):
        old = next(f for f in DATA["files"] if f["id"] == "moss-turbo-int8")
        facts = {**{fact: old[fact] for fact in exchange.FACTS}, "name": "moss_base_turbo_v9.safetensors", "sha256": "0" * 64}
        changed = exchange.exchanged("moss-turbo-int8", facts)
        name_it = [graph for graph in exchange.graphs() if old["name"] in graph.read_text("utf-8")]
        self.assertGreater(len(name_it), 5)
        self.assertEqual(set(changed), {LIST, *name_it})
        for place, text in changed.items():
            self.assertNotIn(old["name"], text)
            before = place.read_text("utf-8").replace(old["name"], facts["name"]).replace(old["sha256"], facts["sha256"])
            self.assertEqual(text, before)
        self.assertEqual(set(exchange.exchanged("moss-turbo-int8", {**facts, "name": old["name"]})), {LIST})
        for file, wrong in (("nobody", facts), ("moss-turbo-int8", {**facts, "bytes": 0}), ("moss-turbo-int8", {"name": "x.safetensors"})):
            with self.assertRaises(ValueError):
                exchange.exchanged(file, wrong)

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
