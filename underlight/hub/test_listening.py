"""How this computer reaches its own ComfyUI, whatever that listens on and whatever certificate it was given."""
import asyncio
import shutil
import ssl
import subprocess
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import underlight  # noqa: F401
from underlight.hub import places
from underlight.hub.call import Call
from underlight.hub.comfy import Comfy, address

OWN = "192.0.2.9"


def started_with(listen, port=8188, key=None, certificate=None):
    return SimpleNamespace(listen=listen, port=port, tls_keyfile=key, tls_certfile=certificate)


class Address(unittest.TestCase):
    def test_this_computer_calls_comfyui_where_it_listens(self):
        for listen, host in (
            ("127.0.0.1", "127.0.0.1"), ("0.0.0.0", "127.0.0.1"), ("0.0.0.0,::", "127.0.0.1"), ("::,0.0.0.0", "127.0.0.1"), ("127.0.0.1,::1", "127.0.0.1"), ("", "127.0.0.1"),
            ("::", "[::1]"), ("::1", "[::1]"), (OWN, OWN), (f"{OWN},::1", "[::1]"), ("2001:db8::9", "[2001:db8::9]"), ("desk.example", "desk.example"),
        ):
            self.assertEqual(address(started_with(listen)), f"http://{host}:8188", listen)

    def test_it_speaks_tls_when_comfyui_has_both_files_for_it(self):
        self.assertEqual(address(started_with("0.0.0.0,::", 8443, "key.pem", "certificate.pem")), "https://127.0.0.1:8443")
        self.assertEqual(address(started_with("127.0.0.1", 8443, None, "certificate.pem")), "http://127.0.0.1:8443")


@unittest.skipUnless(shutil.which("openssl") and find_spec("aiohttp"), "needs openssl and aiohttp")
class Certificate(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.key, self.certificate = self.root / "key.pem", self.root / "certificate.pem"
        made = subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=desk.example", "-keyout", str(self.key), "-out", str(self.certificate)], capture_output=True, timeout=60)
        if made.returncode:
            self.skipTest("this openssl makes no certificate")

    def test_one_that_the_person_made_for_another_name_keeps_neither_the_calls_nor_the_messages_out(self):
        from aiohttp import web

        from underlight.hub.watcher import watch

        async def whole():
            listens = asyncio.Event()

            async def prompt(request):
                return web.json_response({"exec_info": {"queue_remaining": 0}})

            async def messages(request):
                line = web.WebSocketResponse()
                await line.prepare(request)
                await line.receive()
                listens.set()
                return line

            secure = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            secure.load_cert_chain(self.certificate, self.key)
            app = web.Application()
            app.router.add_get("/api/prompt", prompt)
            app.router.add_get("/ws", messages)
            runner = web.AppRunner(app)
            await runner.setup()
            await web.TCPSite(runner, "127.0.0.1", 0, ssl_context=secure).start()
            comfy = Comfy(address(started_with("127.0.0.1", runner.addresses[0][1], str(self.key), str(self.certificate))))
            ears = asyncio.create_task(watch(Call("en", "page", places.Places(self.root, self.root, self.root, self.root, self.root, {}), comfy)))
            try:
                self.assertTrue(await asyncio.to_thread(comfy.answers))
                await asyncio.wait_for(listens.wait(), 10)
            finally:
                ears.cancel()
                await runner.cleanup()

        asyncio.run(whole())


if __name__ == "__main__":
    unittest.main()
