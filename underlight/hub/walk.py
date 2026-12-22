"""Walk through every door of a running desk and print one line per promise: `python underlight/hub/walk.py [address]`.

Needs the card `blank_picture`, which ComfyUI offers when it was started with UNDERLIGHT_DEV=1. Leaves one sheet behind, and two copies of its picture in ComfyUI's output folder.
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACK.parent))
sys.dont_write_bytecode = True

import importlib  # noqa: E402

hub = importlib.import_module(f"{PACK.name}.hub")
places, settings = hub.places, hub.settings
Comfy = importlib.import_module(f"{PACK.name}.hub.comfy").Comfy

IDEA = "a paper boat 纸船"
failed = 0


def promise(words, kept, seen=""):
    global failed
    failed += not kept
    print(f"{'ok  ' if kept else 'FAIL'} {words}{f'  ({seen})' if seen != '' else ''}", flush=True)
    return kept


class Chat:
    """An AI program: starts the chat door and talks to it line by line."""

    def __init__(self, version="2025-11-25"):
        self.program = subprocess.Popen([sys.executable, "-B", str(PACK / "cli.py"), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.count = 0
        self.hello = self.ask("initialize", protocolVersion=version, capabilities={}, clientInfo={"name": "walk", "version": "1"})
        self.send(method="notifications/initialized")

    def send(self, **message):
        self.program.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
        self.program.stdin.flush()

    def ask(self, method, **params):
        self.count += 1
        self.send(id=self.count, method=method, params=params)
        for line in self.program.stdout:
            answer = json.loads(line)
            if answer.get("id") == self.count and "method" not in answer:
                return answer["result"]
        raise SystemExit("FAIL The chat door closed in the middle of a call")

    def use(self, name, **given):
        return self.ask("tools/call", name=name, arguments=given)["content"]

    def close(self):
        self.program.stdin.close()
        return self.program.wait(10)


def terminal(*words):
    done = subprocess.run([sys.executable, "-B", str(PACK / "cli.py"), *words], capture_output=True, stdin=subprocess.DEVNULL, timeout=90)
    return done.returncode, done.stdout.decode("utf-8", "replace").strip() or done.stderr.decode("utf-8", "replace").strip()


def facts(text):
    return dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)


def refused(comfy, headers, body=b"{}"):
    request = urllib.request.Request(comfy.url + "/underlight/do/list_sheets", body, headers)
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10)
    except urllib.error.HTTPError as error:
        return error.code == 403
    return False


def page(comfy):
    def do(operation, **given):
        return comfy.post(f"/underlight/do/{operation}", given, timeout=60)

    offers = {offered["name"] for offered in comfy.get("/underlight/operations")}
    promise("The page is offered what only a person may do", "answer_request" in offers)
    ready = {"Content-Type": "application/json", "X-Underlight": "1"}
    promise("Another website cannot use the desk", refused(comfy, {**ready, "Origin": "https://example.com"}) and refused(comfy, {**ready, "Host": "example.com"}))
    promise("A plain web form cannot use the desk", refused(comfy, {"Content-Type": "application/x-www-form-urlencoded"}))
    made = do("make", idea=IDEA, prompt="a paper boat", card="blank_picture")
    if not promise("The page draws", made["ok"], made.get("trouble", {}).get("say", "")):
        return ""
    sheet = made["result"]["sheet"]
    promise("Waiting ends when the picture is there", do("wait", id=sheet)["result"]["state"] == "done")
    version = do("read_sheet", sheet=sheet)["result"]["versions"][-1]
    promise("The sheet keeps the person's own words", version["idea"] == IDEA, version["idea"])
    promise("The page gets a small picture", comfy.bytes(f"/underlight/picture/{sheet}/{version['id']}?width=300")[8:12] == b"WEBP")
    promise("Nothing is left over from the unfinished picture", comfy.bytes(f"/underlight/preview/{sheet}") == b"")
    return sheet


def chat(sheet):
    versions = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
    spoken = []
    for version in versions[1:]:
        other = Chat(version)
        spoken.append(other.hello["protocolVersion"])
        other.close()
    ai = Chat()
    promise("The chat door speaks every version of the protocol", [ai.hello["protocolVersion"], *spoken] == list(versions))
    tools = ai.ask("tools/list")["tools"]
    promise("The chat is offered no way to say yes for the person", "answer_request" not in {tool["name"] for tool in tools}, f"{len(tools)} tools")
    made = ai.use("make", idea=IDEA, prompt="a paper boat on a pond", card="blank_picture", sheet=sheet)[0]["text"]
    waited = ai.use("wait", id=sheet)[0]["text"]
    seen = ai.use("look", sheet=sheet)
    said = [made, waited, seen[0]["text"]]
    pictures = [part for part in seen if part["type"] == "image"]
    promise("The chat draws on the same sheet", facts(said[2]).get("you_see") == "v2", facts(said[2]).get("you_see"))
    promise("The picture reaches the AI as a JPEG under 1 MB", len(pictures) == 1 and pictures[0]["mimeType"] == "image/jpeg" and len(pictures[0]["data"]) < 1_000_000, f"{len(pictures[0]['data']) // 1000 if pictures else 0} kB")
    promise("The AI is told in words what it looks at", {"size", "idea", "words_by", "changed"} <= facts(said[2]).keys(), facts(said[2]).get("changed"))
    promise("Make, wait and look are short to read", sum(map(len, said)) < 1400, f"{sum(map(len, said))} characters")
    beside = ai.use("look", sheet=sheet, version="v1", beside="v2")
    promise("Two versions stand side by side", "left" in beside[0]["text"] and beside[1]["type"] == "image")
    promise("An AI can find out whether it sees", ai.use("look", sheet="test")[1]["type"] == "image" and "cannot_see" in ai.use("look", sheet="test", version="nothing at all")[0]["text"])
    promise("A mistake comes with a way out", "The last ones" in ai.use("look", sheet="zzzz")[0]["text"])
    promise("The chat door closes when the AI program does", ai.close() == 0)


def keyboard(sheet, comfy):
    code, listed = terminal()
    promise("The terminal lists what it can do", code == 0 and "save_as" in listed)
    code, stopped = terminal("stop", "--id", sheet)
    promise("Stop has nothing to stop and says so", code == 0 and facts(stopped).get("stopped") == "false")
    last = places.last_start()
    here = hub.Call("en", "shell", last.places, comfy)
    before = settings.read(here).get("saving", {}).get("folder", "")
    folder = here.places.output / "underlight" / "walk"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        saved = [Path(facts(terminal("save_as", "--sheet", sheet, "--folder", str(folder))[1]).get("file", "?")) for _ in range(2)]
        promise("Saving gives the picture the idea's name and replaces nothing", saved[0] != saved[1] and all(file.is_file() for file in saved), ", ".join(file.name for file in saved))
    finally:
        settings.change(here, "saving", folder=before)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    last = places.last_start()
    comfy = Comfy(sys.argv[1] if len(sys.argv) > 1 else last.url if last else "http://127.0.0.1:8188")
    if not promise("The desk is there", comfy.has_underlight()):
        return 1
    if len(sys.argv) > 1 and (last is None or last.url.rstrip("/") != comfy.url):
        print("The chat and the terminal reach the desk that was started last, which is another one. Start this one again and leave the address out.")
        return 1
    began = time.monotonic()
    if sheet := page(comfy):
        chat(sheet)
        keyboard(sheet, comfy)
    print(f"{'Every promise held' if not failed else f'{failed} not kept'}, {time.monotonic() - began:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
