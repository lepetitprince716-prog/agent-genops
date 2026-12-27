from __future__ import annotations

import json
import subprocess
import time
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation, tasks
from . import card, state, trainers, words
from .checking import copying, may_show, shown
from .files import write_json

_A_HANDFUL = 6
_WIDTH = 768


def _asks(call: Call, training: str = "", describer: bool = False, **_: Any) -> dict[str, Any] | None:
    """A training begun on the page: nobody has asked the person yet whether an AI may look."""
    job = state.read(call, training)
    return None if describer or job.may_be_seen is not None or not job.looked_over else {"name": job.name, "count": len(job.kept_pictures)}


@operation(writes=True, asks=_asks)
def train_words(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    write: Annotated[dict[str, str], 'Descriptions by picture number, for example {"4": "1girl, red coat, ..."}. Follow the guide in the answer.'] = {},
    means: Annotated[dict[str, str], 'What you wrote, once more in the language the person speaks, by picture number: one short line each, so that they can check it, and `shared` under the key "shared". Leave it out when they speak English.'] = {},
    shared: Annotated[str, "Once, with your first descriptions: what all these pictures have in common and you therefore never write, in English and at most twelve words, for example: thick ink lines, flat colours, dotted shadows."] = "",
    show: Annotated[list[int], "Show these pictures with their descriptions again, to read or correct them."] = [],
    describer: Annotated[bool, "Let the small describer on this computer write all that are missing. Use it only when you cannot or may not see the pictures; it knows less than you."] = False,
    written_by: Annotated[str, "Your name."] = "",
) -> Answer:
    """Third step: describe the pictures. Call it without anything to get the guide and the first six pictures, send what you wrote, and get the next six. Let the person read some of them at the end; they can change every one."""
    job = state.read(call, training)
    if copying(job.id):
        return Answer({"training": job.id}, Next("train_status", {"training": job.id}, call.say("training.next.copying")))
    if not job.looked_over:
        raise Trouble("training_not_looked_over", Repair("train_check", {"training": job.id}), name=job.name)
    if (write or describer) and job.run:
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    place, form = state.folder(call, job.id), job.recipe["words"]["form"]
    if describer:
        return _by_itself(call, job, place)
    if call.agreed and not job.may_be_seen:
        job = state.change(place, lambda now: replace(now, may_be_seen=True))
    if shared:
        job = state.change(place, lambda now: replace(now, shared=" ".join(shared.split())[:120], shared_means=words.in_their_language(means.get("shared", ""))[:120]))
    refused = []
    if write:
        good, refused = _sorted_out(call, job, write)
        said = {int(number): words.in_their_language(line)[:300] for number, line in means.items() if str(number).isdigit()}
        by = written_by or "AI"
        job = state.change(place, lambda now: replace(now, pictures=tuple(replace(p, words=good[p.number], written_by=by, means=said.get(p.number, ""), wish="") if p.number in good else p for p in now.pictures)))
    blank = [p for p in job.kept_pictures if not p.words or p.wish]
    result: dict[str, Any] = {"training": job.id, "described": len(job.kept_pictures) - len(blank), "left": len(blank)}
    if refused:
        result["not_taken"] = refused
    if not write and not show:
        result["guide"] = words.guide(job.recipe["words"]["guide"])
    if wishes := [{"number": p.number, "the_person_says": p.wish, "it_was": p.words} for p in job.kept_pictures if p.wish]:
        result["to_correct"] = wishes
        blank.sort(key=lambda p: not p.wish)
    again = [job.picture(entry["number"]) for entry in refused]
    chosen = [job.picture(number) for number in show] or [*again, *(p for p in blank if p not in again)][:_A_HANDFUL]
    if chosen and may_show(call, job):
        result["shown_in_this_order"] = [picture.number for picture in chosen]
        result["pictures"] = [_one(job.id, place, picture) for picture in chosen]
    if show:
        result["descriptions"] = [{"number": p.number, "words": p.words, "written_by": p.written_by} for p in chosen]
    if wishes and not may_show(call, job):
        return Answer(result, Next("train_words", {"training": job.id, "write": {str(wish["number"]): "..." for wish in wishes}}, call.say("training.next.correct")))
    if blank and not may_show(call, job):
        return Answer(result, Next("train_words", {"training": job.id, "describer": True}, call.say("training.next.describer")))
    if blank:
        return Answer(result, Next("train_words", {"training": job.id, "write": {str(p.number): "..." for p in chosen if p in blank}}, call.say("training.next.write")))
    result["notes"] = notes(call, job, form)
    result["trigger"] = job.trigger
    return Answer(result, Next("train_run", {"training": job.id}, call.say("training.next.train")))


def notes(call: Call, job: state.Training, form: words.Form) -> list[str]:
    texts, found = [p.words for p in job.kept_pictures if p.words], []
    if shared := words.openings(texts, form):
        found.append(call.say("training.words.openings", opening=shared[0], count=shared[1]))
    if (same := words.repeated(texts)) > 1:
        found.append(call.say("training.words.repeated", count=same))
    if (by := [p.written_by == "describer" for p in job.kept_pictures]) and any(by):
        found.append(call.say("training.words.all_by_describer" if all(by) else "training.words.by_describer"))
    return found


def _sorted_out(call: Call, job: state.Training, write: dict[str, Any]) -> tuple[dict[int, str], list[dict[str, Any]]]:
    """A text that would teach the wrong thing goes back with the reason."""
    form, good, refused = job.recipe["words"]["form"], {}, []
    for given, text in write.items():
        if not str(given).isdigit() or not isinstance(text, str):
            raise Trouble("wrong_argument", argument="write", wanted='{"number": "description"}', given=str(given)[:40])
        number = job.picture(int(given)).number
        text = words.tidy(text, form)
        wrong = words.faults(text, form, job.aim, job.trigger)
        if text and not wrong:
            good[number] = text
        else:
            why = [call.say(f"training.words.{code}", words=meant) for code, meant in wrong or [("few" if form == "tags" else "short", "0")]]
            refused.append({"number": number, "why": " ".join(why)})
    return good, refused


def _one(training: str, place: Path, picture: state.Picture) -> dict[str, Any]:
    name = f"{Path(picture.file).stem}-{_WIDTH}.jpg"
    from . import imaging

    imaging.small(place / "pictures" / picture.file, place / "shown" / name, _WIDTH)
    known = {"words": picture.words, "written_by": picture.written_by} if picture.words else {}
    return shown(training, place, name, number=picture.number, **known)


def _by_itself(call: Call, job: state.Training, place: Path) -> Answer:
    if job.recipe["words"]["form"] != "tags":
        raise Trouble("training_no_describer", Repair("train_words", {"training": job.id}), name=job.name)
    if (running := describing(job.id)) is None:
        blank = [p for p in job.kept_pictures if not p.words]
        describe = _pretend if card.practising() else partial(_describe, *trainers.describer(call))
        running = tasks.start(call, "training_words", lambda progress: describe(place, blank, progress), total=len(blank), unit="steps", training=job.id, name=job.name)
    ended = tasks.wait(running.id, 0 if call.door == "page" else 35)
    if ended.trouble:
        raise Trouble.again(ended.trouble)
    if ended.state != "done":
        return Answer({"training": job.id, "described": ended.done, "of": ended.total}, Next("train_status", {"training": job.id}, call.say("training.next.describing")))
    return Answer({"training": job.id, "described": ended.done}, Next("train_words", {"training": job.id, "show": [p.number for p in state.read(call, job.id).kept_pictures if p.written_by == "describer"][:_A_HANDFUL]}, call.say("training.next.read_some")))


def describing(training: str) -> tasks.Task | None:
    return next((task for task in tasks.recent("training_words") if task.state == "running" and task.facts["training"] == training), None)


def _describe(python: Path, model: Path, place: Path, pictures: list[state.Picture], progress: tasks.Progress) -> dict[str, Any]:
    order = place / "run" / "describe.json"
    write_json(order, {"model": str(model), "pictures": {p.number: str(place / "pictures" / p.file) for p in pictures}})
    script = Path(__file__).with_name("describers") / "tags.py"
    process = subprocess.Popen([str(python), "-B", "-I", str(script), str(order)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=trainers.environment())
    try:
        done = 0
        for line in process.stdout:
            if not line.startswith("{"):
                continue
            said = json.loads(line)
            text = _without_manner(said["tags"])
            state.change(place, lambda now: replace(now, pictures=tuple(replace(p, words=text, written_by="describer") if p.number == said["number"] and not p.words else p for p in now.pictures)))
            done += 1
            progress.at(done)
        if process.wait(60) or done < len(pictures):
            raise Trouble("training_describer_failed", detail=(process.stderr.read().strip().splitlines() or ["-"])[-1][:300])
    finally:
        process.kill()
    return {"described": done}


def _pretend(place: Path, pictures: list[state.Picture], progress: tasks.Progress) -> dict[str, Any]:
    """In a rehearsal nobody looks, and the words say so."""
    for done, picture in enumerate(pictures, 1):
        text = f"rehearsal, stand-in words, picture {picture.number}, nobody looked"
        state.change(place, lambda now: replace(now, pictures=tuple(replace(p, words=text, written_by="describer") if p.number == picture.number and not p.words else p for p in now.pictures)))
        progress.at(done)
        time.sleep(0.05)
    return {"described": len(pictures)}


def _without_manner(tags: list[str]) -> str:
    return words.tidy(", ".join(tag for tag in tags if not words.faults(f"{tag}, a, b, c", "tags")), "tags")
