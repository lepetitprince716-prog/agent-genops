"""What the page asks for. An AI uses `find_things` and `use_thing`."""
from __future__ import annotations

import os
import subprocess
import sys
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Trouble, operation, settings
from . import away, faces, narrowed, order, ours, own, sharing
from .acting import the
from .files import same
from .finding import may_tell_all
from .gallery import Picture, gallery, sittings
from .hand import Hand, choice_for, of_sheet
from .library import Thing, library
from .memory import Memory
from .on_sheets import outgrown, with_sheet
from .worn import trigger

PAGE = 60


@operation(doors=("page",))
def open_drawer(
    call: Call,
    what: Annotated[Literal["style", "base", "picture"], "Which drawer."],
    sheet: Annotated[str, "The sheet in hand."] = "",
    model: Annotated[str, "The kind of picture, when the person chose one that the sheet does not have yet; or the base model of a node. A dash when nobody knows."] = "",
    card: Annotated[str, "The card in hand, when it is another one than the sheet was drawn with. Every card has its own names for its models."] = "",
    worn: Annotated[list[str], "The styles in hand, by name, when they differ from the sheet's."] = [],
    shelf: Annotated[str, "Only what lies in this folder of ComfyUI, for a node that loads nothing else."] = "",
    words: Annotated[str, "What to look for."] = "",
    after: Annotated[int, "Skip this many."] = 0,
    narrow: Annotated[bool, "Pictures: only those in `among`."] = False,
    among: Annotated[list[str], "Pictures by their files in the output folder."] = [],
    model_file: Annotated[str, "Only pictures made with this base model, by the plain name of its file."] = "",
    style_file: Annotated[str, "Only pictures made with this LoRA."] = "",
) -> Answer:
    """One page of a drawer, with what belongs to the sheet in hand first."""
    if what == "picture":
        wanted, made = {same(file) for file in among}, narrowed.made_with(call) if model_file or style_file else {}
        def fits(picture: Picture) -> bool:
            base, styles = made.get(picture.file, ("", frozenset()))
            return (not narrow or same(picture.file) in wanted) and (not model_file or base == model_file) and (not style_file or style_file in styles)

        def once(found: list[Picture]) -> list[Picture]:
            away = frozenset() if narrow else outgrown(call, gallery(call).files(), (picture.file for picture in found))
            return [picture for picture in found if picture.file not in away]

        page, total, unread = gallery(call).newest(words, after, PAGE, only=fits, last=once)
        begins = set(sittings(page))
        items = [_picture(with_sheet(call, picture), n in begins) for n, picture in enumerate(page)]
        return Answer({"items": items, "total": total, "unread": unread, "hand": {}, "bytes": 0, "tell_ai": may_tell_all(call), **({} if after else {"used": narrowed.told(call)})})
    lib = library(call)
    hand = Hand() if model == "-" else of_sheet(call, sheet, model, card)
    if worn:
        hand = Hand(**{**vars(hand), "styles": tuple({"name": name} for name in worn)})
    last = gallery(call).last_with()
    found, unread = (order.styles if what == "style" else order.bases)(call, lib, hand, words, 0.25, lambda thing: faces.its_own(thing, last))
    if shelf:
        found = [one for one in found if one.thing.file.shelf == shelf]
    page = found[after : after + PAGE]
    items = [_style(call, one, faces.there(one.thing, last)) if isinstance(one, order.Style) else _base(one, faces.there(one.thing, last)) for one in page]
    return Answer({
        "items": items, **({"covers": faces.covers()} if what == "base" else {}), "total": len(found), "unread": unread, "bytes": sum(one.thing.file.size for one in found),
        "hand": {"name": hand.kind, "choice": hand.choice, "known": bool(hand.thing or hand.family)},
    })


@operation(doors=("page",))
def about_thing(call: Call, id: Annotated[str, "Which one."]) -> Answer:
    """Everything known about one thing, for the page that shows it large."""
    thing = the(call, id)
    if isinstance(thing, Picture):
        known = thing.memory or Memory()
        return Answer({
            **_picture(thing, False), "idea": known.idea, "words": known.words, "negative": known.negative, "written_by": known.written_by, "settings": known.settings,
            "seed": known.seed, "touched": known.touched, "base": _name(call, "base", known.base), "styles": [{"name": _name(call, "style", style["name"]), "strength": style.get("strength"), "here": bool(library(call).find(call, "style", style["name"]))} for style in known.styles],
            "again": bool(known.card or known.made_by == "comfyui"), "how": sharing.told(call, known, thing), "file": thing.file,
        })
    facts, file = thing.facts, thing.file
    family = library(call).family(thing)
    choice = choice_for(call, thing, family)
    return Answer({
        "id": file.id, "choice": choice.id if choice else "", "what": file.kind, "name": thing.title, "good_for": ours.good_for(call, file), "file": file.name, "bytes": file.size, "made_for": facts.made_for or (family.name if family else ""), "maker": facts.maker, "own": own.kept(call).get(same(file.name), {}).get("name", ""),
        "triggers": facts.triggers, "triggers_sure": facts.triggers_sure, "strength": facts.strength, "page": facts.page, "mark": facts.mark, "only_words": bool(thing.words_for), "used": library(call).used(file.name), "sheets": away.used_by(call, thing)[:5],
    })


@operation(doors=("page",))
def list_put_away(call: Call) -> Answer:
    """What is put away and can come back."""
    notes = away.lying_away(call)
    return Answer({"items": [{**{name: note[name] for name in ("id", "at", "kind", "bytes")}, "name": away.called(note)} for note in notes], "bytes": sum(note["bytes"] for note in notes)})


@operation(doors=("page",), far=False)
def show_in_folder(call: Call, id: Annotated[str, "A thing, or something that is put away. Empty shows the shared copies."] = "") -> Answer:
    """Open the folder in the person's file manager."""
    note = next((note for note in away.lying_away(call) if note["id"] == id), None)
    if note:
        path = note["moves"][0][1]
    elif id:
        thing = the(call, id)
        path = str(thing.path if isinstance(thing, Picture) else thing.file.path)
    else:
        path = str(call.places.output / sharing.SHARED)
    if not os.path.exists(path):
        raise Trouble("unknown_thing", given=id)
    if sys.platform == "win32":
        # Explorer wants the comma and the quotation marks exactly like this, which a list of arguments would spoil.
        subprocess.Popen(f'explorer /select,"{path}"')
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path if os.path.isdir(path) else os.path.dirname(path)])
    return Answer({})


@operation(doors=("page",), writes=True)
def let_ai_read_pictures(call: Call, yes: Annotated[bool, "What the person chose."]) -> Answer:
    """Whether the person's AI may read the words in pictures that were not made on the desk."""
    settings.change(call, "drawers", tell_ai=yes)
    return Answer({"tell_ai": yes})


def _style(call: Call, style: order.Style, face: str) -> dict[str, Any]:
    facts = style.thing.facts
    return {
        **_model(style.thing, face, style.used), "good_for": ours.good_for(call, style.thing.file), "state": style.fit.state, "needs": style.fit.needs, "helper": facts.helper, "worn": style.worn is not None, "trigger": trigger(style.thing),
        "strength": style.worn if style.worn is not None else facts.strength or 1, "made_for": facts.made_for if facts.made_for != style.fit.needs else "",
    }


def _base(base: order.Base, face: str) -> dict[str, Any]:
    kind = base.thing.facts.made_for or (base.family.name if base.family else "")
    return {**_model(base.thing, face, base.used), "way": base.way, "belongs": (ours.model_of(base.thing.file) or {}).get("id", ""), "choice": base.choice, "kind": kind, "bytes": base.thing.file.size}


def _model(thing: Thing, face: str, used: float) -> dict[str, Any]:
    return {"id": thing.file.id, "name": thing.title, "file": thing.file.name, "shelf": thing.file.shelf, "face": face, "read": thing.read, "used": used}


def _picture(picture: Picture, begins: bool) -> dict[str, Any]:
    known = picture.memory or Memory()
    return {
        "id": picture.id, "face": picture.stamp[-12:], "width": picture.width, "height": picture.height, "made": picture.made, "says": (known.idea or known.words)[:200],
        "file": picture.file, "sheet": known.sheet, "version": known.version, **({"begins": True} if begins else {}),
    }


def _name(call: Call, kind: Literal["style", "base"], name: str) -> str:
    thing = library(call).find(call, kind, name) if name else None
    return thing.title if thing else kind == "style" and own.called(call, name) or _stem(name)


def _stem(name: str) -> str:
    return same(name).rsplit("\\", 1)[-1].rsplit(".", 1)[0]

