"""One page in the browser this computer has, driven over the browser's own protocol. Enough for a visit: open, find, press, type, drag, and answer a request in place of the server."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import posters

WIDE, HIGH = 980, 1163
"""The pane beside a conversation, where the page is used most."""
_FLAGS = ("--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-background-networking", "--mute-audio", "--hide-scrollbars", "--disable-gpu", "--enable-unsafe-swiftshader", "--remote-debugging-port=0")
"""The page is drawn by the processor: the card may be full of a picture or a training."""
_KEPT = re.compile(r"^\w+://[^/]+(/api)?/settings(/|$)")
_SETTINGS = {"Comfy.TutorialCompleted": True, "Comfy.VueNodes.Enabled": True, "Comfy.Locale": "en", "Comfy.Workflow.Persist": False, "Comfy.Workflow.ShowMissingModelsWarning": False, "Comfy.Workflow.ShowMissingNodesWarning": False}
_DEEP = """
const deep = (from, selector) => { const found = [...from.querySelectorAll(selector)]; for (const one of from.querySelectorAll('*')) if (one.shadowRoot) found.push(...deep(one.shadowRoot, selector)); return found }
const seen = one => one.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && one.getBoundingClientRect().width > 1
"""

Answer = Callable[[dict[str, Any]], Any]


class PageFailed(RuntimeError):
    """The page did not come to where the next step begins."""


def program(wanted: str = "") -> str:
    return wanted or str(posters.find_browser())


class Browser:
    def __init__(self, wanted: str = "") -> None:
        self._profile = Path(tempfile.mkdtemp(prefix="underlight-tour-"))
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._program, self._let_go = posters.start_quiet([program(wanted), *_FLAGS, *posters.SYSTEM_FLAGS, f"--user-data-dir={self._profile}", "about:blank"])
        self._waiting: dict[int, asyncio.Future[Any]] = {}
        self._count, self._session, self._answers = 0, "", {}
        self.asked, self._on_the_way = 0, set[str]()
        self.said: list[str] = []
        try:
            self._run(self._connect())
        except BaseException:
            self.close()
            raise

    def _run(self, work: Any, seconds: float = 60) -> Any:
        return asyncio.run_coroutine_threadsafe(work, self._loop).result(seconds)

    async def _connect(self) -> None:
        import aiohttp

        port, until = self._profile / "DevToolsActivePort", time.monotonic() + 30
        while not (port.is_file() and len(lines := port.read_text().splitlines()) > 1):
            if time.monotonic() > until or self._program.poll() is not None:
                raise PageFailed("the browser did not start")
            await asyncio.sleep(0.1)
        self._http = aiohttp.ClientSession()
        self._socket = await self._http.ws_connect(f"ws://127.0.0.1:{lines[0]}{lines[1]}", max_msg_size=0)
        self._ears = self._loop.create_task(self._listen())
        target = await self._ask("Target.createTarget", url="about:blank")
        self._session = (await self._ask("Target.attachToTarget", targetId=target["targetId"], flatten=True))["sessionId"]
        for part in ("Page", "Runtime", "Network"):
            await self._ask(f"{part}.enable")
        await self._ask("Emulation.setDeviceMetricsOverride", width=WIDE, height=HIGH, deviceScaleFactor=1, mobile=False)
        await self._ask("Fetch.enable", patterns=[{"urlPattern": pattern} for pattern in ("*/underlight/do/*", "*/prompt*", "*/settings*")])

    async def _ask(self, method: str, **given: Any) -> dict[str, Any]:
        self._count += 1
        self._waiting[self._count] = answer = self._loop.create_future()
        await self._socket.send_json({"id": self._count, "method": method, "params": given, **({"sessionId": self._session} if self._session else {})})
        return await answer

    async def _listen(self) -> None:
        async for message in self._socket:
            told = json.loads(message.data)
            if "id" in told:
                answer = self._waiting.pop(told["id"])
                if not answer.done():
                    answer.set_exception(PageFailed(told["error"]["message"])) if "error" in told else answer.set_result(told["result"])
            elif told["method"] == "Fetch.requestPaused":
                self._loop.create_task(self._pass(told["params"]))
            elif told["method"] == "Network.requestWillBeSent":
                if told["params"].get("type") not in ("EventSource", "WebSocket"):
                    self.asked += 1
                    self._on_the_way.add(told["params"]["requestId"])
            elif told["method"] in ("Network.loadingFinished", "Network.loadingFailed"):
                self._on_the_way.discard(told["params"]["requestId"])
            elif told["method"] == "Runtime.exceptionThrown":
                details = told["params"]["exceptionDetails"]
                self.said.append(str(details.get("exception", {}).get("description") or details.get("text"))[:400])

    async def _pass(self, paused: dict[str, Any]) -> None:
        """A request somebody wants to answer is answered by them, every other one goes to the server. ComfyUI's settings are the person's: a visit reads its own and keeps none."""
        request, id = paused["request"], paused["requestId"]
        path = request["url"].split("?")[0]
        if _KEPT.search(path):
            await self._answer(id, _SETTINGS if request["method"] == "GET" else {})
            return
        act = self._answers.get(path.rsplit("/", 1)[-1]) if request["method"] == "POST" else None
        if act is None:
            with contextlib.suppress(PageFailed):  # The page may have gone on meanwhile, and its questions with it.
                await self._ask("Fetch.continueRequest", requestId=id)
            return
        body = request.get("postData") or (await self._ask("Fetch.getRequestPostData", requestId=id)).get("postData", "{}") if request.get("hasPostData") else "{}"
        answer = await self._loop.run_in_executor(None, act, json.loads(body))
        if answer is None:
            await self._ask("Fetch.continueRequest", requestId=id)
            return
        await self._answer(id, answer)

    async def _answer(self, id: str, answer: Any) -> None:
        await self._ask("Fetch.fulfillRequest", requestId=id, responseCode=200, responseHeaders=[{"name": "Content-Type", "value": "application/json"}], body=base64.b64encode(json.dumps(answer).encode()).decode())

    def answers(self, **by_name: Answer) -> None:
        """Who answers the requests with these last names in their address. An answer of None lets the request through."""
        self._answers = by_name

    def ask(self, method: str, **given: Any) -> dict[str, Any]:
        return self._run(self._ask(method, **given))

    def open(self, address: str) -> None:
        self.said = []
        self.ask("Page.navigate", url="about:blank")
        self._on_the_way.clear()
        self.ask("Storage.clearDataForOrigin", origin=address.split("/", 3)[0] + "//" + address.split("/", 3)[2], storageTypes="local_storage")
        self.ask("Page.navigate", url=address)

    def js(self, body: str, *given: Any) -> Any:
        """What a function body returns in the page. It sees `deep`, `seen` and `given`."""
        told = self.ask("Runtime.evaluate", expression=f"(async () => {{ const given = {json.dumps(given)};{_DEEP}{body} }})()", awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in told:
            raise PageFailed(told["exceptionDetails"].get("exception", {}).get("description", "a script error")[:400])
        return told["result"].get("value")

    def until(self, body: str, *given: Any, seconds: float = 20, what: str = "") -> Any:
        end = time.monotonic() + seconds
        while not (found := self.js(body, *given)):
            if time.monotonic() > end:
                raise PageFailed(f"{what or body} did not come")
            time.sleep(0.1)
        return found

    def arrived(self, seconds: float = 10) -> None:
        """Everything the page has asked for is there, or takes longer than anybody waits."""
        end = time.monotonic() + seconds
        while self._on_the_way and time.monotonic() < end:
            time.sleep(0.02)

    def place(self, selector: str, seconds: float = 20) -> list[float]:
        """The middle and the size of the first thing one can see and touch, once it stands still, and a spot on it where nothing else lies over it."""
        look = """
        const one = deep(document, given[0]).find(one => seen(one) && !one.disabled); if (!one) return null
        one.scrollIntoView({ block: 'nearest' }); await new Promise(done => setTimeout(done, 120))
        const box = one.getBoundingClientRect(), spots = [.5, .15, .85, .3, .7].flatMap(down => [.5, .2, .8].map(across => [box.left + box.width * across, box.top + box.height * down]))
        const free = spots.find(([x, y]) => { let hit = document.elementFromPoint(x, y); while (hit?.shadowRoot && hit !== one) { const inner = hit.shadowRoot.elementFromPoint(x, y); if (!inner || inner === hit) break; hit = inner } return hit && (one.contains(hit) || hit.contains(one) && !hit.matches('button')) })
        return free && [box.left + box.width / 2, box.top + box.height / 2, box.width, box.height, ...free]"""
        before = None
        for _ in range(40):
            if (now := self.until(look, selector, seconds=seconds, what=selector)) == before:
                break
            before = now
        return now

    def press(self, selector: str, seconds: float = 20) -> None:
        self.drag([self.place(selector, seconds)[4:]])

    def drag(self, path: list[list[float]]) -> None:
        """Down at the first place, over all the others, up at the last. One place alone is a press."""
        def mouse(kind: str, at: list[float], down: int) -> None:
            self.ask("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], button="left" if down or kind == "mouseReleased" else "none", buttons=down, clickCount=1)

        mouse("mouseMoved", path[0], 0)
        mouse("mousePressed", path[0], 1)
        for at in path[1:]:
            mouse("mouseMoved", at, 1)
        mouse("mouseReleased", path[-1], 0)

    def type(self, selector: str, words: str) -> None:
        self.press(selector)
        self.ask("Input.insertText", text=words)
        self.until("return deep(document, given[0]).some(one => seen(one) && one.value.trim() === given[1])", selector, words, seconds=3, what=f"the words in {selector}")

    def shot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(self.ask("Page.captureScreenshot", format="png")["data"]))

    def close(self) -> None:
        async def end() -> None:
            await self._socket.send_json({"id": 0, "method": "Browser.close"})
            self._ears.cancel()
            await self._socket.close()
            await self._http.close()

        try:
            self._run(end(), 10)
            self._program.wait(10)
        except Exception:  # whatever holds it, this browser is ours alone
            self._program.kill()
            self._program.wait()
        self._let_go()
        self._loop.call_soon_threadsafe(self._loop.stop)
        shutil.rmtree(self._profile, ignore_errors=True)
