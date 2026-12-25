from __future__ import annotations

import json
import threading
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any, Literal

from ..cards import shelf
from ..connect import reaching
from ..hub import Answer, Call, Remembering, Trouble, errands, guests, jobs, operation, places, settings, sheets, tasks, texts
from ..machine import computer, model_folders
from ..models import broken_off, bundle, files, fit, index, lately, missing, suits, to_fetch
from . import asking, looks, themes, waiting

FIRST_CARD = "text_to_picture"
OWN = Path(__file__).with_name("own")
"""A picture of one's own lies among the cards, and is brought in with `bring_drawing`. Only the page knows this one."""


def look_ahead() -> None:
    """While ComfyUI still starts: what the first page would have to wait for."""
    def look() -> None:
        for slow in (computer, lambda: [lately(folder) for folder in model_folders()], reaching.programs_here):
            with suppress(Exception):
                slow()

    threading.Thread(target=look, name="underlight looks ahead", daemon=True).start()


@operation(doors=("page",))
def open_page(call: Call, sheet: Annotated[str, "The sheet to put on the table. Empty takes the last one."] = "", language: Annotated[str, "Speak this one, whatever was chosen."] = "") -> Answer:
    """Everything the page needs to draw itself, in one answer."""
    chosen = settings.read(call).get("desk", {})
    call = replace(call, language=texts.nearest(language or chosen.get("language") or call.language))
    known = sheets.recent(call)
    on_table = _named(call, sheet) if sheet else next(iter(known), None)
    waiting.go_on(call)
    cards = _cards(call)
    return Answer({
        "language": call.language,
        "depth": chosen.get("depth", "first"),
        "look": themes.told(call),
        "first_start": not places.IS_PIECE and not known and not chosen.get("begun") and not _ready(call) and not any(task.kind == "download" and task.state == "running" for task in tasks.recent()),
        "envelopes": [envelope for envelope in shelf.ENVELOPES if any(card["envelope"] == envelope for card in cards)],
        "cards": cards,
        "circle": next((card.id for card in shelf.cards().values() if "mark" in card.takes.values()), ""),
        "light": next((card.id for card in shelf.cards().values() if "lamps" in card.takes.values()), ""),
        "lettering": next((card.id for card in shelf.cards().values() if "poster" in card.takes.values()), ""),
        "models": sorted({choice.model for card in shelf.cards().values() for choice in card.choices} - {""}),
        "sheets": [resting(paper) for paper in known],
        "sheet": on_table and sheets.for_page(call, on_table),
        "drawing": [_progress(job) for paper in known if (job := jobs.of(paper.id))],
        "waiting": waiting.kept(call),
        "guest": {**guests.told(call), "near": asking.near(call)},
        "asks": [] if call.far else [one.told() for one in errands.still_open()],
        "tasks": [task.told() for task in (*(task for task in tasks.recent() if task.state == "running"), *broken_off(call))],
    })


@operation(writes=True, asks=looks.held)
def choose(
    call: Call,
    language: Annotated[str, "The language of the page."] = "",
    depth: Annotated[Literal["", "first", "more", "all"], "How much the page shows."] = "",
    begun: Annotated[bool, "The first start is over."] = False,
    skin: Annotated[Literal["", "handmade", "glass"], "What the desk is made of. handmade: taped prints, a yellow note, a small fox. glass: nothing but pictures and clear glass, no edges."] = "",
    theme: Annotated[Literal["", "underlight", "darkroom", "cyanotype", "graphite", "vermilion", "own"], "underlight: a light table, in glass the room takes the hue of the pictures. darkroom: red safelight. cyanotype: blue prints. graphite: pencil greys. vermilion: ink and red. own: from colours."] = "",
    when: Annotated[Literal["", "night", "day", "system"], "night is dark, day is light, system follows the computer."] = "",
    colours: Annotated[dict[str, str], 'A theme of their own: room, paper, light, and touch for what the person touched, such as {"room": "#3a2147"}. What is left out stays, everything else follows and stays readable.'] = {},  # noqa: B006
    theme_name: Annotated[str, "What the person calls their own theme."] = "",
    wallpaper: Annotated[str, "A picture behind the desk: its full path, its name as the person says it, or the id of one of their sheets. `none` takes it away."] = "",
    dim: Annotated[int, "How far the wallpaper steps back, 0 to 100."] = -1,
    blur: Annotated[int, "How soft the wallpaper is, 0 to 100."] = -1,
) -> Answer:
    """Change how the desk looks: its skin, its theme, day or night, their own colours, a wallpaper; also its language. Every open page follows at once."""
    look = {name: value for name, value in (("skin", skin), ("theme", theme), ("when", when), ("colours", colours), ("theme_name", theme_name), ("wallpaper", wallpaper)) if value} | {name: value for name, value in (("dim", dim), ("blur", blur)) if value >= 0}
    given = {name: value for name, value in (("language", language), ("depth", depth), ("begun", begun)) if value}
    if given:
        settings.change(call, "desk", **given)
    return Answer({**settings.read(call).get("desk", {}), "look": looks.choose(call, look) if look else themes.told(call)})


@operation(doors=("page",), writes=True, far=True)
def put_on_top(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """Lay another version of a sheet on top. The next picture starts from it, and an AI that reads the sheet sees it."""
    return Answer(sheets.for_page(call, sheets.update(call, sheet, lambda paper: sheets.on_top(paper, version))))


def _named(call: Call, sheet: str) -> sheets.Sheet | None:
    """`recent` ends after the newest ones, and an address may name any."""
    try:
        return sheets.read(call, sheet)
    except Trouble:
        return None


def resting(paper: sheets.Sheet) -> dict[str, Any]:
    """A sheet as it lies beside the table: its title and the newest picture on it."""
    drawn = [v for v in paper.versions if v.picture]
    top = next((v for v in drawn if v.id == paper.now), drawn[-1] if drawn else None)
    return {"id": paper.id, "title": paper.title, "picture": top.id if top else "", "file": top.picture if top else "", "number": top.rating.get("best", 0) if top else 0}


def _cards(call: Call) -> list[dict[str, Any]]:
    """Every card, in the order it lies in its envelope."""
    call = replace(call, comfy=call.comfy and Remembering(call.comfy))
    needed = {choice.model: files(choice.model) for card in shelf.cards().values() for choice in card.choices if choice.model}
    known = index(call, {file["folder"] for wanted in needed.values() for file in wanted})
    lacks = {model: missing(call, model, known) for model in needed}
    fetch = to_fetch(call, needed, known)
    told = [*(_card(call, card, lacks, fetch) for card in shelf.lying()), _own(call)]
    return sorted(told, key=lambda card: (shelf.ENVELOPES.index(card["envelope"]), card["place"]))


def _card(call: Call, card: shelf.Card | shelf.Entry, lacks: dict[str, list[dict[str, Any]]], fetch: dict[str, int]) -> dict[str, Any]:
    if isinstance(card, shelf.Entry):
        inside = _card(call, shelf.card(card.id), lacks, fetch) if card.opens in shelf.cards() else {"model": ""}
        only = card.first["with"].get("model")
        models = [model for model in inside.get("models", []) if only in (None, model["id"])]
        return {**inside, **shelf.told(call, card), "models": models, **({"model": only} if only else {}), "begins": card.begins, "place": card.place, "wishes": card.wishes, "pictures": _pictures(call, card.id, card.pictures())}
    told = shelf.told(call, card)
    needs = [sum(file["bytes"] for file in choice.loads(lacks.get(choice.model, ()))) for choice in card.choices]
    told["models"] = [{**model, "loads": choice.model, **({"called": bundle(choice.model)["name"], "fit": fit(call, choice.model)} if choice.model else {}), "reads": choice.reads, "lacks": need, "fetch": need and fetch.get(choice.model, 0), "begun": bool(need) and _paints(choice.model, lacks.get(choice.model, ()))} for model, choice, need in zip(told["models"], card.choices, needs)]
    return {**told, **({"page": card.page} if card.page else {}), "place": card.place, "model": suits(call, card.choices).id, "wishes": card.wishes, "pictures": _pictures(call, card.id, card.pictures())}


def _paints(model: str, lacks: Iterable[dict[str, Any]]) -> bool:
    """Whether the file that paints is here already and only something beside it is still to come."""
    painters = [file for file in files(model) if file["folder"] in ("diffusion_models", "checkpoints")] if model else []
    return bool(painters) and not any(file in painters for file in lacks)


def _own(call: Call) -> dict[str, Any]:
    return {
        "id": "own", "envelope": "draw", "place": 4, "name": call.say("desk.own.name"), "line": call.say("desk.own.line"), "takes": {"file": "file"}, "gives": "picture", "settings": [], "models": [], "model": "",
        "wishes": json.loads((OWN / "wishes.json").read_text(encoding="utf-8")), "pictures": _pictures(call, "own", [which for which in shelf.PICTURES if (OWN / f"{which}.webp").is_file()]),
    }


def _pictures(call: Call, card: str, there: Iterable[str]) -> dict[str, str]:
    return {which: f"/underlight/card/{card}/{which}?language={call.language}" for which in there}


def _ready(call: Call) -> bool:
    choice = suits(call, shelf.card(FIRST_CARD).choices)
    return not choice.model or not missing(call, choice.model)


def _progress(job: jobs.Job) -> dict[str, Any]:
    return {"sheet": job.sheet, "version": job.version, "share": round(job.share, 3), "expected": job.expected}
