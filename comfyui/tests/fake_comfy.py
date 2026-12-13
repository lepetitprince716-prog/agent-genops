# SPDX-License-Identifier: Apache-2.0
"""A tiny stand-in for the ComfyUI HTTP API, enough for the CLI tests."""

from __future__ import annotations

import json
import re
import struct
import threading
import uuid
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

GB = 1024 ** 3


def tiny_png(width: int = 8, height: int = 8, value: int = 128, text: dict | None = None) -> bytes:
    """An 8-bit grayscale PNG; with value=None a checkerboard."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            rows.append(value if value is not None else (255 if (x + y) % 2 else 0))
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
    for key, val in (text or {}).items():
        out += chunk(b"tEXt", key.encode("latin-1") + b"\x00" + val.encode("latin-1"))
    out += chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")
    return out


OBJECT_INFO = {
    "CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["sd_xl_base_1.0.safetensors", "dreamshaper_8.safetensors"], {}]}}},
    "CLIPTextEncode": {"input": {"required": {"text": ["STRING", {"multiline": True}], "clip": ["CLIP"]}}},
    "EmptyLatentImage": {"input": {"required": {"width": ["INT", {}], "height": ["INT", {}], "batch_size": ["INT", {}]}}},
    "PrimitiveInt": {"input": {"required": {"value": ["INT", {}]}}},
    "Seed (rgthree)": {"input": {"required": {"seed": ["INT", {}]}}},
    "KSampler": {"input": {"required": {"seed": ["INT", {}], "steps": ["INT", {}], "cfg": ["FLOAT", {}],
                                        "sampler_name": [["euler", "dpmpp_2m"], {}], "scheduler": [["normal", "karras"], {}],
                                        "denoise": ["FLOAT", {}], "model": ["MODEL"], "positive": ["CONDITIONING"],
                                        "negative": ["CONDITIONING"], "latent_image": ["LATENT"]}}},
    "VAEDecode": {"input": {"required": {"samples": ["LATENT"], "vae": ["VAE"]}}},
    "SaveImage": {"input": {"required": {"images": ["IMAGE"], "filename_prefix": ["STRING", {}]}}},
    "LoraLoader": {"input": {"required": {"lora_name": ["COMBO", {"options": ["detail_tweaker.safetensors"]}]}}},
    "UNETLoader": {"input": {"required": {"unet_name": [["flux1-dev-fp8.safetensors"], {}]}}},
    "LoadImage": {"input": {"required": {"image": [[], {"image_upload": True}]}}},
    "ImageCrop": {"input": {"required": {"image": ["IMAGE"], "width": ["INT", {}], "height": ["INT", {}],
                                         "x": ["INT", {}], "y": ["INT", {}]}}},
    "ImageScale": {"input": {"required": {"image": ["IMAGE"], "upscale_method": [["nearest-exact", "lanczos"], {}],
                                          "width": ["INT", {}], "height": ["INT", {}], "crop": [["disabled", "center"], {}]}}},
    "VAEEncode": {"input": {"required": {"pixels": ["IMAGE"], "vae": ["VAE"]}}},
    "SolidMask": {"input": {"required": {"value": ["FLOAT", {}], "width": ["INT", {}], "height": ["INT", {}]}}},
    "FeatherMask": {"input": {"required": {"mask": ["MASK"], "left": ["INT", {}], "top": ["INT", {}],
                                           "right": ["INT", {}], "bottom": ["INT", {}]}}},
    "ImageCompositeMasked": {"input": {"required": {"destination": ["IMAGE"], "source": ["IMAGE"], "x": ["INT", {}],
                                                    "y": ["INT", {}], "resize_source": ["BOOLEAN", {}]},
                                       "optional": {"mask": ["MASK"]}}},
}


class FakeComfy:
    def __init__(self):
        self.mode = "ok"  # ok | oom | invalid | busy | slow
        self.view_value: int | None = None  # None: a checkerboard image; a number: one flat gray value
        self.view_bytes: bytes | None = None  # served by /view in place of the image above
        self.fail_paths: dict[str, int] = {}  # path prefix -> HTTP status the server answers with instead
        self.system = {"os": "posix", "python_version": "3.12.4 (main)", "comfyui_version": "0.45.0",
                       "pytorch_version": "2.9.0+cu128", "argv": ["main.py", "--lowvram"],
                       "ram_total": 32 * GB, "ram_free": 20 * GB}
        self.devices = [{"name": "cuda:0 NVIDIA GeForce RTX 4060 Ti", "type": "cuda",
                         "vram_total": 16 * GB, "vram_free": 15 * GB}]
        self.submitted: list[dict] = []
        self.uploads: list[str] = []
        self.history: dict[str, dict] = {}
        self.freed = 0
        self.interrupted = 0
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code: int, body, content_type: str = "application/json"):
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                parts = urlsplit(self.path)
                failing = next((code for prefix, code in server.fail_paths.items() if parts.path.startswith(prefix)), None)
                if failing:
                    return self._send(failing, {"error": "failing on purpose"})
                if parts.path == "/system_stats":
                    return self._send(200, {"system": server.system, "devices": server.devices})
                if parts.path == "/queue":
                    busy = server.mode == "busy"
                    return self._send(200, {"queue_running": [[0, "other", {}, {}, []]] if busy else [], "queue_pending": []})
                if parts.path == "/object_info":
                    return self._send(200, OBJECT_INFO)
                if parts.path.startswith("/history/"):
                    pid = parts.path.split("/", 2)[2]
                    item = server.history.get(pid)
                    return self._send(200, {pid: item} if item else {})
                if parts.path == "/view":
                    q = parse_qs(parts.query)
                    if q.get("filename", [""])[0].endswith(".png"):
                        image = tiny_png(16, 16, server.view_value) if server.view_bytes is None else server.view_bytes
                        return self._send(200, image, "image/png")
                    return self._send(404, {"error": "not found"})
                return self._send(404, {"error": "unknown path"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                path = urlsplit(self.path).path
                failing = next((code for prefix, code in server.fail_paths.items() if path.startswith(prefix)), None)
                if failing:
                    return self._send(failing, {"error": "failing on purpose"})
                if path == "/upload/image":
                    found = re.search(rb'filename="([^"]+)"', raw)
                    name = found.group(1).decode() if found else "upload.png"
                    server.uploads.append(name)
                    return self._send(200, {"name": name, "subfolder": "", "type": "input"})
                if path == "/prompt":
                    body = json.loads(raw)
                    prompt = body["prompt"]
                    server.submitted.append(prompt)
                    for nid, node in prompt.items():
                        if node["class_type"] not in OBJECT_INFO:
                            return self._send(400, {"error": {"type": "missing_node_type",
                                                              "message": f"Node '{node['class_type']}' not found. The custom node may not be installed.",
                                                              "details": f"Node ID '#{nid}'"}, "node_errors": {}})
                        if node["class_type"] == "CheckpointLoaderSimple":
                            options = OBJECT_INFO["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"]
                            if node["inputs"]["ckpt_name"] not in options[0]:
                                return self._send(400, {
                                    "error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation", "details": ""},
                                    "node_errors": {nid: {"class_type": "CheckpointLoaderSimple", "dependent_outputs": [],
                                                          "errors": [{"type": "value_not_in_list", "message": "Value not in list",
                                                                      "details": f"ckpt_name: '{node['inputs']['ckpt_name']}' not in {options[0]}",
                                                                      "extra_info": {"input_name": "ckpt_name", "input_config": options,
                                                                                     "received_value": node["inputs"]["ckpt_name"]}}]}}})
                    pid = uuid.uuid4().hex
                    if server.mode == "oom":
                        server.history[pid] = {"outputs": {}, "status": {"status_str": "error", "completed": False, "messages": [
                            ["execution_start", {"prompt_id": pid}],
                            ["execution_error", {"prompt_id": pid, "node_id": "6", "node_type": "KSampler",
                                                 "exception_type": "torch.OutOfMemoryError",
                                                 "exception_message": "Allocation on device. CUDA out of memory. Tried to allocate 2.00 GiB",
                                                 "traceback": ["  File \"execution.py\", line 1, in execute\n"]}]]}}
                    else:
                        server.history[pid] = {"outputs": {"7": {"images": [{"filename": f"ComfyUI_{len(server.history):05d}_.png", "subfolder": "", "type": "output"}]}},
                                               "status": {"status_str": "success", "completed": True, "messages": []}}
                    return self._send(200, {"prompt_id": pid, "number": len(server.submitted), "node_errors": {}})
                if path == "/free":
                    server.freed += 1
                    return self._send(200, {})
                if path == "/interrupt":
                    server.interrupted += 1
                    return self._send(200, {})
                if path == "/queue":
                    return self._send(200, {})
                return self._send(404, {"error": "unknown path"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()
