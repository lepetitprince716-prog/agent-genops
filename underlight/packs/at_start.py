"""Puts the chosen node packs in ComfyUI's way before it loads any. `prestartup_script.py` runs this as a single file, so it imports nothing of ours."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

TRY = "UNDERLIGHT_TRY"
FILES = "files.json"


def home(user: str | Path) -> Path:
    return Path(user) / "underlight" / "packs"


def read(home: Path) -> dict[str, Any]:
    """`now` is the set in use, `next` the one for the next start, `starting` the one whose start is being watched, `proven` those that
    answered once. "" is the set without any pack of ours."""
    empty = {"sets": {}, "now": "", "next": "", "starting": None, "proven": [], "news": []}
    try:
        return {**empty, **json.loads((home / "sets.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return empty


def write(home: Path, state: dict[str, Any]) -> None:
    home.mkdir(parents=True, exist_ok=True)
    draft = home / "sets.json.new"
    draft.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    os.replace(draft, home / "sets.json")


def tell(state: dict[str, Any], code: str, **facts: Any) -> None:
    state["news"] = [*(one for one in state["news"] if one["code"] != code), {"code": code, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), **facts}]


def choose(home: Path) -> dict[str, Any] | None:
    """The set for this start, written down as being tried. One that was tried and never answered is taken back first."""
    state = read(home)
    if watched := state["starting"]:
        number, failures = watched["set"], watched["failures"] + 1
        if number not in state["proven"] or failures > 1:
            back = "" if number in state["proven"] else proven_before(state, number)
            tell(state, "came_back", set=number, to=back)
            state.update(now=back, next=back)
            failures = 0
    else:
        failures = 0
    number = state["next"]
    chosen = state["sets"].get(number)
    if chosen:
        changed = [pack["id"] for pack in chosen["packs"] if not whole(home / pack["path"])]
        if changed:
            tell(state, "changed", set=number, packs=changed)
        chosen = {**chosen, "packs": [pack for pack in chosen["packs"] if pack["id"] not in changed]}
    state["starting"] = {"set": number, "failures": failures} if chosen else None
    state["now"] = number if number in state["proven"] or not number else state["now"]
    write(home, state)
    return chosen


def proven_before(state: dict[str, Any], number: str) -> str:
    while number := state["sets"].get(number, {}).get("before", ""):
        if number in state["proven"]:
            return number
    return ""


def whole(folder: Path) -> bool:
    """Every file that came in the archive is as it was. What a pack writes for itself beside them does not matter."""
    try:
        expected = json.loads((folder.parent / FILES).read_text(encoding="utf-8"))
        return all(hashlib.sha256((folder / name).read_bytes()).hexdigest() == wanted for name, wanted in expected.items())
    except (OSError, ValueError):
        return False


def put_in(home: Path, chosen: dict[str, Any], folder_paths: Any, args: Any) -> None:
    """ComfyUI's own packages come first on the path, so ours can only add."""
    named = _step_aside({name for pack in chosen["packs"] for name in pack.get("instead_of", ())}, folder_paths, args)
    sys.path.extend(str(home / "python" / name) for name in chosen["python"])
    for pack in chosen["packs"]:
        folder = home / pack["path"]
        folder_paths.add_model_folder_path("custom_nodes", str(folder.parent))
        if named:
            args.whitelist_custom_nodes.append(folder.name)


def _step_aside(names: set[str], folder_paths: Any, args: Any) -> bool:
    """A pack of the person's own that a newer one stands in for stays where it is, unloaded: ComfyUI is given the names of all others."""
    if not names or args.disable_all_custom_nodes:
        return False
    folders = [folder for folder in folder_paths.get_folder_paths("custom_nodes") if os.path.isdir(folder)]
    args.disable_all_custom_nodes = True
    args.whitelist_custom_nodes = [name for folder in folders for name in os.listdir(folder) if name not in names]
    return True


_held: list[Any] = []


def only_one(home: Path) -> bool:
    """False while another ComfyUI with the same user folder runs. The lock goes with the process, however it ends."""
    lock = open(home / "in_use.lock", "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return False
    _held.append(lock)
    return True


def leave_with(parent: int) -> None:
    """A trial ends when the ComfyUI that began it ends, however that happens."""

    def watch() -> None:
        if os.name == "nt":
            import _winapi

            try:
                _winapi.WaitForSingleObject(_winapi.OpenProcess(0x00100000, False, parent), 0xFFFFFFFF)
            except OSError:
                pass
        else:
            while os.getppid() == parent:
                time.sleep(2)
        os._exit(1)

    threading.Thread(target=watch, name="underlight trial", daemon=True).start()


def main() -> None:
    import folder_paths
    from comfy.cli_args import args

    if trial := os.environ.get(TRY):
        plan = json.loads(Path(trial).read_text(encoding="utf-8"))
        leave_with(plan["parent"])
        put_in(Path(plan["home"]), plan["set"], folder_paths, args)
        return
    where = home(folder_paths.get_user_directory())
    if not (where / "sets.json").exists():
        return
    # A start that ends by itself before it answers says nothing about the packs.
    watched = not getattr(args, "quick_test_for_ci", False) and only_one(where)
    state = read(where)
    if chosen := choose(where) if watched else state["sets"].get(state["now"]):
        put_in(where, chosen, folder_paths, args)
