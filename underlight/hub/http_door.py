from __future__ import annotations

import asyncio
import json
import mimetypes
from typing import Any
from urllib.parse import urlsplit

from aiohttp import web

from . import operations, pictures, places, texts
from .call import Call, Door
from .comfy import Comfy
from .watcher import watch

PAGE = places.PACK / "desk" / "page"
_LOCAL = {"127.0.0.1", "localhost", "::1"}


def open_door(server: Any) -> None:
    from comfy.cli_args import args

    host = "127.0.0.1" if args.listen in ("127.0.0.1", "0.0.0.0", "::", "0.0.0.0,::") else args.listen.split(",")[0]
    url = f"http://{host}:{args.port}"
    here = places.inside()
    places.remember(url, here)
    comfy = Comfy(url)
    routes = server.routes
    server.loop.create_task(watch(url))

    def call_of(request: web.Request) -> Call:
        door: Door = "chat" if request.headers.get("X-Underlight-Door") == "chat" else "shell" if request.headers.get("X-Underlight-Door") == "shell" else "page"
        language = request.query.get("language") or request.headers.get("Accept-Language", "en")
        return Call(texts.nearest(language), door, here, comfy)

    @routes.get("/underlight")
    async def front(request: web.Request) -> web.StreamResponse:
        raise web.HTTPFound("/underlight/")

    @routes.get("/underlight/")
    async def page(request: web.Request) -> web.StreamResponse:
        return _file(PAGE / "index.html")

    @routes.get("/underlight/page/{path:.+}")
    async def part(request: web.Request) -> web.StreamResponse:
        path = (PAGE / request.match_info["path"]).resolve()
        if not path.is_relative_to(PAGE.resolve()) or not path.is_file():
            raise web.HTTPNotFound()
        return _file(path)

    @routes.get("/underlight/picture/{sheet}/{version}")
    async def picture(request: web.Request) -> web.StreamResponse:
        match = request.match_info
        body, kind = await asyncio.to_thread(pictures.shown, call_of(request), match["sheet"], match["version"], request.query.get("width", ""), request.query.get("part", ""))
        return web.Response(body=body, content_type=kind, headers={"Cache-Control": "private, max-age=3600"})

    @routes.get("/underlight/texts/{language}")
    async def words(request: web.Request) -> web.StreamResponse:
        language = texts.nearest(request.match_info["language"])
        return web.json_response({"language": language, "texts": texts.load(language)})

    @routes.get("/underlight/operations")
    async def list_operations(request: web.Request) -> web.StreamResponse:
        call = call_of(request)
        return web.json_response([{"name": op.name, "about": op.about, "schema": op.schema, "writes": op.writes} for op in operations.offered(call.door)])

    @routes.post("/underlight/do/{name}")
    async def do(request: web.Request) -> web.StreamResponse:
        _only_ours(request)
        try:
            given = json.loads(await request.text() or "{}")
        except ValueError:
            raise web.HTTPBadRequest(text="not JSON") from None
        answer = await asyncio.to_thread(operations.run, request.match_info["name"], given, call_of(request))
        return web.json_response(answer)


def _only_ours(request: web.Request) -> None:
    """A web page elsewhere cannot send this header without a permission we never give."""
    host = urlsplit(f"//{request.headers.get('Host', '')}").hostname
    if request.headers.get("X-Underlight") != "1" or (request.remote in _LOCAL and host not in _LOCAL):
        raise web.HTTPForbidden()


def _file(path: Any) -> web.FileResponse:
    kind = "text/javascript" if path.suffix in (".js", ".mjs") else mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return web.FileResponse(path, headers={"Content-Type": kind, "Cache-Control": "no-cache"})
