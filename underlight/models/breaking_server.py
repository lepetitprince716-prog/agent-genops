"""A download server for the tests that misbehaves on purpose, one way per path."""
from __future__ import annotations

import hashlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class BreakingServer:
    def __init__(self, body: bytes) -> None:
        self.body, self.sha256 = body, hashlib.sha256(body).hexdigest()
        self.log: list[str] = []
        self.open_now = self.open_most = 0
        self.broken: dict[str, int] = {}
        self.gate = threading.Event()
        self.gate.set()
        self.closing = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:
                outer.open_now += 1
                outer.open_most = max(outer.open_most, outer.open_now)
                try:
                    outer._answer(self)
                except OSError:
                    pass
                finally:
                    outer.open_now -= 1

            def log_message(self, *words: object) -> None:
                pass

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *words: object) -> None:
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def link(self, way: str) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/{way}"

    def close(self) -> None:
        self.gate.set()
        self.closing.set()
        self.server.shutdown()
        self.server.server_close()

    def _answer(self, to: BaseHTTPRequestHandler) -> None:
        way = to.path.strip("/")
        asked = to.headers.get("Range")
        start = int(asked.removeprefix("bytes=").split("-")[0]) if asked else 0
        self.log.append(f"{way} from {start}")
        body, status = self.body, 206 if asked else 200
        if way == "circle":
            to.send_response(302)
            to.send_header("Location", "/circle")
            to.send_header("Content-Length", "0")
            return to.end_headers()
        if way == "page":
            return self._short(to, 200, b" <script>location.reload()</script>", "application/octet-stream", told=False)
        if way == "last_byte":
            body = body[:-1] + bytes([body[-1] ^ 1])
        if way.startswith("far") and self.closing.wait(0.6):
            return
        if way == "gone":
            return self._short(to, 404, b"")
        if way == "busy":
            return self._short(to, 503, b"")
        if way == "quota":
            return self._short(to, 200, b'{"error": "come back tomorrow"}', "application/octet-stream", told=False)
        if way == "endless":
            return self._endless(to)
        if way == "login":
            return self._short(to, 200, b"<html>Sign in</html>", "text/html; charset=utf-8")
        if way in ("wrong_bytes", "wrong_then_breaks"):
            body = bytes(len(body))
        if way == "another_file":
            body = body[: len(body) // 2]
        if way in ("no_resume", "whole_again", "whole_breaks"):
            start, status = 0, 200
        to.send_response(status)
        if status == 206:
            told = 0 if way == "elsewhere" else start
            to.send_header("Content-Range", f"bytes {told}-{len(body) - 1}/{len(body)}")
        to.send_header("Content-Type", "application/octet-stream")
        if way == "longer":
            body = body + b"more than was asked for"
        else:
            to.send_header("Content-Length", str(len(body) - start))
        if way == "longer":
            to.send_header("Connection", "close")
            to.close_connection = True
        to.end_headers()
        end = len(body)
        if way in ("breaks", "no_resume") and self.broken.setdefault(way, 0) < 2:
            self.broken[way] += 1
            end = min(end, start + len(body) // 3)
        if way == "whole_breaks":
            end = end * 99 // 100
        if way in ("always_breaks", "wrong_then_breaks"):
            end = start + 1000
        if way == "falls_silent":
            end = start + 1000
        if way == "crawls" or way.startswith("far"):
            for at in range(start, end, 2000):
                to.wfile.write(body[at:at + 2000])
                if self.closing.wait(0.05):
                    return
        if way == "silent" or way == "late" and len(self.log) == 1:
            self.closing.wait(60)
            return
        for at in range(end if way == "crawls" or way.startswith("far") else start, end, 65536):
            self.gate.wait()
            to.wfile.write(body[at:min(end, at + 65536)])
        if way == "falls_silent":
            time.sleep(8)  # longer than the tests wait for a sign
        if end < len(body):
            to.close_connection = True
            self.log.append(f"{way} hung up at {end}")

    def _endless(self, to: BaseHTTPRequestHandler) -> None:
        to.send_response(200)
        to.send_header("Connection", "close")
        to.end_headers()
        to.close_connection = True
        while not self.closing.is_set():
            to.wfile.write(b"PK" * 32768)

    def _short(self, to: BaseHTTPRequestHandler, status: int, body: bytes, kind: str = "text/plain", told: bool = True) -> None:
        to.send_response(status)
        to.send_header("Content-Type", kind)
        if told:
            to.send_header("Content-Length", str(len(body)))
        else:
            to.send_header("Connection", "close")
            to.close_connection = True
        to.end_headers()
        to.wfile.write(body)
