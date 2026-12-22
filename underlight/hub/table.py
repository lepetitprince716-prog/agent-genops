from __future__ import annotations

import subprocess
import time
import webbrowser
from dataclasses import replace
from typing import Annotated

from . import jobs, operations, pictures, places, requests, sheets, tasks
from .call import Answer, Call, Next
from .comfy import Comfy
from .operations import operation
from .troubles import Trouble

LONGEST_WAIT = 45


@operation()
def wait(call: Call, id: Annotated[str, "A sheet, a task (t-...) or a question to the person (r-...). Leave empty for the sheet last worked on."] = "") -> Answer:
    """Wait up to 45 seconds, then say how it stands: done, still going, or failed and why."""
    if id.startswith("t-"):
        task = tasks.wait(id, LONGEST_WAIT)
        return Answer({"task": task.told()}, Next("wait", {"id": id}, call.say("hub.next.wait_more")) if task.state == "running" else None)
    if id.startswith("r-"):
        request = requests.wait(id, LONGEST_WAIT)
        return Answer({"request": request.told(call)}, Next("wait", {"id": id}, call.say("hub.next.person_decides")) if request.state == "asked" else None)
    paper = sheets.read(call, id)
    job = jobs.wait(paper.id, LONGEST_WAIT)
    version = sheets.read(call, paper.id).version()
    told = {"sheet": paper.id, "version": version.id, "state": version.state}
    if job is not None:
        return Answer({**told, "share_done": round(job.share, 2)}, Next("wait", {"id": paper.id}, call.say("hub.next.wait_more")))
    if version.trouble:
        raise Trouble.again(version.trouble)
    return Answer({**told, "seconds": version.seconds}, _to_look(call, paper))


@operation()
def look(
    call: Call,
    sheet: Annotated[str, "The sheet to look at. Leave empty for the one last worked on."] = "",
    version: Annotated[str, "Which version, for example v2. Leave empty for the one on top."] = "",
    beside: Annotated[str, "A second version to show next to it."] = "",
    part: Annotated[str, "Only one part, enlarged: left,top,right,bottom as shares of the whole, for example 0.4,0.1,0.7,0.5."] = "",
) -> Answer:
    """Show a finished picture to you. Say what you see against what the person asked for. Never promise that hands or small details are right."""
    paper = sheets.read(call, sheet)
    wanted = [paper.version(version), *([paper.version(beside)] if beside else [])]
    for found in wanted:
        pictures.path_of(call, paper.id, found.id)
    tail = f"&part={part}" if part else ""
    shown = [{"version": v.id, "path": f"/underlight/picture/{paper.id}/{v.id}?width=1024{tail}", "file": str(pictures.path_of(call, paper.id, v.id))} for v in wanted]
    return Answer({"sheet": paper.id, "idea": wanted[0].idea, "prompt": wanted[0].prompt, "pictures": shown}, Next("open_desk", {"sheet": paper.id}, call.say("hub.next.show_person")))


@operation()
def read_sheet(call: Call, sheet: Annotated[str, "Leave empty for the one last worked on."] = "") -> Answer:
    """Read what is on a sheet: the person's words, every version, what the person set by hand, and any note they left for you."""
    paper = sheets.read(call, sheet)
    return Answer(paper.told(), _to_look(call, paper) if paper.now and paper.version().picture else None)


@operation(offline=True)
def open_desk(call: Call, sheet: Annotated[str, "Open this sheet. Leave empty for the one last worked on."] = "") -> Answer:
    """Open the desk in the person's browser. Starts ComfyUI first if it is closed."""
    comfy = call.comfy or _start()
    address = f"{comfy.url}/underlight/" + (f"#{sheet}" if sheet else "")
    webbrowser.open(address)
    return Answer({"address": address}, Next("list_cards", {}, call.say("hub.next.cards")))


@operation(writes=True)
def stop(call: Call, id: Annotated[str, "The sheet or the task (t-...) to stop. Leave empty for the sheet last worked on."] = "") -> Answer:
    """Stop our own drawing or task. Work that somebody else started in ComfyUI is left alone."""
    if id.startswith("t-"):
        tasks.stop(id)
        return Answer({"task": tasks.wait(id, 10).told()})
    paper = sheets.read(call, id)
    job = jobs.of(paper.id)
    if job is not None:
        call.running().post("/interrupt", {"prompt_id": job.prompt})
        call.running().post("/queue", {"delete": [job.prompt]})
    return Answer({"sheet": paper.id, "stopped": job is not None})


@operation(doors=("page",))
def list_requests(call: Call) -> Answer:
    """Questions that wait for the person."""
    return Answer({"requests": [request.told(call) for request in requests.waiting()]})


@operation(doors=("page",), writes=True)
def answer_request(call: Call, id: Annotated[str, "The question."], yes: Annotated[bool, "What the person pressed."]) -> Answer:
    """The person's yes or no. A yes does what was asked."""
    request = requests.read(id)
    if request.state != "asked":
        raise Trouble("already_answered", given=id)
    told = operations.run(request.do, request.given, replace(call, agreed=True)) if yes else None
    return Answer({"request": requests.answer(id, yes, told).told(call)})


@operation(doors=("page",))
def list_tasks(call: Call) -> Answer:
    """Downloads, repairs and training runs, newest first."""
    return Answer({"tasks": [task.told() for task in tasks.recent()]})


@operation(doors=("page",))
def list_sheets(call: Call) -> Answer:
    """The sheets on the desk, newest first."""
    return Answer({"sheets": [paper.told() for paper in sheets.recent(call)]})


def _to_look(call: Call, paper: sheets.Sheet) -> Next:
    return Next("look", {"sheet": paper.id}, call.say("hub.next.look"))


def _start() -> Comfy:
    last = places.last_start()
    if last is None:
        raise Trouble("never_started")
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    process = subprocess.Popen([last.python, *last.arguments], cwd=last.folder, creationflags=flags)
    comfy = Comfy(last.url)
    until = time.monotonic() + LONGEST_WAIT
    while time.monotonic() < until and process.poll() is None:
        if comfy.answers():
            return comfy
        time.sleep(0.5)
    raise Trouble("comfy_did_not_start", folder=last.folder)

