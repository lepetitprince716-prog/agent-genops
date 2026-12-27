from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from itertools import zip_longest
from pathlib import Path
from typing import Any

from . import events, places, sheets
from .call import Call
from .comfy import Refused
from .handed import Handed
from .troubles import Repair, Trouble

log = logging.getLogger("underlight")
CLIENT = "underlight"
PREFIXES = ("underlight/sheet", "underlight/clip", "underlight/first", "underlight/solid")
less = Handed("cards")
"""Knows how the same picture is drawn with less of the graphics card's memory."""
ended = Handed("doctor")
"""Knows why ComfyUI ended while it was drawing."""
_changed = threading.Condition()
_running: dict[str, Job] = {}
_previews: dict[str, tuple[int, bytes, str]] = {}


@dataclass(frozen=True)
class Job:
    """A graph in ComfyUI's queue, and the version on a sheet that waits for what it makes."""

    prompt: str
    call: Call
    sheet: str
    version: str
    graph: dict[str, Any] = field(default_factory=dict, repr=False)
    expected: float = 0
    facts: tuple[dict[str, Any], ...] = ()
    saves: tuple[str, ...] = ()
    accepted: bool = False
    drawing: bool = False
    began: float = 0
    share: float = 0
    steps: dict[str, tuple[float, float]] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=dict)
    parts: dict[str, str] = field(default_factory=dict)
    blocked: Failure | None = None
    away: bool = False
    """It is drawn on another computer, and ComfyUI knows nothing of it."""
    works_on: dict[str, int] = field(default_factory=dict)
    """For each node that works on only one of several pictures, the number of that picture from 1."""
    place: int = 0
    there: frozenset[int] = frozenset()
    early: tuple[str, ...] = ()
    """The nodes that save each picture as it was before its last and longest part, in the order of `saves`."""


@dataclass(frozen=True)
class Failure:
    """What ComfyUI said when it refused a graph (`kind` is "refused"), stopped drawing one (`kind` is the exception's
    class, `trace` its traceback), or finished without making a file ("nothing_made")."""

    kind: str
    message: str
    node: str = ""
    trace: str = ""
    graph: dict[str, Any] = field(default_factory=dict)
    node_id: str = ""


_first: list[Callable[[Call], None]] = []


def before(function: Callable[[Call], None]) -> Callable[[Call], None]:
    """Offer a function that runs before a drawing is queued, for example to free the graphics card. It may raise a Trouble."""
    _first.append(function)
    return function


_explainers: list[Callable[[Call, Failure], Trouble | None]] = []


def explains(function: Callable[[Call, Failure], Trouble | None]) -> Callable[[Call, Failure], Trouble | None]:
    """Offer a function that knows what some failures mean. The first one with an answer is believed."""
    _explainers.append(function)
    return function


_after: list[Callable[[Call, str, str], None]] = []
_expected: set[str] = set()


def after(function: Callable[[Call, str, str], None]) -> Callable[[Call, str, str], None]:
    """Offer a function that hears of every version that was drawn: the call, the sheet and the version. It has a thread of its own."""
    _after.append(function)
    return function


_follows: list[Callable[[Call, str, str], bool]] = []


def follows(function: Callable[[Call, str, str], bool]) -> Callable[[Call, str, str], bool]:
    """Offer a function that knows whether another drawing follows by itself on a version that is finished. An `after` begins it, and says `expect(sheet, False)` when it has."""
    _follows.append(function)
    return function


def expect(sheet: str, more: bool) -> None:
    """Say that another drawing follows on this sheet by itself, or that none does. Whoever waits for the sheet then stays between the two."""
    with _changed:
        (_expected.add if more else _expected.discard)(sheet)
        _changed.notify_all()


_signers: dict[str, Callable[[str, sheets.Version], Any]] = {}


def signs(name: str, function: Callable[[str, sheets.Version], Any]) -> None:
    """Have ComfyUI write something into every picture beside the graph. `function` gets the id of the sheet and the version."""
    _signers[name] = function


_renewers: list[Callable[[Call, sheets.Version, Any], Any]] = []


def renews(function: Callable[[Call, sheets.Version, Any], Any]) -> Callable[[Call, sheets.Version, Any], Any]:
    """Offer a function that brings a graph or a document from another day up to today, before it is drawn again. Model files may have moved since."""
    _renewers.append(function)
    return function


def explained(call: Call, failure: Failure) -> Trouble:
    for function in _explainers:
        try:
            if known := function(call, failure):
                known.told(call.language)  # an explanation that cannot be said would leave the picture waiting for ever
                return known
        except Exception:
            log.exception("an explainer failed on %s", failure.kind)
    if failure.kind == "refused":
        return Trouble("graph_refused", Repair("check_computer"), detail=failure.message)
    if failure.kind == "nothing_made":
        return Trouble("nothing_made", Repair("check_computer"))
    return Trouble("drawing_failed", Repair("check_computer"), node=failure.node, detail=failure.message[:400])


def sheet_of(failure: Failure) -> str:
    """The sheet whose drawing failed, for a repair that draws it differently. Known only while the failure is being explained."""
    return place_of(failure)[0]


def place_of(failure: Failure) -> tuple[str, str]:
    """That sheet and the version on it."""
    return next(((job.sheet, job.version) for job in list(_running.values()) if job.graph is failure.graph), ("", ""))


def start(
    call: Call, graph: dict[str, Any], sheet: str, version: str, expected: float = 0, canvas: dict[str, Any] | None = None, facts: Iterable[dict[str, Any]] = (), saves: Iterable[str] = (),
    early: Iterable[str] = (),
) -> None:
    """Queue a graph. What it saves lands on the version; `facts` go to the pieces one by one, in the order they are made.

    `saves` names the nodes that save, one for each of the facts. Their pictures then arrive on the sheet one after the other, each in its place.
    One node that saves them all is named as often, and calls `arrived` for each. What `early` names lies in the same places until the last ones come, with `unfinished` among its facts.
    """
    facts, saves, early = tuple(facts), tuple(saves), tuple(early)
    keep(call, graph, sheet, version, expected, canvas, facts, saves, early)
    if saves:
        sheets.change(call, sheet, version, pieces=_places(facts))
    _submit(Job(str(uuid.uuid4()), call, sheet, version, graph, expected, facts, saves, works_on=_works_on(graph, saves), early=early), canvas)


def keep(
    call: Call, graph: dict[str, Any], sheet: str, version: str, expected: float = 0, canvas: dict[str, Any] | None = None, facts: Iterable[dict[str, Any]] = (), saves: Iterable[str] = (),
    early: Iterable[str] = (),
) -> None:
    """Write down how a version is drawn, for the day it has to be drawn again."""
    places.write(_kept(call, sheet, version), json.dumps({"graph": graph, "canvas": canvas, "expected": expected, "facts": [*facts], "saves": [*saves], "early": [*early]}, ensure_ascii=False))


def elsewhere(call: Call, sheet: str, version: str, fetch: Callable[[], dict[str, Any]], expected: float = 0) -> None:
    """Follow a picture that is drawn on another computer. `fetch` waits for it and returns its `pieces` and what else the version then holds.
    When it raises a Trouble, the version is the person's again, with everything on it. It cannot be stopped: nobody knows how to take a sent wish back."""
    job = Job(str(uuid.uuid4()), call, sheet, version, expected=expected, drawing=True, began=time.monotonic(), away=True)
    with _changed:
        _running[job.prompt] = job
    _remember(call)
    sheets.change(call, sheet, version, state="drawing", trouble=None)
    events.tell("progress", sheet=sheet, version=version, share=0, expected=expected, passed=0)

    def follow() -> None:
        try:
            made = fetch()
            known = {**made, **standing(call, made["pieces"]), "state": "done", "seconds": round(time.monotonic() - job.began, 1)}
        except Trouble as trouble:
            known = {"state": "yours", "trouble": trouble.told(call.language)}
        except Exception as error:
            log.exception("a picture from elsewhere did not arrive")
            known = {"state": "yours", "trouble": Trouble("our_fault", operation="make", detail=type(error).__name__).told(call.language)}
        _end(job, **known)

    threading.Thread(target=follow, name="underlight elsewhere", daemon=True).start()


def _places(facts: Iterable[dict[str, Any]]) -> tuple[sheets.Piece, ...]:
    """Where the pictures will lie. A piece without a file is still being drawn."""
    return tuple(sheets.Piece("", facts=fact) for fact in facts)


def follow(call: Call, prompt: str, graph: dict[str, Any], sheet: str, version: str, expected: float = 0, canvas: dict[str, Any] | None = None) -> None:
    """Take charge of a job that ComfyUI's editor queued itself. It has to be in ComfyUI's queue or history by now."""
    keep(call, graph, sheet, version, expected, canvas)
    with _changed:
        _running[prompt] = _known_parts(Job(prompt, call, sheet, version, graph, expected, accepted=True), canvas)
    _remember(call)
    reconcile()


def again(call: Call, sheet: str, version: str) -> None:
    """Draw a version once more in its own place, with the graph it had."""
    paper = sheets.read(call, sheet)
    try:
        kept = places.read(_kept(call, sheet, version))
    except (OSError, ValueError):
        raise Trouble("nothing_to_repeat", sheet=paper.title) from None
    facts, saves = tuple(kept["facts"]), tuple(kept.get("saves", ()))
    sheets.change(call, sheet, version, state="waiting", picture="", pieces=_places(facts) if saves else (), seconds=0, trouble=None)
    for function in _renewers:
        kept |= {what: function(call, paper.version(version), kept[what]) for what in ("graph", "canvas")}
    graph = kept["graph"]
    linked = {value[0] for node in graph.values() for value in node["inputs"].values() if isinstance(value, list) and value}
    # ComfyUI skips a node whose inputs did not change, and would name the file that is gone. It ignores inputs it does not know.
    fresh = {name: node if name in linked else {**node, "inputs": {**node["inputs"], "underlight_again": uuid.uuid4().hex}} for name, node in graph.items()}
    _submit(Job(str(uuid.uuid4()), call, sheet, version, fresh, kept["expected"], facts, saves, works_on=_works_on(fresh, saves), early=tuple(kept.get("early", ()))), kept["canvas"])


def everywhere() -> list[Job]:
    return list(_running.values())


def on(sheet: str) -> list[Job]:
    return [job for job in everywhere() if job.sheet == sheet]


def of(sheet: str) -> Job | None:
    return next(reversed(on(sheet)), None)


def wait(sheet: str, seconds: float) -> Job | None:
    """The sheet's job if it is still going after this long, or None once all are over."""
    until = time.monotonic() + seconds
    with _changed:
        while ((job := of(sheet)) or sheet in _expected) and (left := until - time.monotonic()) > 0:
            _changed.wait(left)
        return job


def stop(sheet: str, seconds: float = 10) -> bool:
    """Stop our jobs on a sheet, waiting or running. False when one is still busy after this long, for example loading a model."""
    until = time.monotonic() + seconds
    if any(job.away for job in on(sheet)):
        return False
    while going := on(sheet):
        for job in going:
            # Unlike /interrupt this takes a waiting job out of the queue too, and never hits a job that started in between.
            job.call.running().post(f"/api/jobs/{job.prompt}/cancel", {})
        reconcile()
        if wait(sheet, 0.5) and time.monotonic() > until:
            return False
    return True


def preview(sheet: str) -> tuple[int, bytes, str] | None:
    """The unfinished picture as last shown: its number, the bytes and their kind."""
    return _previews.get(sheet)


def hear(message: dict[str, Any]) -> None:
    """Take in one message from ComfyUI's websocket."""
    kind, data = message.get("type"), message.get("data")
    if kind == "status":
        reconcile()
        return
    job = _running.get(str(data.get("prompt_id"))) if isinstance(data, dict) else None
    if job is None:
        return
    if kind == "execution_start":
        _draws(job)
    elif kind == "progress_state":
        steps = {**job.steps, **{name: (node["value"], node["max"]) for name, node in data["nodes"].items() if node.get("max", 0) > 1 or name in job.weights}}
        now = next((job.works_on[own] for name, node in data["nodes"].items() if node.get("state") == "running" and (own := node.get("display_node_id", name)) in job.works_on), job.place)
        share, own = _share_of_several(job, steps, now) if job.works_on else (_share(job, steps), 0)
        job = _set(job, steps=steps, share=max(job.share, share), place=now)
        place = {"place": now, "of_place": round(own, 3)} if now else {}
        at = {"at": name} if (name := next((name for name, node in data["nodes"].items() if node.get("state") == "running"), "")) else {}
        events.tell("progress", sheet=job.sheet, version=job.version, **at, share=round(job.share, 3), expected=job.expected, passed=round(time.monotonic() - job.began, 1) if job.began else 0, **place, **_doing(job, data["nodes"]))
    elif kind == "execution_error" and data.get("exception_type") == "ExecutionBlocked":
        _set(job, blocked=_failure(job, data))
    elif kind == "executed" and job.saves.count(str(data.get("node"))) == 1:
        _arrives(job, job.saves.index(str(data["node"])), _files({"": data.get("output") or {}}))
    elif kind == "executed" and str(data.get("node")) in job.early:
        _arrives(job, job.early.index(str(data["node"])), _files({"": data.get("output") or {}}), unfinished=True)
    elif kind == "executing" and data.get("node") is None:
        _judge(job)


def arrived(prompt: str, place: int, file: str) -> None:
    """A node of ours saved one of its several pictures and goes on with the next."""
    job = _running.get(prompt)
    if job and place < len(job.saves):
        _arrives(job, place, [file])


def file_name(prompt: str) -> str:
    """What a node of ours that has no input for it saves its files under."""
    job = _running.get(prompt)
    return _name(job) if job else PREFIXES[0]


def _name(job: Job) -> str:
    """ComfyUI goes on counting from the files that lie there, so the name of a picture that was put away would go to the next one."""
    return f"underlight/{job.sheet}-{job.version}"


def reworded(prompt: str, change: Callable[[Any], Any], version: Callable[[sheets.Version], sheets.Version]) -> bool:
    """A node of ours found the words a drawing goes on with. `change` puts them into the graph and the document that are kept, and into the facts of its pieces. False when no such job is ours."""
    with _changed:
        job = _running.get(prompt)
        if job is None:
            return False
        path = _kept(job.call, job.sheet, job.version)
        places.write(path, json.dumps(change(places.read(path)), ensure_ascii=False))
        job = _set(job, facts=tuple(change([dict(fact) for fact in job.facts])))
        its = version(sheets.read(job.call, job.sheet).version(job.version))
        sheets.change(job.call, job.sheet, job.version, prompt=its.prompt, written_by=its.written_by, wrote=its.wrote, pieces=tuple(replace(piece, facts=change(dict(piece.facts))) for piece in its.pieces))
        return True


def _share(job: Job, steps: dict[str, tuple[float, float]]) -> float:
    """How far it is, in steps. A part whose recipe weighs it counts as so many, and is there from the beginning, so that a long end is seen coming."""
    each = {name: (value / (whole or 1) * job.weights[name], job.weights[name]) if name in job.weights else (value, whole) for name, (value, whole) in steps.items()}
    coming = sum(weight for name, weight in job.weights.items() if name not in steps)
    return sum(value for value, _ in each.values()) / (sum(whole for _, whole in each.values()) + coming or 1)


def _works_on(graph: dict[str, Any], saves: tuple[str, ...]) -> dict[str, int]:
    """Which of several pictures a node works on. One that they share is not named, and neither is anything where one node saves them all."""
    if len({*saves}) < 2:
        return {}
    feeds: dict[str, set[int]] = {}
    for number, save in enumerate(saves, 1):
        waiting = [save]
        while waiting:
            name = waiting.pop()
            if number not in feeds.setdefault(name, set()):
                feeds[name].add(number)
                waiting += [value[0] for value in graph.get(name, {}).get("inputs", {}).values() if isinstance(value, list) and value and value[0] in graph]
    return {name: next(iter(numbers)) for name, numbers in feeds.items() if len(numbers) == 1}


def _share_of_several(job: Job, steps: dict[str, tuple[float, float]], now: int) -> tuple[float, float]:
    """How far all of them are, and how far the one is that is being drawn. ComfyUI tells the steps of one picture only when it begins it."""
    own = [step for name, step in steps.items() if job.works_on.get(name) == now]
    share = 1.0 if now in job.there else sum(value for value, _ in own) / (sum(whole for _, whole in own) or 1)
    return (len(job.there - {now}) + share) / len(job.saves), share


def _doing(job: Job, nodes: dict[str, Any]) -> dict[str, Any]:
    """The part that is at work now, by the key of its name. A quick one is over before it could be read."""
    now = next((name for name, node in reversed(nodes.items()) if node.get("state") == "running" and name in job.weights), "")
    return {"doing": job.parts[now]} if now in job.parts else {}


def _known_parts(job: Job, canvas: dict[str, Any] | None) -> Job:
    """What the recipe of the card says about its parts: their names, and how long those take that take long."""
    note = (canvas or {}).get("extra", {}).get("underlight", {})
    recipe, parts = note.get("recipe") or {}, note.get("parts") or {}
    weighs = recipe.get("weighs") or {}
    return replace(job, weights={id: weighs[name] for id, name in parts.items() if name in weighs}, parts={id: f"card.{note.get('card')}.part.{name}" for id, name in parts.items() if name in weighs})


def see(prompt: str, picture: bytes, kind: str) -> None:
    """Take in one preview of a picture that is being drawn."""
    if job := _running.get(prompt):
        number = _previews.get(job.sheet, (0,))[0] + 1
        _previews[job.sheet] = (number, picture, kind)
        events.tell("preview", sheet=job.sheet, version=job.version, number=number, **({"place": job.place} if job.place else {}))


def reconcile() -> bool:
    """Compare our jobs with ComfyUI's own queue and history. Finds what began or ended while nobody listened, and what somebody took out of the queue.
    True when there was such news."""
    going = [job for job in list(_running.values()) if job.accepted]
    news = False
    if not going:
        return news
    try:
        # The queue is read before the history: a job that ends in between is then in the history for certain.
        queue = going[0].call.running().get("/queue")
        running, waiting = ({entry[1] for entry in queue[name]} for name in ("queue_running", "queue_pending"))
        for job in going:
            if job.prompt in running:
                news = _draws(job) or news
            elif job.prompt not in waiting:
                news = True
                if not _judge(job):
                    _end(job, state="stopped")
    except (OSError, ValueError, Refused) as error:
        log.info("ComfyUI did not answer about its queue: %s", error)
    return news


def recover(call: Call) -> None:
    """At the start of ComfyUI: say so on every version whose drawing the last run took with it."""
    try:
        lost = places.read(_note(call))
    except (OSError, ValueError):
        return
    for sheet, version in lost:
        try:
            paper = sheets.read(call, sheet)
            if (its := paper.version(version)).state in ("waiting", "drawing") and not _kept(call, sheet, version).is_file():
                sheets.change(call, sheet, version, state="yours", trouble=Trouble("lost_elsewhere", sheet=paper.title).told(call.language))
            elif its.state in ("waiting", "drawing"):
                sheets.change(call, sheet, version, state="failed", trouble=lost_trouble(paper, version).told(call.language), **_broken_off(call, its))
        except Trouble as trouble:
            log.warning("could not mark %s %s as lost: %s", sheet, version, trouble.code)
    _remember(call)


def lost_trouble(paper: sheets.Sheet, version: str) -> Trouble:
    return Trouble("drawing_lost", Repair("draw_again", {"sheet": paper.id, "version": version}), sheet=paper.title)


def _under_its_own_name(job: Job) -> dict[str, Any]:
    own = {"filename_prefix": _name(job)}
    return {name: {**node, "inputs": {**node["inputs"], **own}} if node.get("inputs", {}).get("filename_prefix") in PREFIXES else node for name, node in job.graph.items()}


def _submit(job: Job, canvas: dict[str, Any] | None) -> None:
    job = _known_parts(job, canvas)
    extra: dict[str, Any] = {"preview_method": "auto"}
    if inside := {**({"workflow": canvas} if canvas else {}), **_signed(job)}:
        extra["extra_pnginfo"] = inside
    # Our own id, known before ComfyUI has it: a quick job is over before the answer to this request arrives.
    with _changed:
        _running[job.prompt] = job
    try:
        _remember(job.call)
        for function in _first:
            function(job.call)
        answer = job.call.running().post("/prompt", {"prompt": _under_its_own_name(job), "prompt_id": job.prompt, "client_id": CLIENT, "extra_data": extra}, timeout=40)
    except Refused as refused:
        trouble = explained(job.call, refusal(job.graph, refused.body))
    except Trouble as told:
        trouble = told
    except Exception as error:
        log.exception("could not queue a job")
        trouble = Trouble("our_fault", Repair("draw_again", {"sheet": job.sheet, "version": job.version}), operation="draw", detail=f"{type(error).__name__}: {error}")
    else:
        # Accepted, although a second output of the graph may have been refused: that explains it if nothing arrives.
        _set(job, accepted=True, blocked=refusal(job.graph, answer) if answer.get("node_errors") else None)
        return
    _end(job, state="failed", trouble=trouble.told(job.call.language))
    raise trouble


def _signed(job: Job) -> dict[str, Any]:
    if not _signers:
        return {}
    version = sheets.read(job.call, job.sheet).version(job.version)
    return {name: function(job.sheet, version) for name, function in _signers.items()}


def _judge(job: Job) -> bool:
    """End a job that ComfyUI's history tells about. False when it is not in there."""
    entry = job.call.running().get(f"/history/{job.prompt}").get(job.prompt)
    if entry is None:
        return False
    said = dict((entry.get("status") or {}).get("messages") or [])
    ends = next((said[name] for name in ("execution_success", "execution_error", "execution_interrupted") if name in said), {})
    seconds = round((ends.get("timestamp", 0) - said.get("execution_start", ends).get("timestamp", 0)) / 1000, 1)
    if "execution_interrupted" in said:
        _end(job, state="stopped", seconds=seconds)
        return True
    failure = _failure(job, said["execution_error"]) if "execution_error" in said else None
    made = {} if failure else _made(job, entry.get("outputs") or {})
    if not failure and not made:
        failure = _running.get(job.prompt, job).blocked or Failure("nothing_made", "", graph=job.graph)
    if failure:
        _end(job, state="failed", seconds=seconds, trouble=explained(job.call, failure).told(job.call.language))
    else:
        _end(job, state="done", seconds=seconds, **made)
    return True


def _arrives(job: Job, place: int, files: list[str], unfinished: bool = False) -> None:
    """One of several pictures is there while the others are still being drawn."""
    with _changed:
        if job.prompt in _running and files:
            pieces = [*sheets.read(job.call, job.sheet).version(job.version).pieces]
            pieces[place] = sheets.Piece(files[0], sheets.kind_of(files[0]), {**job.facts[place], **({"unfinished": True} if unfinished else {})})
            _set(job, there=_running[job.prompt].there | ({place + 1} if not unfinished else set()))
            sheets.change(job.call, job.sheet, job.version, **standing(job.call, tuple(pieces)))


def _made(job: Job, outputs: dict[str, Any]) -> dict[str, Any]:
    # A node of ours tells what it found out about its pictures as `ui={"underlight_facts": [one for each]}`; ComfyUI passes that on.
    told = next((output["underlight_facts"] for output in outputs.values() if output.get("underlight_facts")), [])
    facts = [{**mine, **its} for mine, its in zip_longest(job.facts, told, fillvalue={})]
    if job.saves:
        files = {node: iter(_files({"": outputs.get(node) or {}})) for node in job.saves}
        found = [next(files[node], "") for node in job.saves]
        each = [next((output["underlight_facts"][0] for node, output in outputs.items() if node.endswith(f"_{number}") and output.get("underlight_facts")), {}) for number in range(1, len(found) + 1)]
        facts = [{**mine, **its} for mine, its in zip(job.facts, each)]
        pieces = tuple(sheets.Piece(file, sheets.kind_of(file), fact) for file, fact in zip(found, facts) if file)
    else:
        pieces = tuple(sheets.Piece(file, sheets.kind_of(file), facts[n] if n < len(facts) else {}) for n, file in enumerate(_files(outputs)))
    return standing(job.call, pieces) if pieces else {}


def _files(outputs: dict[str, Any]) -> list[str]:
    items = [item for output in outputs.values() for told in output.values() if isinstance(told, list) for item in told if isinstance(item, dict)]
    return ["/".join(filter(None, (str(item.get("subfolder") or "").replace("\\", "/"), item["filename"]))) for item in items if item.get("type") == "output" and item.get("filename")]


def _broken_off(call: Call, version: sheets.Version) -> dict[str, Any]:
    """What is there of several pictures when the drawing ends early. Each keeps its number, so the places of the others stay empty."""
    return standing(call, version.pieces if any(piece.file for piece in version.pieces) else ())


def standing(call: Call, pieces: tuple[sheets.Piece, ...]) -> dict[str, Any]:
    """The first picture that is there stands for all of them."""
    picture = next((piece.file for piece in pieces if piece.kind == "picture" and piece.file), "")
    width, height = _size(call.places.output / picture) if picture else (0, 0)
    return {"pieces": pieces, "picture": picture, "width": width, "height": height}


def _size(path: Path) -> tuple[int, int]:
    from PIL import Image

    try:
        with Image.open(path) as image:
            return image.size
    except OSError:
        return 0, 0


def _draws(job: Job) -> bool:
    with _changed:
        known = _running.get(job.prompt)
        if known is None or known.drawing:
            return False
        _set(job, drawing=True, began=time.monotonic())
        sheets.change(job.call, job.sheet, job.version, state="drawing")
        return True


def _set(job: Job, **known: Any) -> Job:
    with _changed:
        changed = replace(_running.get(job.prompt, job), **known)
        if job.prompt in _running:
            _running[job.prompt] = changed
        return changed


def _end(job: Job, **known: Any) -> None:
    with _changed:
        if job.prompt not in _running:
            return
        try:
            if job.saves and known.get("state") != "done":
                known |= _broken_off(job.call, sheets.read(job.call, job.sheet).version(job.version))
            sheets.change(job.call, job.sheet, job.version, **known)
            if known.get("state") == "done" and any(function(job.call, job.sheet, job.version) for function in _follows):
                _expected.add(job.sheet)
        finally:
            _running.pop(job.prompt)
            _previews.pop(job.sheet, None)
            if known.get("state") != "done":
                _expected.discard(job.sheet)
            _changed.notify_all()
    _remember(job.call)
    if known.get("state") == "done":
        for function in _after:
            threading.Thread(target=function, args=(job.call, job.sheet, job.version), name="underlight after a drawing", daemon=True).start()


def _remember(call: Call) -> None:
    with _changed:
        places.write(_note(call), json.dumps([[job.sheet, job.version] for job in _running.values()]))


def _note(call: Call) -> Path:
    return call.places.data / "drawing.json"


def _kept(call: Call, sheet: str, version: str) -> Path:
    return call.places.data / "graphs" / sheet / f"{version}.json"


def _failure(job: Job, data: dict[str, Any]) -> Failure:
    return Failure(
        kind=data.get("exception_type", ""), message=str(data.get("exception_message", "")).strip(), node=data.get("node_type", ""),
        trace="".join(data.get("traceback") or []), graph=job.graph, node_id=str(data.get("node_id", "")),
    )


def refusal(graph: dict[str, Any], body: Any) -> Failure:
    """What ComfyUI says when it does not take a graph."""
    if not isinstance(body, dict):
        return Failure("refused", str(body), graph=graph)
    wrong = body.get("node_errors") or {}
    details = [f"{node.get('class_type')}: {error.get('message')} {error.get('details', '')}".strip() for node in wrong.values() for error in node.get("errors", [])]
    error = body.get("error") if isinstance(body.get("error"), dict) else {"message": str(body.get("error") or body)}
    first = next(iter(wrong), "") or str((error.get("extra_info") or {}).get("node_id", ""))
    node = graph.get(first, {}).get("class_type", "")
    return Failure("refused", "; ".join(details) or str(error.get("message")), node=node, graph=graph, node_id=first)
