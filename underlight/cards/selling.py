"""What may be done with a picture, by the terms of everything it was made with."""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Annotated, Any

from ..hub import Answer, Call, Trouble, operation, sheets, texts
from ..models import bundle, called, catalogue, missing, terms
from . import beginning, shelf, takes


def of(call: Call, paper: sheets.Sheet, version: sheets.Version) -> list[str]:
    """A line for each model and style, and one for a file that somebody brought."""
    made_with: dict[str, None] = {}
    beside: dict[str, None] = {}
    for one in _made_of(paper, version):
        card = shelf.cards().get(one.card)
        choice = card.like(one) if card else None
        if base := _plain(one.settings.get("base")):
            beside[call.say("cards.sell.unknown", name=base)] = None
        elif choice and choice.model:
            made_with[choice.model] = None
        elif not one.card and one.picture and not one.source and not one.settings:
            beside[call.say("cards.sell.brought")] = None
        elif one.card and not choice:
            beside[call.say("cards.sell.unknown", name=one.choice or one.card)] = None
        for style in one.settings.get("styles") or ():
            name = _plain(style.get("name"))
            if known := _by_file().get(name.casefold()):
                made_with[known] = None
            elif "strength" in style:
                beside[call.say("cards.sell.unknown", name=name)] = None
    return [*_lines(call, made_with), *beside]


@operation(offline=True)
def may_sell(call: Call, sheet: Annotated[str, "Empty: your last one."] = "") -> Answer:
    """What the makers of the models and styles allow: may the pictures be sold or printed, with each maker's page."""
    try:
        paper = sheets.read(call, sheet)
    except Trouble:
        if sheet:
            raise
        paper = None
    here = {**catalogue()["bundles"], **catalogue()["styles"]}
    offered = [name for name, entry in here.items() if entry.get("offer") != "reserve" and not missing(call, name)] if call.comfy else []
    this = {"this_sheet": paper.title, "made_with": of(call, paper, paper.version())} if paper and paper.now else {}
    return Answer({**this, "all_on_this_computer": _lines(call, offered), "say": call.say("cards.sell.ask_the_maker")})


def _made_of(paper: sheets.Sheet, version: sheets.Version) -> Iterator[sheets.Version]:
    """The version and every one it was made from. Words alone make a new picture, also on an old sheet."""
    known, seen = {one.id: one for one in paper.versions}, set()
    while version and version.id not in seen:
        yield version
        seen.add(version.id)
        card = shelf.cards().get(version.card)
        begun = version.settings.get(beginning.NAME)
        source = known.get(begun["version"] if isinstance(begun, dict) else version.source)
        if card and card.takes and not takes.needs_sheet(card.takes) and not begun and not (source and sheets.tried(source)):
            return
        version = source


def _lines(call: Call, names: Any) -> list[str]:
    """The same terms are said once, for all they hold for."""
    alike: dict[tuple[str, str], dict[str, None]] = {}
    for name in names:
        its = bundle(name)
        page = its.get("page") or catalogue()["terms"][its["terms"]]["url"]
        alike.setdefault((texts.worded(call.language, terms(name)), page), {})[texts.worded(call.language, called(name))] = None
    return [f"{', '.join(named)}: {said} {page}" for (said, page), named in alike.items()]


def _by_file() -> dict[str, str]:
    files = catalogue()["files"]
    return {_plain(files[file]["name"]).casefold(): name for name, style in catalogue()["styles"].items() for file in style["files"]}


def _plain(file: Any) -> str:
    return re.split(r"[\\/]", str(file or ""))[-1].removesuffix(".safetensors")
