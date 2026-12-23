"""A trainer nobody here thought of, described by the person's AI in one piece of data. Never code."""
from __future__ import annotations

import inspect
import json
import re
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation
from . import state
from .files import write_json
from .recipes import bases
from .trainers import HERE, about, copies
from .values import WORDS

_HOLES = "python source program run here pictures name title steps looks save_every save_after_looks seed resolution batch gather, and the roles of the files of the base"
_PARTS = {"about": about.About, "houses": about.House, "bases": about.Base, "reports": about.Reports, "stops": about.Stops, "goes_on": about.GoesOn}


def _asks(call: Call, about: dict[str, Any] = {}, folder: str = "", training: str = "") -> dict[str, Any] | None:
    if not about:
        return None
    told, copy = _checked(call, about, folder)
    programs = {base.program for base in told.bases.values()} | {word for run in told.runs for word in run["words"][1:2] if word != "{program}"}
    return {"name": told.name, "programs": ", ".join(sorted(programs)), "folder": str(copy.folder), "python": str(copy.python) if copy.python else {"text": "training.connect.no_python"}}


@operation(writes=True, offline=True, asks=_asks)
def train_connect(
    call: Call,
    about: Annotated[dict[str, Any], "What there is to know of the trainer, in the form of the example. Leave it empty to get an example, what each part means, and the words."] = {},
    folder: Annotated[str, "Where the person has it."] = "",
    training: Annotated[str, "The training it is wanted for. Leave empty for the one last worked on."] = "",
) -> Answer:
    """Connect a trainer that is not known here, with one description made of data: read its source or its help first and write down only what stands there. The person is asked and sees which program will run, from which folder. Try it with train_try before a whole training."""
    if not about:
        return Answer(_example())
    told, copy = _checked(call, about, folder)
    write_json(_home(call) / _plain(told.name) / "about.json", about)
    copies.remember(call, copy.folder)
    return Answer({"name": told.name, "version": copy.version, "python": str(copy.python or ""), "bases": [base for base in told.bases if copy.can(base)]}, Next("train_ways", {"training": training}, call.say("training.next.ways")))


def _home(call: Call) -> Path:
    return state.home(call) / about.CONNECTIONS


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _checked(call: Call, given: dict[str, Any], folder: str) -> tuple[about.About, copies.Copy]:
    try:
        told = about.parse(given, str(_home(call) / _plain(str(given.get("name", "")))))
        if told.fetch or told.tried:
            raise about.Unfit("fetch, tried: only for trainers that come with this pack")
        if told.apart or not all(about.is_inside(house.inside) for house in told.houses):
            raise about.Unfit("apart, inside: a trainer that can be started, in the folder it is known by")
        for number, run in enumerate(told.runs, 1):
            program = run["words"][1] if len(run["words"]) > 1 else ""
            if program != "{program}" and not (program.endswith(".py") and about.is_inside(program)):
                raise about.Unfit(f"runs {number}: after {{python}} comes {{program}}, or a .py file inside the folder of the trainer")
        if strange := unfit(told):
            raise about.Unfit(strange)
    except (about.Unfit, TypeError, KeyError) as wrong:
        raise Trouble("training_connection_unfit", detail=str(wrong)) from None
    if (known := about.everyone().get(told.name)) or _plain(told.name) in map(_plain, about.everyone()):
        raise Trouble("training_connection_known", name=known.name if known else told.name)
    there = Path(folder)
    found = copies.at({told.name: told}, there) if there.is_absolute() and there.is_dir() else []
    if not found:
        raise Trouble("training_connection_not_found", Repair("train_connect"), name=told.name, folder=folder, marks=", ".join(mark for house in told.houses for mark in house.marks) or "-")
    copy = found[0]
    # The person agrees to one Python. Another that might be taken later must not lie where they were not told of.
    if hidden := [place for house in told.houses for place in house.pythons if not about.is_inside(place) and (copy.python is None or copy.python not in (copies.python_in(copy.folder / place), copies.python_in(copy.source / place)))]:
        raise Trouble("training_connection_unfit", detail=f"pythons: {', '.join(hidden)}: outside the folder of the trainer only the one it runs with now")
    return told, copy


def _roles(base: str) -> list[str]:
    known = bases()[base]
    return sorted([*known["files"], *(["folder"] if "folder" in known else [])])


def unfit(told: about.About) -> str:
    """The first name in it that means nothing here, with those that do."""
    if not told.bases:
        return f"bases: at least one of {', '.join(bases())}"
    for name, base in told.bases.items():
        if name not in bases():
            return f"bases.{name}: one of {', '.join(bases())}"
        if strange := set(base.files) - set(_roles(name)):
            return f"bases.{name}.files.{min(strange)}: one of {', '.join(_roles(name))}"
        for word, rule in {**told.words, **base.words}.items():
            if word not in WORDS:
                return f"words.{word}: one of {', '.join(WORDS)}"
            named = rule.get("as") if isinstance(rule, dict) and WORDS[word].kind == "choice" else None
            if isinstance(named, dict) and (strange := set(named) - {*WORDS[word].choices, "*"}):
                return f"words.{word}.as.{min(strange)}: one of {', '.join(WORDS[word].choices)}"
    return ""


def _example() -> dict[str, Any]:
    return {
        "example": json.loads((HERE / "example.json").read_text(encoding="utf-8")), "bases": {base: _roles(base) for base in bases()},
        "words": {name: list(word.choices) or word.kind for name, word in WORDS.items()}, "placeholders": _HOLES, "readers": "argparse, follows, fields, defaults, asks, schema",
        "parts": {name: {"means": inspect.getdoc(kind), "holds": about.fields_of(kind)} for name, kind in _PARTS.items()},
    }
