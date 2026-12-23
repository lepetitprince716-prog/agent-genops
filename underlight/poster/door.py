from __future__ import annotations

from typing import Any

from aiohttp import web

from ..hub import places
from ..hub.http_door import ours
from .faces import faces


def open_door(server: Any) -> None:
    @server.routes.get("/underlight/font/{id}")
    @ours
    async def font(request: web.Request) -> web.StreamResponse:
        folder = places.inside().data / "fonts"
        face = next((face for face in faces() if face.id == request.match_info["id"]), None)
        if face is None or not face.ready(folder):
            raise web.HTTPNotFound()
        return web.FileResponse(face.path(folder), headers={"Content-Type": "font/ttf", "Cache-Control": "private, max-age=604800"})
