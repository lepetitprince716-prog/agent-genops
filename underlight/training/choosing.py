from __future__ import annotations

import contextlib
import re
import secrets
import shutil
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, Next, Repair, Trouble, lying, operation, tasks
from . import beside, card, formats, state, ways
from .files import read_json, write_json
from .recipes import Recipe, choose, recipes

_AREA = 3_000_000
_AT_MOST = 5000
_PATIENCE = 35
_ABANDONED = 86400
INCOMING = "incoming"


def _asks(call: Call, folder: str, name: str, may_see: bool = True, training: str = "", **_: Any) -> dict[str, Any]:
    path, chosen = _folder(call, folder)
    count = sum(1 for _ in _pictures_in(path))
    return {"count": count, "folder": str(path) if chosen else path.name, "name": name, "seeing": {"text": "training.seeing.yes" if may_see else "training.seeing.no"}}


@operation(writes=True, asks=_asks)
def train_pictures(
    call: Call,
    folder: Annotated[str, "The folder with the person's pictures: its full path, or only its name as they say it. Then it is looked for where people keep pictures."],
    name: Annotated[str, "What the person calls this style or character."],
    aim: Annotated[Literal["style", "character"], "style: how the pictures are drawn. character: who is in them."] = "style",
    base: Annotated[str, "The model it is made for: anima (drawings), illustrious (drawings), krea2 (photographs and materials), moss (anything). Empty takes the first that this graphics card can train."] = "",
    may_see: Annotated[bool, "true: you look at the pictures and describe them. If you run in the cloud they are sent to you, and the person is asked about that. false: a small describer on this computer does it and you never see them."] = True,
    training: Annotated[str, "Add the pictures to this training instead of starting a new one."] = "",
    trigger: Annotated[str, "The word that calls the style, if descriptions that lie beside the pictures begin with one already. It is taken off them and put before every one again."] = "",
    trainer_folder: Annotated[str, "The full path of a trainer the person has already. When they speak of their own, ask where it lies and name it here. Empty: the best one for this computer."] = "",
) -> Answer:
    """First of six steps to a style of the person's own (a LoRA): copy their pictures into a new training. Descriptions that lie beside them (.txt, .caption, metadata.jsonl) and folders like 10_name with their repeats are taken over. Their own files stay as they are. The person confirms that the pictures are theirs or that they may use them."""
    path, chosen = _folder(call, folder)
    sources = list(_pictures_in(path))
    if not sources:
        raise Trouble("training_no_pictures", folder=folder)
    if len(sources) > _AT_MOST:
        raise Trouble("training_too_many", count=len(sources), most=_AT_MOST)
    theirs = ways.name_folder(call, trainer_folder)[0] if trainer_folder else None
    if training:
        job = state.read(call, training)
    else:
        recipe = recipe_for(call, aim, base)
        job = state.new(call, name, aim, recipe.told(), trigger.strip() or recipe.trigger(_word(name)))
    place = state.folder(call, job.id)
    known = {picture.source for picture in job.pictures}
    fresh = [source for source in sources if str(source) not in known]
    if job.run and fresh:
        raise Trouble("training_already_trained", Repair("train_again", {"training": job.id}), name=job.name)
    state.change(place, lambda now: replace(now, may_be_seen=may_see if call.agreed else now.may_be_seen, looked_over=now.looked_over and not fresh, **({"hands": {"trainer": theirs.about.name, "folder": str(theirs.folder), "by": "ai"}} if theirs else {})))
    task = tasks.start(call, "training_pictures", lambda progress: _gather(place, fresh, progress), total=len(fresh), unit="steps", training=job.id, name=job.name)
    told = {**chosen, "training": job.id, "name": job.name, "base": call.say(f"training.base.{job.recipe['base']}"), "licence": call.say(f"training.terms.{job.recipe['base']}"), "task": task.id, **({"who_trains": theirs.name} if theirs else {}), **state.page(call, job.id)}
    if tasks.wait(task.id, 0 if call.door == "page" else _PATIENCE).state == "running":
        return Answer(told, Next("train_status", {"training": job.id}, call.say("training.next.copying")))
    if (ended := tasks.read(task.id)).trouble:
        raise Trouble.again(ended.trouble)
    after = state.load(place)
    told |= beside.uneven(after)
    if written := [picture.words for picture in after.pictures if picture.written_by == "person"]:
        told |= {"descriptions_taken_over": len(written), **({"all_begin_with": start, "ask": call.say("training.beside.trigger", word=start)} if (start := beside.common_start(written)) and not trigger else {})}
    return Answer({**told, "pictures": len(after.pictures), "not_taken": refusals(call, after)}, Next("train_check", {"training": job.id}, call.say("training.next.check")))


def refusals(call: Call, job: state.Training) -> list[dict[str, str]]:
    return [{"file": Path(one["source"]).name, "why": call.say(f"training.refused.{one['why']}", lines=one.get("lines", ""))} for one in job.refused]


def recipe_for(call: Call, aim: state.Aim, base: str) -> Recipe:
    if base and base not in {recipe.base for recipe in recipes().values()}:
        raise Trouble("training_no_recipe", given=base, aim=aim, known=", ".join(r.base for r in recipes().values() if r.aim == aim))
    memory = card.memory()
    if memory is None:
        raise Trouble("training_no_card", Repair("check_computer"))
    return choose(aim, base, memory.total)


def clear_away(incoming: Path) -> None:
    """Copies the page handed over and nobody came back for. Another page may still be sending today's."""
    for batch in incoming.iterdir() if incoming.is_dir() else ():
        if time.time() - batch.stat().st_mtime > _ABANDONED:
            shutil.rmtree(batch, ignore_errors=True)


def _word(name: str) -> str:
    """A word the base model has never met, so that it stands for nothing else."""
    letters = re.sub(r"[^a-z]", "", name.lower())[:8]
    return f"{letters if len(letters) > 2 else 'mystyle'}{secrets.randbelow(90) + 10}"


def _folder(call: Call, given: str) -> tuple[Path, dict[str, str]]:
    if call.door != "page":
        return lying.find(call, given, "train_pictures", "folder", formats.SUFFIXES, folder=True, page="/underlight/training/")
    path = Path(given.strip().strip('"')).expanduser()
    if not path.is_absolute() or not path.exists():
        raise Trouble("training_no_folder", given=given)
    return path, {}


def file_at(given: str) -> Path:
    path = Path(given.strip().strip('"')).expanduser()
    if not path.is_absolute() or not path.is_file():
        raise Trouble("training_no_such_file", given=given)
    return path


def _pictures_in(path: Path) -> Iterator[Path]:
    if path.is_file():
        yield from [path] if path.suffix.lower() in formats.SUFFIXES else []
        return
    yield from sorted(p for p in path.rglob("*") if p.suffix.lower() in formats.SUFFIXES and p.is_file() and not p.name.startswith("."))


def _gather(place: Path, sources: list[Path], progress: tasks.Progress) -> dict[str, Any]:
    from . import imaging

    pictures = place / "pictures"
    pictures.mkdir(exist_ok=True)
    traits = read_json(place / "traits.json") or {}
    job = state.load(place)
    fresh, used, done = [], [], 0
    refused = [{"source": str(file), "why": "lines", "lines": lines} for file, lines in beside.unread(sources)]
    number = max((p.number for p in job.pictures), default=0)

    def keep() -> None:
        write_json(place / "traits.json", traits)
        taken, refusals = tuple(fresh), tuple(refused)
        fresh.clear(), refused.clear()
        state.change(place, lambda now: replace(now, pictures=(*now.pictures, *taken), refused=(*now.refused, *refusals)))
        while used:
            used.pop().unlink(missing_ok=True)

    try:
        for source in sources:
            try:
                made = imaging.prepare(source, pictures / f"{number + 1:04d}", _AREA)
                traits[made.file] = imaging.traits(pictures / made.file)
                number += 1
                fresh.append(state.Picture(number, made.file, str(source), made.width, made.height, made.changes, repeats=beside.repeats_of(source), **beside.as_theirs(beside.words_of(source), job.recipe["words"]["form"], job.trigger)))
            except imaging.Unreadable as why:
                refused.append({"source": str(source), "why": why.args[0]})
            except OSError as error:
                if shutil.disk_usage(place).free < 50_000_000:
                    raise Trouble("training_disk_full", needs="1") from error
                refused.append({"source": str(source), "why": "broken"})
            if source.is_relative_to(place.parent / INCOMING):
                used.append(source)
            done += 1
            progress.at(done)
            if done % 50 == 0:
                keep()
    except BaseException:
        with contextlib.suppress(OSError):
            keep()
        raise
    keep()
    for batch in {place.parent / INCOMING / source.relative_to(place.parent / INCOMING).parts[0] for source in sources if source.is_relative_to(place.parent / INCOMING)}:
        shutil.rmtree(batch, ignore_errors=True)
    return {"pictures": number}
