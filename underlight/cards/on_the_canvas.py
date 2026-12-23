from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Annotated, Any

from ..hub import Answer, Call, jobs, operation, sheets
from ..models import listed_now
from . import laying, shelf, takes, wearing


@operation(doors=("page",))
def lay_sheet(
    call: Call,
    sheet: Annotated[str, "Which sheet. Empty takes the last one."] = "",
    version: Annotated[str, "Which of its versions. Empty takes the one on top."] = "",
    model: Annotated[str, "Lay it for another kind of picture."] = "",
    settings: Annotated[dict[str, Any], "Settings that differ from the version's."] = {},
    words: Annotated[str, "Words that differ from the version's."] = "",
) -> Answer:
    """One version of a sheet as a document for ComfyUI's editor, with its finished picture on it."""
    paper = sheets.read(call, sheet)
    drawn = paper.version(version)
    card = shelf.card(drawn.card)
    choice = card.choice(model or drawn.choice)
    changed = bool(model or settings or words)
    wanted = replace(drawn, choice=choice.id, settings=card.settings({**_kept(choice, drawn), **settings}, choice), prompt=words or drawn.prompt)
    shown = _picture(call, drawn)
    thing = takes.take(call, card.takes, paper, {**drawn.settings, **settings})
    laid = laying.lay(call, card, choice, wanted.prompt, wanted.settings, thing, shown)
    if not changed and (altered := _altered(call, drawn, laid, shown, listed_now(call, choice.model))):
        laid = altered
    return Answer({
        "document": laid.of(paper.id, drawn.id), "title": paper.title, "sheet": paper.id, "version": drawn.id, "words": wanted.prompt,
        "drawing": bool(jobs.on(paper.id)), "touched": _touched(drawn, wanted),
        "kinds": [{"id": c.id, "name": call.say(f"card.{card.id}.model.{c.id}"), "paces": bool(c.quick), "reads": c.reads} for c in card.choices],
        "options": {control.id: {option: call.say(f"card.{card.id}.{control.id}.{option}") for option in control.options} for control in card.controls if control.options},
    })


def _kept(choice: shelf.Choice, drawn: sheets.Version) -> dict[str, Any]:
    """The settings that still mean something for this model. What was worn fits only the model it was put on."""
    return {name: value for name, value in drawn.settings.items() if (name != "pace" or choice.quick) and (name not in wearing.NAMES or choice.id == drawn.choice)}


def _touched(drawn: sheets.Version, wanted: sheets.Version) -> list[str]:
    """What stands in yellow: the person's own words, and what they set by hand."""
    words = ["prompt"] if wanted.prompt.endswith(drawn.idea) or wanted.prompt != drawn.prompt else []
    changed = [name for name, value in wanted.settings.items() if name in drawn.settings and drawn.settings[name] != value]
    return list(dict.fromkeys([*words, *(name for name in drawn.touched if name in wanted.settings or name == "model"), *changed, *(["model"] if wanted.choice != drawn.choice else [])]))


def _picture(call: Call, version: sheets.Version) -> dict[str, str] | None:
    if not version.picture or not (call.places.output / version.picture).is_file():
        return None
    folder, _, name = version.picture.rpartition("/")
    return {"filename": name, "subfolder": folder, "type": "output"}


def _altered(call: Call, version: sheets.Version, laid: laying.Laid, shown: dict[str, str] | None, listed: dict[str, str]) -> laying.Laid | None:
    """The document inside the picture, when the person rebuilt the sheet in the editor and our own no longer describes it."""
    if not shown:
        return None
    from PIL import Image

    try:
        with Image.open(call.places.output / version.picture) as image:
            ran, document = (_renamed(json.loads(image.info.get(name, "null")), listed) for name in ("prompt", "workflow"))
    except (OSError, ValueError):
        return None
    if not ran or not document or "underlight" not in (document.get("extra") or {}) or _plain(ran) == _plain(laid.graph):
        return None
    document["extra"]["underlight"]["shown"] = shown
    return laying.Laid(ran, document)


def _renamed(kept: Any, listed: dict[str, str]) -> Any:
    """What a picture remembers, with each model file under the name ComfyUI has for it today. The person may have moved it since."""
    if isinstance(kept, dict):
        return {name: _renamed(value, listed) for name, value in kept.items()}
    if isinstance(kept, list):
        return [_renamed(value, listed) for value in kept]
    return listed.get(re.split(r"[\\/]", kept)[-1], kept) if isinstance(kept, str) else kept


def _plain(graph: dict[str, Any]) -> dict[str, Any]:
    """What ComfyUI computes from. Titles and its own notes to itself are left out."""
    return {id: (node["class_type"], {name: value for name, value in node["inputs"].items() if name != "underlight_again"}) for id, node in graph.items()}
