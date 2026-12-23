from __future__ import annotations

import uuid
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, sheets
from ..hub.comfy import Refused
from ..models import as_comfy_names, missing
from . import casting, people

_looked: set[str] = set()

_WHOSE = "A sheet by its number, `abcd/v2` for one of its versions, or the full path of a picture. Empty takes the picture on top of the last sheet."


@operation()
def list_cast(call: Call) -> Answer:
    """Who the person draws again and again, by name. A sentence with one of these names is enough for the card same_person."""
    return Answer({"cast": [_told(call, one) for one in people.known(call)]}, None if call.door == "page" else Next("make", {"card": casting.CARD, "idea": "..."}, call.say("cast.next.make")))


@operation(writes=True)
def keep_person(
    call: Call,
    name: Annotated[str, "What they are called from now on."],
    picture: Annotated[str, _WHOSE] = "",
    signs: Annotated[str, "What must not get lost, in English and in a few words: hair and its cut, each piece of clothing with its colour, scars, odd socks. You write it after a look at the picture."] = "",
    was: Annotated[str, "Their name until now, when only the name or the signs change."] = "",
) -> Answer:
    """Give somebody in a picture a name, so that they can come back in any other picture: a person, an animal, a lantern with legs. One figure alone and seen whole works best."""
    known = people.by_name(call, was or ("" if picture else name))
    if was and not known:
        raise Trouble("unknown_person", Repair("list_cast"), given=was)
    if known and not picture:
        one = people.rename(call, known, name, signs or None)
    else:
        paper = None if picture else sheets.read(call)
        (member,) = casting.read(call, paper, picture or [casting.on_top(paper).id])[:1]
        one = people.keep(call, name, casting.file_of(call, member.picture), signs, known.id if known else "")
    return Answer({"person": _told(call, one)}, Next("make", {"card": casting.CARD, "idea": f"{one.name} ..."}, call.say("cast.next.make")))


@operation(writes=True)
def forget_person(call: Call, name: Annotated[str, "Their name."]) -> Answer:
    """Take somebody off the desk. Pictures and sheets stay as they are."""
    if not (one := people.by_name(call, name)):
        raise Trouble("unknown_person", Repair("list_cast"), given=name)
    people.let_go(call, one)
    return Answer({"gone": one.name, "cast": [other.name for other in people.known(call)]})


@operation(doors=("page",))
def who_is_this(call: Call, who: Annotated[list[str], "Names, versions, or files."], sheet: Annotated[str, "Which sheet a version belongs to."] = "") -> Answer:
    """How those look who shall be in the picture."""
    paper = sheets.read(call, sheet) if sheet else None
    return Answer({"cast": [{**one.kept(), "id": _id(call, one.name), **_figure(call, one.picture)} for one in casting.read(call, paper, who)]})


def _id(call: Call, name: str) -> str:
    return one.id if name and (one := people.by_name(call, name)) else ""


def _told(call: Call, one: people.Person) -> dict[str, Any]:
    if call.door != "page":
        return {"name": one.name, "signs": one.signs or "not written down yet: look at the picture and keep them with keep_person"}
    try:
        return {"id": one.id, "name": one.name, "signs": one.signs, "picture": one.picture, **_figure(call, one.picture)}
    except Trouble:
        return {"id": one.id, "name": one.name, "signs": one.signs, "picture": one.picture, "figure": "", "cut": False}


def _figure(call: Call, picture: str) -> dict[str, Any]:
    from . import figure

    file = casting.file_of(call, picture)
    try:
        key, cut = figure.standing(call.places.data, file)
    except (OSError, ValueError, SyntaxError):
        raise Trouble("person_gone", Repair("list_cast"), given=file.name) from None
    if not cut and key not in _looked:
        _looked.add(key)
        _look(call, picture, key)
    return {"figure": f"/underlight/figure/{key}?{int(cut)}", "cut": cut}


def _look(call: Call, picture: str, key: str) -> None:
    """The model that finds outlines is asked only where it lies already. Nobody downloads it for this."""
    if missing(call, "cutout"):
        return
    graph = {
        "picture": {"class_type": "LoadImage", "inputs": {"image": picture}},
        "model": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "outline": {"class_type": "RemoveBackground", "inputs": {"image": ["picture", 0], "bg_removal_model": ["model", 0]}},
        "keep": {"class_type": "UnderlightFigure", "inputs": {"picture": ["picture", 0], "outline": ["outline", 0], "key": key, "asked": str(uuid.uuid4())}},
    }
    try:
        call.running().post("/prompt", {"prompt": as_comfy_names(call, "cutout", graph), "prompt_id": str(uuid.uuid4()), "client_id": jobs.CLIENT}, timeout=40)
    except (OSError, Refused):
        _looked.discard(key)
