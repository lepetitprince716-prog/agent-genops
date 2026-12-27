"""The three requests this add-on knows, after https://image.novelai.net/docs/index.html as it stood on 2026-12-22.
Each is made because the person pressed something. Nothing is tried a second time by itself."""
from __future__ import annotations

import base64
import http.client
import io
import json
import os
import socket
import ssl
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from ...hub import Trouble
from .price import Account

AT = "https://image.novelai.net"
_WHO = "Underlight-Sketchiii/0.1 (+https://github.com/lepetitprince716-prog/agent-genops)"
_MOST = 80_000_000
_LONG = 180


class LineBroke(Exception):
    """The wish was sent and no whole answer came. Nobody here knows whether the picture was drawn."""


def account(key: str) -> Account:
    try:
        told = json.loads(_ask(key, "/user/subscription"))
    except ValueError:
        raise Trouble("novelai_away") from None
    left, usage = told.get("trainingStepsLeft") or {}, told.get("usage")
    return Account(
        tier=int(told.get("tier") or 0), active=bool(told.get("active")), anlas=int(left.get("fixedTrainingStepsLeft") or 0) + int(left.get("purchasedTrainingSteps") or 0),
        allowance=int(usage["percent"]) + int(usage.get("purchasedPercent") or 0) if usage else None, used_up=bool(usage and usage.get("isNegative")),
        at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def draw(key: str, wish: dict[str, Any]) -> bytes:
    """One picture, as the file the service made."""
    came = _ask(key, "/ai/generate-image", wish, seconds=_LONG)
    try:
        if came.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(came)) as box:
                return box.read(box.namelist()[0])
        return base64.b64decode(json.loads(came)["images"][0]["image"])
    except (ValueError, LookupError, TypeError, zipfile.BadZipFile):
        raise LineBroke from None


def wish(model: str, prompt: str, settings: dict[str, Any]) -> dict[str, Any]:
    """`a scene | one person | another`: what stands behind the bars goes into boxes of its own, as on the service's page."""
    base, *people = [part.strip() for part in prompt.split("|")]
    undesired = str(settings.get("undesired") or "")

    def said(words: str, each: list[str]) -> dict[str, Any]:
        return {"caption": {"base_caption": words, "char_captions": [{"char_caption": one, "centers": [{"x": 0.5, "y": 0.5}]} for one in each]}, "use_coords": False, "use_order": True}

    return {
        "input": base, "model": model, "action": "generate",
        "parameters": {
            "params_version": 4 if model.startswith("nai-diffusion-5") else 3, "width": settings["width"], "height": settings["height"], "scale": settings["cfg"], "sampler": settings["sampler"], "steps": settings["steps"],
            "seed": settings["seed"] % 2**32, "n_samples": 1, "noise_schedule": settings["scheduler"], "cfg_rescale": 0, "ucPreset": 3, "qualityToggle": False, "sm": False, "sm_dyn": False, "dynamic_thresholding": False,
            "legacy": False, "legacy_v3_extend": False, "add_original_image": False, "prompt": base, "negative_prompt": undesired,
            "v4_prompt": said(base, people), "v4_negative_prompt": {**said(undesired, [""] * len(people)), "legacy_uc": False},
        },
    }


def _ask(key: str, path: str, given: dict[str, Any] | None = None, seconds: float = 20) -> bytes:
    headers = {"Authorization": f"Bearer {key}", "User-Agent": _WHO, "Accept": "application/json", **({"Content-Type": "application/json"} if given else {})}
    request = urllib.request.Request(_at() + path, data=json.dumps(given).encode() if given else None, headers=headers)
    try:
        with urllib.request.build_opener(_StayHere, *([] if _at() == AT else [urllib.request.ProxyHandler({})])).open(request, timeout=seconds) as answer:
            came = answer.read(_MOST)
            if (length := answer.headers.get("Content-Length")) and len(came) < int(length):
                raise http.client.IncompleteRead(came)
            return came
    except urllib.error.HTTPError as error:
        if error.code >= 500:
            raise (LineBroke if given else Trouble("novelai_away")) from None
        raise _refusal(error, key) from None
    except urllib.error.URLError as error:
        # Only a connection that was never made is certain not to have carried anything.
        if not given or isinstance(error.reason, (ConnectionRefusedError, socket.gaierror, ssl.SSLCertVerificationError)):
            raise Trouble("novelai_away") from None
        raise LineBroke from None
    except (OSError, http.client.HTTPException):
        raise (LineBroke if given else Trouble("novelai_away")) from None


class _StayHere(urllib.request.HTTPRedirectHandler):
    """The key goes to the one address and is carried nowhere else."""

    def redirect_request(self, *_: Any, **__: Any) -> None:
        return None


def _refusal(error: urllib.error.HTTPError, key: str) -> Trouble:
    code = {401: "novelai_wrong_key", 402: "novelai_no_anlas", 429: "novelai_busy"}.get(error.code)
    if code:
        return Trouble(code)
    try:
        said = str(json.loads(error.read(4000)).get("message") or "")
    except (OSError, ValueError, AttributeError):
        said = ""
    return Trouble("novelai_refused", said=f"{error.code} {said.replace(key, '...')}".strip()[:200])


def _at() -> str:
    """A test may put a service of its own on this computer in its place, and nothing else."""
    other = os.environ.get("UNDERLIGHT_NOVELAI_AT", "")
    return other if urlsplit(other).hostname in ("127.0.0.1", "localhost") else AT
