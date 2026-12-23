"""A small NovelAI on this computer, for tests: it knows one key, keeps accounts, and does what goes wrong when told to."""
from __future__ import annotations

import base64
import io
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw
from PIL.PngImagePlugin import PngInfo

KEY = "pst-" + "Ab3dEf7h" * 7


class Pretend(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0) -> None:
        super().__init__(("127.0.0.1", port), _Answers)
        self.tier, self.anlas, self.percent, self.negative, self.active = 3, 8231, 87, False, True
        self.takes = 0
        """What the next picture costs, whatever anybody reckoned."""
        self.wrong = ""
        """`400`, `402`, `429`, `500`, `break` (the line, after the picture was paid) or `zip`."""
        self.slow = 0.0
        self.asked: list[str] = []
        self.wishes: list[dict] = []

    @property
    def at(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def begin(self) -> Pretend:
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()
        return self


class _Answers(BaseHTTPRequestHandler):
    server: Pretend

    def log_message(self, *_: object) -> None:
        pass

    def _says(self, code: int, given: object, kind: str = "application/json") -> None:
        body = given if isinstance(given, bytes) else json.dumps(given).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _knows(self) -> bool:
        self.server.asked.append(self.path)
        if self.headers.get("Authorization") == f"Bearer {KEY}" and not self.headers["User-Agent"].startswith("Python"):
            return True
        self._says(401, {"statusCode": 401, "message": "Unauthorized"})
        return False

    def do_GET(self) -> None:
        if not self._knows():
            return
        its = self.server
        self._says(200, {
            "tier": its.tier, "active": its.active, "paymentProcessor": None, "expiresAt": 0, "perks": {}, "paymentProcessorData": None, "accountType": 0, "isGracePeriod": False, "isPaypal": False,
            "trainingStepsLeft": {"fixedTrainingStepsLeft": max(its.anlas - 231, 0), "purchasedTrainingSteps": min(its.anlas, 231)},
            "usage": {"percent": its.percent, "purchasedPercent": 0, "isNegative": its.negative, "timeUntilNextPercent": 60},
        })

    def do_POST(self) -> None:
        wish = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self._knows():
            return
        its = self.server
        its.wishes.append(wish)
        time.sleep(its.slow)
        if its.wrong.isdigit():
            return self._says(int(its.wrong), {"statusCode": int(its.wrong), "message": f"no picture for {self.headers['Authorization']}"})
        its.anlas -= its.takes
        picture = drawn(wish)
        if its.wrong == "break":
            self.send_response(201)
            self.send_header("Content-Length", str(len(picture) * 2))
            self.end_headers()
            self.wfile.write(b'{"images": [')
            return self.connection.close()
        if its.wrong == "zip":
            import zipfile

            box = io.BytesIO()
            with zipfile.ZipFile(box, "w") as inside:
                inside.writestr("image_0.png", picture)
            return self._says(201, box.getvalue(), "application/zip")
        self._says(201, {"images": [{"image": base64.b64encode(picture).decode(), "index": 0, "seed": wish["parameters"]["seed"]}]})


def drawn(wish: dict) -> bytes:
    """No picture of the service: a sheet that says it is a stand-in."""
    its = wish["parameters"]
    width, height = its["width"], its["height"]
    image = Image.new("RGB", (width, height), (214, 226, 224))
    pen = ImageDraw.Draw(image)
    for ring in range(8):
        reach = (ring + 1) * min(width, height) // 18
        pen.ellipse([width // 2 - reach, height // 2 - reach, width // 2 + reach, height // 2 + reach], outline=(52, 78, 86), width=5)
    pen.text((40, 40), "stand-in", fill=(52, 78, 86), font_size=44)
    noted = PngInfo()
    noted.add_text("Source", "Pretend")
    noted.add_text("Comment", json.dumps({"prompt": its["prompt"], "steps": its["steps"], "height": height, "width": width, "scale": its["scale"], "seed": its["seed"], "sampler": its["sampler"], "noise_schedule": its["noise_schedule"]}))
    box = io.BytesIO()
    image.save(box, "PNG", pnginfo=noted)
    return box.getvalue()


if __name__ == "__main__":
    import sys

    Pretend(int(sys.argv[1])).serve_forever()
