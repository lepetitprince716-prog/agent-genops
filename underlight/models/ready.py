from __future__ import annotations

import errno
import os
import threading
import time
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, events, nearest, operation, settings, tasks, texts
from ..machine import shown, summary
from . import kept
from .model_list import bundle, called, catalogue, files, link, terms
from .choosing import RUNS, advised, fit, fit_said, fit_told, hardly
from .fetch import fetch, itself, take_over
from .folders import elsewhere, free, home, index, is_unlike, look_up, missing, to_fetch, volume

SPARE = 3 * 10**9
_TELLS_SPEED = 50 * 10**6
"""A small file is over before the connection is at full speed."""
_going: dict[tuple[str, ...], str] = {}
_starting = threading.Lock()


@dataclass(frozen=True)
class Item:
    """One file that is not here yet: where it goes, a whole one elsewhere on this computer, or a damaged one in its place."""

    file: dict[str, Any]
    target: Path
    lying: Path | None
    damaged: bool

    @property
    def arrived(self) -> int:
        part = nearest.part_of(self.target)
        return min(part.stat().st_size, self.file["bytes"]) if part.is_file() else 0

    @property
    def to_download(self) -> int:
        return 0 if self.lying else self.file["bytes"] - self.arrived

    @property
    def to_write(self) -> int:
        """A file on the same drive is linked and takes no room."""
        return 0 if self.lying and volume(itself(self.lying).parent) == volume(self.target.parent) else self.file["bytes"] - self.arrived


@dataclass(frozen=True)
class Plan:
    items: tuple[Item, ...]

    @property
    def download(self) -> int:
        return sum(item.to_download for item in self.items)

    @property
    def here(self) -> int:
        return sum(item.file["bytes"] for item in self.items if item.lying)

    @property
    def folder(self) -> Path:
        """What to show: the folder of the one file, or the models folder around several."""
        largest = max(self.items, key=lambda item: item.file["bytes"]).target.parent
        return largest if all(item.target.parent == largest for item in self.items) else largest.parent


def plan(call: Call, wanted: list[str]) -> Plan:
    needed = list({file["id"]: file for name in wanted for file in files(name)}.values())
    known = index(call, (file["folder"] for file in needed))
    absent = [(file, *look_up(known, file)) for file in needed]
    absent = [(file, path) for file, path, whole in absent if not whole]
    lying = elsewhere(call, [file for file, _ in absent])
    homes = {kind: home(call, kind) for kind in {file["folder"] for file, path in absent if path is None}}
    return Plan(tuple(Item(file, path or homes[file["folder"]] / file["name"], lying.get(file["id"]), path is not None) for file, path in absent))


_MB_FROM, _GB_FROM = 999_500, 999_500_000
"""From here on a rounded number would need four digits in the smaller unit."""


def told_size(size: float) -> str:
    """How large something is, for the person and the AI. The page says it with `size` in `server.js`; both round alike, and what is there is never 0."""
    if size >= _GB_FROM:
        return f"{round(size / 1e9, 1):g} GB"
    if size >= _MB_FROM:
        return f"{size / 1e6:.0f} MB"
    return f"{max(round(size / 1e3), 1) if size > 0 else 0} KB"


def told_part(came: int, whole: int) -> dict[str, str]:
    """Both sizes in one unit, with as many digits as it takes to tell them apart."""
    unit, name, digits = (1e9, "GB", 1) if whole >= 1e9 else (1e6, "MB", 0) if whole >= 1e6 else (1e3, "KB", 0)
    while came != whole and f"{came / unit:.{digits}f}" == f"{whole / unit:.{digits}f}":
        digits += 1
    return {"have": f"{came / unit:.{digits}f} {name}", "whole": f"{whole / unit:.{digits}f} {name}"}


def size_to_fetch(call: Call, model: str) -> str:
    """How much of a model has to be downloaded, in words. Nothing when every file lies on this computer, wherever that is."""
    left = to_fetch(call, [model], index(call, {file["folder"] for file in files(model)}))[model] if model else 0
    return told_size(left) if left else ""


def told_download(call: Call, size: float) -> str | dict[str, Any]:
    """The same with the time it takes here, once something large was downloaded on this computer."""
    speed = settings.read(call).get("models", {}).get("speed", 0)
    return {"text": "models.size_and_time", "size": told_size(size), "count": max(1, round(size / speed / 60))} if speed else told_size(size)


def _remember_speed(call: Call, size: int, seconds: float) -> None:
    if size >= _TELLS_SPEED and seconds > 0:
        settings.change(call, "models", speed=round(size / seconds))


def _facts(call: Call, model: str = "") -> dict[str, Any] | None:
    if not model or _running((model,)):
        return None
    planned = plan(call, [model])
    if not planned.items or call.door == "page" and (not hardly(call, model) or any(item.arrived for item in planned.items)):
        return None  # on the page the button names the size, and what broke off was agreed to before
    _allow(call, model, planned)
    download, here = told_size(planned.download), told_size(planned.here)
    how = "all_here" if not planned.download else "some_here" if planned.here else "download"
    return {
        "name": called(model), "how": advised(call, model, {"text": f"models.ask.{how}", "download": download, "here": here}), "folder": shown(planned.folder),
        "free": told_size(free(planned.folder)), "terms": terms(model),
    }


@operation(writes=True, asks=_facts, asks_page=True)
def get_ready(call: Call, model: Annotated[str, "Which model or style, by its id. Leave empty to see what there is, what fits this computer and what may be done with the pictures."] = "") -> Answer:
    """Bring a model or a style onto this computer. The person is asked first and sees the size. A download that broke off goes on where it stopped."""
    if not model:
        return Answer(listed(call), Next("get_ready", {"model": "anima-turbo"}, call.say("models.next.choose")))
    # what the person agreed to at the first start goes on together
    rest = unfinished(call) if call.door == "page" else []
    return Answer(*_begin(call, [model, *(name for name in rest if name != model)] if model in rest else [model]))


def _facts_instead(call: Call, model: str) -> dict[str, Any] | None:
    return _facts(call, _instead(model))


@operation(writes=True, asks=_facts_instead, asks_page=True)
def get_instead(call: Call, model: Annotated[str, "The model that could not be fetched."]) -> Answer:
    """Bring the model that does the same work as one that cannot be fetched from here, from another source. It stands in for it until that one arrives."""
    other = _instead(model)
    known = settings.read(call).get("models", {})
    wanted = [other if name == model else name for name in known.get("wanted", [])]
    closed = _places(file for file in files(model) if file["id"] not in bundle(other)["files"])
    left_out = [name for name in wanted if name != other and any(_places([file]) <= closed for file in missing(call, name))]
    settings.change(call, "models", standing_in={**known.get("standing_in", {}), model: other}, wanted=[name for name in wanted if name not in left_out])
    result, following = _begin(call, [other, *(name for name in unfinished(call) if name != other)] if other in wanted else [other], left_out)
    return Answer({**result, **({"left_out": left_out} if left_out else {})}, following)


def _places(wanted: Iterable[dict[str, Any]]) -> set[str]:
    return {source["host"] for file in wanted for source in file["sources"]}


def _instead(model: str) -> str:
    if other := bundle(model).get("instead"):
        return other
    raise Trouble("nothing_instead", Repair("get_ready", {"model": model}), name=called(model))


@operation(doors=("page",))
def what_is_missing(call: Call, model: Annotated[str, "Which model, by its id."]) -> Answer:
    """The files of a model that are not on this computer: how much there is to download, where it goes and what is free there."""
    planned = plan(call, [model])
    if not planned.items:
        return Answer({"files": []})
    going = _running((model,))
    return Answer({
        "files": [item.file["name"] for item in planned.items], "size": told_size(planned.download), "bytes": planned.download, "folder": shown(planned.folder),
        "free": told_size(free(planned.folder)), "task": going.id if going else "",
    })


@operation(doors=("page", "shell"))
def list_models(call: Call) -> Answer:
    """All models and styles: what each is for, its size, its terms, whether it fits this computer, and whether it is here."""
    return Answer(listed(call))


def listed(call: Call) -> dict[str, Any]:
    known = index(call, {file["folder"] for file in catalogue()["files"].values()})
    offered = [entry for entry in catalogue()["bundles"].values() if entry["offer"] != "reserve"]
    return {
        "computer": summary(call),
        "models": [{**described(call, entry, known), "jobs": entry["jobs"], "runs": fit(call, entry["id"]) in RUNS, "fits": fit_said(call, entry["id"]), **_in_a_line(call, entry, offered)} for entry in offered],
        "styles": [{**described(call, entry, known), "works_on": entry["base"]} for entry in catalogue()["styles"].values()],
        "unfinished": unfinished(call),
    }


def _in_a_line(call: Call, entry: dict[str, Any], among: list[dict[str, Any]]) -> dict[str, Any]:
    """The same as facts, for a list that has one line for each: `with` names the entry before it that is this very model with another task."""
    first = next(other for other in among if other is entry or _is_one(other, entry))
    return {"fit": fit_told(call, entry["id"]), "tight": fit(call, entry["id"]) == "tight", "licence": entry["terms"], **({"with": first["id"]} if first is not entry else {})}


def _is_one(one: dict[str, Any], other: dict[str, Any]) -> bool:
    """Whether two entries are one model: the name, the needs and the terms agree, and the files that draw are the same on the disk. Files that only look for something, such as a face, make no other model."""
    def draws(entry: dict[str, Any]) -> set[str]:
        return {file["id"] for file in files(entry["id"]) if file["folder"] != "detection"}

    named = [entry["name"].split(" + ")[0] for entry in (one, other)]
    return named[0] == named[1] and one["needs"] == other["needs"] and one["terms"] == other["terms"] and (draws(one) <= draws(other) or draws(other) <= draws(one))


def unfinished(call: Call) -> list[str]:
    """What the person chose at the first start and has not arrived yet."""
    return [name for name in settings.read(call).get("models", {}).get("wanted", []) if missing(call, name)]


def described(call: Call, entry: dict[str, Any], known: dict[str, Any]) -> dict[str, Any]:
    """One model or style as the page and the AI read it."""
    wanted = files(entry["id"])
    absent = [file for file in wanted if not look_up(known, file)[1]]
    login = next((file["login"] for file in absent if "login" in file), "")
    size = sum(file["bytes"] for file in wanted)
    damaged = kept.told(call, wanted)
    return {
        "id": entry["id"], "name": _name(call, entry["id"]), "what_for": call.say(f"models.for.{entry['id']}"),
        "ready": not absent, "size": told_size(size), "bytes": size, "bytes_missing": sum(file["bytes"] for file in absent),
        "terms": call.say(f"models.terms.{entry['terms']}"), "terms_page": entry.get("page") or catalogue()["terms"][entry["terms"]]["url"],
        **({"login": login} if login else {}),
        **({"kept_damaged": damaged} if damaged else {}),
    }


def begin(call: Call, wanted: list[str], left_out: Sequence[str] = ()) -> tasks.Task | None:
    """Start getting these ready, in this order, or join the task that already does. None when all is here."""
    key = tuple(wanted)
    with _starting:
        if running := _running(key):
            return running
        planned = plan(call, wanted)
        if not planned.items:
            return None
        for name in wanted:
            _allow(call, name, Plan(tuple(item for item in planned.items if item.file["id"] in bundle(name)["files"])))
        _room(call, wanted, called(wanted[0]) if len(wanted) == 1 else " + ".join(_name(call, name) for name in wanted), planned)
        task = tasks.start(call, "download", lambda progress: _work(call, wanted, planned, progress, left_out), total=sum(i.file["bytes"] for i in planned.items), name=_name(settings.to_person(call), wanted[0]), models=wanted)
        _going[key] = task.id
        settings.change(call, "models", begun=wanted)
        return task


def broken_off(call: Call) -> list[tasks.Task]:
    """A download that ended with ComfyUI, told like one that broke off, so that the page can offer to go on. Tasks do not outlive ComfyUI; what arrived does."""
    begun = [name for name in settings.read(call).get("models", {}).get("begun", []) if name in {**catalogue()["bundles"], **catalogue()["styles"]}]
    absent = {file["id"]: file for name in begun for file in missing(call, name)}
    came = sum(part.stat().st_size for file in absent.values() if (part := nearest.part_of(home(call, file["folder"]) / file["name"])).is_file())
    if not came or any(task.kind == "download" for task in tasks.recent()):
        return []
    needed = {file["id"]: file["bytes"] for name in begun for file in files(name)}
    total = sum(needed.values())
    done = total - sum(file["bytes"] for file in absent.values()) + came
    first = next(name for name in begun if missing(call, name))
    other = (Repair("get_instead", {"model": first}),) if bundle(first).get("instead") else ()
    file = missing(call, first)[0]
    trouble = Trouble("download_stopped", Repair("get_ready", {"model": first}), *other, name=called(first), done=told_size(done), total=told_size(total), **_by_hand(file, home(call, file["folder"])))
    return [tasks.Task("broken-off", "download", {"models": begun}, "failed", done, total, trouble=trouble.told(call.language))]


def _begin(call: Call, wanted: list[str], left_out: Sequence[str] = ()) -> tuple[dict[str, Any], Next]:
    task = begin(call, wanted, left_out)
    if task is None:
        return {"model": wanted[0], "ready": True}, Next("list_cards", {}, call.say("models.next.draw"))
    return {"model": wanted[0], "ready": False, "task": task.id, "size": told_size(task.total)}, Next("wait", {"id": task.id}, call.say("models.next.wait"))


def _running(key: tuple[str, ...]) -> tasks.Task | None:
    """The task that already brings all of these, alone or with others."""
    going = (tasks.read(task) for models, task in _going.items() if set(key) <= set(models))
    return next((task for task in going if task.state == "running"), None)


def arriving(model: str) -> bool:
    return _running((model,)) is not None


def joined(call: Call, names: Iterable[str]) -> str:
    return ("、" if call.language in ("zh-Hans", "zh-Hant", "ja") else ", ").join(names)


def _name(call: Call, model: str) -> str:
    return texts.worded(call.language, called(model))


def _allow(call: Call, name: str, planned: Plan) -> None:
    behind = next((item for item in planned.items if "login" in item.file and not item.lying), None)
    if behind:
        raise Trouble(
            "login_needed", Repair("get_ready", {"model": name}), name=called(name),
            page=behind.file["login"], file=behind.file["name"], folder=shown(behind.target.parent),
        )


def _room(call: Call, wanted: list[str], name: str | dict[str, str], planned: Plan) -> None:
    others = {item.target: item for models in _going if _running(models) for item in plan(call, [*models]).items}
    for item in planned.items:
        others.pop(item.target, None)
    by_volume: dict[int, list[Item]] = {}
    for item in planned.items:
        by_volume.setdefault(volume(item.target.parent), []).append(item)
    for drive, items in by_volume.items():
        needed = sum(item.to_write for item in items)
        coming = sum(item.to_write for item in others.values() if volume(item.target.parent) == drive)
        folder = items[0].target.parent
        if needed and free(folder) < needed + coming + SPARE:
            raise _full(_owner(wanted, items[0].file), name, needed + SPARE, folder, coming)


def _owner(wanted: list[str], file: dict[str, Any]) -> str:
    """The first of these models that needs this file."""
    return next(name for name in wanted if file["id"] in bundle(name)["files"])


def _full(owner: str, name: str | dict[str, str], needed: int, folder: Path, coming: int = 0) -> Trouble:
    code, more = ("model_needs_more_room", {"coming": told_size(coming)}) if coming else ("model_needs_room", {})
    return Trouble(code, Repair("get_ready", {"model": owner}), name=name, needed=told_size(needed), free=told_size(free(folder)), folder=shown(folder), **more)


def _work(call: Call, wanted: list[str], planned: Plan, progress: tasks.Progress, left_out: Sequence[str] = ()) -> dict[str, Any]:
    call = settings.to_person(call)
    past, total = 0, sum(item.file["bytes"] for item in planned.items)
    pace = _Pace()
    arrived: list[str] = []
    damaged: list[str] = []
    left = {item.file["id"] for item in planned.items}
    for item in planned.items:
        owner = _owner(wanted, item.file)
        name, noted, place = _name(call, owner), "", ""
        began: tuple[float, int] | None = None  # when loading began, and how much was here by then

        def note(sentence: str, host: str) -> None:
            nonlocal noted, place
            noted, place = sentence, host

        def report(done: int, doing: str) -> None:
            nonlocal began
            began = (began or (time.monotonic(), done)) if doing == "download" else None
            speed = pace.at(past + done) if doing == "download" else 0
            key, facts = (noted, {"place": place}) if noted and doing == "download" else (f"models.doing.{doing}", {})
            if pace.due(key + place, done == item.file["bytes"]):
                seconds = round((total - past - done) / speed) if speed else None
                progress.at(past + done, total, doing=call.say(key, name=name, **facts), said={"text": key, "name": called(owner), **facts}, name=name, model=owner, file=item.file["name"],
                            speed=round(speed), seconds_left=seconds, arrived=list(arrived))
            else:
                progress.ask()

        report(0 if item.lying else item.arrived, "check" if item.lying else "download")
        if aside := _bring(call, owner, called(owner), item, report, note):
            damaged.append(kept.said(call, aside, item.target.name))
        if began:
            then, had = began
            _remember_speed(call, item.file["bytes"] - had, time.monotonic() - then)
        past += item.file["bytes"]
        pace.start_again()
        left.discard(item.file["id"])
        arrived += [name for name in wanted if name not in arrived and not left & set(bundle(name)["files"])]
        progress.at(past, total, arrived=list(arrived))
    if left_out:
        events.tell("trouble", trouble=Trouble("styles_left_out", names=joined(call, (_name(call, name) for name in left_out))).told(call.language))
    return {"models": wanted, **({"say": " ".join(damaged)} if damaged else {})}


def _bring(call: Call, owner: str, name: str | dict[str, str], item: Item, report: Any, note: Any) -> Path | None:
    """Returns where the damaged file lies that was there before."""
    aside = None
    again = Repair("get_ready", {"model": owner})
    other = (Repair("get_instead", {"model": owner}),) if bundle(owner).get("instead") else ()
    try:
        if item.damaged:
            aside = _set_aside(call, name, item.target, again)
        lying = item.lying
        while lying:
            if take_over(item.file, lying, item.target, report):
                return aside
            is_unlike(lying)
            unlike, lying = lying, elsewhere(call, [item.file]).get(item.file["id"])
        if item.lying:
            raise Trouble("another_file_there", again, name=name, file=unlike.name, folder=shown(unlike.parent), size=told_size(plan(call, [owner]).download))
        fetch(item.file, item.target, report, note)
        return aside
    except nearest.Stopped as stopped:
        if stopped.damaged:
            raise Trouble("download_damaged", again, *other, name=name, **_by_hand(item.file, item.target.parent)) from None
        raise Trouble("download_stopped", again, *other, name=name, done=told_size(stopped.done), total=told_size(item.file["bytes"]), **_by_hand(item.file, item.target.parent)) from None
    except OSError as error:
        if error.errno == errno.ENOSPC:
            raise _full(owner, name, item.file["bytes"] - item.arrived + SPARE, item.target.parent) from None
        raise


def _by_hand(file: dict[str, Any], folder: Path) -> dict[str, str]:
    return {"file": file["name"], "address": link(file["sources"][0]), "folder": shown(folder)}


def _set_aside(call: Call, name: str, target: Path, again: Repair) -> Path | None:
    """Keep a damaged file under a name ComfyUI does not list. ComfyUI has to let go of it first."""
    if not target.exists():
        return None
    call.running().post("/free", {"unload_models": True, "free_memory": True})
    aside = next(path for n in range(1000) if not (path := target.with_name(f"{target.name}.damaged{n or ''}")).exists())
    until = time.monotonic() + 15
    while True:
        try:
            os.replace(target, aside)
            kept.only_the_newest(call, aside, target.name)
            return aside
        except PermissionError:
            if time.monotonic() > until:
                raise Trouble("model_file_in_use", again, name=target.name) from None
            time.sleep(0.5)


class _Pace:
    """Speed over the last ten seconds, and how often the page hears about it."""

    def __init__(self) -> None:
        self.start_again()
        self._told, self._doing = 0.0, ""

    def start_again(self) -> None:
        self._seen: deque[tuple[float, int]] = deque(maxlen=400)

    def at(self, done: int) -> float:
        now = time.monotonic()
        if self._seen and self._seen[0][1] == done:
            self._seen.clear()  # waiting for the first byte says nothing about the speed
        if not self._seen or now - self._seen[-1][0] > 0.05:
            self._seen.append((now, done))
        while now - self._seen[0][0] > 10:
            self._seen.popleft()
        then, had = self._seen[0]
        return max(0.0, (done - had) / (now - then)) if now - then > 3 else 0.0

    def due(self, doing: str, last: bool) -> bool:
        now = time.monotonic()
        if last or doing != self._doing or now - self._told > 0.5:
            self._told, self._doing = now, doing
            return True
        return False
