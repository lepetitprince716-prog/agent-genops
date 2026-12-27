"""ComfyUI is going to take away every address of its table that is asked for without `/api`. The desk stays where it is, and nothing of ours asks for one of those."""
import http.server
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from importlib.util import find_spec
from pathlib import Path

from underlight.hub import Comfy
from underlight.hub.places import PACK

_BARE = re.compile(r"""(?<!apiURL\()(?<!fetchApi\()['"`]/(?:view\?|upload/|prompt['"`]|history['"`/?]|queue['"`])""")
# In Python the others go through `Comfy`, which puts it in front.
_BARE_VIEW = re.compile(r"""['"]/view\?""")
_A_PART = """
def open_door(server):
    server.routes.get("/underlight/something")(print)
"""
_START = """
import asyncio, sys, types
from pathlib import Path
from aiohttp import web

base = Path(sys.argv[1])
server = types.SimpleNamespace(app=web.Application(), routes=web.RouteTableDef(), loop=asyncio.new_event_loop())
sys.modules["server"] = types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=server))
sys.modules["comfy.cli_args"] = types.SimpleNamespace(args=types.SimpleNamespace(listen="127.0.0.1", port=8188, tls_keyfile=None, tls_certfile=None))
sys.modules["comfy"] = types.SimpleNamespace(cli_args=sys.modules["comfy.cli_args"])
here = lambda name: lambda *_: str(base / name)
sys.modules["folder_paths"] = types.SimpleNamespace(__file__=str(base / "folder_paths.py"), folder_names_and_paths={}, get_user_directory=here("user"), get_input_directory=here("input"), get_output_directory=here("output"))
sys.path.insert(0, sys.argv[1])
import underlight
print(len(server.routes), *sorted(place.canonical for place in server.app.router.resources() if place.canonical.endswith(("underlight/", "something"))), underlight._opened_already(), sep="|")
"""


class Addresses(unittest.TestCase):
    def test_what_is_comfyuis_own_is_asked_for_below_api(self):
        asked = []

        class Ear(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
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

    def test_no_page_names_one_without_api_and_none_is_told_one(self):
        bare = [
            f"{path.relative_to(PACK).as_posix()}: {found[0]}"
            for path in sorted(PACK.rglob("*")) if path.suffix in (".js", ".mjs", ".html", ".py") and not path.name.startswith("test_") and not {"cwc", "ruler", "tests"} & {*path.relative_to(PACK).parts}
            for found in (_BARE_VIEW if path.suffix == ".py" else _BARE).finditer(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(bare, [])

    @unittest.skipUnless(find_spec("aiohttp"), "needs aiohttp")
    def test_the_desk_stands_beside_comfyuis_table_and_is_found_there(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = Path(folder, "underlight")
            shutil.copytree(PACK / "hub", pack / "hub", ignore=shutil.ignore_patterns("__pycache__", "test_*"))
            shutil.copy(PACK / "__init__.py", pack)
            (pack / "desk").mkdir()
            (pack / "desk" / "__init__.py").write_text(_A_PART)
            done = subprocess.run([sys.executable, "-B", "-c", _START, folder], capture_output=True, timeout=200, env={**os.environ, "PYTHONUTF8": "1"})
        self.assertEqual(done.stdout.decode().strip().split("|"), ["0", "/api/underlight/", "/api/underlight/something", "/underlight/", "/underlight/something", "another Underlight has opened the desk already"], done.stderr.decode()[-2000:])


if __name__ == "__main__":
    unittest.main()
