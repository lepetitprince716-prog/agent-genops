from __future__ import annotations

import asyncio
import logging
import struct
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import aiohttp

from . import jobs
from .call import Call
from .comfy import UNSIGNED
from .parsing import parsed

log = logging.getLogger("underlight")
_PREVIEW_WITH_METADATA = 4
_PICTURES = ("image/jpeg", "image/png", "image/webp")
# ComfyUI forgets a listener when an older connection of the same name ends late. News that reaches us only by asking means just that.
_SILENCE = 3
_ABILITIES = {"type": "feature_flags", "data": {"supports_preview_metadata": True}}


async def watch(call: Call) -> None:
    """Listen to ComfyUI as our own client for as long as it runs. One thread, so that messages are taken in order."""
    ears = ThreadPoolExecutor(1, "underlight ears")

    async def take(act: Callable[..., Any], *given: Any) -> Any:
        try:
            return await asyncio.get_running_loop().run_in_executor(ears, act, *given)
        except Exception:
            log.exception("a message from ComfyUI was not understood")

    await take(jobs.recover, call)
    url = f"{call.running().url}/ws?clientId={jobs.CLIENT}"
    while True:
        try:
            async with aiohttp.ClientSession() as session, session.ws_connect(url, heartbeat=30, max_msg_size=0, ssl=UNSIGNED) as socket:
                # ComfyUI names the job a preview belongs to only for clients that say this first.
                await socket.send_json(_ABILITIES)
                await take(jobs.reconcile)
                while True:
                    try:
                        message = await socket.receive(timeout=_SILENCE)
                    except asyncio.TimeoutError:
                        if await take(jobs.reconcile):
                            break
                        continue
                    if message.type is aiohttp.WSMsgType.TEXT:
                        if told := _told(message.data):
                            await take(jobs.hear, told)
                    elif message.type is aiohttp.WSMsgType.BINARY:
                        if seen := preview(message.data):
                            await take(jobs.see, *seen)
                    else:
                        break
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            pass
        await asyncio.sleep(0.5)


def preview(raw: bytes) -> tuple[str, bytes, str] | None:
    """The job, the picture and its kind out of a binary message; None for messages that are something else."""
    if len(raw) < 8 or struct.unpack(">I", raw[:4])[0] != _PREVIEW_WITH_METADATA:
        return None
    end = 8 + struct.unpack(">I", raw[4:8])[0]
    about = _told(raw[8:end])
    return str(about.get("prompt_id", "")), raw[end:], kind if (kind := about.get("image_type")) in _PICTURES else _PICTURES[0]


def _told(raw: str | bytes) -> dict[str, Any]:
    """What a message says. Other packs send theirs over the same line, in any shape."""
    try:
        told = parsed(raw)
    except ValueError:
        return {}
    return told if isinstance(told, dict) else {}
