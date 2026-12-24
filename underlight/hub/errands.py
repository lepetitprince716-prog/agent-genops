"""What the person wants from their own AI, laid on the desk by one press on the page. An AI comes and takes it; nothing is sent anywhere from here."""
from __future__ import annotations

import json
import logging
import secrets
import threading
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from . import events, guests, places
from .call import Call
from .handed import Handed
from .sheets import stamp
from .troubles import Trouble

Kind = Literal["imagine", "tune", "mend"]
OPEN = ("waiting", "taken")
_KEPT = 20
_OLD = 3600
"""Seconds after which nobody wants to be surprised by an answer any more."""
_TOLD = ("id", "kind", "sheet", "state", "who", "idea", "number", "why", "version", "made_at", "taken_at")
log = logging.getLogger("underlight")
words = Handed("desk")
"""Knows how an errand is said to the one who takes it."""
_lock = threading.RLock()
_laid: dict[str, Errand] = {}


@dataclass(frozen=True)
class Errand:
    """`lay` is the version on top when the person pressed, `sees` what the page said went wrong, with its buttons. `beside` is the program whose window shows the page.
    `chat` took it. `version` and `why` are what came. `refused`: whoever answered after it was taken back has heard so."""

    id: str
    kind: Kind
    sheet: str = ""
    idea: str = ""
    number: int = 0
    card: str = ""
    model: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    lay: str = ""
    sees: dict[str, Any] = field(default_factory=dict)
    beside: str = ""
    state: Literal["waiting", "taken", "done", "withdrawn"] = "waiting"
    who: str = ""
    chat: str = ""
    why: str = ""
    version: str = ""
    made_at: str = ""
    taken_at: str = ""
    refused: bool = False

    def told(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in _TOLD}


def lay(call: Call, kind: Kind, sheet: str, **wanted: Any) -> Errand:
    """One a sheet. A second press replaces the first while nobody has taken it."""
    with _lock:
        known = next((one for one in still_open() if one.sheet == sheet), None)
        if known and known.state == "taken":
            _set(call, replace(known, state="withdrawn"))
        id = known.id if known and known.state == "waiting" else f"a-{secrets.token_hex(3)}"
        return _set(call, Errand(id=id, kind=kind, sheet=sheet, made_at=stamp(), **wanted))


def read(id: str) -> Errand:
    if id not in _laid:
        raise Trouble("unknown_ask", given=id)
    return _laid[id]


def still_open() -> list[Errand]:
    return [one for one in _laid.values() if one.state in OPEN]


def waiting(call: Call) -> list[Errand]:
    """Those nobody has taken, the oldest first."""
    with _lock:
        for one in [one for one in _laid.values() if one.state == "waiting" and _age(one) > _OLD]:
            _set(call, replace(one, state="withdrawn"))
        return [one for one in _laid.values() if one.state == "waiting"]


def next_for(call: Call, chat: str, sheet: str | None = None) -> Errand | None:
    """The one this chat may take. Exactly one listener gets each, and what waits for one that is busy waits on; a chat that asks without listening gets what nobody is there for."""
    for one in waiting(call):
        if sheet is not None and one.sheet != sheet:
            continue
        hears = guests.who_hears(one.sheet, one.beside)
        if hears is None or hears.chat == chat:
            return one
    return None


def take(call: Call, id: str, chat: str, who: str) -> Errand:
    with _lock:
        known = read(id)
        if known.state != "waiting":
            raise Trouble("ask_is_taken")
        for old in [one for one in _laid.values() if one.state == "withdrawn" and chat and one.chat == chat and not one.refused]:
            _laid[old.id] = replace(old, refused=True)
        guests.works_on(chat, known.sheet)
        return _set(call, replace(known, state="taken", chat=chat, who=who, taken_at=stamp()))


def lay_back(call: Call, id: str) -> None:
    """Whoever took it went away before they had heard it."""
    with _lock:
        if (known := read(id)).state == "taken":
            _set(call, replace(known, state="waiting", chat="", who="", taken_at=""))


def withdraw(call: Call, id: str) -> Errand:
    with _lock:
        known = read(id)
        return _set(call, replace(known, state="withdrawn")) if known.state in OPEN else known


def came(call: Call, sheet: str, version: str, why: str = "", who: str = "") -> None:
    """An answer of an AI lies on this sheet, whichever way it came."""
    with _lock:
        for one in [one for one in still_open() if sheet and one.sheet == sheet]:
            _set(call, replace(one, state="done", version=version, why=why, who=one.who or who))
            guests.calls(one.chat)


def goes_on(call: Call, chat: str) -> None:
    """A chat that listens again has done with what it took."""
    with _lock:
        for one in [one for one in still_open() if one.state == "taken" and chat and one.chat == chat]:
            _set(call, replace(one, state="done"))


def still_wanted(call: Call, sheet: str, chat: str, id: str = "") -> None:
    """Told once to an AI that answers what the person took back meanwhile. If they want it after all, the same call goes through."""
    with _lock:
        gone = [one for one in _laid.values() if one.state == "withdrawn" and not one.refused and (one.id == id if id else one.taken_at and one.sheet == sheet and chat in ("", one.chat))]
        for one in gone:
            _laid[one.id] = replace(one, refused=True)
    if gone:
        _keep(call)
        raise Trouble("ask_taken_back")


def bring_back(call: Call) -> None:
    """At the start of ComfyUI."""
    try:
        known = {field.name for field in fields(Errand)}
        for told in places.read(_file(call)):
            _laid.setdefault(told["id"], Errand(**{name: value for name, value in told.items() if name in known}))
    except (OSError, ValueError, TypeError, KeyError):
        return


def _age(one: Errand) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(one.made_at)).total_seconds()


def _set(call: Call, errand: Errand) -> Errand:
    with _lock:
        _laid.pop(errand.id, None)
        _laid[errand.id] = errand
        for old in [one.id for one in _laid.values() if one.state not in OPEN][:-_KEPT]:
            del _laid[old]
        _keep(call)
    events.tell("ask", ask=errand.told())
    return errand


def _keep(call: Call) -> None:
    try:
        places.write(_file(call), json.dumps([asdict(one) for one in _laid.values()], ensure_ascii=False))
    except OSError:
        log.exception("what the person asked for could not be written down")


def _file(call: Call) -> Path:
    return call.places.data / "errands.json"
