from __future__ import annotations

import math
import secrets
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from functools import lru_cache, reduce
from pathlib import Path
from types import UnionType
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from ..hub import Call, Repair, Trouble
from .files import alone, is_held, read_json, write_json

_LETTERS = "bcdfghjkmnpqrstvwxz23456789"
Aim = Literal["style", "character"]
RunState = Literal["starting", "training", "paused", "waiting", "done", "failed"]
TRY = Path("run/try")
Stage = Literal["check", "describe", "train", "compare", "keep", "kept"]


@dataclass(frozen=True)
class Picture:
    """A copy made for training. `source` is where it came from and never leaves this computer.

    `repeats` is how often it is looked at for every look at one that counts once. `words` is what the model reads, `means` the same in the person's language, `wish` a correction in that language that an AI has not taken up yet.
    """

    number: int
    file: str
    source: str
    width: int
    height: int
    changes: tuple[str, ...] = ()
    kept: bool = True
    words: str = ""
    written_by: str = ""
    means: str = ""
    wish: str = ""
    repeats: int = 1


@dataclass(frozen=True)
class Version:
    """`name` is what the person's own file was called, for one that was trained elsewhere. `epoch`: which look at all pictures it was kept after, where only that is known."""

    id: str
    step: int
    file: str
    name: str = ""
    epoch: int = 0


@dataclass(frozen=True)
class Sample:
    """What the model drew on the way, always from the same words and the same seed."""

    step: int
    file: str


@dataclass(frozen=True)
class Run:
    """`part` counts the trainer's starts: every pause ends one part and going on begins the next.

    `eased` is what was given up, in our words, because the memory of the card did not do, `rung` how far down the recipe's ladder that went.
    `lost` are steps that have to be done again because the trainer could not save when it was ended. `mib` is the most it held on the card.
    `failed_at` is the step it last failed at: twice at the same one, and going on helps nobody.
    """

    total: int
    save_every: int
    card_gb: int
    state: RunState = "starting"
    part: int = 0
    step: int = 0
    resume: str = ""
    resume_step: int = 0
    versions: tuple[Version, ...] = ()
    samples: tuple[Sample, ...] = ()
    seconds_per_step: float = 0
    loss: float = 0
    card: str = ""
    rehearsal: bool = False
    why: str = ""
    who: str = ""
    trouble: dict[str, Any] | None = None
    eased: tuple[dict[str, Any], ...] = ()
    rung: int = 0
    lost: int = 0
    mib: int = 0
    failed_at: int = -1

    @property
    def learnt(self) -> bool:
        """Something was kept that belongs to this trainer and these values, so that both stay as they are."""
        return bool(self.versions or self.resume)


@dataclass(frozen=True)
class Comparison:
    """`columns` are without the style and with some versions of it, `rows` are ideas. `cells` hold files by "row/column".

    `answers` are the person's: which columns look like their pictures, by row. A row without any is an answer too.
    """

    columns: tuple[dict[str, Any], ...]
    rows: tuple[dict[str, Any], ...]
    cells: dict[str, str] = field(default_factory=dict)
    answers: dict[str, list[str]] = field(default_factory=dict)

    @property
    def missing(self) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Row by row: the person can judge the first idea while the others are still being drawn."""
        return [(row, column) for row in self.rows for column in self.columns if f"{row['id']}/{column['id']}" not in self.cells]

    @property
    def answered(self) -> bool:
        return all(row["id"] in self.answers for row in self.rows)

    def votes(self) -> dict[str, int]:
        return {column["id"]: sum(column["id"] in answer for answer in self.answers.values()) for column in self.columns if column["version"]}


@dataclass(frozen=True)
class Training:
    """`may_be_seen`: whether an AI outside this computer may look at the pictures, None until the person was asked.

    `values` are the person's own, in our words, over those of the recipe. `hands`: the trainer they took and the folder it lies in, None for the best one.
    `turned`: which of the values the person turned with their own hand.
    `tried` is what a try of a few steps found with these values and these hands.
    `shared` is what all pictures have in common, `shared_means` the same in the person's language: it stays out of the descriptions and so becomes the style.
    """

    id: str
    name: str
    aim: Aim
    recipe: dict[str, Any]
    trigger: str
    pictures: tuple[Picture, ...] = ()
    refused: tuple[dict[str, str], ...] = ()
    looked_over: bool = False
    may_be_seen: bool | None = None
    shared: str = ""
    shared_means: str = ""
    run: Run | None = None
    comparison: Comparison | None = None
    strengths: Comparison | None = None
    chosen: str = ""
    kept: dict[str, Any] | None = None
    values: dict[str, Any] = field(default_factory=dict)
    turned: tuple[str, ...] = ()
    hands: dict[str, str] | None = None
    tried: dict[str, Any] | None = None
    made_at: str = ""
    changed_at: str = ""

    @property
    def kept_pictures(self) -> tuple[Picture, ...]:
        return tuple(picture for picture in self.pictures if picture.kept)

    def turns(self, picture: Picture) -> int:
        """How often this one is looked at in one look at all. Only what differs between pictures counts."""
        return picture.repeats // self.repeats

    @property
    def repeats(self) -> int:
        """How often even the pictures that count least were looked at in one look of an earlier training."""
        return max(1, math.gcd(*(kept.repeats for kept in self.kept_pictures)))

    @property
    def a_look(self) -> int:
        """How many pictures one look at all of them takes, at least 1."""
        return max(1, sum(map(self.turns, self.kept_pictures)))

    @property
    def stage(self) -> Stage:
        if not self.looked_over:
            return "check"
        if any(not picture.words for picture in self.kept_pictures):
            return "describe"
        if self.run is None or self.run.state != "done":
            return "train"
        if self.kept:
            return "kept"
        return "keep" if self.comparison and self.comparison.answered else "compare"

    def picture(self, number: int) -> Picture:
        for picture in self.pictures:
            if picture.number == number:
                return picture
        raise Trouble("training_no_such_picture", given=number, count=len(self.pictures))

    def version(self, wanted: str) -> Version:
        versions = self.run.versions if self.run else ()
        for version in versions:
            if version.id == wanted:
                return version
        raise Trouble("training_no_such_version", given=wanted, known=", ".join(v.id for v in versions) or "-")


def home(call: Call) -> Path:
    return call.places.data / "training"


def folder(call: Call, training: str) -> Path:
    return home(call) / training


def page(call: Call, training: str) -> dict[str, str]:
    """Where the person can watch and take part, while ComfyUI runs."""
    return {"page": f"{call.comfy.url}/underlight/training/#{training}"} if call.comfy and call.door != "page" else {}


def new(call: Call, name: str, aim: Aim, recipe: dict[str, Any], trigger: str) -> Training:
    while (folder(call, code := "".join(secrets.choice(_LETTERS) for _ in range(4)))).exists():
        pass
    training = Training(code, name.strip()[:60], aim, recipe, trigger, made_at=_now())
    save(folder(call, code), training)
    return training


def read(call: Call, training: str = "") -> Training:
    """The one with this id, or the one last worked on."""
    if not training:
        found = recent(call)
        if not found:
            raise Trouble("training_none_yet", Repair("train_pictures"))
        return found[0]
    if not training.isalnum() or not (folder(call, training) / "job.json").is_file():
        raise Trouble("training_unknown", given=training, known=", ".join(t.name if call.door == "page" else f"{t.id} ({t.name})" for t in recent(call)[:5]) or "-")
    return load(folder(call, training))


def recent(call: Call) -> list[Training]:
    return every(call)[0]


def every(call: Call) -> tuple[list[Training], list[Trouble]]:
    """The newest first, and what is wrong with the records that cannot be read. Those stay on disk as they are."""
    jobs, damaged = [], []
    for path in sorted(home(call).glob("*/job.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            jobs.append(load(path.parent))
        except Trouble as trouble:
            damaged.append(trouble)
    return jobs, damaged


def found(place: Path) -> Training | None:
    """For a record beside the one in hand: a damaged one counts as none."""
    try:
        return load(place) if (place / "job.json").is_file() else None
    except Trouble:
        return None


def load(place: Path) -> Training:
    training = _read(place)
    if _going(training) and not is_held(place / "keeper.lock"):
        training = _read(place)  # the keeper may have finished between the first reading and the lock
        if _going(training):
            training = replace(training, run=replace(training.run, state="paused", why="cut_off"))
    return training


def _going(training: Training) -> bool:
    return training.run is not None and training.run.state in ("starting", "training", "waiting")


def change(place: Path, turn: Callable[[Training], Training]) -> Training:
    with alone(place / "job.lock"):
        return save(place, turn(load(place)))


def change_run(place: Path, **known: Any) -> Training:
    return change(place, lambda training: replace(training, run=replace(training.run, **known)))


def save(place: Path, training: Training) -> Training:
    training = replace(training, changed_at=_now())
    write_json(place / "job.json", asdict(training))
    return training


def _read(place: Path) -> Training:
    try:
        return _of(read_json(place / "job.json"))
    except (AttributeError, KeyError, TypeError, ValueError):
        raise Trouble("training_damaged", folder=str(place)) from None


def _of(data: dict[str, Any]) -> Training:
    pictures = tuple(_made(Picture, p, changes=tuple(p["changes"])) for p in data["pictures"])
    run = data["run"]
    if run:
        run = _made(Run, run, versions=tuple(_made(Version, v) for v in run["versions"]), samples=tuple(_made(Sample, s) for s in run.get("samples", ())), eased=tuple(run.get("eased", ())))
    sheets = {name: sheet and _made(Comparison, sheet, columns=tuple(sheet["columns"]), rows=tuple(sheet["rows"]))
              for name in ("comparison", "strengths") for sheet in [data[name]]}
    return _made(Training, data, refused=tuple(data["refused"]), pictures=pictures, run=run, **sheets)


def _made(kind: type, data: dict[str, Any], **inner: Any) -> Any:
    """Fields that a later version of this pack added are left out. A value of another sort than the field holds is refused."""
    made = kind(**{**{name: value for name, value in data.items() if name in kind.__dataclass_fields__}, **inner})
    for name, sorts in _sorts(kind).items():
        if not isinstance(getattr(made, name), sorts):
            raise ValueError(f"{kind.__name__}.{name}")
    return made


@lru_cache(maxsize=None)
def _sorts(kind: type) -> dict[str, tuple[type, ...]]:
    return {name: _sort(hint) for name, hint in get_type_hints(kind).items()}


def _sort(hint: Any) -> tuple[type, ...]:
    origin = get_origin(hint)
    if origin is Literal:
        return (str,)
    if origin in (Union, UnionType):
        return tuple(sort for one in get_args(hint) for sort in _sort(one))
    plain = origin or hint
    # JSON has no tuples, and a trainer's count of steps or seconds may come either way.
    return (list, tuple) if plain is tuple else (int, float) if plain in (int, float) else (plain,)


def given_up(eased: tuple[dict[str, Any], ...]) -> dict[str, Any] | None:
    """What was changed because the memory did not do, as one text that whoever shows it says in their language."""
    last = {name: value for change in eased for name, value in change.items() if name != "gather"}
    parts = [{"text": f"training.eased.{name}", "value": value} for name, value in last.items()]
    return reduce(lambda first, then: {"text": "training.eased.both", "first": first, "then": then}, parts) if parts else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
