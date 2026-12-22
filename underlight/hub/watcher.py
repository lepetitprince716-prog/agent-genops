from __future__ import annotations

import asyncio
import json

import aiohttp

from . import jobs


async def watch(url: str) -> None:
    """Listen to ComfyUI as our own client for as long as it runs."""
    while True:
        try:
            async with aiohttp.ClientSession() as session, session.ws_connect(f"{url}/ws?clientId={jobs.CLIENT}", heartbeat=30, max_msg_size=0) as socket:
                async for message in socket:
                    if message.type is aiohttp.WSMsgType.TEXT:
                        await asyncio.to_thread(jobs.hear, json.loads(message.data))
        except (aiohttp.ClientError, OSError):
            pass
        await asyncio.sleep(0.5)
