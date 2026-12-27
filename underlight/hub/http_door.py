from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import locale
import mimetypes
import os
import posixpath
import re
import socket
import time
from collections.abc import Awaitable, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from functools import wraps
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from aiohttp import web

from . import errands, guests, jobs, operations, paths, pictures, places, requests, texts
from .call import Call, Door, Missed, Talk
from .comfy import Comfy, address
from .handed import Handed
from .troubles import Trouble
from .watcher import watch

PAGE = places.PACK / "desk" / "page"
FONTS = places.PACK / "fonts"
_DOORS: dict[str | None, Door] = {"chat": "chat", "shell": "shell"}
# Windows keeps the names of all kinds in its registry, where any program may change them.
_KINDS = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css"}
# Threads of our own: waiting for a picture would otherwise use up the few that ComfyUI's own web server shares.
_hands = ThreadPoolExecutor(48, "underlight")
_SHOWN_AT_ONCE = "private, max-age=3600, stale-while-revalidate=2592000"
"""A picture seen within the last month lies there at once, and the browser asks on the side whether it is still the same."""
_FOR_GOOD = "private, max-age=31536000, immutable"
_stamp = ""
"""Of the page's files, as they were when it was last opened."""
_held: dict[tuple[str, str], tuple[bytes, str]] = {}
"""The files under that stamp that a page has asked for. To read them from the disk each time takes longer than all else about them."""
_IMPORTED = re.compile(r"""^(?:import\s*|(?:import|export)\b[^'"`;()=]*?\bfrom\s*)(['"])([^'"]+)\1""", re.M)
_LOOKS, _BREATHES = 0.2, 10
"""Seconds between two looks for somebody who listens, and between two signs of life on their line."""
chosen = Handed("desk")
"""Says in which language the desk is going to speak, and with which letters."""
Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


class _Beside:
    def __init__(self, server: Any, routes: web.RouteTableDef) -> None:
        self._server, self.routes = server, routes

    def __getattr__(self, name: str) -> Any:
        return getattr(self._server, name)


@contextmanager
def beside(server: Any) -> Iterator[Any]:
    """The server on which the parts open their doors. What stands in ComfyUI's own table it serves without /api only for now, and warns of. The page of this desk has such an address, so its doors stand beside that table, under both."""
    routes = web.RouteTableDef()
    yield _Beside(server, routes)
    server.app.add_routes([web.RouteDef(route.method, before + route.path, route.handler, route.kwargs) for route in routes if isinstance(route, web.RouteDef) for before in ("", "/api")])


def open_door(server: Any) -> None:
    from comfy.cli_args import args

    comfy = Comfy(address(args))
    here = places.inside()
    places.remember(comfy.url, here)
    requests.bring_back(here)
    errands.bring_back(Call("en", "page", here, comfy))
    routes = server.routes
    server.loop.create_task(watch(Call("en", "page", here, comfy)))

    def call_of(request: web.Request) -> Call:
        language = request.query.get("language") or request.headers.get("Accept-Language", "en")
        try:
            patience = min(max(float(request.headers.get("X-Underlight-Patience", 45)), 0), 45)
        except ValueError:
            patience = 45
        far = from_afar(request)
        return Call(texts.nearest(language), door_of(request, far), here, comfy, patience=patience, ai=unquote(request.headers.get("X-Underlight-Ai", ""))[:40], who=request.headers.get("X-Underlight-Who", ""), talk=Talk.heard(request.headers.get("X-Underlight-Talk", "")), missed=Missed.heard(request.headers.get("X-Underlight-Missed", "")), far=far, chat=request.headers.get("X-Underlight-Chat", "") or request.headers.get("X-Underlight-Who", ""), thread=unquote(request.headers.get("X-Underlight-Thread", "")))

    async def off_the_loop(act: Callable[..., Any], *given: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(_hands, act, *given)

    @routes.get("/underlight")
    async def front(request: web.Request) -> web.StreamResponse:
        raise web.HTTPFound("/underlight/")

    @routes.get("/underlight/")
    @ours
    async def page(request: web.Request) -> web.StreamResponse:
        call = call_of(request)

        def its_front() -> web.Response:
            language, letters = chosen.ahead(call, request.query.get("language", "")) if chosen else (call.language, ())
            return front_of(PAGE / "index.html", language, letters)

        return await off_the_loop(its_front)

    @routes.get("/underlight/{folder:page|fonts}{stamp:(@[0-9a-f]+)?}/{path:.+}")
    @ours
    async def part(request: web.Request) -> web.StreamResponse:
        stamped = request.match_info["stamp"] == f"@{_stamp}"
        name = (request.match_info["folder"], request.match_info["path"])
        if stamped and (held := _held.get(name)):
            return _said(*held)
        folder = {"page": PAGE, "fonts": FONTS}[name[0]].resolve()
        path = (folder / request.match_info["path"]).resolve()
        if not path.is_relative_to(folder) or not path.is_file():
            raise web.HTTPNotFound()
        if not stamped:
            return _file(path)
        _held[name] = path.read_bytes(), _kind_of(path)
        return _said(*_held[name])

    @routes.get("/underlight/picture/{sheet}/{version}")
    @ours
    async def picture(request: web.Request) -> web.StreamResponse:
        ask, sheet, version = request.query.get, request.match_info["sheet"], request.match_info["version"]
        keeps = {"Cache-Control": "no-store" if sheet == "test" else _SHOWN_AT_ONCE}
        try:
            if ask("for") == "ai":
                body, kind = await off_the_loop(pictures.for_ai, call_of(request), sheet, version, ask("beside", ""), ask("part", ""), ask("number", ""))
            else:
                keeps["ETag"] = await off_the_loop(pictures.mark, call_of(request), sheet, version, ask("number", ""))
                if request.headers.get("If-None-Match") == keeps["ETag"]:
                    return web.Response(status=304, headers=keeps)
                body, kind = await off_the_loop(pictures.shown, call_of(request), sheet, version, ask("width", ""), ask("part", ""), ask("number", ""))
        except Trouble as trouble:
            return web.json_response({"ok": False, "trouble": trouble.told(call_of(request).language)}, status=404)
        return web.Response(body=body, content_type=kind, headers=keeps)

    @routes.get("/underlight/card/{card}/{which}")
    @ours
    async def card(request: web.Request) -> web.StreamResponse:
        path = pictures.of_card(here, request.match_info["card"], request.match_info["which"], call_of(request).language)
        if path is None:
            raise web.HTTPNotFound()
        return _file(path)

    @routes.get("/underlight/preview/{sheet}")
    @ours
    async def preview(request: web.Request) -> web.StreamResponse:
        seen = jobs.preview(request.match_info["sheet"])
        if seen is None:
            return web.Response(status=204)
        return web.Response(body=seen[1], content_type=seen[2], headers={"Cache-Control": "no-store"})

    @routes.get("/underlight/texts/{language}")
    @ours
    async def words(request: web.Request) -> web.StreamResponse:
        language = texts.nearest(request.match_info["language"])
        return web.json_response({"language": language, "texts": texts.everything(language)})

    @routes.get("/underlight/operations")
    @ours
    async def list_operations(request: web.Request) -> web.StreamResponse:
        call = call_of(request)
        return web.json_response([{"name": op.name, "about": op.about, "schema": op.schema, "writes": op.writes} for op in operations.offered(call.door)])

    @routes.post("/underlight/do/{name}")
    @ours
    async def do(request: web.Request) -> web.StreamResponse:
        if request.headers.get("X-Underlight") != "1":
            raise web.HTTPForbidden(text="the header X-Underlight is missing")
        if errand := request.query.get("ask"):
            given = {"ask": errand, "answer": in_words(await request.read())}
        else:
            try:
                given = json.loads(await request.text() or "{}")
            except ValueError:
                raise web.HTTPBadRequest(text="not JSON") from None
        return web.json_response(await off_the_loop(operations.run, request.match_info["name"], given, call_of(request)))

    @routes.get("/underlight/listen")
    @ours
    async def listen(request: web.Request) -> web.StreamResponse:
        """Held open until the person asks their AI for something. Empty lines are signs of life. A program of ours gets the answer as JSON, any other the letter."""
        if request.headers.get("X-Underlight") != "1" or from_afar(request):
            raise web.HTTPForbidden(text="only a program at this computer listens here")
        ask = request.query.get
        chat, who = ask("chat", ""), (ask("who", "") or "AI")[:40]
        call = replace(call_of(request), ai=who, chat=chat)
        line = web.StreamResponse(headers={"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"})
        await line.prepare(request)
        until, breathed = time.monotonic() + _seconds(ask("seconds")), time.monotonic()
        await off_the_loop(errands.goes_on, call, chat)
        ear = guests.sits_down(who, chat, min(_seconds(ask("ago"), 0), 1e9))
        try:
            while time.monotonic() < until and not _hung_up(request):
                if errands.next_for(call, chat) and (told := await off_the_loop(errands.words.take_next, call, chat, who)):
                    id, words = told
                    if _hung_up(request):
                        errands.lay_back(call, id)
                        break
                    try:
                        await line.write(words.encode("utf-8", "replace"))
                        guests.goes_off(ear)
                    except OSError:
                        errands.lay_back(call, id)
                    break
                if time.monotonic() - breathed > _BREATHES:
                    breathed = time.monotonic()
                    await line.write(b"\n")
                await asyncio.sleep(_LOOKS)
        except OSError:
            pass
        finally:
            guests.gets_up(ear)
        return line


def _hung_up(request: web.Request) -> bool:
    return request.transport is None or request.transport.is_closing()


def _seconds(said: str | None, otherwise: float = float("inf")) -> float:
    try:
        return max(float(said), 0) if said else otherwise
    except ValueError:
        return otherwise


def in_words(sent: bytes) -> str:
    """A text file as an AI wrote it. PowerShell 5.1 writes two bytes a letter, and some programs the letters of this computer's own language."""
    if sent[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return sent.decode("utf-16", "replace")
    try:
        return sent.decode("utf-8-sig")
    except UnicodeDecodeError:
        return sent.decode(locale.getpreferredencoding(False), "replace")


def ours(handler: Handler) -> Handler:
    """Turn away other websites. One that points its own name at this computer gives itself away by the name; every other one by its origin.
    An address that names a place on another computer leads nowhere."""

    @wraps(handler)
    async def guarded(request: web.Request) -> web.StreamResponse:
        host, origin = request.headers.get("Host", ""), request.headers.get("Origin")
        if not _is_this_computer(urlsplit(f"//{host}").hostname or "") or (origin is not None and urlsplit(origin).netloc.lower() != host.lower()):
            raise web.HTTPForbidden(text="this desk answers only to its own page")
        if paths.elsewhere([*request.match_info.values()]):
            raise web.HTTPNotFound()
        return await handler(request)

    return guarded


def door_of(request: web.Request, far: bool) -> Door:
    """Another device is always a page: an AI or a terminal at this computer may name files that lie anywhere on it."""
    return "page" if far else _DOORS.get(request.headers.get("X-Underlight-Door"), "page")


def from_afar(request: web.Request) -> bool:
    """Whether another device in the network asks. A proxy on this computer looks like this computer."""
    own = request.transport.get_extra_info("sockname") if request.transport else None
    try:
        asks = ipaddress.ip_address((request.remote or "127.0.0.1").partition("%")[0])
        asks = getattr(asks, "ipv4_mapped", None) or asks
        return not asks.is_loopback and not (own and request.remote == own[0])
    except ValueError:
        return True


def _is_this_computer(name: str) -> bool:
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        own = socket.gethostname().lower()
        return name == "localhost" or name.endswith((".localhost", ".local")) or name == own or name.startswith(own + ".")


def front_of(path: Path, language: str = "en", letters: tuple[str, ...] = ()) -> web.Response:
    """A page of ours, in the language it is going to speak. The files it brings lie under an address that changes when one of them does, so a browser asks for each only once. Every script of its start is named in its head, or the browser would find them one layer after the other, and so are its `letters`, which it would ask for only once it has laid out the words."""
    global _stamp
    now = _as_they_are()
    if now != _stamp:
        _held.clear()
        _stamp = now
    html = path.read_text(encoding="utf-8").replace('<html lang="en"', f'<html lang="{language}"', 1).replace("/underlight/texts/en", f"/underlight/texts/{language}")
    ahead = "".join(f'<link rel="modulepreload" href="{address}">\n' for address in scripts_of(html))
    ahead += "".join(f'<link rel="preload" href="/underlight/fonts/files/{name}.woff2" as="font" type="font/woff2" crossorigin>\n' for name in letters if (FONTS / "files" / f"{name}.woff2").is_file())
    html = html.replace('<script type="module"', f'{ahead}<script type="module"', 1)
    return web.Response(text=re.sub(r"/underlight/(page|fonts)/", rf"/underlight/\1@{_stamp}/", html), content_type="text/html", headers={"Cache-Control": "no-cache"})


def scripts_of(html: str) -> list[str]:
    """The address of every script a page starts with: those it names, and all that these import."""
    found = re.findall(r'<script type="module" src="([^"]+)"', html)
    for script in found:
        found += [one for one in _imported_by(script) if one not in found]
    return found


def _imported_by(address: str) -> list[str]:
    _, _, folder, name = address.split("/", 3)
    text = ({"page": PAGE, "fonts": FONTS}[folder] / name).read_text(encoding="utf-8")
    return list(dict.fromkeys(posixpath.normpath(posixpath.join(posixpath.dirname(address), told)) for _, told in _IMPORTED.findall(text)))


def _as_they_are() -> str:
    seen = hashlib.blake2b(digest_size=6)
    for root in (PAGE, FONTS):
        for folder, inside, names in os.walk(root):
            inside.sort()
            for name in sorted(names):
                file = os.stat(os.path.join(folder, name))
                seen.update(f"{name} {file.st_mtime_ns} {file.st_size}\n".encode())
    return seen.hexdigest()


def _kind_of(path: Path) -> str:
    return _KINDS.get(path.suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _said(body: bytes, kind: str) -> web.Response:
    return web.Response(body=body, headers={"Content-Type": kind, "Cache-Control": _FOR_GOOD})


def _file(path: Path) -> web.FileResponse:
    return web.FileResponse(path, headers={"Content-Type": _kind_of(path), "Cache-Control": "no-cache"})
