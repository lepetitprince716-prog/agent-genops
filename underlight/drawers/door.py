from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from ..hub import Call, Trouble, places
from ..hub.comfy import Comfy
from ..hub.http_door import ours
from . import faces
from .files import WEIGHTS
from .library import library


def open_door(server: Any) -> None:
    """The reduced pictures of the drawers, and an ear for what ComfyUI is asked to run."""

    def call() -> Call:
        start = places.last_start()
        return Call("en", "page", start.places, Comfy(start.url))

    @server.routes.get("/underlight/drawers/face/{id}")
    @ours
    async def face(request: web.Request) -> web.StreamResponse:
        width = request.query.get("width", "480")
        try:
            body = await asyncio.to_thread(faces.of, call(), request.match_info["id"], int(width) if width.isdigit() else 480)
        except Trouble:
            raise web.HTTPNotFound() from None
        return web.Response(body=body, content_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})

    def seen(asked: dict[str, Any]) -> dict[str, Any]:
        names = {value for node in (asked.get("prompt") or {}).values() if isinstance(node, dict) for value in (node.get("inputs") or {}).values() if isinstance(value, str) and value.lower().endswith(WEIGHTS)}
        if names:
            asyncio.get_running_loop().run_in_executor(None, library(call()).note_used, names)
        return asked

    server.add_on_prompt_handler(seen)
