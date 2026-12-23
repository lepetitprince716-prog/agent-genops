"""Opens the fitting room's page in Edge or Chrome, unseen, puts nodes on it, and hears what goes wrong."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

READY = "!!(window.app?.graph && window.app.extensionManager && window.LiteGraph?.registered_node_types?.KSampler)"
_NOT_LOADED = re.compile(r"^Failed extension: (/extensions/.+)$", re.M)
LONGEST_OPENING = 60
# After the page stands, extensions still finish their own start.
SETTLES = 2.0
PUT_AND_LOAD = """(async names => {
  const app = window.app, failed = {}
  app.graph.clear()
  for (const name of names) {
    try {
      const node = window.LiteGraph.createNode(name)
      if (node) app.graph.add(node)
      else failed[name] = 'the page does not know it'
    } catch (error) { failed[name] = String(error?.message ?? error).slice(0, 160) }
  }
  try { await app.loadGraphData(JSON.parse(JSON.stringify(app.graph.serialize()))) }
  catch (error) { failed[''] = String(error?.message ?? error).slice(0, 160) }
  return failed
})"""


@dataclass
class Seen:
    """`failed` names nodes the page could not put down, "" for the whole graph. `errors` are told without what differs from run to run."""

    opened: bool
    errors: set[str] = field(default_factory=set)
    failed: dict[str, str] = field(default_factory=dict)


def browser() -> str:
    if os.name != "nt":
        return next((found for name in ("google-chrome", "chromium", "microsoft-edge", "chromium-browser") if (found := shutil.which(name))), "")
    homes = [os.environ.get(name, "") for name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    tails = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
    return next((str(path) for tail in tails for home in homes if home and (path := Path(home, tail)).is_file()), "")


def look(program: str, url: str, nodes: Iterable[str]) -> Seen:
    import asyncio

    with tempfile.TemporaryDirectory(prefix="underlight-", ignore_cleanup_errors=True) as profile:
        process = subprocess.Popen(
            [program, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-gpu",
             "--disable-extensions", "--disable-sync", "--disable-background-networking", "--window-size=1440,900", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            return asyncio.run(_look(_door(Path(profile, "DevToolsActivePort"), process), url, sorted(nodes)))
        finally:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            process.kill()
            process.wait(20)


def _door(note: Path, process: subprocess.Popen) -> int:
    for _ in range(150):
        try:
            return int(note.read_text().split()[0])
        except (OSError, IndexError, ValueError):
            if process.poll() is not None:
                break
            time.sleep(0.2)
    raise OSError("the browser did not open")


async def _look(door: int, url: str, nodes: list[str]) -> Seen:
    import asyncio

    import aiohttp

    errors: set[str] = set()
    async with aiohttp.ClientSession() as session:
        async with session.get(f"http://127.0.0.1:{door}/json/list") as answer:
            page = next(target for target in await answer.json(content_type=None) if target["type"] == "page")
        async with session.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=0) as socket:
            asked: dict[int, asyncio.Future] = {}

            async def hear() -> None:
                async for message in socket:
                    said = json.loads(message.data)
                    if said.get("id") in asked:
                        asked.pop(said["id"]).set_result(said)
                    else:
                        errors.update(errors_in(said))

            async def do(method: str, **given: Any) -> dict[str, Any]:
                number = len(asked) + time.monotonic_ns() % 1_000_000_000
                asked[number] = asyncio.get_running_loop().create_future()
                await socket.send_json({"id": number, "method": method, "params": given})
                return (await asyncio.wait_for(asked[number], 60)).get("result", {})

            async def value(script: str) -> Any:
                return (await do("Runtime.evaluate", expression=script, awaitPromise=True, returnByValue=True)).get("result", {}).get("value")

            hearing = asyncio.create_task(hear())
            try:
                for part in ("Runtime", "Log", "Page"):
                    await do(f"{part}.enable")
                await do("Page.navigate", url=url)
                until = time.monotonic() + LONGEST_OPENING
                while not await value(READY):
                    if time.monotonic() > until:
                        return Seen(False, errors)
                    await asyncio.sleep(0.3)
                await asyncio.sleep(SETTLES)
                failed = await value(f"{PUT_AND_LOAD}({json.dumps(nodes)})") or {}
                await asyncio.sleep(0.5)
                return Seen(True, errors, failed)
            finally:
                hearing.cancel()


def errors_in(said: dict[str, Any]) -> list[str]:
    """Uncaught errors, what a pack's own files report, and files of a pack that do not load. The rest of the console is full of notes nobody needs."""
    given = said.get("params", {})
    if said.get("method") == "Runtime.exceptionThrown":
        thrown = given["exceptionDetails"]
        return [_plain(thrown.get("exception", {}).get("description") or thrown.get("text", ""))]
    if said.get("method") == "Runtime.consoleAPICalled":
        text = " ".join(str(arg.get("value") or arg.get("description") or "") for arg in given["args"])
        # ComfyUI's page from 1.61 on warns once about all the scripts that did not load.
        if failed := _NOT_LOADED.findall(text):
            return [_plain(line) for line in failed]
        if given["type"] == "error":
            frames = given.get("stackTrace", {}).get("callFrames", [])
            return [_plain(text)] if any(_of_pack(frame["url"]) for frame in frames) or _of_pack(text) else []
    if said.get("method") == "Log.entryAdded" and given["entry"]["level"] == "error" and _of_pack(given["entry"].get("url", "")):
        return [_plain(f"{given['entry']['text']} {given['entry']['url']}")]
    return []


def _of_pack(text: str) -> bool:
    return "/extensions/" in text and "/extensions/core/" not in text


def _plain(text: str) -> str:
    """Without what differs between two runs or two versions: the address, the version in a folder's name, numbers."""
    first = unquote(" ".join(line.strip() for line in text.strip().splitlines()[:2]))
    return re.sub(r"\d+", "0", re.sub(r"https?://127\.0\.0\.1:\d+|@[\w.]+(?=/)|\?[^\s)]*", "", first))[:240]
