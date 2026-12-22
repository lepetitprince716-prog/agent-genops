from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from aiohttp import web

from . import imaging


def open_door(server: Any, home: Path) -> None:
    """The pictures of a training, for the page and for an AI that may see them."""

    @server.routes.get("/underlight/training/{training}/shown/{name}")
    async def shown(request: web.Request) -> web.StreamResponse:
        return _file(home, request, "shown", request.match_info["name"])

    @server.routes.get("/underlight/training/{training}/picture/{name}")
    async def picture(request: web.Request) -> web.StreamResponse:
        found = _path(home, request, "pictures", request.match_info["name"])
        width = min(max(int(request.query.get("width", "512")), 64), 1536)
        small = await asyncio.to_thread(imaging.small, found, found.parents[1] / "shown" / f"{found.stem}-{width}.webp", width)
        return web.FileResponse(small, headers={"Cache-Control": "private, max-age=3600"})


def _file(home: Path, request: web.Request, *inside: str) -> web.FileResponse:
    return web.FileResponse(_path(home, request, *inside), headers={"Cache-Control": "no-cache"})


def _path(home: Path, request: web.Request, *inside: str) -> Path:
    path = home.joinpath(request.match_info["training"], *inside).resolve()
    if not path.is_relative_to(home.resolve()) or not path.is_file() or path.suffix not in (".webp", ".png", ".jpg"):
        raise web.HTTPNotFound()
    return path
