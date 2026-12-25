from __future__ import annotations

import http.client
import json
import ssl
import urllib.error
import urllib.request
from typing import Any, Literal

# It is always the ComfyUI on this computer. A certificate it was given names another address than ours, or nobody signed it.
UNSIGNED = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
UNSIGNED.check_hostname, UNSIGNED.verify_mode = False, ssl.CERT_NONE
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=UNSIGNED))


def address(started_with: Any) -> str:
    """Where this computer itself reaches the ComfyUI that was started with these words. Python keeps `::` apart from IPv4: alone it hears nothing at 127.0.0.1."""
    heard = started_with.listen.split(",")
    own = next((own for own, everywhere in (("127.0.0.1", ("0.0.0.0", "")), ("::1", ("::",))) if {own, *everywhere} & {*heard}), heard[0])
    return f"{'https' if started_with.tls_keyfile and started_with.tls_certfile else 'http'}://{f'[{own}]' if ':' in own else own}:{started_with.port}"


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
        return self._ask(urllib.request.Request(self._address(path)), timeout)

    def post(self, path: str, body: Any, timeout: float = 30, headers: dict[str, str] | None = None) -> Any:
        known = {"Content-Type": "application/json", "X-Underlight": "1", **(headers or {})}
        return self._ask(urllib.request.Request(self._address(path), json.dumps(body).encode(), known), timeout)

    def bytes(self, path: str, timeout: float = 30, headers: dict[str, str] | None = None) -> bytes:
        try:
            with _direct.open(urllib.request.Request(self._address(path), headers=headers or {}), timeout=timeout) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            if headers is None:
                raise
            raise Refused(error.code, "") from None

    def state(self, patience: float) -> Literal["open", "busy", "closed", "other"]:
        """Whether our desk is behind this address. `busy`: it takes the call and does not answer in time. `other`: something answers that is not our desk."""
        try:
            self.get("/underlight/operations", timeout=patience)
            return "open"
        except TimeoutError:
            return "busy"
        except urllib.error.URLError as error:
            return "busy" if isinstance(error.reason, TimeoutError) else "closed"
        except OSError:
            return "closed"
        except (ValueError, Refused, http.client.HTTPException):
            return "other"

    def has_underlight(self) -> bool:
        """Also while it is too busy to answer."""
        return self.state(5) in ("open", "busy")

    def answers(self) -> bool:
        try:
            self.get("/prompt", timeout=2)
            return True
        except (OSError, ValueError, Refused):
            return False

    def _address(self, path: str) -> str:
        """ComfyUI has everything of its own below `/api` and is going to take it away elsewhere."""
        return self.url + (path if path.startswith(("/underlight", "/api/")) else f"/api{path}")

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


class Remembering:
    """A ComfyUI for the length of one answer, which would ask it the same again and again."""

    def __init__(self, comfy: Comfy) -> None:
        self._comfy = comfy
        self._said: dict[str, Any] = {}

    def get(self, path: str, **given: Any) -> Any:
        if path not in self._said:
            self._said[path] = self._comfy.get(path, **given)
        return self._said[path]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._comfy, name)

    def __eq__(self, other: object) -> bool:
        return self._comfy == getattr(other, "_comfy", other)

    def __hash__(self) -> int:
        return hash(self._comfy)
