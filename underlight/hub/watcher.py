from __future__ import annotations

import asyncio
import json
import logging
import struct
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import aiohttp

from . import jobs
from .call import Call

log = logging.getLogger("underlight")
_PREVIEW_WITH_METADATA = 4
_ABILITIES = {"type": "feature_flags", "data": {"supports_preview_metadata": True}}


async def watch(call: Call) -> None:
    """Listen to ComfyUI as our own client for as long as it runs. One thread, so that messages are taken in order."""
    ears = ThreadPoolExecutor(1, "underlight ears")

    async def take(act: Callable[..., None], *given: Any) -> None:
        try:
            await asyncio.get_running_loop().run_in_executor(ears, act, *given)
        except Exception:
            log.exception("a message from ComfyUI was not understood")

    await take(jobs.recover, call)
    url = f"{call.running().url}/ws?clientId={jobs.CLIENT}"
    while True:
        try:
            async with aiohttp.ClientSession() as session, session.ws_connect(url, heartbeat=30, max_msg_size=0) as socket:
                # ComfyUI names the job a preview belongs to only for clients that say this first.
                await socket.send_json(_ABILITIES)
                await take(jobs.reconcile)
                async for message in socket:
                    if message.type is aiohttp.WSMsgType.TEXT:
                        await take(jobs.hear, json.loads(message.data))
                    elif message.type is aiohttp.WSMsgType.BINARY and (seen := preview(message.data)):
                        await take(jobs.see, *seen)
        except (aiohttp.ClientError, OSError, ValueError):
            pass
        await asyncio.sleep(0.5)


def preview(raw: bytes) -> tuple[str, bytes, str] | None:
    """The job, the picture and its kind out of a binary message; None for messages that are something else."""
    if len(raw) < 8 or struct.unpack(">I", raw[:4])[0] != _PREVIEW_WITH_METADATA:
        return None
    end = 8 + struct.unpack(">I", raw[4:8])[0]
    about = json.loads(raw[8:end])
    return about.get("prompt_id", ""), raw[end:], about.get("image_type", "image/jpeg")
