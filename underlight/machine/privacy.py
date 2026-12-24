from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import Any

# values taken from this package's own tables, never from the machine
_FIXED = {"id", "kind", "vendor", "found", "tag", "index_url", "os", "managed_by"}


class Redactor:
    def __init__(self, homes: list[Path], user: str, computer: str) -> None:
        self.homes = []
        for home in homes:
            parts = [re.escape(p) for p in re.split(r"[\\/]+", str(home)) if p]
            if len(parts) > 1:
                lead = r"[\\/]+" if str(home).startswith(("/", "\\")) else ""
                self.homes.append(re.compile(lead + r"[\\/]+".join(parts) + r"(?=$|[\\/\s\"'),;])", re.I))
        names = [(user, "<user>"), (computer, "<computer>")]
        names += [(Path(home).name, "<user>") for home in homes]
        self.names = []
        for name, label in names:
            if len(name) >= 2:
                pattern = re.escape(name)
                if len(name) < 4:
                    pattern = rf"(?<![A-Za-z0-9]){pattern}(?![A-Za-z0-9])"
                self.names.append((re.compile(pattern, re.I), label))

    def text(self, value: str) -> str:
        for home in self.homes:
            value = home.sub("~", value)
        if "\\" in value or "/" in value:
            value = re.sub(r"(?<=[\\/])Users([\\/])(?!Public\b|<user>)[^\\/]+", r"Users\1<user>", value, flags=re.I)
            value = re.sub(r"OneDrive - [^\\/]+", "OneDrive - <organisation>", value)
            value = re.sub(r"[^\\/\s@]+@[^\\/\s@]+\.[A-Za-z]{2,}", "<account>", value)
            value = re.sub(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", "<address>", value)
        for pattern, label in self.names:
            value = pattern.sub(label, value)
        return value

    def clean(self, value: Any) -> Any:
        """A copy of a result tree with every string redacted."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, tuple):
            return tuple(self.clean(v) for v in value)
        if dataclasses.is_dataclass(value):
            # a client's name is a product name; a card or user name is not treated differently
            fixed = _FIXED | ({"name"} if type(value).__name__ == "Client" else set())
            return dataclasses.replace(
                value,
                **{f.name: self.clean(getattr(value, f.name)) for f in dataclasses.fields(value) if f.name not in fixed},
            )
        return value
