# SPDX-License-Identifier: Apache-2.0
"""Minimal client for the ComfyUI server API, standard library only."""

from __future__ import annotations

import http.client
import ipaddress
import json
import mimetypes
import os
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

DEFAULT_URL = "http://127.0.0.1:8188"
# Ports a local ComfyUI commonly listens on: the portable/manual default and the desktop app's.
# 8188 is ComfyUI's default everywhere. The desktop app moves a build to the next free port when 8188 is
# busy, and builds migrated from the older desktop app keep its port 8000.
COMMON_PORTS = (8188, 8189, 8190, 8000)


class ServerError(Exception):
    """The server could not be reached, or it answered with an HTTP error.

    kind: "http" (it answered with an error status), "refused", "timeout", "tls", "dns" or "other".
    """

    def __init__(self, message: str, status: int | None = None, body: Any = None, kind: str = "http"):
        super().__init__(message)
        self.status = status
        self.body = body
        self.kind = kind


def _failure_kind(reason: Any) -> str:
    if isinstance(reason, ssl.SSLError):
        return "tls"
    if isinstance(reason, ConnectionRefusedError):
        return "refused"
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(reason, socket.gaierror):
        return "dns"
    return "other"


def resolve_url(url: str | None = None) -> str:
    raw = (url or os.environ.get("COMFY_URL") or DEFAULT_URL).strip().rstrip("/")
    if "://" not in raw:
        raw = "http://" + raw
    return raw


def _is_local_host(host: str) -> bool:
    if host in ("localhost", "") or host.endswith(".localhost"):
        return True
    try:
        addr = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return addr.is_loopback or addr.is_private or addr.is_link_local


def _decode(body: bytes) -> Any:
    if not body:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return body.decode("utf-8", "replace")


class Client:
    def __init__(self, url: str | None = None, timeout: float = 30.0):
        self.base = resolve_url(url)
        self.timeout = timeout
        try:
            host = urllib.parse.urlsplit(self.base).hostname or ""
        except ValueError:
            host = ""  # the first request reports the bad address
        # A local ComfyUI must not be sent through a system or environment proxy.
        handlers = [urllib.request.ProxyHandler({})] if _is_local_host(host) else []
        self._opener = urllib.request.build_opener(*handlers)

    def _request(
        self,
        method: str,
        path: str,
        payload: Any = None,
        *,
        timeout: float | None = None,
        raw: bool = False,
        data: bytes | None = None,
        content_type: str | None = None,
    ) -> Any:
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        try:
            req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
            with self._opener.open(req, timeout=timeout or self.timeout) as resp:
                body = resp.read()
        except urllib.error.HTTPError as exc:
            body = _decode(exc.read())
            raise ServerError(f"HTTP {exc.code} from {path}", status=exc.code, body=body) from None
        except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ServerError(f"cannot reach {self.base}: {reason}", kind=_failure_kind(reason)) from None
        except http.client.InvalidURL as exc:
            raise ServerError(f"not a valid address: {self.base} ({exc})", kind="other") from None
        except http.client.HTTPException as exc:
            raise ServerError(f"{self.base} did not answer like a web server: {exc}", kind="other") from None
        except ValueError as exc:
            raise ServerError(f"not a valid address: {self.base} ({exc})", kind="other") from None
        if raw:
            return body
        decoded = _decode(body)
        return {} if decoded is None else decoded

    def system_stats(self) -> dict:
        return self._request("GET", "/system_stats")

    def queue(self) -> dict:
        return self._request("GET", "/queue")

    def object_info(self, node_type: str | None = None) -> dict:
        path = "/object_info"
        if node_type:
            path += "/" + urllib.parse.quote(node_type, safe="")
        return self._request("GET", path, timeout=max(self.timeout, 120.0))

    def submit(self, prompt: dict, client_id: str | None = None) -> dict:
        body = {"prompt": prompt, "client_id": client_id or uuid.uuid4().hex}
        return self._request("POST", "/prompt", body)

    def history(self, prompt_id: str | None = None, max_items: int | None = None) -> dict:
        path = "/history"
        if prompt_id:
            path += "/" + urllib.parse.quote(prompt_id, safe="")
        elif max_items:
            path += f"?max_items={int(max_items)}"
        return self._request("GET", path)

    def view(self, filename: str, subfolder: str = "", folder_type: str = "output") -> bytes:
        query = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": folder_type})
        return self._request("GET", "/view?" + query, raw=True, timeout=max(self.timeout, 120.0))

    def interrupt(self) -> None:
        self._request("POST", "/interrupt", {})

    def clear_queue(self) -> None:
        self._request("POST", "/queue", {"clear": True})

    def free(self) -> None:
        self._request("POST", "/free", {"unload_models": True, "free_memory": True})

    def upload_image(self, path: Path, overwrite: bool = True) -> dict:
        """Upload a local image into ComfyUI's input folder; returns {name, subfolder, type}."""
        boundary = uuid.uuid4().hex
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n".encode("utf-8"),
            path.read_bytes(),
            f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\n"
            f"{'true' if overwrite else 'false'}\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        return self._request(
            "POST",
            "/upload/image",
            data=b"".join(parts),
            content_type=f"multipart/form-data; boundary={boundary}",
            timeout=max(self.timeout, 120.0),
        )


def find_local_server(timeout: float = 2.0) -> str | None:
    """Return the URL of a ComfyUI answering on a common local port, or None."""
    for port in COMMON_PORTS:
        url = f"http://127.0.0.1:{port}"
        try:
            stats = Client(url, timeout=timeout).system_stats()
        except ServerError:
            continue
        if isinstance(stats, dict) and "system" in stats:
            return url
    return None
