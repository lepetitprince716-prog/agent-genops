from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from . import jobs, opening, operations, orders, pictures, requests, saving, sheets, tasks, texts, turned, watching
from .call import Answer, Call, Next
from .handed import Handed
from .operations import operation
from .troubles import Repair, Trouble

__all__ = ["opening", "saving"]
selling = Handed("cards")
_LAST = "Empty: your last one."
_goes_on: list[Callable[[Call, sheets.Sheet, sheets.Version, int], Next | None]] = []


def goes_on(function: Callable[[Call, sheets.Sheet, sheets.Version, int], Next | None]) -> Callable[[Call, sheets.Sheet, sheets.Version, int], Next | None]:
    """Offer a function that knows what comes after looking at some versions. It gets the number of the picture that was looked at, or 0."""
    _goes_on.append(function)
    return function



_tells: list[Callable[[Call, sheets.Version], dict[str, Any]]] = []


def tells(function: Callable[[Call, sheets.Version], dict[str, Any]]) -> Callable[[Call, sheets.Version], dict[str, Any]]:
    """Offer a function that knows more of some versions than their values. What it answers stands in what an AI reads of them."""
    _tells.append(function)
    return function


def _how_long(call: Call, task: tasks.Task) -> str:
    """What lasts longer than somebody stays patient without a word is told in minutes."""
    share, passed = task.done / task.total if task.total else 0, (datetime.now(timezone.utc) - datetime.fromisoformat(task.made_at)).total_seconds()
    left = passed / share * (1 - share) / 60 if share and passed > 20 else 0
    return call.say("hub.next.minutes_left", minutes=round(left)) if left >= 1.5 else call.say("hub.next.still_going")


@operation(offline=True)
def wait(call: Call, id: Annotated[str, "A sheet, a task (t-...) or a question (r-...). Empty: what you began last."] = "") -> Answer:
    """Wait up to 45 seconds, then say how it stands: done, still going, or failed and why."""
    if not id and (asked := requests.open_of(call)) and not any(jobs.on(paper.id) for paper in sheets.recent(call, 1)):
        id = asked.id
    if not requests.is_known(id):  # a question may wait in this very program
        if call.comfy is None and jobs.ended and (known := jobs.ended.why_lost(call, id)):
            raise known
        call.running()
    if id.startswith("t-"):
        task = tasks.wait(id, call.patience)
        if task.trouble:
            raise Trouble.again(task.trouble)
        told = {"task": task.id, "kind": task.kind, "state": task.state, "share_done": round(task.done / task.total, 2) if task.total else 0, **task.result}
        if task.state == "running":
            return Answer(told, Next("wait", {"id": id}, _how_long(call, task)))
        following = told.pop("next", None)
        return Answer(told, following and Next(following["do"], following["with"], following["say"]))
    if id.startswith("r-"):
        return _answered(call, requests.wait(id, call.patience))
    try:
        paper = sheets.read(call, id)
    except Trouble:
        if not id and (nothing := orders.unfinished(call, id, None)):
            return nothing
        raise
    jobs.reconcile()
    was = turned.state(paper)
    known = turned.told_before(call.who, paper.id, was)
    job = jobs.wait(paper.id, call.patience)
    same = turned.state(sheets.read(call, paper.id)) == was
    if job is None and same and (nothing := orders.unfinished(call, id, sheets.read(call, paper.id))):
        return nothing
    known = known and same  # what a drawing came to is news
    if job is None and (known or sheets.turned_on(paper)):
        turned.wait_for_hand(paper.id, turned.count(paper.id) if known else -1, call.patience, unless=lambda: bool(jobs.on(paper.id)))
        job = jobs.of(paper.id)
    paper = sheets.read(call, paper.id)
    if jobs.ended and paper.now and (paper.version().trouble or {}).get("code") == "drawing_lost":
        jobs.ended.settled(call.patience)
        paper = sheets.read(call, paper.id)
    version = paper.version()
    told = {"sheet": paper.id, "version": version.id, "state": version.state, **({"note": paper.note} if paper.note else {})}
    if job is not None:
        return Answer({**told, "share_done": round(job.share, 2)}, Next("wait", {"id": paper.id}, call.say("hub.next.wait_more")))
    if version.trouble:
        failed = Trouble.again(version.trouble)
        failed.beside = (call.say("hub.failed_is", sheet=paper.title, version=version.id), *orders.told(call, paper).values())
        raise failed
    if version.state in ("waiting", "drawing"):
        raise jobs.lost_trouble(paper, version.id)
    if version.state == "yours":
        return _persons_turn(call, paper, told)
    told |= {**orders.told(call, paper), "settings": sheets.settings_of(version), **sheets.since_then(paper, version), **_more(call, version), **_turned(call, paper)}
    told.pop("tell_the_person", None)  # it goes on to look, and speaks after that
    if version.state == "stopped":
        return Answer(told, Next("draw_again", {"sheet": paper.id, "version": version.id}, call.say("hub.next.draw_again")))
    if known:
        if turned.state(paper) == was:
            return Answer(told, Next("wait", {"id": paper.id}, call.say("hub.next.no_hand")))
        if sheets.turned_on(paper):
            return Answer(told, Next("make", {"sheet": paper.id}, call.say("hub.next.draw_turned")))
    return Answer({**told, "seconds": version.seconds}, _to_look(call, paper))


@operation(offline=True)
def look(
    call: Call,
    sheet: Annotated[str, f'{_LAST} "test" shows a word instead, to find out whether you see pictures.'] = "",
    version: Annotated[str, "Which version, for example v2. Empty: the one on top. In the test: the word you read."] = "",
    beside: Annotated[str, "A second version, shown to its right."] = "",
    part: Annotated[str, "Only one part, enlarged: left,top,right,bottom as shares of the whole, for example 0.4,0.1,0.7,0.5."] = "",
    number: Annotated[int, "One of several pictures."] = 0,
) -> Answer:
    """See a finished picture yourself; the person does not see it by this. Look before you speak of a picture or say which of two is better. If you cannot see it, say so, describe nothing and let the person look. Never promise that hands or small details are right."""
    if sheet == "test":
        return _test(call, version)
    paper = sheets.read(call, sheet)
    first = paper.version(version)
    paper = sheets.read(call, paper.id)
    wanted = [first, *([paper.version(beside)] if beside else [])]
    files = [str(pictures.path_of(call, paper.id, v.id, number if v is first else 0)) for v in wanted]
    given = {"for": "ai", "beside": wanted[-1].id if beside else "", "part": part, "number": number or ""}
    count = sum(piece.kind == "picture" and bool(piece.file) for piece in first.pieces)
    clip = pictures.clip_of(call, first)
    told = {
        "sheet": paper.id,
        "you_see": f"{first.id} on the left, {wanted[1].id} on the right" if beside else f"{first.id}, picture {number}" if number else f"{first.id}, its {count} pictures by number" if count > 1 and not part else f"{first.id}, a clip: moments of it from the first to the last, each with its second" if clip and not part else first.id,
        "part": part, **pictures.facts(Path(files[0])), **_was_another_size(paper, first), "settings": sheets.settings_of(first), "words_by": first.written_by or "the person", **_more(call, first), **_turned(call, paper), **_known(call, first, number), "changed": sheets.since_then(paper, first).get("changed"), "idea": first.idea, "added": first.added, "files": [*files, *([str(clip)] if clip else [])],
        **orders.still_refused(call, paper), "may_it_be_sold": selling.of(call, paper, first) if selling and not part else [],
        "pictures": [{"path": f"/underlight/picture/{paper.id}/{first.id}?{urlencode({name: value for name, value in given.items() if value})}"}],
        **watching.address(call),
    }
    following = None if beside else next(filter(None, (function(call, paper, first, number) for function in _goes_on)), None)
    if not following and first.id == paper.now and call.door == "chat" and watching.in_front():
        return Answer(told)  # an open page shows it by itself
    return Answer(told, following or (Next("open_desk", {"sheet": paper.id}, call.say("hub.next.show_person")) if first.id == paper.now else Next("open_desk", {"sheet": f"{paper.id}/{first.id}"}, call.say("hub.next.bring_back"))))


@operation(offline=True)
def read_sheet(call: Call, sheet: Annotated[str, "Empty: the one open on the person's page, with what the page says to them."] = "") -> Answer:
    """Read a sheet, above all when the person says that the page does not work: what they said, the version on top in full, the others in a line each, what the person holds. Without the picture."""
    page = None if sheet or call.door == "page" else watching.in_front()
    paper = sheets.read(call, page.sheet if page else sheet)
    if call.door == "page":
        return Answer(sheets.for_page(call, paper, call.language), _to_look(call, paper) if paper.now and paper.version().picture else None)
    sees, press = watching.seen(call) if page else ({}, None)
    told: dict[str, Any] = {**sees, "sheet": paper.id, "title": paper.title, "note": paper.note, **orders.still_refused(call, paper)}
    if not paper.now:
        return Answer(told, press)
    top = paper.version()
    names = ("id", "state", "card", "choice", "idea", "prompt", "added", "written_by", "source")
    told["on_top"] = {name: value for name in names if (value := getattr(top, name))} | {"settings": sheets.settings_of(top), **sheets.since_then(paper, top), **_more(call, top)}
    told |= _turned(call, paper)
    told["others"] = [f"{v.id} {v.state}: {'. '.join(filter(None, (v.idea[:60], sheets.values_of(v))))}" for v in paper.versions if v is not top][-12:]
    if top.trouble:
        again = Trouble.again(top.trouble)
        told["trouble"] = again.told(call.language)["say"]
        ways = again.told(call.language)["repairs"]
        return Answer(told, press or (Next(ways[0]["do"], ways[0]["with"], ways[0]["say"]) if ways else None))
    return Answer(told, press or (_to_look(call, paper) if top.picture else None))


@operation(writes=True, draws=True)
def draw_again(call: Call, sheet: Annotated[str, _LAST] = "", version: Annotated[str, "Empty: the one on top."] = "") -> Answer:
    """Draw a version once more exactly as it was, after it was lost, stopped or failed. For a different picture use make with this sheet."""
    paper = sheets.read(call, sheet)
    wanted = paper.version(version)
    if not any(job.version == wanted.id for job in jobs.on(paper.id)):
        jobs.again(call, paper.id, wanted.id)
    return Answer({"sheet": paper.id, "version": wanted.id}, Next("wait", {"id": paper.id}, call.say("hub.next.wait_more")))


@operation(writes=True, far=True)
def stop(call: Call, id: Annotated[str, "The sheet or the task (t-...) to stop. Empty: the sheet last worked on."] = "") -> Answer:
    """Stop our own drawing or task. Work that somebody else started in ComfyUI is left alone."""
    if id.startswith("t-"):
        if call.far:
            raise Trouble("at_the_computer")
        tasks.stop(id)
        return Answer({"task": id, "state": tasks.wait(id, 10).state})
    paper = sheets.read(call, id)
    if not jobs.on(paper.id):
        return Answer({"sheet": paper.id, "stopped": False, "why": call.say("hub.nothing_to_stop")})
    if jobs.stop(paper.id):
        return Answer({"sheet": paper.id, "stopped": True})
    return Answer({"sheet": paper.id, "stopped": False, "why": call.say("hub.stops_soon")}, Next("wait", {"id": paper.id}, call.say("hub.next.wait_more")))


@operation(doors=("page",))
def list_requests(call: Call) -> Answer:
    """Questions that wait for the person."""
    return Answer({"requests": [] if call.far else [request.told(call) for request in requests.waiting()]})


@operation(doors=("chat", "shell"), writes=True)
def ask_person(
    call: Call,
    question: Annotated[str, "One short question, in the person's language."],
    choices: Annotated[list[dict], 'Up to four answers to take with one touch: {"words": "Upright", "sheet": "k7dq", "version": "v3"}. With a sheet its picture stands above the words. The person may also write something else.'] = [],
) -> Answer:
    """Ask the person something on their desk, best with pictures to choose from. Only when the answer changes what you do next."""
    offered = [{name: str(choice.get(name) or "") for name in ("words", "sheet", "version")} for choice in choices[:4]]
    for choice in offered:
        if choice["sheet"]:
            paper = sheets.read(call, choice["sheet"])
            choice |= {"sheet": paper.id, "version": paper.version(choice["version"]).id}
    if watching.in_front() is None:
        return Answer({"asked": False, "say": call.say("hub.ask_in_the_chat"), "question": question, "choices": [choice["words"] for choice in offered], **watching.address(call)})
    request = requests.file(call, "ask_person", {"question": question, "choices": offered}, {"question": question}, offered)
    return Answer({"asked": request.id}, Next("wait", {"id": request.id}, call.say("hub.next.person_chooses")))


@operation(doors=("page",), writes=True, offline=True)
def answer_request(
    call: Call,
    id: Annotated[str, "The question."],
    yes: Annotated[bool, "What the person pressed."] = False,
    choice: Annotated[int, "Which of the choices, from 1."] = 0,
    words: Annotated[str, "What the person wrote instead."] = "",
) -> Answer:
    """The person's yes or no, what they chose, or what they wrote. A yes does what was asked."""
    choices = requests.read(id).choices
    if choices is None:
        settled = requests.answer(id, yes, lambda asked: operations.run(asked.do, asked.given, replace(call, agreed=True, read=asked.facts)), call.places)
        return Answer({"request": settled.told(call)})
    if choice and not 1 <= choice <= len(choices):
        raise Trouble("not_a_choice", argument="choice", given=choice, choices=", ".join(str(number + 1) for number in range(len(choices))))
    said = {"chose": choice, **{name: value for name, value in choices[choice - 1].items() if value}} if choice else {"wrote": words}
    settled = requests.answer(id, bool(choice or words.strip()), lambda asked: {"ok": True, "result": said, "next": None}, call.places)
    return Answer({"request": settled.told(call)})


@operation(doors=("page",))
def list_tasks(call: Call) -> Answer:
    """Downloads, repairs and training runs, newest first."""
    return Answer({"tasks": [task.told() for task in tasks.recent()]})


@operation(doors=("page",))
def list_sheets(call: Call) -> Answer:
    """The sheets on the desk, newest first."""
    return Answer({"sheets": [sheets.for_page(call, paper, call.language) for paper in sheets.recent(call)]})


def _was_another_size(paper: sheets.Sheet, version: sheets.Version) -> dict[str, str]:
    """Said in numbers, or a picture that grew is taken for one that was cut."""
    source = next((one for one in paper.versions if one.id == version.source), version)
    then, now = (source.width, source.height), (version.width, version.height)
    return {"size": f"{then[0]}x{then[1]} in {source.id} -> {now[0]}x{now[1]}"} if all(then) and all(now) and then != now else {}


def _more(call: Call, version: sheets.Version) -> dict[str, Any]:
    return {name: said for function in _tells for name, said in function(call, version).items()}


def _turned(call: Call, paper: sheets.Sheet) -> dict[str, Any]:
    """What the person or an AI turned since, for a chat that then knows it."""
    turned.tells(call.who, paper.id, turned.state(paper))
    now = sheets.turned_on(paper)
    return {"turned_and_not_drawn_yet": turned.line(now)} if now else {}


def _persons_turn(call: Call, paper: sheets.Sheet, told: dict[str, Any]) -> Answer:
    """Nothing goes on by itself here. Whoever waits is told as soon as the person did their part."""
    before, until = paper.version(), time.monotonic() + call.patience
    while time.monotonic() < until and (now := sheets.read(call, paper.id)).version() == before:
        time.sleep(0.4)
        if jobs.on(paper.id):
            break
    now = sheets.read(call, paper.id)
    if now.version().state == "yours":
        return Answer({**told, "whose_turn": call.say("hub.persons_turn")}, Next("wait", {"id": paper.id}, call.say("hub.next.persons_turn")))
    return Answer({**told, "version": now.now, "state": now.version().state}, Next("wait", {"id": paper.id}, call.say("hub.next.wait_more")) if jobs.on(paper.id) else _to_look(call, now))


def _known(call: Call, version: sheets.Version, number: int) -> dict[str, Any]:
    pieces = [piece for piece in version.pieces if piece.kind == "picture"]
    return {name: texts.worded(call.language, fact) for name, fact in pieces[max(number, 1) - 1].facts.items() if isinstance(fact, dict) or number} if len(pieces) >= max(number, 1) else {}



def _answered(call: Call, request: requests.Request) -> Answer:
    if request.state == "no" and request.choices is not None:
        return Answer({"person_said": "nothing", "say": call.say("hub.said_nothing")})
    if request.state == "no":
        return Answer({"person_said": "no", "say": call.say("hub.said_no")})
    if request.state != "yes" or request.answer is None:
        return Answer({"asked": request.id, "question": request.told(call)["question"]}, Next("wait", {"id": request.id}, operations.person_decides(call, request.do) if request.choices is None else call.say("hub.next.person_chooses")))
    if not request.answer["ok"]:
        raise Trouble.again(request.answer["trouble"])
    following = request.answer["next"]
    back = {"say": call.say("setup.back")} if request.answer["result"].get("restarted") else {}
    if request.choices is not None:
        return Answer({"person_said": request.answer["result"]})
    return Answer({"person_said": "yes", **request.answer["result"], **back}, following and Next(following["do"], following["with"], following["say"]))


def _test(call: Call, said: str) -> Answer:
    if not said:
        pictures.draw_test_word()
        return Answer({"you_see": "one word", "pictures": [{"path": "/underlight/picture/test/word?for=ai"}]}, Next("look", {"sheet": "test", "version": "..."}, call.say("hub.next.say_word")))
    if pictures.is_test_word(said):
        return Answer({"you_can_see": True})
    raise Trouble("cannot_see", Repair("open_desk"), given=said)


def _to_look(call: Call, paper: sheets.Sheet) -> Next:
    return Next("look", {"sheet": paper.id}, call.say("hub.next.look"))
