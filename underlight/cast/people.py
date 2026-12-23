"""Who the person draws again and again: a name, a picture, and what marks them."""
from __future__ import annotations

import json
import re
import secrets
import shutil
import threading
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from ..hub import Call, Repair, Trouble, events, places

LONGEST_NAME = 24
_SQUARE = r"\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af"
_lock = threading.Lock()


@dataclass(frozen=True)
class Person:
    """`picture` lies in ComfyUI's input folder, so that its own loader and a saved graph find it. `signs` are the small things that make them who they are, in English."""

    id: str
    name: str
    picture: str
    signs: str = ""


def known(call: Call) -> list[Person]:
    """The one who was named last stands first."""
    try:
        found = places.read(_file(call))
    except (OSError, ValueError):
        return []
    return [Person(**{key: str(one.get(key, "")) for key in Person.__dataclass_fields__}) for one in found.get("people", [])]


def by_name(call: Call, name: str) -> Person | None:
    wanted = name.strip().casefold()
    return next((one for one in known(call) if wanted in (one.name.casefold(), one.id)), None)


def named_in(people: Iterable[Person], words: str, exactly: bool = False) -> list[Person]:
    """Those whose names stand in these words, in the order they come. `exactly` also wants large and small letters as they were given: nobody named Rose is meant by a rose."""
    found = [(at.start(), one) for one in people if (at := _pattern(one.name, exactly).search(words))]
    return [one for _, one in sorted(found, key=lambda pair: pair[0])]


def keep(call: Call, name: str, picture: Path, signs: str = "", id: str = "") -> Person:
    """Under a new name, or under the one somebody has already: then the new picture counts from now on."""
    name = plain_name(name)
    with _lock:
        people = known(call)
        old = next((one for one in people if one.id == id), None) or next((one for one in people if one.name.casefold() == name.casefold()), None)
        if any(one.name.casefold() == name.casefold() and one != old for one in people):
            raise Trouble("name_taken", name=name)
        one = Person(old.id if old else secrets.token_hex(4), name, _copied(call, picture), signs.strip() or (old.signs if old else ""))
        _write(call, [one, *(other for other in people if other.id != one.id)])
    return one


def rename(call: Call, person: Person, name: str = "", signs: str | None = None) -> Person:
    name = plain_name(name) if name else person.name
    with _lock:
        people = known(call)
        if any(one.name.casefold() == name.casefold() and one.id != person.id for one in people):
            raise Trouble("name_taken", name=name)
        now = replace(person, name=name, signs=person.signs if signs is None else signs.strip())
        _write(call, [now if one.id == person.id else one for one in people])
    return now


def let_go(call: Call, person: Person) -> None:
    """Off the desk. The picture stays where it is: older sheets were drawn with it."""
    with _lock:
        _write(call, [one for one in known(call) if one.id != person.id])


def plain_name(name: str) -> str:
    name = " ".join(re.sub(r'["\'`<>{}\[\]()/\\|:;*_#,.!?，。、：；！？「」『』“”]', " ", name).split())
    if not name or len(name) > LONGEST_NAME:
        raise Trouble("name_of_nobody", Repair("list_cast"), most=LONGEST_NAME)
    return name


def _pattern(name: str, exactly: bool) -> re.Pattern[str]:
    edge = (r"(?<![^\W\d_" + _SQUARE + "])", r"(?![^\W\d_" + _SQUARE + "])") if re.search(r"[^\W\d_" + _SQUARE + "]", name) else ("", "")
    return re.compile(edge[0] + re.escape(name) + edge[1], 0 if exactly else re.IGNORECASE)


def _copied(call: Call, picture: Path) -> str:
    folder = call.places.input / "underlight" / "cast"
    if picture.resolve().parent == folder.resolve():
        return f"underlight/cast/{picture.name}"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(6)}{picture.suffix.lower()}"
    shutil.copyfile(picture, folder / name)
    return f"underlight/cast/{name}"


def _write(call: Call, people: list[Person]) -> None:
    places.write(_file(call), json.dumps({"people": [asdict(one) for one in people]}, ensure_ascii=False, indent=1))
    events.tell("cast")


def _file(call: Call) -> Path:
    return call.places.data / "cast.json"
