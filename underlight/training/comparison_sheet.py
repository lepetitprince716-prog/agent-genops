from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from ..hub import Call
from . import contact, imaging, looking_over, state
from .comparing import verdict, version_name
from .files import read_json

_SEEN, _THE_SAME, _FROM_THE_SET = 0.12, 0.01, 0.97


def label(call: Call, row: dict[str, Any]) -> str:
    return row["label"] or call.say(f"training.idea.{row['id']}")


def head(call: Call, job: state.Training, column: dict[str, Any], which: str) -> str:
    if which == "strengths":
        return call.say("training.sheet.strength", strength=column["id"])
    if not column["version"]:
        return call.say("training.sheet.without")
    version = job.version(column["version"])
    return f"{version.id}, {version.name}" if version.name else call.say("training.sheet.version", version=version.id, step=version.step)


def lay(call: Call, job: state.Training, place: Path, which: str, sheet: state.Comparison) -> str:
    side, gap, edge, margin = 330, 10, 20, 200
    pen, small = contact.Pen(26, call.language, heavy=True), contact.Pen(22, call.language)
    heads = [pen.lines(head(call, job, column, which), side - gap) for column in sheet.columns]
    top = edge + max(map(len, heads)) * 34 + 8
    canvas = Image.new("RGB", (margin + len(sheet.columns) * (side + gap), top + len(sheet.rows) * (side + gap)), contact.GROUND)
    draw = ImageDraw.Draw(canvas)
    for across, column in enumerate(sheet.columns):
        left = margin + across * (side + gap)
        for line, text in enumerate(reversed(heads[across])):
            pen.write(draw, (left, top - 16 - line * 34), text, contact.INK)
        for down, row in enumerate(sheet.rows):
            contact.put(canvas, place / "sheet" / sheet.cells[f"{row['id']}/{column['id']}"], (left, top + down * (side + gap), side, side))
    for down, row in enumerate(sheet.rows):
        for line, text in enumerate(small.lines(label(call, row), margin - 2 * edge)[: side // 30]):
            small.write(draw, (edge, top + down * (side + gap) + 20 + line * 30), text, contact.INK)
    name = f"{which}-{call.language}.jpg"
    (place / "shown").mkdir(exist_ok=True)
    canvas.save(place / "shown" / name, "JPEG", quality=90)
    return name


def notes(call: Call, place: Path, sheet: state.Comparison) -> list[str]:
    """Two things a person overlooks. Neither says whether the style was learnt: that is for their eyes, so the first is dropped once they have seen it."""
    last, notes = sheet.columns[-1]["id"], []
    change = [_difference(place / "sheet" / sheet.cells[f"{row['id']}/without"], place / "sheet" / sheet.cells[f"{row['id']}/{last}"]) for row in sheet.rows]
    seen = sheet.answered and verdict(sheet)[2] != "not_learnt"
    if not seen and float(np.median(change)) < _THE_SAME:
        notes.append(call.say("training.note.the_same", version=version_name(call, last)))
    job = state.load(place)
    known = read_json(place / "traits.json") or {}
    pictures = [picture for picture in job.kept_pictures if picture.file in known]
    copies = []
    for row in sheet.rows if pictures else ():
        best, alike = looking_over.nearest(imaging.traits(place / "sheet" / sheet.cells[f"{row['id']}/{last}"]), [known[p.file] for p in pictures])
        if alike > _FROM_THE_SET:
            copies.append(call.say("training.note.copy", idea=label(call, row), number=pictures[best].number))
    return notes + copies


def _difference(one: Path, other: Path) -> float:
    """The share of the picture where an eye sees a difference. An average would lose a style that lives in its lines."""
    with Image.open(one) as a, Image.open(other) as b:
        pair = [np.asarray(image.convert("RGB").resize((256, 256), Image.Resampling.BOX), dtype=np.float32) / 255 for image in (a, b)]
    return float((np.abs(pair[0] - pair[1]).max(2) > _SEEN).mean())
