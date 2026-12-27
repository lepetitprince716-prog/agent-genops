"""The whole desk without ComfyUI: `python underlight/cards/tour/sweep/stand.py <folder> [port]` opens every door of the pack on a made-up ComfyUI and prints its address.

It knows the nodes a running one described (`captured/object_info.json`), has every model file by name, and what a model would draw is a plain picture of the right size.
Nothing is loaded, nothing leaves this computer."""
from __future__ import annotations

import asyncio
import collections
import io
import json
import os
import shutil
import sys
import types
import uuid
from pathlib import Path
from threading import RLock, local
from typing import Any

from aiohttp import web
from PIL import Image, ImageDraw

PACK = Path(__file__).resolve().parents[3]
NODES = {name: node for path in sorted(PACK.glob("*/captured/object_info.json")) for name, node in json.loads(path.read_text(encoding="utf-8")).items()}
CARD = {"name": "cuda:0 NVIDIA GeForce RTX 5080 : native", "type": "cuda", "index": 0, "vram_total": 17094934528, "vram_free": 15000000000, "torch_vram_total": 0, "torch_vram_free": 0}


MADE_UP: web.AppKey[Any] = web.AppKey("made up", object)


class Cuts:
    stop_after = 0
    into: Path | None = None
    count = 0

    def __init__(self) -> None:
        self.in_place: list[str] = []
        self.busy = local()
        self.lock = RLock()

    def take(self, base: Path, written: str) -> None:
        """Runs inside of whatever is about to change something, and copying changes something too."""
        if not self.into or getattr(self.busy, "now", False):
            return
        self.busy.now = True
        try:
            with self.lock:
                self.count += 1
                if self.count <= 40:
                    shutil.copytree(base / "user", self.into / f"{self.count:02}", ignore=lambda _, names: [one for one in names if not one.endswith((".json", ".jsonl", ".txt")) and "." in one])
                if written.endswith(".json") and Path(written).is_relative_to(base / "user") and Path(written).is_file():
                    self.in_place.append(Path(written).relative_to(base).as_posix())
        finally:
            self.busy.now = False


cuts = Cuts()
done = collections.Counter[str]()


class MadeUp:
    """What ComfyUI is for us: a queue, a history, and people who listen."""

    def __init__(self, base: Path, port: int) -> None:
        self.base, self.port = base, port
        self.app, self.loop = web.Application(client_max_size=1 << 28, middlewares=[notes_who_writes]), asyncio.get_running_loop()
        self.routes = web.RouteTableDef()
        self.history: dict[str, Any] = {}
        self.waiting: list[tuple[str, dict[str, Any]]] = []
        self.ears: dict[str, web.WebSocketResponse] = {}
        self.handlers: list[Any] = []
        self.refuses = self.touched = self.bare = False
        self.app[MADE_UP] = self
        self.gate = asyncio.Event()
        self.gate.set()
        self.supports: list[str] = []

    def add_on_prompt_handler(self, handler: Any) -> None:
        self.handlers.append(handler)

    def send_sync(self, event: str, data: Any, sid: str | None = None) -> None:
        self.loop.call_soon_threadsafe(lambda: self.loop.create_task(self.tell(event, data)))

    async def tell(self, event: str, data: Any) -> None:
        for ear in [*self.ears.values()]:
            if not ear.closed:
                try:
                    await ear.send_json({"type": event, "data": data})
                except OSError:
                    continue

    async def draw(self) -> None:
        while True:
            while not self.waiting:
                await asyncio.sleep(0.02)
            await self.gate.wait()
            if not self.waiting:
                continue
            id, asked = self.waiting[0]
            await self.tell("execution_start", {"prompt_id": id})
            outputs = await asyncio.to_thread(self.made, asked)
            for node, told in outputs.items():
                await self.tell("executed", {"prompt_id": id, "node": node, "display_node": node, "output": told})
            self.history[id] = {"prompt": [1, id, asked["prompt"], asked.get("extra_data", {}), [*outputs]], "outputs": outputs, "status": {"status_str": "success", "completed": True, "messages": []}}
            self.waiting[:] = [one for one in self.waiting if one[0] != id]
            await self.tell("execution_success", {"prompt_id": id})
            await self.tell("executing", {"prompt_id": id, "node": None})

    def made(self, asked: dict[str, Any]) -> dict[str, Any]:
        made = {}
        extra = ((asked.get("extra_data") or {}).get("extra_pnginfo") or {}).get("workflow") or {}
        settings = ((extra.get("extra") or {}).get("underlight") or {}).get("settings") or {}
        wide, high = (int(settings.get(side) or other) for side, other in (("width", 1024), ("height", 768)))
        for id, node in asked["prompt"].items():
            if not NODES.get(node["class_type"], {}).get("output_node"):
                continue
            prefix = str(node["inputs"].get("filename_prefix", "underlight/made"))
            folder, _, stem = prefix.rpartition("/")
            into = self.base / "output" / folder
            into.mkdir(parents=True, exist_ok=True)
            name = f"{stem}_{sum(1 for _ in into.glob(f'{stem}_*')) + 1:05}_.png"
            picture(wide, high, stem).save(into / name)
            made[id] = {"images": [{"filename": name, "subfolder": folder, "type": "output"}]}
        return made


def picture(wide: int, high: int, says: str) -> Image.Image:
    made = Image.linear_gradient("L").resize((wide, high)).convert("RGB")
    tint = sum(says.encode()) % 160
    made = Image.blend(made, Image.new("RGB", made.size, (60 + tint, 120, 220 - tint)), 0.5)
    ImageDraw.Draw(made).ellipse((wide * 0.3, high * 0.2, wide * 0.7, high * 0.9), fill=(230, 200, 150))
    return made


def own_doors(comfy: MadeUp) -> web.RouteTableDef:
    routes = web.RouteTableDef()

    async def told(value: Any) -> web.Response:
        return web.json_response(value)

    routes.get("/api/system_stats")(lambda _: told({"system": {"os": "win32", "comfyui_version": "0.47.0", "python_version": "3.12", "pytorch_version": "2.9", "ram_total": 1 << 36, "ram_free": 1 << 35, "argv": []}, "devices": [CARD]}))
    routes.get("/api/object_info")(lambda _: told(NODES))
    routes.get("/api/object_info/{kind}")(lambda asked: told({kind: NODES[kind]} if (kind := asked.match_info["kind"]) in NODES else {}))
    routes.get("/api/queue")(lambda _: told({"queue_running": [[0, id, given["prompt"], given.get("extra_data", {}), []] for id, given in comfy.waiting[:1]], "queue_pending": [[0, id, given["prompt"], given.get("extra_data", {}), []] for id, given in comfy.waiting[1:]]}))
    routes.get("/api/prompt")(lambda _: told({"exec_info": {"queue_remaining": len(comfy.waiting)}}))
    routes.get("/api/history")(lambda _: told(comfy.history))
    routes.get("/api/history/{id}")(lambda asked: told({id: comfy.history[id]} if (id := asked.match_info["id"]) in comfy.history else {}))
    routes.get("/api/settings")(lambda _: told({"Comfy.Locale": "en"}))
    for path in ("/api/free", "/api/interrupt", "/api/queue", "/api/history", "/api/settings"):
        routes.post(path)(lambda _: told({}))

    @routes.post("/api/prompt")
    async def prompt(asked: web.Request) -> web.Response:
        given = await asked.json()
        for handler in comfy.handlers:
            given = handler(given) or given
        if comfy.refuses:
            return web.json_response({"error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation", "details": ""}, "node_errors": {}}, status=400)
        if unknown := [node["class_type"] for node in given["prompt"].values() if node["class_type"] not in NODES]:
            return web.json_response({"error": {"type": "invalid_prompt", "message": f"Node '{unknown[0]}' not found."}, "node_errors": {}}, status=400)
        id = str(given.get("prompt_id") or uuid.uuid4())
        comfy.waiting.append((id, given))
        return web.json_response({"prompt_id": id, "number": len(comfy.history), "node_errors": {}})

    @routes.post("/api/jobs/{id}/cancel")
    async def cancel(asked: web.Request) -> web.Response:
        comfy.waiting[:] = [one for one in comfy.waiting if one[0] != asked.match_info["id"]]
        return web.json_response({})

    @routes.get("/api/view")
    async def view(asked: web.Request) -> web.StreamResponse:
        folder = (comfy.base / asked.query.get("type", "output")).resolve()
        path = (folder / asked.query.get("subfolder", "") / asked.query.get("filename", "")).resolve()
        if not path.is_relative_to(folder) or not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path)

    @routes.post("/api/upload/image")
    async def upload(asked: web.Request) -> web.Response:
        form = await asked.post()
        sent, folder = form["image"], str(form.get("subfolder", ""))
        assert isinstance(sent, web.FileField)
        into = comfy.base / "input" / folder
        into.mkdir(parents=True, exist_ok=True)
        (into / sent.filename).write_bytes(sent.file.read())
        return web.json_response({"name": sent.filename, "subfolder": folder, "type": "input"})

    async def ears(asked: web.Request) -> web.WebSocketResponse:
        ear = web.WebSocketResponse()
        await ear.prepare(asked)
        own = asked.query.get("clientId") or uuid.uuid4().hex
        comfy.ears[own] = ear
        await ear.send_json({"type": "status", "data": {"status": {"exec_info": {"queue_remaining": len(comfy.waiting)}}, "sid": own}})
        async for _ in ear:
            pass
        comfy.ears.pop(own, None)
        return ear

    routes.get("/api/ws")(ears)
    routes.get("/ws")(ears)

    @routes.post("/stand/{gate:hold|go|refuse|bare}")
    async def hold(asked: web.Request) -> web.Response:
        """A drawing waits at `hold` until `go`, so that a test sees the desk while something is on its way. After `refuse` ComfyUI takes no graph any more."""
        gate = asked.match_info["gate"]
        comfy.refuses, comfy.bare = gate == "refuse", gate == "bare"
        comfy.gate.clear() if gate == "hold" else comfy.gate.set()
        return web.json_response({})

    @routes.get("/stand/work")
    async def work(_: web.Request) -> web.Response:
        """How many files were opened, folders listed and questions put to ComfyUI since this was last asked."""
        told = {**done}
        done.clear()
        return web.json_response(told)

    @routes.get("/stand/drawing")
    async def drawing(_: web.Request) -> web.Response:
        from underlight.hub import operations

        return web.json_response([one.name for one in operations.offered("page") if one.draws])

    @routes.get("/stand/writing")
    async def writing(_: web.Request) -> web.Response:
        from underlight.hub import operations

        return web.json_response([one.name for one in operations.offered("page") if one.writes or one.draws])

    @routes.post("/stand/stop/{after}")
    async def stop(asked: web.Request) -> web.Response:
        """From now on every long work is stopped at this report of it."""
        cuts.stop_after = int(asked.match_info["after"])
        return web.json_response({})

    @routes.post("/stand/cuts/{into:[a-z_0-9]*}")
    async def cut(asked: web.Request) -> web.Response:
        """From now on what lies on the disk is copied before each change, as a computer that goes out would leave it. Without a name it ends, and says what was written in place."""
        into = asked.match_info["into"]
        cuts.into, cuts.count = comfy.base / "cuts" / into if into else None, 0
        told, cuts.in_place = cuts.in_place, []
        return web.json_response(told)

    @routes.get("/stand/touched")
    async def touched(_: web.Request) -> web.Response:
        """Whether somebody has written something since the last time this was asked."""
        was, comfy.touched = comfy.touched, False
        return web.json_response(was)

    return routes


@web.middleware
async def notes_who_writes(request: web.Request, handler: Any) -> web.StreamResponse:
    from underlight.hub import operations

    if request.path.startswith("/api/"):
        done["questions"] += 1
    name = request.path.rpartition("/")[2]
    if request.method == "POST" and not request.path.startswith("/stand/") and any(one.writes or one.draws for one in operations.offered("page") if one.name == name or "/do/" not in request.path):
        request.app[MADE_UP].touched = True
    return await handler(request)


def lay_out(base: Path) -> dict[str, tuple[list[str], set[str]]]:
    """The folders of a ComfyUI, with every file the nodes offered as an empty one, so that nothing counts as missing."""
    for name in ("models", "input", "output", "user", "temp", "custom_nodes"):
        (base / name).mkdir(parents=True, exist_ok=True)
    (base / "input" / "example.png").write_bytes(_bytes(picture(640, 480, "example")))
    kinds = ("checkpoints", "loras", "vae", "text_encoders", "diffusion_models", "upscale_models", "controlnet", "clip_vision", "embeddings", "model_patches", "style_models", "background_removal", "geometry_estimation", "ultralytics", "depth_anything")
    return {"custom_nodes": ([str(base / "custom_nodes")], set()), **{kind: ([str(base / "models" / kind)], {".safetensors", ".pth", ".pt"}) for kind in kinds}}


def _bytes(made: Image.Image) -> bytes:
    held = io.BytesIO()
    made.save(held, "PNG")
    return held.getvalue()


def stand_in_modules(base: Path, port: int, comfy: MadeUp) -> None:
    folders = types.ModuleType("folder_paths")
    folders.__file__ = str(base / "folder_paths.py")
    known = lay_out(base)
    vars(folders).update(
        folder_names_and_paths=known, base_path=str(base), models_dir=str(base / "models"), supported_pt_extensions={".safetensors", ".pt", ".pth"},
        **{f"get_{name}_directory": (lambda name=name: str(base / name)) for name in ("user", "input", "output", "temp")},
        get_folder_paths=lambda kind: known.get(kind, ([], set()))[0], get_filename_list=lambda kind: [], get_full_path=lambda kind, name: None,
        get_annotated_filepath=lambda name: str(base / "input" / name), exists_annotated_filepath=lambda name: (base / "input" / name).is_file(),
        get_system_user_directory=lambda name: str(base / "user" / f"__{name}"),
    )
    options, server = types.ModuleType("comfy.cli_args"), types.ModuleType("server")
    vars(options)["args"] = types.SimpleNamespace(listen="127.0.0.1", port=port, tls_keyfile=None, tls_certfile=None, base_directory=str(base), output_directory=None, enable_manager=False, lowvram=False, novram=False, cpu=False)
    comfy_package = types.ModuleType("comfy")
    comfy_package.__path__ = []  # type: ignore[attr-defined]
    vars(server)["PromptServer"] = types.SimpleNamespace(instance=comfy)
    sys.modules.update({"folder_paths": folders, "comfy": comfy_package, "comfy.cli_args": options, "server": server})


def shut_in(base: Path) -> None:
    """Whoever presses every button also presses the ones that connect an AI, open a folder or fetch gigabytes. From here nothing is written outside `base`, no program starts and no other computer hears of it."""
    home = base / "home"
    home.mkdir(exist_ok=True)
    os.environ.update({name: str(home) for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "TEMP", "TMP", "TMPDIR")})
    os.environ.update(UNDERLIGHT_TESTS="1", UNDERLIGHT_PRETEND=json.dumps({"card": "NVIDIA GeForce RTX 5080", "card_gb": 16, "memory_gb": 64, "model_folders": []}))
    mine = tuple(os.path.normcase(os.path.realpath(place)) + os.sep for place in (base, PACK / ".state"))
    changes = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.link", "os.symlink", "os.truncate", "shutil.rmtree", "shutil.move", "shutil.copyfile", "os.chmod"}

    def ours(place: Any) -> bool:
        return not isinstance(place, (str, bytes, os.PathLike)) or (os.path.normcase(os.path.realpath(os.fsdecode(place))) + os.sep).startswith(mine)

    def watch(event: str, given: tuple[Any, ...]) -> None:
        if event in {"open", "os.listdir", "os.scandir"}:
            done["files" if event == "open" else "folders"] += 1
        if cuts.into and (event in changes or event == "open" and isinstance(given[1], str) and set(given[1]) & set("wx")):
            cuts.take(base, str(given[0]) if event == "open" else "")
        if event in {"subprocess.Popen", "os.startfile", "os.system", "os.exec", "os.posix_spawn"}:
            raise FileNotFoundError(f"no program starts here: {given[0] or 'it'}")
        if event == "socket.connect" and isinstance(given[1], tuple) and str(given[1][0]) not in {"127.0.0.1", "::1", "localhost"}:
            raise ConnectionRefusedError("no other computer is reached from here")
        if event == "socket.getaddrinfo" and str(given[0]) not in {"127.0.0.1", "::1", "localhost", "None"}:
            raise OSError("no other computer is reached from here")
        if event == "open" and (isinstance(given[1], str) and set(given[1]) & set("wax+") or not given[1] and isinstance(given[2], int) and given[2] & (os.O_WRONLY | os.O_RDWR)) and not ours(given[0]) and str(given[0]) != os.devnull:
            raise PermissionError(f"nothing is written there: {given[0]}")
        if event in changes and not all(ours(place) for place in given[-2:] if isinstance(place, (str, bytes, os.PathLike))):
            raise PermissionError(f"nothing is changed there: {given}")

    sys.addaudithook(watch)


def open_every_door(base: Path, comfy: MadeUp) -> None:
    """The pack as ComfyUI loads it, with every model of the list at hand."""
    from importlib import import_module

    for file in json.loads((PACK / "models" / "models.json").read_text(encoding="utf-8"))["files"]:
        path = base / "models" / file["folder"] / file["name"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    # The pack notes its last start beside itself. Several of these stand side by side, so each gets a note of its own before the first door opens.
    empty = sys.modules["underlight"] = types.ModuleType("underlight")
    empty.__path__ = [str(PACK)]
    for name, note in (("hub.places", "_LAST_START"), ("doctor.diary", "NOTE")):
        own = import_module(f"underlight.{name}")
        setattr(own, note, base / "user" / getattr(own, note).name)
    del sys.modules["underlight"]
    import_module("underlight")
    vars(import_module("underlight.training.trainers.installing"))["_to_bin"] = lambda path: shutil.rmtree(path, ignore_errors=True)
    folders, *others = (import_module(f"underlight.models.{name}") for name in ("folders", "ready", "damage"))
    card = import_module("underlight.training.card")
    vars(card)["memory"] = lambda: card.Memory(16384, 15000)
    progress = import_module("underlight.hub.tasks").Progress
    ask, reports = progress.ask, collections.Counter[str]()

    def ask_or_stop(self: Any) -> None:
        reports[self._task] += 1
        if reports[self._task] == cuts.stop_after:
            import_module("underlight.hub.tasks").stop(self._task)
        ask(self)

    progress.ask = ask_or_stop
    look = folders.look_up
    for one in (folders, *others):  # An empty file stands for gigabytes.
        vars(one)["look_up"] = lambda known, file: (path, True) if not comfy.bare and (path := look(known, file)[0]) else (None, False)


async def serve(base: Path, port: int = 0) -> None:
    import socket

    held = socket.socket()
    held.bind(("127.0.0.1", port))
    port = held.getsockname()[1]
    base = base.resolve()
    shut_in(base)
    comfy = MadeUp(base, port)
    stand_in_modules(base, port, comfy)
    open_every_door(base, comfy)
    comfy.app.add_routes(own_doors(comfy))
    comfy.app.add_routes(comfy.routes)
    runner = web.AppRunner(comfy.app, access_log=None)
    await runner.setup()
    await web.SockSite(runner, held).start()
    comfy.loop.create_task(comfy.draw())
    print(f"http://127.0.0.1:{port}", flush=True)
    # Whoever started it holds the other end, and goes with it. Windows lets no library load that looks at stdin while somebody reads there, so it is read under another number.
    other_end = os.fdopen(os.dup(0), "rb")
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    await asyncio.to_thread(other_end.read)


if __name__ == "__main__":
    sys.path[0] = str(PACK.parent)  # Not `-m`: that would load the pack before ComfyUI stands there.
    asyncio.run(serve(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0))
