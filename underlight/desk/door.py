from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from urllib.parse import unquote

from aiohttp import web

from ..hub import Call, Comfy, Trouble, http_door, places, settings, texts
from . import looks, themes, wallpaper


def ahead(call: Call, language: str) -> tuple[str, tuple[str, ...]]:
    """The language `open_page` will answer in, and the letters every first view in it is written with. English takes the Latin ones of the Chinese hand."""
    language = texts.nearest(language or settings.read(call).get("desk", {}).get("language") or call.language)
    return language, ("hand-zh-Hans-latin",) if language == "en" else (f"pen-{language}", f"hand-{language}-0", f"hand-{language}-latin")


def open_door(server: Any) -> None:
    """The colours every page waits for, and the picture behind them."""
    http_door.chosen.bring(SimpleNamespace(ahead=ahead))

    def call_of(request: web.Request) -> Call:
        start = places.last_start()
        return Call(texts.nearest(request.query.get("language") or request.headers.get("Accept-Language", "en")), "page", start.places, Comfy(start.url), far=http_door.from_afar(request))

    @server.routes.get("/underlight/theme.css")
    @http_door.ours
    async def colours(request: web.Request) -> web.StreamResponse:
        """`try` is a look nobody has chosen yet, as JSON: what is being pulled at. `pieces` gives all themes, each for its small piece."""
        try:
            tried = json.loads(request.query.get("try", "null"))
        except ValueError:
            raise web.HTTPBadRequest(text="not JSON") from None
        now = themes.parsed(tried) if tried else await asyncio.to_thread(themes.look, call_of(request))
        return web.Response(text=themes.sheet(now, "pieces" in request.query), content_type="text/css", headers={"Cache-Control": "no-store"})

    @server.routes.get("/underlight/wallpaper/{name}")
    @http_door.ours
    async def picture(request: web.Request) -> web.StreamResponse:
        path = wallpaper.path_of(call_of(request), request.match_info["name"])
        if path is None:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Content-Type": "image/webp", "Cache-Control": "private, max-age=31536000, immutable"})

    @server.routes.post("/underlight/wallpaper")
    @http_door.ours
    async def lay(request: web.Request) -> web.StreamResponse:
        """A file from the page goes straight into the person's own folder, and not through ComfyUI's input folder, where every workflow lists it."""
        if request.headers.get("X-Underlight") != "1":
            raise web.HTTPForbidden(text="the header X-Underlight is missing")
        call, body, name = call_of(request), bytearray(), unquote(request.query.get("name", ""))[:120]
        try:
            if call.far:
                raise Trouble("at_the_computer")
            async for piece in request.content.iter_chunked(1 << 20):
                body += piece
                if len(body) > wallpaper.LARGEST_FILE:
                    raise Trouble("wallpaper_too_large", given=name)
            now = await asyncio.to_thread(looks.lay, call, bytes(body), name)
        except Trouble as trouble:
            return web.json_response({"ok": False, "trouble": trouble.told(call.language)})
        except OSError as error:
            if (full := Trouble.of_the_disk(error)) is None:
                raise
            return web.json_response({"ok": False, "trouble": full.told(call.language)})
        return web.json_response({"ok": True, "result": now, "next": None})
