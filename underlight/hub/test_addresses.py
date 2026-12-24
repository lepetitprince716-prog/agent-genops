"""ComfyUI is going to take away every address of its own that is asked for without `/api`. Nothing of ours asks for one of those."""
import http.server
import re
import threading
import unittest

from underlight.hub import Comfy
from underlight.hub.places import PACK

_BARE = re.compile(r"""(?<!apiURL\()(?<!fetchApi\()['"`]/(?:view\?|upload/|prompt['"`]|history['"`/?]|queue['"`])""")


class Addresses(unittest.TestCase):
    def test_what_is_comfyuis_own_is_asked_for_below_api(self):
        asked = []

        class Ear(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            do_POST = do_GET

            def log_message(self, *_):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Ear)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        comfy = Comfy(f"http://127.0.0.1:{server.server_port}")
        self.assertTrue(comfy.answers())
        comfy.post("/free", {})
        comfy.bytes("/api/view?filename=a.png")
        self.assertEqual(comfy.state(5), "open")
        self.assertEqual(asked, ["/api/prompt", "/api/free", "/api/view?filename=a.png", "/underlight/operations"])

    def test_no_page_names_one_without_api(self):
        bare = [
            f"{path.relative_to(PACK).as_posix()}: {found[0]}"
            for path in sorted(PACK.rglob("*")) if path.suffix in (".js", ".mjs", ".html") and not {"cwc", "ruler", "tests"} & {*path.relative_to(PACK).parts}
            for found in _BARE.finditer(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(bare, [])


if __name__ == "__main__":
    unittest.main()
