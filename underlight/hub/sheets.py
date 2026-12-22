from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from . import events
from .call import Call
from .places import write
from .troubles import Trouble

State = Literal["waiting", "drawing", "done", "failed", "stopped"]
_LETTERS = "bcdfghjkmnpqrstvwxz23456789"
_lock = threading.RLock()


@dataclass(frozen=True)
class Version:
    """One picture on a sheet. `idea` is what the person said; `prompt` is what the model read, and `written_by` wrote it."""

    id: str
    card: str
    choice: str
    idea: str = ""
    prompt: str = ""
    written_by: str = ""
    added: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    touched: tuple[str, ...] = ()
    source: str = ""
    state: State = "waiting"
    picture: str = ""
    width: int = 0
    height: int = 0
    seconds: float = 0
    trouble: dict[str, Any] | None = None
    made_at: str = ""


@dataclass(frozen=True)
class Sheet:
    id: str
    title: str
    now: str = ""
    versions: tuple[Version, ...] = ()
    note: str = ""
    made_at: str = ""
    changed_at: str = ""

    def version(self, wanted: str = "") -> Version:
        for version in self.versions:
            if version.id == (wanted or self.now):
                return version
        raise Trouble("unknown_version", sheet=self.id, given=wanted, known=", ".join(v.id for v in self.versions))

    def told(self) -> dict[str, Any]:
        return asdict(self)


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new(call: Call, title: str) -> Sheet:
    folder = _folder(call)
    while (folder / f"{(code := ''.join(secrets.choice(_LETTERS) for _ in range(4)))}.json").exists():
        pass
    return _keep(call, Sheet(id=code, title=title.strip()[:80], made_at=stamp()))


def read(call: Call, sheet: str = "") -> Sheet:
    """The sheet with this id, or the one last worked on."""
    if not sheet:
        found = recent(call, 1)
        if not found:
            raise Trouble("desk_is_empty")
        return found[0]
    path = _folder(call) / f"{sheet}.json"
    if not sheet.isalnum() or not path.is_file():
        raise Trouble("unknown_sheet", given=sheet, known=", ".join(s.id for s in recent(call, 5)))
    return _open(path)


def recent(call: Call, limit: int = 50) -> list[Sheet]:
    paths = sorted(_folder(call).glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [_open(path) for path in paths[:limit]]


def add(call: Call, sheet: str, **known: Any) -> Version:
    with _lock:
        paper = read(call, sheet)
        version = Version(id=f"v{len(paper.versions) + 1}", made_at=stamp(), **known)
        _keep(call, replace(paper, versions=(*paper.versions, version), now=version.id))
        return version


def change(call: Call, sheet: str, version: str, **known: Any) -> Version:
    with _lock:
        paper = read(call, sheet)
        changed = replace(paper.version(version), **known)
        _keep(call, replace(paper, versions=tuple(changed if v.id == version else v for v in paper.versions)))
        return changed


def update(call: Call, sheet: str, turn: Callable[[Sheet], Sheet]) -> Sheet:
    with _lock:
        return _keep(call, turn(read(call, sheet)))


def _folder(call: Call) -> Path:
    folder = call.places.data / "sheets"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _open(path: Path) -> Sheet:
    data = json.loads(path.read_text(encoding="utf-8"))
    versions = tuple(Version(**{**v, "touched": tuple(v["touched"])}) for v in data.pop("versions"))
    return Sheet(**data, versions=versions)


def _keep(call: Call, sheet: Sheet) -> Sheet:
    sheet = replace(sheet, changed_at=stamp())
    write(_folder(call) / f"{sheet.id}.json", json.dumps(sheet.told(), ensure_ascii=False, indent=1))
    events.tell("sheet", sheet=sheet.told())
    return sheet
