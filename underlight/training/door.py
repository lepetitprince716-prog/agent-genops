from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from aiohttp import web

from ..hub import http_door
from . import beside, formats, imaging
from .choosing import INCOMING

_LARGEST = 400_000_000


def open_door(server: Any, home: Path) -> None:
    """The page of the trainings, the way in for pictures dropped onto it, and their pictures for the page and for an AI that may see them."""
    routes = server.routes

    @routes.get("/underlight/training")
    async def front(request: web.Request) -> web.StreamResponse:
        raise web.HTTPFound("/underlight/training/")

    @routes.get("/underlight/training/")
    @http_door.ours
    async def page(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(http_door.PAGE / "training" / "index.html", headers={"Cache-Control": "no-cache"})

    @routes.post("/underlight/training/incoming/{batch}")
    @http_door.ours
    async def incoming(request: web.Request) -> web.StreamResponse:
        batch, name = request.match_info["batch"], Path(request.query.get("name", "")).name
        if request.headers.get("X-Underlight") != "1" or http_door.from_afar(request) or not batch.isalnum() or Path(name).suffix.lower() not in formats.SUFFIXES | set(beside.SUFFIXES) and name != beside.LIST:
            raise web.HTTPForbidden()
        folder = home / INCOMING / batch / Path(request.query.get("folder", "")).name
        folder.mkdir(parents=True, exist_ok=True)
        target = next(path for n in range(1, 10000) if not (path := folder / (name if n == 1 else f"{Path(name).stem} {n}{Path(name).suffix}")).exists())
        size = 0
        with open(target, "xb") as file:
            async for piece in request.content.iter_chunked(1 << 20):
                size += len(piece)
                if size > _LARGEST:
                    raise web.HTTPRequestEntityTooLarge(_LARGEST, size)
                file.write(piece)
        return web.json_response({"ok": True})

    @routes.get("/underlight/training/{training}/shown/{name}")
    @http_door.ours
    async def shown(request: web.Request) -> web.StreamResponse:
        return _file(home, request, "shown", request.match_info["name"])

    @routes.get("/underlight/training/{training}/picture/{name}")
    @http_door.ours
    async def picture(request: web.Request) -> web.StreamResponse:
        return await _small(request, _path(home, request, "pictures", request.match_info["name"]), "")

    @routes.get("/underlight/training/{training}/drawn/{name}")
    @http_door.ours
    async def drawn(request: web.Request) -> web.StreamResponse:
        return await _small(request, _path(home, request, "sheet", request.match_info["name"]), "drawn-")

    @routes.get("/underlight/training/{training}/sample/{step}")
    @http_door.ours
    async def sample(request: web.Request) -> web.StreamResponse:
        """`step` and not a file name: every start of the trainer writes into a folder of its own."""
        from . import state

        place = _path(home, request, "job.json", kinds=(".json",)).parent
        run = state.load(place).run
        found = next((s for s in run.samples if str(s.step) == request.match_info["step"]), None) if run else None
        if found is None:
            raise web.HTTPNotFound()
        return web.FileResponse(place / found.file, headers={"Cache-Control": "private, max-age=3600"})


async def _small(request: web.Request, found: Path, before: str) -> web.StreamResponse:
    width = request.query.get("width", "512")
    width = min(max(int(width) if width.isdigit() else 512, 64), 1536)
    small = await asyncio.to_thread(imaging.small, found, found.parents[1] / "shown" / f"{before}{found.stem}-{width}.jpg", width)
    return web.FileResponse(small, headers={"Cache-Control": "private, max-age=3600"})


def _file(home: Path, request: web.Request, *inside: str) -> web.FileResponse:
    return web.FileResponse(_path(home, request, *inside), headers={"Cache-Control": "no-cache"})


def _path(home: Path, request: web.Request, *inside: str, kinds: tuple[str, ...] = (".webp", ".png", ".jpg")) -> Path:
    path = home.joinpath(request.match_info["training"], *inside).resolve()
    if not path.is_relative_to(home.resolve()) or not path.is_file() or path.suffix not in kinds:
        raise web.HTTPNotFound()
    return path
