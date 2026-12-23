from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any, Literal

from ..cards import shelf
from ..hub import Answer, Call, jobs, operation, settings, sheets, tasks, texts
from ..models import missing, suits
from . import waiting

FIRST_CARD = "text_to_picture"


@operation(doors=("page",))
def open_page(call: Call, sheet: Annotated[str, "The sheet to put on the table. Empty takes the last one."] = "", language: Annotated[str, "Speak this one, whatever was chosen."] = "") -> Answer:
    """Everything the page needs to draw itself, in one answer."""
    chosen = settings.read(call).get("desk", {})
    call = replace(call, language=texts.nearest(language or chosen.get("language") or call.language))
    known = sheets.recent(call)
    on_table = next((paper for paper in known if paper.id == sheet), None) or (known[0] if known and not sheet else None)
    waiting.go_on(call)
    return Answer({
        "language": call.language,
        "depth": chosen.get("depth", "first"),
        "first_start": not known and not chosen.get("begun") and not _ready(call),
        "cards": [_card(call, card) for card in shelf.cards().values() if set(card.takes.values()) == {"words"}],
        "circle": next((card.id for card in shelf.cards().values() if "mark" in card.takes.values()), ""),
        "light": next((card.id for card in shelf.cards().values() if "lamps" in card.takes.values()), ""),
        "lettering": next((card.id for card in shelf.cards().values() if "poster" in card.takes.values()), ""),
        "models": sorted({choice.model for card in shelf.cards().values() for choice in card.choices} - {""}),
        "sheets": [resting(paper) for paper in known],
        "sheet": on_table and on_table.told(),
        "drawing": [_progress(job) for paper in known if (job := jobs.of(paper.id))],
        "waiting": waiting.kept(call),
        "tasks": [task.told() for task in tasks.recent() if task.state == "running"],
    })


@operation(doors=("page",), writes=True)
def choose(
    call: Call,
    language: Annotated[str, "The language of the page."] = "",
    depth: Annotated[Literal["", "first", "more"], "How much the page shows."] = "",
    begun: Annotated[bool, "The first start is over."] = False,
) -> Answer:
    """Remember how the person wants the page."""
    given = {"language": language, "depth": depth, "begun": begun}
    return Answer(settings.change(call, "desk", **{name: value for name, value in given.items() if value}))


@operation(doors=("page",), writes=True)
def put_on_top(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """Lay another version of a sheet on top. The next picture starts from it, and an AI that reads the sheet sees it."""
    sheets.read(call, sheet).version(version)
    return Answer(sheets.update(call, sheet, lambda paper: replace(paper, now=version)).told())


def resting(paper: sheets.Sheet) -> dict[str, Any]:
    """A sheet as it lies beside the table: its title and the newest picture on it."""
    drawn = [v for v in paper.versions if v.picture]
    top = next((v for v in drawn if v.id == paper.now), drawn[-1] if drawn else None)
    return {"id": paper.id, "title": paper.title, "picture": top.id if top else "", "file": top.picture if top else ""}


def _card(call: Call, card: shelf.Card) -> dict[str, Any]:
    told = shelf.told(call, card)
    controls = {control.id: control for control in card.controls}
    told["settings"] = [{**setting, **_scale(controls[setting["id"]])} for setting in told["settings"]]
    told["models"] = [{**model, "loads": choice.model, "reads": choice.reads} for model, choice in zip(told["models"], card.choices)]
    return {**told, "model": suits(call, card.choices).id}


def _scale(control: shelf.Control) -> dict[str, Any]:
    return {"low": control.low, "high": control.high, "step": control.step} if control.kind == "number" else {}


def _ready(call: Call) -> bool:
    choice = suits(call, shelf.card(FIRST_CARD).choices)
    return not choice.model or not missing(call, choice.model)


def _progress(job: jobs.Job) -> dict[str, Any]:
    return {"sheet": job.sheet, "version": job.version, "share": round(job.share, 3), "expected": job.expected}
