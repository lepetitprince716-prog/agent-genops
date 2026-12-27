from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Next, Trouble, lying, operation, operations, settings, sheets
from . import memory, order, ours, picture_file, search
from .gallery import Picture, gallery
from .hand import of_sheet
from .library import library, name_worn
from .on_sheets import with_sheet
from .worn import trigger

BEST = 10


@operation()
def find_things(
    call: Call,
    what: Annotated[Literal["style", "base", "picture"], "Styles (LoRA files), base models, or pictures made on this computer."],
    words: Annotated[str, "What to look for, in any language. Empty: the ones used last."] = "",
    model: Annotated[str, "Styles for this model: an id from list_cards, or a base model's name. Empty: that of the last sheet."] = "",
    after: Annotated[int, "Skip this many, to see more."] = 0,
) -> Answer:
    """Find what is on the person's computer: ten at a time, the best first. Put a style on with make: settings={"styles": [{"id": ..., "strength": ...}]}; its trigger words are added by themselves."""
    if what == "picture":
        return _pictures(call, words, after)
    lib = library(call)
    hand = of_sheet(call, model=model)
    if what == "base":
        found, unread = order.bases(call, lib, hand, words, 8)
        found = [base for base in found if base.draws]
        told = [{"id": base.thing.file.id, "name": base.thing.title, "kind": base.family.name if base.family else base.thing.facts.made_for or "unknown", "use": _way(base)} for base in found[after : after + BEST]]
        return Answer(_page(told, len(found), after, unread))
    found, unread = order.styles(call, lib, hand, words, 8)
    told = [_style(call, style) for style in found[after : after + BEST]]
    best = found[after] if found[after : after + 1] and found[after].fit.state == "fits" and not found[after].thing.facts.helper and words else None
    wear = {"idea": "...", "prompt": "...", **({"model": hand.choice} if hand.choice else {}), "settings": {"styles": [{"id": best.thing.file.id}]}} if best else {}
    return Answer({"for": hand.kind, **_page(told, len(found), after, unread)}, Next("make", wear, call.say("drawers.next.wear")) if best else None)


def _page(told: list[dict[str, Any]], total: int, after: int, unread: int) -> dict[str, Any]:
    more = max(total - after - len(told), 0)
    return {"found": told, **({"more": more} if more else {}), **({"still_reading": unread} if unread else {})}


def _style(call: Call, style: order.Style) -> dict[str, Any]:
    told, fit = style.thing.facts, style.fit
    return {
        "id": style.thing.file.id, "name": style.thing.title, **({"good_for": good_for} if (good_for := ours.good_for(call, style.thing.file)) else {}), "fits": "no, this is a helper file and no style" if told.helper else "yes" if fit.state == "fits" else f"no, made for {fit.needs or 'another model'}" if fit.state == "other" else "not sure",
        **({"trigger": trigger(style.thing)} if told.triggers else {}), **({"strength": told.strength} if told.strength else {}),
        **({"made_for": told.made_for} if told.made_for and told.made_for != fit.needs else {}), **({"on_the_sheet": style.worn} if style.worn is not None else {}),
    }


def _way(base: order.Base) -> str:
    if base.way in ("in_hand", "ready"):
        return f"make with model={base.choice}"
    return f'make with model={base.choice} and settings={{"base": "{base.thing.file.id}"}}, not tuned for it' if base.way == "same_kind" else "only in ComfyUI's node graph"


def _pictures(call: Call, words: str, after: int) -> Answer:
    page, total, unread = gallery(call).newest(words, after, BEST, lambda picture: may_tell(call, with_sheet(call, picture)))
    told = [_picture(call, with_sheet(call, picture)) for picture in page]
    result = _page(told, total, after, unread if search.words(words) else 0)
    if total or not words.strip() or not operations.takes("bring_picture", "file"):
        return Answer(result)
    try:
        path, _ = lying.find(call, words, "bring_picture", "file")
    except Trouble as trouble:
        if trouble.code != "lies_nowhere":
            raise
        return Answer({**result, "nothing": call.say("drawers.nothing", words=words, address=trouble.facts["address"])})
    return Answer({"a_file_on_this_computer": str(path)}, Next("bring_picture", {"file": str(path)}, call.say("drawers.next.bring_picture")))


def _picture(call: Call, picture: Picture) -> dict[str, Any]:
    known = picture.memory
    made = {"id": picture.id, "made": f"{datetime.fromtimestamp(picture.made).astimezone():%Y-%m-%d %H:%M}"}
    if known is None or not known.made_by:
        return {**made, "words": None}
    if not may_tell(call, picture):
        return {**made, "words": "kept on this computer until the person allows it"}
    return {
        **made, **({"sheet": f"{known.sheet} {known.version}", **({} if known.idea else _title(call, known.sheet))} if known.sheet else {}), **({"idea": known.idea[:160]} if known.idea else {}),
        **({"words": known.words[:240]} if known.words and known.words != known.idea else {}), **({"model": known.choice or known.base} if known.choice or known.base else {}),
        **({"styles": [name_worn(style["name"]) or style["name"] for style in known.styles]} if known.styles else {}),
    }


def _title(call: Call, sheet: str) -> dict[str, str]:
    """A picture that was brought in has no words of its own, but the person knows its sheet by a name."""
    try:
        return {"title": sheets.read(call, sheet).title}
    except Trouble:
        return {}


def may_tell(call: Call, picture: Picture) -> bool:
    """What was made on the desk is known to the person's AI already. Words in other pictures leave this computer only when the person says so."""
    return call.door != "chat" or bool(picture.memory and picture.memory.made_by == "desk") or may_tell_all(call)


def asks_for_words(call: Call, picture: Picture) -> dict[str, Any] | None:
    """The question before an AI hears them, or None."""
    return None if may_tell(call, picture) else {"what": {"text": "drawers.ask.words"}}


def asks_for_words_in(call: Call, file: Path) -> dict[str, Any] | None:
    """The same for a picture or clip that may lie anywhere."""
    if not file.is_file():
        return None
    output = call.places.output.resolve()
    name = file.relative_to(output).as_posix() if file.is_relative_to(output) else ""
    return asks_for_words(call, with_sheet(call, Picture("", file, name, 0, "", memory.understand(picture_file.read(file).texts))))


def may_tell_all(call: Call) -> bool:
    return bool(settings.read(call).get("drawers", {}).get("tell_ai"))
