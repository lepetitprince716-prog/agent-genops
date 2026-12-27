"""The whole desk without ComfyUI: `python underlight/poster/quick stand-in <empty folder> <port>`. It answers what our doors ask a ComfyUI for, and nothing it is asked to draw ever arrives. Of ComfyUI's own packages it needs torch and scipy, loaded from the start as they are there."""
from __future__ import annotations

import asyncio
import json
import os
import random
import struct
import sys
from importlib import import_module
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

KINDS = ("checkpoints", "diffusion_models", "text_encoders", "vae", "loras", "controlnet", "upscale_models", "embeddings", "clip_vision", "detection", "geometry_estimation", "background_removal", "custom_nodes")
WORDS = ("清晨的盐田，一个人用扫帚扫着天上的倒影", "a fox under a paper lamp", "在补一只像山那么大的袜子", "an old tram in the rain, seen from above", "夜里的渔港，灯都亮着", "a letter that turns into a bird")
SHAPES = ((1216, 832), (832, 1216), (1024, 1024), (1536, 864))


def _module(name: str, **holds: Any) -> None:
    sys.modules[name] = ModuleType(name)
    vars(sys.modules[name]).update(holds)


def _comfyui(home: Path, port: int, web: Any) -> Any:
    for name in ("user", "input", "output", "temp", *(f"models/{kind}" for kind in KINDS)):
        (home / name).mkdir(parents=True, exist_ok=True)
    folders = {kind: ([str(home / "models" / kind)], {".safetensors"}) for kind in KINDS}
    _module(
        "folder_paths", __file__=str(home / "folder_paths.py"), folder_names_and_paths=folders, get_folder_paths=lambda kind: folders[kind][0], get_filename_list=lambda _: [],
        **{f"get_{name}_directory": lambda name=name: str(home / name) for name in ("user", "input", "output", "temp")},
    )
    args = SimpleNamespace(listen="127.0.0.1", port=port, tls_keyfile=None, tls_certfile=None)
    _module("comfy")
    _module("comfy.cli_args", args=args)
    server = SimpleNamespace(app=web.Application(client_max_size=1 << 28), routes=web.RouteTableDef(), loop=asyncio.get_running_loop(), port=port, send_sync=lambda *_: None, sockets={}, client_id=None, add_on_prompt_handler=lambda _: None)
    _module("server", PromptServer=SimpleNamespace(instance=server))
    return server


def _as_comfyui_answers(web: Any, nodes: dict[str, Any]) -> list[Any]:
    async def object_info(request: Any) -> Any:
        kind = request.match_info["kind"]
        return web.json_response({kind: nodes[kind]} if kind in nodes else {})

    async def listens(request: Any) -> Any:
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        await socket.send_json({"type": "status", "data": {"sid": "stand-in", "status": {"exec_info": {"queue_remaining": 0}}}})
        async for _ in socket:
            pass
        return socket

    def says(answer: Any) -> Any:
        async def said(_: Any) -> Any:
            return web.json_response(answer)

        return said

    return [
        web.get("/api/object_info/{kind}", object_info), web.get("/api/object_info", says(nodes)), web.get("/ws", listens), web.get("/api/ws", listens),
        web.get("/api/prompt", says({"exec_info": {"queue_remaining": 0}})), web.get("/api/queue", says({"queue_running": [], "queue_pending": []})), web.get("/api/history", says({})), web.get("/api/history/{prompt}", says({})),
        web.get("/api/system_stats", says({"system": {"comfyui_version": "0"}, "devices": [{"name": "a card nobody measured", "type": "cuda", "vram_total": 16 << 30, "vram_free": 15 << 30}]})),
    ]


def _model(path: Path, base: str) -> None:
    head = json.dumps({"__metadata__": {"ss_base_model_version": base, "ss_tag_frequency": json.dumps({"a": {"ink": 9, "paper": 7}})}, "a.lora_down.weight": {"dtype": "F16", "shape": [1, 1], "data_offsets": [0, 2]}}).encode()
    path.write_bytes(struct.pack("<Q", len(head)) + head + b"\0\0")


def _somebodys_things(home: Path) -> dict[str, str]:
    """Twenty presses, one of them of four pictures, and some styles. What comes back are the sheets that a view needs."""
    from PIL import Image, ImageFilter

    from ...hub import Call, Comfy, places, sheets

    here, chance = places.inside(), random.Random(7)
    call, found = Call("zh-Hans", "page", here, Comfy("http://127.0.0.1:1")), {}
    for number in range(20):
        width, height = SHAPES[number % len(SHAPES)]
        kind = {17: "wall", 18: "four"}.get(number, "one")
        names = [f"press-{number}-{one}.png" for one in range(1 if kind == "one" else 4)]
        for name in names:
            rough = Image.frombytes("RGB", (24, 16), chance.randbytes(24 * 16 * 3)).resize((width, height), Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(3))
            rough.save(here.output / name, compress_level=1)
        words = WORDS[number % len(WORDS)]
        sheet = sheets.new(call, words)
        pieces = tuple(sheets.Piece(name, "picture", {"seed": at}) for at, name in enumerate(names))
        settings = {"width": width, "height": height, "seed": number, "steps": 10}
        sheets.add(call, sheet.id, card="draft_wall" if kind == "wall" else "text_to_picture", choice="anima", state="done", idea=words, prompt=words, picture=names[0], pieces=pieces, width=width, height=height, settings=settings, seconds=11.9)
        found[kind] = sheet.id
    for number in range(24):
        _model(here.models["loras"][0] / f"style-{number}.safetensors", "anima" if number % 2 else "sdxl_base_v1-0")
    return found


async def serve(home: Path, port: int) -> None:
    from aiohttp import web

    from ... import parts
    from ...cards import drawing, pretend, shelf
    from ...desk import opening
    from ...hub import Call, Comfy, http_door, places, settings
    from ...models import suits

    server = _comfyui(home, port, web)
    for its_own in ("numpy", "scipy.ndimage", "scipy.signal", "torch"):
        import_module(its_own)
    places._LAST_START = home / "last_start.json"
    with http_door.beside(server) as beside:
        for part in (http_door, *parts):
            if hasattr(part, "open_door"):
                part.open_door(beside)
    server.app.add_routes(_as_comfyui_answers(web, pretend.NODES))
    # a tool that lies on what a model found cannot open here, so these cards wait for theirs
    waiting = {choice.model for card in shelf.cards().values() if {"lamps", "places", "things"} & {*card.takes.values()} for choice in card.choices}
    for part in (opening, drawing, sys.modules[suits.__module__]):
        vars(part)["missing"] = lambda call, model, *known, lacks=part.missing: lacks(call, model, *known) if model in waiting else []
    settings.change(Call("en", "page", places.inside(), Comfy(f"http://127.0.0.1:{port}")), "desk", begun=True)
    found = _somebodys_things(home)
    runner = web.AppRunner(server.app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    print(json.dumps({"port": port, "sheets": found, "cards": {card.id: card.envelope for card in shelf.lying()}}), flush=True)
    await asyncio.get_running_loop().run_in_executor(None, sys.stdin.read)
    os._exit(0)


def main() -> None:
    asyncio.run(serve(Path(sys.argv[2]).resolve(), int(sys.argv[3])))
