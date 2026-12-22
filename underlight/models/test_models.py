import copy
import json
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from underlight.models import check

DATA = json.loads(check.DEFAULT.read_text("utf-8"))


def broken(edit):
    data = copy.deepcopy(DATA)
    edit(data)
    return check.validate(data)


class ShippedList(unittest.TestCase):
    def test_is_valid(self):
        self.assertEqual(check.validate(DATA), [])

    def test_every_job_has_a_bundle_on_the_largest_card(self):
        jobs = {b["job"] for b in DATA["bundles"]}
        self.assertEqual(jobs - {b["job"] for b in DATA["bundles"] if b["tier_gb"] == 16}, {"general-low-memory"})

    def test_gated_files_offer_no_default_way_round_the_gate(self):
        for entry in DATA["files"]:
            if entry["gated"]:
                for source in entry["sources"]:
                    if source["host"] != "huggingface":
                        self.assertIs(source.get("use_by_default"), False, entry["id"])

    def test_size_and_sha_twins_only(self):
        for entry in DATA["files"]:
            for source in entry["sources"]:
                if source["host"] == "modelscope" and source["match"] == "size-only":
                    self.assertTrue(entry["gated"], entry["id"])


class Rejects(unittest.TestCase):
    def assertRejects(self, edit, word):
        errors = broken(edit)
        self.assertTrue(any(word in e for e in errors), errors)

    def test_duplicate_id(self):
        self.assertRejects(lambda d: d["files"].append(copy.deepcopy(d["files"][0])), "duplicate file id")

    def test_two_files_with_one_name(self):
        def edit(d):
            d["files"][1]["name"] = d["files"][0]["name"]
        self.assertRejects(edit, "overwrite")

    def test_unknown_folder(self):
        self.assertRejects(lambda d: d["files"][0].update(folder="unet_extra"), "unknown folder")

    def test_path_in_name(self):
        self.assertRejects(lambda d: d["files"][0].update(name="../x.safetensors"), "plain name")

    def test_plain_http(self):
        self.assertRejects(lambda d: d["files"][0]["licence"].update(url="http://example.org/l"), "https")

    def test_http_source(self):
        def edit(d):
            d["files"][0]["sources"] = [{"host": "github", "url": "http://example.org/a", "match": "size-only"}]
        self.assertRejects(edit, "https")

    def test_zero_and_float_sizes(self):
        for bad in (0, -1, 1.5):
            self.assertRejects(lambda d: d["files"][0].update(bytes=bad), "positive integer")

    def test_masked_hash(self):
        self.assertRejects(lambda d: d["files"][0].update(sha256="*" * 64), "sha256")

    def test_bundle_with_missing_file(self):
        self.assertRejects(lambda d: d["bundles"][0]["files"].append("nothing"), "unknown file")

    def test_stale_bundle_sum(self):
        self.assertRejects(lambda d: d["bundles"][0].update(bytes=d["bundles"][0]["bytes"] + 1), "differs from the sum")


class Urls(unittest.TestCase):
    def test_builds_download_urls(self):
        source = {"host": "huggingface", "repo": "a/b", "path": "d/e f.bin", "revision": "abc"}
        self.assertEqual(check.source_url(source), "https://huggingface.co/a/b/resolve/abc/d/e%20f.bin")
        source = {"host": "modelscope", "repo": "a/b", "path": "d.bin", "revision": "master"}
        self.assertEqual(check.source_url(source), "https://modelscope.cn/api/v1/models/a/b/repo?Revision=master&FilePath=d.bin")


class Head(unittest.TestCase):
    def test_redirect_stays_head(self):
        methods = []

        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(self):
                methods.append(self.command)
                self.send_response(302 if self.path == "/a" else 200)
                if self.path == "/a":
                    self.send_header("Location", "/b")
                self.send_header("Content-Length", "0" if self.path == "/a" else "1234")
                self.end_headers()

            def do_GET(self):
                methods.append(self.command)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("localhost", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), check._KeepHead)
            result = check.remote_size(f"http://localhost:{server.server_port}/a", opener)
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(methods, ["HEAD", "HEAD"])
        self.assertEqual(result, check.Checked(1234))


if __name__ == "__main__":
    unittest.main()
