"""A training as a folder that somebody carries to another computer with nothing but a terminal."""
from __future__ import annotations

import json
import re
import shlex
import shutil
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation
from ..models import catalogue, link
from . import state, trainers, values, ways, words
from .files import write
from .recipes import Recipe, bases, look
from .trainers import Plan, about, copies, handing

NOTE = "training.json"


@operation(writes=True, offline=True)
def train_take_out(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    trainer: Annotated[str, "Which trainer shall do it there, by its name in train_ways. Leave empty for the first that runs on Linux."] = "",
    folder: Annotated[str, "Full path of a folder; the training is put into a new one inside it. Leave empty for ComfyUI's output folder."] = "",
    card_gb: Annotated[int, "Memory of the graphics card it will run on, in GB. 0 takes the values for the largest card."] = 0,
) -> Answer:
    """Take a training to another computer or a rented graphics card with Linux: one folder with the pictures, their descriptions, the trainer's settings, one page and one command. Models are not in it; the command fetches them there. Tell the person that their pictures lie in that folder. What was trained comes back with train_bring_back."""
    job = state.read(call, training)
    if job.stage in ("check", "describe"):
        step = {"check": "train_check", "describe": "train_words"}[job.stage]
        raise Trouble("training_not_ready", Repair(step, {"training": job.id}), name=job.name)
    if not job.kept_pictures:
        raise Trouble("training_no_pictures_yet", Repair("train_pictures"), name=job.name)
    there = Path(folder.strip().strip('"')) if folder else call.places.output
    if not there.is_absolute() or not there.is_dir():
        raise Trouble("training_no_folder", given=folder)
    told = _trainer(call, job, trainer)
    recipe, place = Recipe(**job.recipe), state.folder(call, job.id)
    out = next(path for n in range(1, 1000) if not (path := there / f"{_plain(job.name) or job.id}{'' if n == 1 else f' {n}'}").exists())
    try:
        for picture, again in ((picture, again) for picture in job.kept_pictures for again in range(job.turns(picture))):
            file = out / "pictures" / f"{Path(picture.file).stem}{f'-{again + 1}' if again else ''}{Path(picture.file).suffix}"
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(place / "pictures" / picture.file, file)
            write(file.with_suffix(".txt"), words.finished(picture.words, recipe.words["form"], job.trigger))
        plan, left_out = _write(call, job, recipe, told, out, card_gb)
        write(out / NOTE, json.dumps({"training": job.id, "name": job.name, "trigger": job.trigger, "base": recipe.base, "trainer": told.name}, ensure_ascii=False, indent=1) + "\n")
        write(out / "README.txt", call.say("training.out.page", name=job.name, trainer=told.name, base=call.say(f"training.base.{recipe.base}"), pictures=len(job.kept_pictures), steps=plan.total, home=told.home, licence=recipe.licence, again=call.say(f"training.out.again.{'saved' if _goes_on(told) else 'first'}")))
    except OSError as error:
        raise Trouble("training_not_written", folder=str(out), detail=str(error)[:200]) from error
    return Answer({
        "training": job.id, "folder": str(out), "trainer": told.name, "command": "bash start.sh", "steps": plan.total, "mb": round(sum(file.stat().st_size for file in out.rglob("*") if file.is_file()) / 1e6),
        "leaves_out": {word: call.say(f"training.why.{word}") for word in left_out}, "say": call.say("training.out.done", folder=str(out)),
    }, Next("train_bring_back", {"files": [str(out / "result")]}, call.say("training.next.bring_back")))


def _trainer(call: Call, job: state.Training, wanted: str) -> about.About:
    known, base = about.everyone(state.home(call)), job.recipe["base"]
    wanted = wanted or (job.hands or {}).get("trainer", "")
    if wanted and wanted not in known:
        raise Trouble("training_unknown_trainer", given=wanted, known=", ".join(known))
    able = [way.about for way in ways.everyone(call, job) if base in way.about.bases and "linux" in way.about.systems and not way.about.why_not(base)]
    if found := next((told for told in able if wanted in ("", told.name)), None):
        return found
    again = Repair("train_ways", {"training": job.id})
    if wanted and base in known[wanted].bases:
        if why := known[wanted].why_not(base):
            raise Trouble(why, again, name=wanted, base=base)
        raise Trouble("training_trainer_other_system", again, name=wanted, systems=", ".join(known[wanted].systems))
    raise Trouble("training_trainer_lacks_base", again, name=wanted or "-", base=base)


def _goes_on(told: about.About) -> bool:
    """Whether it finds by itself what it saved. Where it has to be named, only the keeper does that."""
    return bool(told.goes_on) and not told.goes_on.key


def _plain(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f$`\'#&]', " ", name).strip(" .")


def _write(call: Call, job: state.Training, recipe: Recipe, told: about.About, out: Path, card_gb: int) -> tuple[Plan, tuple[str, ...]]:
    """The settings as the trainer reads them, with every path seen from the folder, and the command."""
    copy = next((copy for copy in copies.known(call, {told.name: told}) if copy.can(recipe.base)), None)
    house = next((house for house in told.houses if house.name == told.name), told.houses[0])
    size = recipe.card(card_gb * 1024) if card_gb else max(map(int, recipe.cards))
    now = values.together(recipe.shipped(size or recipe.smallest_card, told.name), job.values)
    count = job.a_look
    steps, apart = recipe.steps(count, now)
    source = copy.source if copy else out / "trainer"
    models = [catalogue()["files"][file] for role, file in recipe.files.items() if role in told.bases[recipe.base].files]
    extra = bases()[recipe.base][ways.FOLDER] if ways.FOLDER in told.bases[recipe.base].files else ""
    plan = Plan(
        about=told.place, trainer=told.name, version="", house=house.name, base=recipe.base, python="python3", source=str(source), title=job.trigger or job.id, values=now, total=steps, save_every=apart,
        files={role: str(out / "models" / catalogue()["files"][file]["name"]) for role, file in recipe.files.items() if role in told.bases[recipe.base].files} | ({ways.FOLDER: str(out / "models" / extra)} if extra else {}),
        look=look(count, now), pictures=str(out / "pictures"), keys=recipe.keys(told.name), environment=house.environment, here=str(out / "result"), run=str(out / "result"), part=1,
    )
    handed = handing.hand(plan)
    if handed.lacks:
        raise Trouble("training_copy_lacks_word", Repair("train_ways", {"training": job.id}), name=told.name, word=handed.lacks[0].split(":")[-1])
    # The longest first, so that a folder inside another keeps its own name.
    paths = sorted(((handing.slashed(path), name) for path, name in ((f"{source}/../", "./"), (source, "./trainer"), (told.place, "./helper"), (out, "."))), key=lambda one: -len(one[0]))

    def seen(value: Any) -> Any:
        if isinstance(value, dict):
            return {name: seen(one) for name, one in value.items()}
        if isinstance(value, list):
            return [seen(one) for one in value]
        if isinstance(value, str):
            for path, name in paths:
                value = value.replace(path, name)
        return value

    files = {name: handing.written(name, seen(value)) for name, value in handed.files.items()}
    for name, text in files.items():
        write(out / "settings" / name, text)
    runs = [seen(run["words"]) for run in handed.runs]
    if any(word.startswith("./helper") for run in runs for word in run):
        for file in Path(told.place).glob("*.py"):
            if file.name not in ("connect.py", "__init__.py") and not file.name.startswith("test_"):
                (out / "helper").mkdir(exist_ok=True)
                write(out / "helper" / file.name, file.read_text(encoding="utf-8"))
    wanted = [(f"models/{file['name']}", file["bytes"], file.get("sha256") or "-", [link(source) for source in file["sources"]]) for file in models]
    if extra:
        pin = trainers.wanted(extra)
        wanted += [(f"models/{extra}/{file['to']}", file["bytes"], file["sha256"], [file["url"], *file.get("also", ())]) for file in pin["files"]]
        for name, snapshot in trainers.branches(pin).items():
            write(out / "models" / extra / name, snapshot)
    if any("./model/" in text for text in files.values()):
        wanted += [(file["to"], file["bytes"], file.get("sha256") or "-", [file["url"], *file.get("also", ())]) for file in told.fetch["files"]]
    write(out / "start.sh", _start(call, told, plan, seen, runs, wanted))
    return plan, handed.left_out


def _start(call: Call, told: about.About, plan: Plan, seen: Any, runs: list[list[str]], wanted: list[tuple[str, int, str, list[str]]]) -> str:
    fetch = (told.fetch or {}).get("source")
    roofs = [house.inside for house in told.houses if house.inside]
    pythons = [f'"$TRAINER/{up}{python}/bin/python"' for house in told.houses for up in dict.fromkeys(("", "../" * len(Path(house.inside).parts))) for python in house.pythons]
    known = {
        "program": shlex.quote(told.bases[plan.base].program),
        "insides": " ".join(f'"$TRAINER/{roof}"' for roof in dict.fromkeys(roofs)),
        "pythons": " ".join(dict.fromkeys(pythons)),
        "files": "\n".join(" ".join((name, str(size), proof, *places)) for name, size, proof, places in wanted),
        "source": shlex.quote(fetch["url"]) if fetch else "-", "digest": fetch["digest"] if fetch else "-",
        "installs": "\n".join(f"    pip {shlex.join(shlex.split(line))}" for line in told.installs) or "    :",
        "environment": "\n".join(f"  export {name}={_word(seen(handing.filled(plan, value)))}" for name, value in plan.environment.items()) or "  :",
        "runs": "\n".join('  "$PYTHON" ' + " ".join(map(_word, run[1:])) for run in runs),
        "goes_on": "yes" if _goes_on(told) else "no",
        "can_fetch": "yes" if fetch and told.installs else "no",
        **{name: shlex.quote(call.say(f"training.out.sh.{name}", trainer=told.name, home=told.home)) for name in ("no_trainer", "will_fetch_trainer", "will_fetch_models", "ask", "view", "stopped", "nothing", "kept", "done", "broke", "failed")},
    }
    text = Path(__file__).with_name("start.sh").read_text(encoding="utf-8")
    return re.sub(r"@(\w+)@", lambda hole: known[hole[1]], text)


def _word(word: str) -> str:
    """For the shell. What lies in the folder is named in full there, because the trainer runs from its own. A word that is a list has its paths in quotes."""
    safe = re.sub(r'([\\"$`])', r"\\\1", word)
    named = re.sub(r'(?:^|(?<=\\"))\.(/trainer)?(?=/|\\"|$)', lambda found: "$TRAINER" if found[1] else "$HERE", safe)
    return f'"{named}"' if named != safe else shlex.quote(word)
