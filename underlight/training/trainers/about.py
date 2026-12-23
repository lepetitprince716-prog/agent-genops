"""What we know of a trainer: one about.json, read once, with nothing in it that nobody understands."""
from __future__ import annotations

import json
import re
from dataclasses import MISSING, dataclass, field, fields, replace
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from typing import Any, Literal

HERE = Path(__file__).parent
CONNECTIONS = "connections"


class Unfit(ValueError):
    """An about.json that says something we do not understand. The text names the place."""


@dataclass(frozen=True)
class House:
    """A roof under which people have this trainer. `marks`: files that are all there. `inside` leads from the folder they know to the programs. `pythons`: folders that may hold its Python, seen from either. `version`: `file:dotted.key` or `file~pattern`. `called` is how the folder is named where that is not the name."""

    name: str
    marks: list[str]
    inside: str = ""
    pythons: list[str] = field(default_factory=list)
    version: list[str] = field(default_factory=list)
    environment: dict[str, str] = field(default_factory=dict)
    called: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Base:
    """`program`: a .py file inside the folder. `files`: the role of a file to where its path is written, or to nothing when it is only a placeholder. `pairs`: how many pairs of layers a finished file has, by kind of network. `words` and `knows` go over those of the trainer. `cannot`: it trains this base, only not from here: it wants another `form` than the files people have, or gives its layers `names` that ComfyUI passes over."""

    program: str
    files: dict[str, str] = field(default_factory=dict)
    networks: list[str] = field(default_factory=lambda: ["lora"])
    keys: dict[str, Any] = field(default_factory=dict)
    words: dict[str, Any] = field(default_factory=dict)
    knows: dict[str, Any] = field(default_factory=dict)
    pairs: dict[str, int] = field(default_factory=dict)
    cannot: Literal["", "form", "names"] = ""


@dataclass(frozen=True)
class Reports:
    """`bar`: what stands before the progress bar of tqdm, or for one that draws none its own words with the number left open: `iteration {step} of`. `loss`: a pattern with one group.

    Names of files are seen from the folder of the start and hold `{step}`, or `{epoch}` where it counts looks. `versions` are finished files on the way, `last` the one at the end, `states` what it goes on from, `ended` what it writes when it is done. `states_whole`: what lies in a kept state once it is complete."""

    bar: str = ""
    loss: str = ""
    versions: str = ""
    last: str = ""
    states: str = ""
    states_whole: str = ""
    samples: str = ""
    ended: str = ""


@dataclass(frozen=True)
class GoesOn:
    """`with` (`key` in here): where the path of the kept state is written. After a pause the trainer counts from `zero`, from `there` where it stood, or goes on `by_itself` from what lies in its folder.

    `hands`: whether a trainer that counts from zero is handed the steps that are left, or the whole length, because its schedule needs it; then we end it."""

    key: str = ""
    counts_from: Literal["zero", "there", "by_itself"] = "there"
    hands: Literal["left", "whole"] = "left"


@dataclass(frozen=True)
class Stops:
    """`touch`: a file below {here} or {run} that asks it to save and end, after the `step` or the `epoch` it is in. A trainer that cannot be asked has no `stops`."""

    touch: str
    waits: Literal["step", "epoch"] = "step"


@dataclass(frozen=True)
class Tried:
    """One run on a real card. `card` is its name without the maker's, `gb` its size."""

    version: str
    house: str
    base: str
    card: str
    gb: int
    resolution: int
    steps: int
    seconds: float
    mib: int
    whole: bool
    date: str


@dataclass(frozen=True)
class About:
    """`writes`: files we hand over, by name, as nested values; {} when it takes only flags. `runs`: what is started, `{python}` first, the last one trains. `words`: ours to where its own stands: `file:dotted.key` or `--flag`, or `{"to": ..., "as": {ours: its}}` where values are called differently. `knows`: where the words stand that it takes, by file or `--`. `needs`: words it must know. `folder`: `each` start has its own, or `one` for all.

    `apart`: why we do not start it, although it is known. Then it says nothing about how. `installs`: what `pip install` is told inside its folder on an empty Linux computer, one start of pip after the other. `also`: for a word of ours, the names it has in old settings files, the one that wins first."""

    name: str
    home: str
    licence: str
    systems: list[str]
    houses: list[House]
    bases: dict[str, Base]
    writes: dict[str, Any] = field(default_factory=dict)
    runs: list[dict[str, Any]] = field(default_factory=list)
    words: dict[str, Any] = field(default_factory=dict)
    reports: Reports = field(default_factory=Reports)
    knows: dict[str, Any] = field(default_factory=dict)
    needs: list[str] = field(default_factory=list)
    folder: Literal["each", "one"] = "each"
    stops: Stops | None = None
    goes_on: GoesOn | None = None
    fetch: dict[str, Any] | None = None
    installs: list[str] = field(default_factory=list)
    also: dict[str, list[str]] = field(default_factory=dict)
    tried: list[Tried] = field(default_factory=list)
    apart: Literal["", "holds_queue"] = ""
    place: str = ""

    def why_not(self, base: str) -> str:
        """The reason we do not start it for a base it knows, as the name of a trouble, or nothing."""
        return f"training_trainer_{self.apart}" if self.apart else f"training_base_{self.bases[base].cannot}" if self.bases[base].cannot else ""

    @property
    def settings(self) -> str:
        """The file a bare name belongs to: the last one that is written."""
        return next(reversed(self.writes), "")

    @property
    def ours(self) -> bool:
        # The pack may lie behind a link, and the keeper is started from where it really is.
        return bool(self.place) and Path(self.place).resolve().parent == HERE.resolve()


_OTHERWISE = {"with": "key"}
_PLAIN = {"str": str, "int": int, "float": (int, float), "bool": bool, "list": list, "dict": dict}


def fields_of(kind: type) -> dict[str, str]:
    """What may stand in this part of an about.json, each with its kind."""
    named = {ours: theirs for theirs, ours in _OTHERWISE.items()} if kind is GoesOn else {}
    return {named.get(part.name, part.name): str(part.type) for part in fields(kind) if part.name != "place"}


def _made(kind: type, given: Any, where: str) -> Any:
    if not isinstance(given, dict):
        raise Unfit(f"{where}: an object is needed")
    known = {part.name: part for part in fields(kind)}
    given = {_OTHERWISE.get(name, name) if kind is GoesOn else name: value for name, value in given.items()}
    if strange := set(given) - set(known) | ({"place"} & set(given)):
        raise Unfit(f"{where}: not known: {', '.join(sorted(strange))}")
    if lacking := [name for name, part in known.items() if name not in given and part.default is MISSING and part.default_factory is MISSING]:
        raise Unfit(f"{where}: missing: {', '.join(lacking)}")
    for name, value in given.items():
        wanted = str(known[name].type)
        if value is None and "None" in wanted:
            continue
        if wanted.startswith("Literal"):
            if value not in (choices := re.findall(r"['\"]([^'\"]*)['\"]", wanted)):
                raise Unfit(f"{where}.{name}: one of {', '.join(choices)}")
        elif (plain := _PLAIN.get(re.match(r"\w+", wanted)[0])) and (not isinstance(value, plain) or isinstance(value, bool) and plain is not bool):
            raise Unfit(f"{where}.{name}: {wanted} is needed")
    return kind(**given)


def parse(told: Any, place: str = "") -> About:
    if not isinstance(told, dict):
        raise Unfit("an object is needed")
    told = {**told}
    for name, kind in (("reports", Reports), ("stops", Stops), ("goes_on", GoesOn)):
        if told.get(name) is not None:
            told[name] = _made(kind, told[name], name)
    for name, kind in (("houses", House), ("tried", Tried)):
        if isinstance(told.get(name), list):
            told[name] = [_made(kind, one, f"{name} {number}") for number, one in enumerate(told[name], 1)]
    if isinstance(told.get("bases"), dict):
        told["bases"] = {name: _made(Base, base, f"bases.{name}") for name, base in told["bases"].items()}
    how = ("writes", "runs", "words", "reports")
    if wrong := [part for part in how if (part in told) == bool(told.get("apart"))]:
        raise Unfit(f"about: {'not with apart' if told.get('apart') else 'missing'}: {', '.join(wrong)}")
    about = _made(About, told, "about")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,60}", about.name):
        raise Unfit("name: letters, digits, dot, line")
    if strange := [file for file in about.writes if not re.fullmatch(r"[\w-]+\.(toml|json|yaml|csv|jsonl)", file)]:
        raise Unfit(f"writes: a plain name with toml, json, yaml, csv or jsonl is needed: {', '.join(strange)}")
    for number, run in enumerate(about.runs, 1):
        if not isinstance(run, dict) or set(run) != {"does", "words"} or run["does"] not in ("prepare", "train") or not isinstance(run["words"], list) or not all(isinstance(word, str) for word in run["words"]):
            raise Unfit(f'runs {number}: {{"does": "prepare" or "train", "words": [...]}} is needed')
        if run["words"][:1] != ["{python}"]:
            raise Unfit(f"runs {number}: the trainer's own Python comes first, written {{python}}")
    for base in about.bases.values():
        if not is_inside(base.program):
            raise Unfit(f"{base.program}: seen from the folder of the trainer, and inside it")
    if not about.apart and (not about.runs or about.runs[-1]["does"] != "train"):
        raise Unfit("runs: the last one trains")
    if about.stops and not re.match(r"\{(here|run)\}/[^.]*[\w.-]+$", about.stops.touch):
        raise Unfit("stops.touch: a file below {here} or {run}")
    return _placed(about, place)


def is_inside(path: str) -> bool:
    """Read the way Windows reads it, which knows more ways out."""
    return not PureWindowsPath(path).anchor and ".." not in PureWindowsPath(path).parts and not re.search(r"[{:]", path)


def _placed(about: About, place: str) -> About:
    object.__setattr__(about, "place", place)
    return about


@lru_cache(maxsize=64)
def _read(file: Path, changed: int) -> About:
    return parse(json.loads(file.read_text(encoding="utf-8")), str(file.parent))


def read(folder: Path | str) -> About:
    file = Path(folder) / "about.json"
    return _read(file, file.stat().st_mtime_ns)


def everyone(trainings: Path | None = None) -> dict[str, About]:
    """Ours, then those that were connected on this computer. `trainings` is the folder of all trainings."""
    found = {(about := read(file.parent)).name: about for file in sorted(HERE.glob("*/about.json"))}
    for file in sorted((trainings / CONNECTIONS).glob("*/about.json")) if trainings else ():
        try:
            # Its author may be anybody: it says what to start, never what to fetch.
            about = replace(read(file.parent), fetch=None)
        except (OSError, ValueError):
            continue
        found.setdefault(about.name, about)
    return found
