from __future__ import annotations

from typing import Any

from aiohttp import web

from ..hub import http_door, places
from . import store


def open_door(server: Any) -> None:
    @server.routes.get("/underlight/forms/{key:[0-9a-f]+}")
    @http_door.ours
    async def forms(request: web.Request) -> web.StreamResponse:
        path = store.path_of(places.inside().data, request.match_info["key"])
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Content-Type": "application/octet-stream", "Content-Encoding": "deflate", "Cache-Control": "private, max-age=86400"})
