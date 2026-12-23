from __future__ import annotations

from typing import Any

from aiohttp import web

from ..hub import places
from ..hub.http_door import ours
from . import figure


def open_door(server: Any) -> None:
    @server.routes.get("/underlight/figure/{key:[0-9a-f]+}")
    @ours
    async def shown(request: web.Request) -> web.StreamResponse:
        path = figure.path_of(places.inside().data, request.match_info["key"])
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Content-Type": "image/webp", "Cache-Control": "private, max-age=86400"})
