"""Who is in the picture: from a name in the sentence, from what somebody laid down, or from what lies on the table."""
from __future__ import annotations

import hashlib
import re
import shutil
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..cards import Taken, drawing, holding, kind, loadable, on_top, shelf
from ..hub import Answer, Call, Next, Repair, Trouble, sheets
from . import people

CARD = "same_person"
MOST = 3
"""Pictures this model still tells apart."""
_ONE = (
    "Image {number} shows {who}: the very same being again, with the same body, head and face, the same hair and haircut where there is hair, "
    "and the same clothes and things in the same colours, left and right as they are there{signs}, except where the sentence above says otherwise."
)
_REST = "Pose, place, light and framing are new. The whole picture is made in the same medium and manner as image 1."
_ONCE, _APART = "{who} is there only once.", "Each of them is there only once, and nobody wears what belongs to another."
_LINE = re.compile(r"^Image (\d) shows (.*?): .*$", re.MULTILINE)
_LAST = re.compile(rf"^.*{re.escape(_REST)}\s*$", re.MULTILINE)
_NOBODY = "who is meant"


@dataclass(frozen=True)
class Member:
    """One of those in the picture. `picture` is named the way ComfyUI's loader names it; `source` is the version it lies on, if it does."""

    picture: str
    name: str = ""
    signs: str = ""
    source: str = ""

    def kept(self) -> dict[str, str]:
        return {"picture": self.picture, **({"name": self.name} if self.name else {})}


def read(call: Call, paper: sheets.Sheet | None, given: Any) -> list[Member]:
    """What stands in the settings: names, sheets such as `abcd/v2`, files, or what an older version of this card kept. One is as good as a list."""
    given = [given] if isinstance(given, (str, dict)) else [*(given or [])]
    found = [*dict.fromkeys(_one(call, paper, one) for one in given)]
    if len(found) > MOST:
        raise Trouble("too_many_people", most=MOST)
    return found


def _one(call: Call, paper: sheets.Sheet | None, given: Any) -> Member:
    if isinstance(given, dict):
        kept = str(given.get("picture", ""))
        person = next((one for one in people.known(call) if one.picture == kept), None)
        return Member(_there(call, kept), person.name if person else str(given.get("name", "")), person.signs if person else "", _made_on(call, paper, kept))
    said = str(given).strip().strip('"')
    if person := people.by_name(call, said):
        return Member(_there(call, person.picture), person.name, person.signs)
    sheet, _, version = said.partition("/")
    if re.fullmatch(r"v\d+", said) and paper:
        return Member(loadable(call, paper.id, said), source=said)
    if re.fullmatch(r"[a-z0-9]{4}", sheet) and (not version or re.fullmatch(r"v\d+", version)):
        its = sheets.read(call, sheet)
        chosen = its.version(version) if version else on_top(its)
        return Member(loadable(call, its.id, chosen.id), source=chosen.id if paper and paper.id == its.id else "")
    return Member(_brought(call, said))


def _there(call: Call, picture: str) -> str:
    if not file_of(call, picture).is_file():
        raise Trouble("person_gone", Repair("list_cast"), given=picture.rsplit("/", 1)[-1])
    return picture


def file_of(call: Call, picture: str) -> Path:
    from_output = picture.endswith(" [output]")
    folder = (call.places.output if from_output else call.places.input).resolve()
    path = (folder / picture.removesuffix(" [output]").removesuffix(" [input]")).resolve()
    if not path.is_relative_to(folder):
        raise Trouble("nobody_there", Repair("list_cast"), given=picture)
    return path


def _brought(call: Call, given: str) -> str:
    """A file from outside is copied, so that the sheet still opens when it has moved. The page only names what was laid into the input folder."""
    folder = call.places.input.resolve()
    path = (folder / given.removesuffix(" [input]")).resolve() if not given.endswith(" [output]") else file_of(call, given)
    if given.endswith(" [output]") and path.is_file():
        return given
    if not path.is_file() or call.door == "page" and not path.is_relative_to(folder):
        raise Trouble("nobody_there", Repair("list_cast"), given=given)
    from PIL import Image

    try:
        with Image.open(path) as opened:
            opened.verify()
    except (OSError, ValueError, SyntaxError):
        raise Trouble("not_a_picture", given=path.name) from None
    if path.is_relative_to(folder):
        return path.relative_to(folder).as_posix()
    kept = folder / "underlight" / "cast" / f"{hashlib.sha256(path.read_bytes()).hexdigest()[:12]}{path.suffix.lower()}"
    kept.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, kept)
    return kept.relative_to(folder).as_posix()


def _made_on(call: Call, paper: sheets.Sheet | None, picture: str) -> str:
    if not paper or not picture.endswith(" [output]"):
        return ""
    file = picture.removesuffix(" [output]")
    return next((version.id for version in paper.versions if version.picture == file), "")


def told(cast: Sequence[Member]) -> str:
    """What the model has to know about its pictures. A line for each, so that one that somebody rewrote is known again."""
    lines = [_ONE.format(number=number, who=one.name or _NOBODY, signs=f" ({one.signs})" if one.signs else "") for number, one in enumerate(cast, 1)]
    once = _APART if len(cast) > 1 else _ONCE.format(who=cast[0].name or "That one")
    return "\n".join([*lines, f"{once} {_REST}"])


def with_told(words: str, cast: Sequence[Member]) -> str:
    """The words with those lines below them. A line about the same person in the same picture stays as somebody wrote it."""
    written = {(int(at[1]), at[2]): at[0] for at in _LINE.finditer(words)}
    scene = "\n".join(line for line in _LAST.sub("", _LINE.sub("", words)).splitlines() if line.strip())
    lines = told(cast).splitlines()
    for number, one in enumerate(cast, 1):
        lines[number - 1] = written.get((number, one.name or _NOBODY), lines[number - 1])
    return "\n".join([scene, *lines])


@shelf.kind(takes="cast")
class Casting(shelf.Card):
    """The card draws somebody again. Its words name them, or they are laid beside the words."""

    def needs_sheet(self, call: Call, given: dict[str, Any]) -> bool:
        return not given["settings"].get("cast") and not self._named(call, given)

    def _named(self, call: Call, given: dict[str, Any]) -> list[people.Person]:
        return people.named_in(people.known(call), f"{given.get('idea', '')}\n{given.get('prompt', '')}")

    def _cast(self, call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> list[Member]:
        before = holding.before(paper, self) if paper else None
        for wanted in (given["settings"].get("cast"), [one.name for one in self._named(call, given)][:MOST], before.drew.get("cast") if before and before.on_top else None):
            if wanted:
                return read(call, paper, wanted)
        version = on_top(paper)
        return [Member(loadable(call, paper.id, version.id), source=version.id)]

    def draw(self, call: Call, given: dict[str, Any], held: Iterable[str] | None) -> Answer | None:
        """An AI that writes for somebody hears first who is in which picture."""
        if call.door == "page" or given["prompt"] or not given["idea"]:
            return None
        paper = sheets.read(call, given["sheet"]) if given["sheet"] or self.needs_sheet(call, given) else None
        cast = self._cast(call, paper, given)
        choice = drawing.chosen_for(call, self, given, holding.before(paper, self) if paper else None)
        asked = {name: value for name, value in given.items() if value and name not in ("added", "written_by")}
        settings = {**given["settings"], "cast": [one.name or one.picture for one in cast]}
        return Answer(
            {"drawn": False, "in_the_picture": [{"image": number, "name": one.name or "nobody named them yet", **({"signs": one.signs} if one.signs else {})} for number, one in enumerate(cast, 1)], "writing": choice.advice},
            Next("make", {**asked, "card": self.id, "model": choice.id, "settings": settings, "prompt": "..."}, call.say("cast.next.write")),
        )

    def asked(self, call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
        """Whoever wrote the words, the model hears below them who is who. Without new words the ones on the sheet stay as they are."""
        cast = self._cast(call, paper, given)
        words = given["prompt"] or given["idea"]
        prompt = with_told(words, cast) if words else ""
        return {**given, "prompt": prompt, "settings": {**given["settings"], "cast": [one.kept() for one in cast]}}


def _back(found: dict[str, Any]) -> list[dict[str, str]] | None:
    names = [name.strip() for name in str(found.get("names") or "").split(",")]
    files = [(number, found.get(f"figure_{number}")) for number in range(1, MOST + 1)]
    return [Member(file, names[number - 1] if number <= len(names) else "").kept() for number, file in files if file] or None


@kind("cast", back=_back, anywhere=True)
def _taken(call: Call, paper: sheets.Sheet | None, name: str, given: Any) -> Taken:
    cast = read(call, paper, given)
    if not cast:
        raise Trouble("nobody_there", Repair("list_cast"), given="")
    files = {f"figure_{number}": cast[number - 1].picture if number <= len(cast) else "" for number in range(1, MOST + 1)}
    files["names"] = ", ".join(one.name for one in cast) if any(one.name for one in cast) else ""
    return Taken({name: [one.kept() for one in cast]}, files, next((one.source for one in cast if one.source), ""))


@shelf.named
def _means(call: Call, words: str) -> str:
    """A name written as it was given is enough, whoever writes it."""
    return CARD if people.named_in(people.known(call), words, exactly=True) else ""
