from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Refused(Exception):
    """ComfyUI answered, and the answer was no."""

    def __init__(self, status: int, body: Any) -> None:
        super().__init__(status, body)
        self.status, self.body = status, body


class Comfy:
    """The running ComfyUI, over its own HTTP interface."""

    def __init__(self, url: str) -> None:
        self.url = url.rstrip("/")

    def get(self, path: str, timeout: float = 10) -> Any:
        return self._ask(urllib.request.Request(self.url + path), timeout)

    def post(self, path: str, body: Any, timeout: float = 30, headers: dict[str, str] | None = None) -> Any:
        known = {"Content-Type": "application/json", "X-Underlight": "1", **(headers or {})}
        return self._ask(urllib.request.Request(self.url + path, json.dumps(body).encode(), known), timeout)

    def bytes(self, path: str, timeout: float = 30) -> bytes:
        with _direct.open(self.url + path, timeout=timeout) as answer:
            return answer.read()

    def has_underlight(self) -> bool:
        """Whether our desk is behind this address. One that is too busy to answer still counts; a closed one or another program does not."""
        try:
            self.get("/underlight/operations", timeout=5)
            return True
        except TimeoutError:
            return True
        except urllib.error.URLError as error:
            return isinstance(error.reason, TimeoutError)
        except (OSError, ValueError, Refused):
            return False

    def answers(self) -> bool:
        try:
            self.get("/prompt", timeout=2)
            return True
        except (OSError, ValueError, Refused):
            return False

    def _ask(self, request: urllib.request.Request, timeout: float) -> Any:
        try:
            with _direct.open(request, timeout=timeout) as answer:
                raw = answer.read()
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                body = json.loads(raw)
            except ValueError:
                body = raw.decode("utf-8", "replace")[:400]
            raise Refused(error.code, body) from None
        return json.loads(raw) if raw.strip() else None
