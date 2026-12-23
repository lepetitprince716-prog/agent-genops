"""Put a newer version in the place of a file on the list, there and in every graph that names it:
`python -m underlight.models.exchange moss-turbo-int8 facts.json`, where facts.json holds the new `name`, `bytes`, `sha256` and `sources`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .check import errors
from .model_list import LIST

CARDS = Path(__file__).parents[1] / "cards"
FACTS = {"name", "bytes", "sha256", "sources"}


def graphs() -> list[Path]:
    return sorted([*CARDS.glob("*/graphs/*.json"), CARDS / "captured" / "sent_by_the_editor.json"])


def exchanged(file: str, facts: dict[str, Any]) -> dict[Path, str]:
    """Every place that changes, with its new text. Nothing is written."""
    data = json.loads(LIST.read_text(encoding="utf-8"))
    entry = next((one for one in data["files"] if one["id"] == file), None)
    if entry is None:
        raise ValueError(f"no file {file} on the list")
    if set(facts) != FACTS:
        raise ValueError(f"the facts are {', '.join(sorted(FACTS))}, all of them and nothing else")
    old, new = json.dumps(entry["name"], ensure_ascii=False), json.dumps(facts["name"], ensure_ascii=False)
    entry.update(facts)
    if wrong := errors(data):
        raise ValueError("\n".join(wrong))
    changed = {LIST: json.dumps(data, indent=1, ensure_ascii=False) + "\n"}
    for graph in graphs() if old != new else ():
        if old in (text := graph.read_text(encoding="utf-8")):
            changed[graph] = text.replace(old, new)
    return changed


def main() -> int:
    asked = argparse.ArgumentParser(description=__doc__)
    asked.add_argument("file")
    asked.add_argument("facts", type=Path)
    args = asked.parse_args()
    try:
        changed = exchanged(args.file, json.loads(args.facts.read_text(encoding="utf-8")))
    except ValueError as wrong:
        print(wrong)
        return 1
    for place, text in changed.items():
        place.write_text(text, encoding="utf-8", newline="\n")
        print("changed:", place.relative_to(CARDS.parent).as_posix())
    print(f"now ask its sources: python -m underlight.models.check --online {args.file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
