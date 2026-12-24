from __future__ import annotations

import errno
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import texts

_LONGEST = 300
"""Signs of what somebody gave that a sentence still holds."""


@dataclass(frozen=True)
class Repair:
    do: str
    given: dict[str, Any] = field(default_factory=dict)


class Trouble(Exception):
    """Something the person or their AI can act on. `code` names it, `facts` fill its text, `repairs` are operations that fix it."""

    def __init__(self, code: str, *repairs: Repair, **facts: Any) -> None:
        if isinstance(given := facts.get("given"), str) and len(given) > _LONGEST:
            facts["given"] = f"{given[:_LONGEST]}…"
        super().__init__(code, facts)
        self.code, self.repairs, self.facts, self.said = code, repairs, facts, ""
        self.beside: tuple[str, ...] = ()
        """Sentences for whoever asked just now. They are not part of what happened, so nobody writes them down."""

    @classmethod
    def again(cls, told: dict[str, Any]) -> Trouble:
        """A trouble that was written down earlier, raised once more."""
        known = cls(told["code"], *(Repair(r["do"], r["with"]) for r in told["repairs"]), **told["facts"])
        known.said = told.get("say", "")
        return known

    @classmethod
    def of_the_disk(cls, error: Exception) -> Trouble | None:
        """What the person can do something about: a full drive, or a file that cannot be written."""
        if isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT):
            return cls("drive_full")
        if isinstance(error, OSError) and error.errno in (errno.EACCES, errno.EPERM, errno.EROFS) and error.filename:
            path = Path(error.filename)
            return cls("file_held", file=path.name, folder=str(path.parent))
        return None

    def told(self, language: str) -> dict[str, Any]:
        from . import operations

        if self.said and not texts.has(f"trouble.{self.code}"):  # it happened to an add-on that is switched off now
            return {"code": self.code, "facts": self.facts, "say": self.said, **({"beside": [*self.beside]} if self.beside else {}), "repairs": []}
        return {
            "code": self.code,
            "facts": self.facts,
            "say": texts.say(language, f"trouble.{self.code}", **self.facts),
            # For whoever wants to know it exactly: the words of a program, a file, a path. The sentence itself does without.
            **({"details": texts.say(language, exact, **self.facts)} if texts.has(exact := f"trouble.{self.code}.details") and self.facts.get("command") != "" else {}),
            **({"beside": [*self.beside]} if self.beside else {}),
            "repairs": [
                {"do": repair.do, "with": repair.given, "say": texts.say(language, f"trouble.{self.code}.{repair.do}", **self.facts)}
                for repair in self.repairs if operations.here(repair.do, repair.given)
            ],
        }
