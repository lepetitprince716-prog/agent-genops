from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation, tasks
from . import state
from .files import read_json

if TYPE_CHECKING:
    from . import looking_over

_A_SHEET = 20


@operation(writes=True)
def train_check(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    leave_out: Annotated[list[int], "Numbers of pictures the person does not want in."] = [],
    keep: Annotated[list[int], "Numbers of pictures the person wants in after all."] = [],
    done: Annotated[bool, "true once the person has decided about the doubtful ones."] = False,
    all: Annotated[bool, "Show every picture instead of only the doubtful ones."] = False,
    page: Annotated[int, "Which sheet to show when they do not fit on one."] = 1,
) -> Answer:
    """Second step: look the pictures over. Shows copies, very small, cut-off and odd ones with a reason. The person decides what stays; nothing is deleted. Only exact copies are left out unasked."""
    job = state.read(call, training)
    if copying(job.id):
        return Answer({"training": job.id}, Next("train_status", {"training": job.id}, call.say("training.next.copying")))
    if not job.pictures:
        raise Trouble("training_no_pictures_yet", Repair("train_pictures"), name=job.name)
    if (leave_out or keep) and job.run:
        raise Trouble("training_already_trained", Repair("train_pictures"), name=job.name)
    for number in (*leave_out, *keep):
        job.picture(number)
    place = state.folder(call, job.id)
    found = findings(place, job)
    copies = set() if job.looked_over else {f.number for f in found if f.code == "copy"} - set(keep)

    def decide(now: state.Training) -> state.Training:
        out, back = set(leave_out) | {n for n in copies if not now.picture(n).doubt}, set(keep)
        pictures = tuple(replace(p, kept=(p.kept and p.number not in out) or p.number in back, doubt=p.doubt or ("asked" if p.number in out | back else "")) for p in now.pictures)
        return replace(now, pictures=pictures, looked_over=now.looked_over or done)

    if leave_out or keep or done or copies:
        job = state.change(place, decide)
    return _told(call, job, place, found, all, max(1, page))


def findings(place: Path, job: state.Training) -> list[looking_over.Finding]:
    from . import looking_over

    traits = read_json(place / "traits.json") or {}
    pictures = [picture for picture in job.pictures if picture.file in traits]
    return looking_over.look_over([p.number for p in pictures], [(p.width, p.height) for p in pictures], [p.changes for p in pictures], [traits[p.file] for p in pictures])


def _told(call: Call, job: state.Training, place: Path, found: list[looking_over.Finding], everything: bool, page: int) -> Answer:
    reasons: dict[int, list[looking_over.Finding]] = defaultdict(list)
    for finding in found:
        reasons[finding.number].append(finding)
    kept, wanted = len(job.kept_pictures), job.recipe["pictures"]
    amount = "none" if not kept else "few" if kept < wanted["fewest"] else "some" if kept < wanted["enough"] else "enough"
    numbers = [p.number for p in job.pictures] if everything else sorted(reasons)
    here = numbers[(page - 1) * _A_SHEET : page * _A_SHEET]
    left_out = [p.number for p in job.pictures if not p.kept]
    result: dict[str, Any] = {
        "training": job.id, "kept": kept, "left_out": len(left_out) if len(left_out) > 60 else left_out,
        "amount": call.say(f"training.amount.{job.aim}.{amount}", kept=kept, **wanted),
        "doubtful": [{"number": n, "kept": job.picture(n).kept, "why": " ".join(call.say(f"training.found.{f.code}", like=f.like) for f in reasons[n])} for n in here if n in reasons],
        "doubtful_in_all": len(reasons), "page": page, "pages": max(1, -(-len(numbers) // _A_SHEET)),
    }
    if here and may_show(call, job):
        result["pictures"] = [_sheet(job, place, reasons, here, f"check-{'all' if everything else 'doubtful'}-{page}.jpg")]
    if job.looked_over:
        if not kept:
            raise Trouble("training_all_left_out", Repair("train_check", {"training": job.id}), name=job.name)
        return Answer(result, Next("train_words", {"training": job.id}, call.say("training.next.words")))
    return Answer(result, Next("train_check", {"training": job.id, "done": True}, call.say("training.next.decide" if reasons else "training.next.nothing_odd")))


def _sheet(job: state.Training, place: Path, reasons: dict[int, list[looking_over.Finding]], numbers: list[int], name: str) -> dict[str, Any]:
    """Copies stand right after the picture they repeat."""
    from . import contact

    like = {n: finding.like for n in numbers for finding in reasons.get(n, []) if finding.like}
    order = sorted({*numbers, *like.values()}, key=lambda n: (like.get(n, n), n))
    tiles = [contact.Tile(place / "pictures" / job.picture(n).file, f"{n} = {like[n]}" if n in like else str(n), faded=not job.picture(n).kept) for n in order]
    contact.contact(tiles, place / "shown" / name)
    return shown(job.id, place, name)


def copying(training: str) -> tasks.Task | None:
    return next((task for task in tasks.recent("training_pictures") if task.state == "running" and task.facts["training"] == training), None)


def may_show(call: Call, job: state.Training) -> bool:
    return call.door == "page" or job.may_be_seen


def shown(training: str, place: Path, name: str, **known: Any) -> dict[str, Any]:
    """A picture as the doors hand it over: the page and the chat fetch `path`, a terminal opens `file`."""
    return {**known, "path": f"/underlight/training/{training}/shown/{name}", "file": str(place / "shown" / name)}
