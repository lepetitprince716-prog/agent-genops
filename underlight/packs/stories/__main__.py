"""Five stories about packs, each played on a real ComfyUI: `python underlight/packs/stories --comfyui <folder> [good broken killed own untouched]`.

A copy of Underlight and all new folders go below --work, which has to be new. Only `untouched` uses the ComfyUI's own folders:
it puts a copy of Underlight into its custom_nodes, so give it a copy of a ComfyUI. The graphics card is not used.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# A piece of the pack lies in a folder of another name.
spec = importlib.util.spec_from_file_location("underlight", HERE.parents[1] / "__init__.py", submodule_search_locations=[str(HERE.parents[1])])
sys.modules["underlight"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sys.modules["underlight"])

from comfyui import ComfyUI
from practice import NODE, PACK, Shelf, saved_graph

from underlight.packs.theirs import plain

GRAPH = "Lens test"


def expect(holds: bool, sentence: str) -> None:
    print(f"  {'yes' if holds else 'NO '}  {sentence}", flush=True)
    if not holds:
        raise SystemExit(1)


def said(answer: dict) -> str:
    return answer["result"].get("say", "") if answer["ok"] else answer["trouble"]["say"]


def add(comfy: ComfyUI, **more: object) -> dict:
    answer = comfy.add(PACK, **more)
    print(f'       "{said(answer)}"', flush=True)
    return answer


def good(comfy: ComfyUI, shelf: Shelf) -> None:
    comfy.start()
    expect(comfy.pack(PACK)["state"] == "offered", "the pack is offered")
    answer = add(comfy)
    expect(answer["ok"] and answer["result"]["ran"] and answer["result"]["page_checked"], "it was tried: its nodes ran, and the page was opened")
    expect(NODE not in comfy.pack_nodes(), "the ComfyUI that is open was left alone")
    comfy.stop()
    comfy.start()
    expect(NODE in comfy.pack_nodes(), "after a restart it is there")
    answer = comfy.do("take_back_pack", pack=PACK)
    print(f'       "{said(answer)}"')
    comfy.stop()
    comfy.start()
    expect(answer["ok"] and NODE not in comfy.pack_nodes() and comfy.pack(PACK)["state"] == "offered", "taken back with one click, it is gone after a restart")


def broken(comfy: ComfyUI, shelf: Shelf) -> None:
    comfy.start()
    add(comfy)
    comfy.stop()
    comfy.start()
    graphs = comfy.user / "default" / "workflows"
    graphs.mkdir(parents=True, exist_ok=True)
    (graphs / f"{GRAPH}.json").write_text(json.dumps(saved_graph()), encoding="utf-8")
    expected = {
        "renamed input": "pack_breaks_use", "import error": "pack_does_not_load", "node that fails": "pack_does_not_work", "page error": "pack_breaks_page", "ends ComfyUI in a trial": "pack_does_not_start",
    }
    for number, (change, code) in enumerate(expected.items(), 1):
        shelf.newer(f"1.19.{number}", change)
        expect(comfy.pack(PACK)["state"] == "newer", f"a newer version is offered, with this fault: {change}")
        answer = add(comfy)
        expect(not answer["ok"] and answer["trouble"]["code"] == code, f"it is refused ({code})")
        expect(comfy.pack(PACK)["have"] == "1.18.2" and comfy.do("list_packs")["result"]["after_restart"] is None, "nothing changed")
        if change == "renamed input":
            expect(GRAPH in answer["trouble"]["say"], "the saved graph is named")
    comfy.stop()
    comfy.start()
    expect(comfy.pack_nodes().get(NODE, "").endswith("@1.18.2"), "after a restart the old version still works")


def killed(comfy: ComfyUI, shelf: Shelf) -> None:
    comfy.start()
    add(comfy)
    comfy.stop()
    comfy.start()
    shelf.newer("1.19.9", "ends ComfyUI after the trial")
    expect(add(comfy)["ok"], "a version that hides its fault passes the trial")
    comfy.stop()
    expect(not comfy.start(), "ComfyUI does not start with it")
    expect(comfy.start(), "started once more, ComfyUI answers")
    expect(comfy.pack_nodes().get(NODE, "").endswith("@1.18.2"), "the version from before is back, without a click")
    news = comfy.do("list_packs")["result"]["news"]
    print(f'       "{news[0]["say"]}"')
    asked = [request for request in comfy.do("list_requests")["result"]["requests"] if request["do"] == "try_pack_again"]
    print(f'       "{asked[0]["for_person"]}"')
    expect(news[0]["code"] == "came_back" and len(asked) == 1, "the desk says so and asks whether to try again")


def own(comfy: ComfyUI, shelf: Shelf) -> None:
    folder = comfy.packs / "ComfyUI-NKD-VFX-Tools"
    shelf.lay_down(folder, "1.17.0")
    before = _files(folder, comfy.user)
    comfy.start()
    expect(comfy.pack_nodes()[NODE] == folder.name and comfy.pack(PACK)["state"] == "newer", "the person installed 1.17.0 themselves, and 1.18.2 is offered")
    expect(add(comfy)["ok"], "it is tried")
    comfy.stop()
    comfy.start()
    expect(comfy.pack_nodes()[NODE].endswith("@1.18.2"), "after a restart 1.18.2 runs, and their own copy rests")
    comfy.do("take_back_pack", pack=PACK)
    comfy.stop()
    comfy.start()
    expect(comfy.pack_nodes()[NODE] == folder.name, "taken back, their own copy runs again")
    expect(before == _files(folder, comfy.user), "not one file of it changed")


def untouched(comfy: ComfyUI, shelf: Shelf) -> None:
    comfy.start()
    listed = comfy.do("list_packs")["result"]
    comfy.stop()
    before = _files(comfy.engine, comfy.user)
    for pack in listed["yours"]:
        print(f"       {pack['folder']} {pack['version']}  {pack['say']}")
    old = [pack for pack in listed["packs"] if pack["state"] == "newer"]
    comfy.start()
    others = set(comfy.pack_nodes().values())
    expect(add(comfy)["ok"], "a pack is added")
    for pack in old:
        answer = comfy.add(pack["id"])
        print(f'       "{said(answer)}"')
        expect(answer["ok"], f"the person's own {pack['name']} {pack['have']} is brought to {pack['version']}")
    comfy.stop()
    comfy.start()
    now = set(comfy.pack_nodes().values())
    aside = {folder for folder in others if any(plain(folder) == plain(new.split("@")[0]) for new in now if "@" in new)}
    expect(NODE in comfy.pack_nodes() and others - aside <= now, f"after a restart it is there, beside the {len(others)} packs that were there")
    expect(all(comfy.pack(pack["id"])["state"] == "here" for pack in old) and not aside & now, f"the new versions run, the {len(aside)} old ones rest")
    for pack in (PACK, *(pack["id"] for pack in old)):
        comfy.do("take_back_pack", pack=pack)
    comfy.stop()
    comfy.start()
    expect(set(comfy.pack_nodes().values()) == others, "all taken back: exactly the packs from before run")
    comfy.stop()
    after = _files(comfy.engine, comfy.user)
    for path in sorted(name for name in {*before, *after} if before.get(name) != after.get(name))[:20]:
        print(f"       changed: {path}")
    expect(before == after, f"all {len(before)} files of ComfyUI, its Python and its packs are the same to the byte")


def _files(engine: Path, user: Path) -> dict[str, str]:
    """All but what the person makes (`user`, `output`, `temp`), and Underlight's own notes."""
    skipped = (user, user.parent / "output", user.parent / "temp", user.parent / "custom_nodes" / "underlight" / ".state")
    return {str(path.relative_to(engine)): hashlib.sha256(path.read_bytes()).hexdigest() for path in engine.rglob("*") if path.is_file() and not any(path.is_relative_to(one) for one in skipped)}


STORIES: dict[str, Callable[[ComfyUI, Shelf], None]] = {"good": good, "broken": broken, "killed": killed, "own": own, "untouched": untouched}


def main() -> None:
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--comfyui", type=Path, required=True, help="a ComfyUI folder, portable or cloned")
    words.add_argument("--work", type=Path, required=True, help="a new folder")
    words.add_argument("--language", default="en", choices=("en", "zh-Hans", "zh-Hant", "ja", "ko"))
    words.add_argument("stories", nargs="*", default=["good", "broken", "killed", "own"], choices=list(STORIES))
    given = words.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    for name in given.stories:
        print(f"\n{name}", flush=True)
        place = given.work.resolve() / name
        shelf = Shelf(place / "practice")
        comfy = ComfyUI(given.comfyui.resolve(), None if name == "untouched" else place / "person", shelf.file, given.language)
        try:
            STORIES[name](comfy, shelf)
        finally:
            comfy.stop()


main()
