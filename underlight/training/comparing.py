from __future__ import annotations

import io
import json
import time
import uuid
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal
from urllib.parse import urlencode

from ..cards import shelf
from ..hub import Answer, Call, Next, Refused, Repair, Trouble, operation, tasks
from ..models import as_comfy_names, missing, told_size
from . import card, dressing, state, words
from .checking import shown
from .running import ideas as ideas_for
from .running import make_room

if TYPE_CHECKING:
    from PIL import Image

HERE = Path(__file__).parent
_VERSIONS = 4
_STRENGTHS = (0.6, 0.8, 1.0, 1.2)
_PATIENCE = 35
_SIZES = {"wide": (1216, 832), "square": (1024, 1024), "tall": (832, 1216)}
Outcome = Literal["learnt", "usable", "not_learnt"]


@operation(writes=True)
def train_compare(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    looks_like: Annotated[dict[str, list[str]], 'The person\'s answer for each row: which columns look like their pictures, for example {"face": ["v4", "v5"], "moving": []}. Never answer for them.'] = {},
    strength_of: Annotated[str, "Compare one version, for example v4, at four strengths instead."] = "",
    ideas: Annotated[list[str], "Other ideas to draw instead of ours, six at most, written the way the pictures were described. Use them when ours miss what the person wants to draw."] = [],
) -> Answer:
    """Fifth step: the same words and the same seeds, without the style and with the versions saved on the way, on one sheet. Show it to the person and ask one question for each row: which of these look like your pictures? Do not say what you think before they have answered."""
    job = state.read(call, training)
    if job.run is None or job.run.state != "done":
        raise Trouble("training_not_finished", Repair("train_status", {"training": job.id}), name=job.name)
    which = "strengths" if strength_of else "comparison"
    place = state.folder(call, job.id)
    sheet: state.Comparison | None = getattr(job, which)
    if sheet is None or ideas or (strength_of and sheet.columns[0]["version"] != strength_of):
        sheet = _planned(call, job, strength_of, ideas)
        state.change(place, lambda now: replace(now, **{which: sheet}))
    if looks_like:
        sheet = _answered(sheet, looks_like)
        job = state.change(place, lambda now: replace(now, **{which: replace(getattr(now, which), answers=sheet.answers)}))
    if sheet.missing:
        _can_draw(call, job)
        running = drawing(job.id, which) or tasks.start(call, "training_compare", lambda progress: _draw(call, place, which, progress), total=len(sheet.columns) * len(sheet.rows), unit="steps", training=job.id, name=job.name, sheet=which)
        ended = tasks.wait(running.id, 0 if call.door == "page" else _PATIENCE)
        if ended.trouble:
            raise Trouble.again(ended.trouble)
        if ended.state == "running":
            given = {"training": job.id, **({"strength_of": strength_of} if strength_of else {})}
            return Answer({"training": job.id, "drawn": int(ended.done), "of": int(ended.total)}, Next("train_compare", given, call.say("training.next.drawing")))
        if ended.state == "stopped":
            raise Trouble("training_compare_stopped", Repair("train_compare", {"training": job.id}), name=job.name)
        job = state.load(place)
        sheet = getattr(job, which)
    return judged(call, job, place, which, sheet) if sheet.answered else _asked(call, job, place, which, sheet)


def _planned(call: Call, job: state.Training, strength_of: str, ideas: list[str]) -> state.Comparison:
    form, usual = job.recipe["words"]["form"], job.recipe["strength"]
    if ideas:
        rows = [{"id": f"idea{n}", "label": idea[:40], "words": words.tidy(idea, form), "shape": "square", "seed": 4300 + n} for n, idea in enumerate(ideas[:6], 1)]
    else:
        rows = [{"id": idea["id"], "label": "", "words": idea[form], "shape": idea["shape"], "seed": idea["seed"]} for idea in ideas_for(job.aim)]
    rows = tuple({**row, "words": words.finished(row["words"], form, job.trigger)} for row in rows)
    if strength_of:
        version = job.version(strength_of)
        columns = [{"id": f"{strength:g}", "version": version.id, "strength": strength} for strength in _STRENGTHS]
        return state.Comparison(tuple(columns), rows[:3])
    versions = [{"id": version.id, "version": version.id, "strength": usual} for version in job.run.versions[-_VERSIONS:]]
    return state.Comparison(({"id": "without", "version": "", "strength": 0}, *versions), rows)


def _can_draw(call: Call, job: state.Training) -> None:
    bundle = _bundle(job)
    if not card.practising() and bundle and (absent := missing(call, bundle)):
        raise Trouble("training_model_missing", Repair("get_ready", {"model": bundle}), files=", ".join(file["name"] for file in absent), size=told_size(sum(f["bytes"] for f in absent)))
    make_room(call)


def _bundle(job: state.Training) -> str:
    return job.recipe["draws_with"].get("bundle") or _choice(job)[1].model if "card" in job.recipe["draws_with"] else job.recipe["bundle"]


def _choice(job: state.Training) -> tuple[shelf.Card, shelf.Choice]:
    chosen = shelf.card(job.recipe["draws_with"]["card"])
    return chosen, chosen.choice(job.recipe["draws_with"]["choice"])


def graph(job: state.Training, row: dict[str, Any], column: dict[str, Any]) -> dict[str, Any]:
    """What ComfyUI runs for one picture: the graph the desk draws with, so that what is judged here is what comes out later."""
    width, height = _SIZES[row["shape"]]
    values = {"prompt": row["words"], "seed": row["seed"], "shape": row["shape"], "width": width, "height": height}
    if card.practising() or "graph" in job.recipe["draws_with"]:
        name = "practice.json" if card.practising() else job.recipe["draws_with"]["graph"]
        drawn = _filled(json.loads((HERE / "graphs" / name).read_text(encoding="utf-8")), values)
    else:
        chosen, choice = _choice(job)
        drawn = chosen.graph(choice, values)
    style = {"training": job.id, "version": column["version"], "strength": column["strength"]}
    if card.practising():
        drawn["picture"]["inputs"] |= style
    elif column["version"]:
        drawn = dressing.put_on(drawn, {"class_type": "UnderlightTrainedStyle", "inputs": style})
    for node in drawn.values():
        if node["class_type"] == "SaveImage":
            node["class_type"], node["inputs"] = "PreviewImage", {"images": node["inputs"]["images"]}
    return drawn


def _filled(drawn: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    for name, places in drawn.pop("_sheet")["bind"].items():
        for place in places:
            node, port = place.split(".")
            drawn[node]["inputs"][port] = values[name]
    return drawn


def drawing(training: str, which: str = "") -> tasks.Task | None:
    return next((task for task in tasks.recent("training_compare") if task.state == "running" and task.facts["training"] == training and which in ("", task.facts["sheet"])), None)


def _draw(call: Call, place: Path, which: str, progress: tasks.Progress) -> dict[str, Any]:
    """The sheet is read anew for every picture: while one is drawn the person may have asked for other ideas, or for another version."""
    (place / "sheet").mkdir(exist_ok=True)
    while (sheet := getattr(job := state.load(place), which)) and sheet.missing:
        row, column = sheet.missing[0]
        whole = len(sheet.columns) * len(sheet.rows)
        progress.at(whole - len(sheet.missing), whole)
        picture = _one(call, as_comfy_names(call, _bundle(job), graph(job, row, column)), progress, whole - len(sheet.missing))
        file = f"{which}-{uuid.uuid4().hex[:8]}.png"
        picture.save(place / "sheet" / file)
        state.change(place, lambda now: _put_in(now, which, sheet, f"{row['id']}/{column['id']}", file))
    return {"training": place.name}


def _put_in(now: state.Training, which: str, drawn_for: state.Comparison, cell: str, file: str) -> state.Training:
    sheet = getattr(now, which)
    if sheet is None or (sheet.rows, sheet.columns) != (drawn_for.rows, drawn_for.columns):
        return now
    return replace(now, **{which: replace(sheet, cells={**sheet.cells, cell: file})})


def _one(call: Call, drawn: dict[str, Any], progress: tasks.Progress, done: int) -> Image.Image:
    from PIL import Image

    comfy, prompt = call.running(), str(uuid.uuid4())
    try:
        comfy.post("/prompt", {"prompt": drawn, "prompt_id": prompt, "client_id": "underlight-training"}, timeout=40)
    except Refused as refused:
        raise Trouble("graph_refused", Repair("check_computer"), detail=str(refused.body)[:300]) from None
    try:
        while not (entry := comfy.get(f"/history/{prompt}").get(prompt)):
            progress.at(done)
            time.sleep(0.3)
    except tasks.Stopped:
        comfy.post(f"/api/jobs/{prompt}/cancel", {})
        raise
    said = dict((entry.get("status") or {}).get("messages") or [])
    if failed := said.get("execution_error"):
        raise Trouble("drawing_failed", Repair("check_computer"), node=failed.get("node_type", ""), detail=str(failed.get("exception_message", ""))[:300])
    item = next((image for output in entry["outputs"].values() for image in output.get("images", [])), None)
    if item is None:
        raise Trouble("training_compare_stopped", Repair("train_compare"), name="")
    with Image.open(io.BytesIO(comfy.bytes("/api/view?" + urlencode({"filename": item["filename"], "subfolder": item["subfolder"], "type": item["type"]})))) as opened:
        return opened.convert("RGB")


def _answered(sheet: state.Comparison, given: dict[str, Any]) -> state.Comparison:
    rows, columns = {row["id"] for row in sheet.rows}, {column["id"] for column in sheet.columns if column["version"]}
    for row, liked in given.items():
        liked = [liked] if isinstance(liked, str) else liked
        if row not in rows:
            raise Trouble("not_a_choice", argument="looks_like", given=row, choices=", ".join(sorted(rows)))
        if not isinstance(liked, list) or set(map(str, liked)) - columns:
            raise Trouble("not_a_choice", argument=f"looks_like.{row}", given=str(liked), choices=", ".join(sorted(columns)))
        given = {**given, row: list(map(str, liked))}
    return replace(sheet, answers={**sheet.answers, **given})


def _asked(call: Call, job: state.Training, place: Path, which: str, sheet: state.Comparison) -> Answer:
    from .comparison_sheet import head, label, lay, notes

    result = {
        "training": job.id, "rows": [{"row": row["id"], "idea": label(call, row), **({"answer": sheet.answers[row["id"]]} if row["id"] in sheet.answers else {})} for row in sheet.rows],
        "columns": [{"column": column["id"], "is": head(call, job, column, which)} for column in sheet.columns],
        "question": call.say(f"training.page.compare.question.{job.aim}"), "notes": notes(call, place, sheet) if which == "comparison" else [],
        "pictures": [shown(job.id, place, lay(call, job, place, which, sheet))], **state.page(call, job.id), "guide": words.guide("watching"),
    }
    given = {"training": job.id, **({"strength_of": sheet.columns[0]["version"]} if which == "strengths" else {}), "looks_like": {row["id"]: ["..."] for row in sheet.rows if row["id"] not in sheet.answers}}
    return Answer(result, Next("train_compare", given, call.say("training.next.ask_rows")))


def verdict(sheet: state.Comparison) -> tuple[str, int, Outcome]:
    """The column the person chose most often, the earlier one when two are level, and what that means."""
    votes = sheet.votes()
    best = max(votes, key=lambda column: votes[column])
    share = votes[best] / len(sheet.rows)
    return best, votes[best], "learnt" if share >= 0.66 else "usable" if share >= 0.5 else "not_learnt"


def version_name(call: Call, version: str) -> str:
    """A person reads "Version 3", an AI needs the id it passes on."""
    return call.say("training.page.version", number=version.removeprefix("v")) if call.door == "page" else version


def judged(call: Call, job: state.Training, place: Path, which: str, sheet: state.Comparison) -> Answer:
    best, count, outcome = verdict(sheet)
    if which == "strengths":
        votes = sheet.votes()
        best = min((column for column in votes if votes[column] == count), key=lambda column: abs(float(column) - job.recipe["strength"]))
        version = sheet.columns[0]["version"]
        return Answer({"training": job.id, "strength": float(best), "say": call.say("training.verdict.strength", strength=best)}, Next("train_keep", {"training": job.id, "version": version, "strength": float(best)}, call.say("training.next.keep")))
    told: dict[str, Any] = {"training": job.id, "outcome": outcome, "votes": sheet.votes(), "say": call.say(f"training.verdict.{outcome}", version=version_name(call, best), count=count, rows=len(sheet.rows))}
    if outcome != "not_learnt":
        told["version"] = best
        return Answer(told, Next("train_keep", {"training": job.id, "version": best, "name": job.name}, call.say("training.next.keep")))
    told["advice"] = call.say(f"training.advice.{next_try(job)}", kept=len(job.kept_pictures), enough=job.recipe["pictures"]["enough"])
    if not job.kept_pictures:
        return Answer(told, Next("train_bring_back", {"training": job.id, "files": ["..."]}, call.say("training.advice.brought")))
    return Answer(told, Next("train_again", {"training": job.id}, call.say("training.next.try_again")))


def next_try(job: state.Training) -> str:
    """One change at a time, the likeliest cause first."""
    if not job.kept_pictures:
        return "brought"
    if len(job.kept_pictures) < job.recipe["pictures"]["enough"]:
        return "more_pictures"
    if any(picture.written_by == "describer" for picture in job.kept_pictures):
        return "words"
    return "mixed"
