"""Every data file can be read, says nothing twice and has the line endings its attributes promise."""
import json
import subprocess
import tomllib
from collections import Counter
from pathlib import Path

from source import files, name


def once(pairs: list[tuple[str, object]]) -> dict[str, object]:
    if twice := [key for key, count in Counter(key for key, _ in pairs).items() if count > 1]:
        raise ValueError(f"written twice: {', '.join(twice)}")
    return dict(pairs)


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = []
    for path in files("*.json", "*.jsonl", "*.toml"):
        if path.parent.name == "samples":  # What other programs write, with their comments.
            continue
        try:
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".toml":
                tomllib.loads(text)
            else:
                for part in text.splitlines() if path.suffix == ".jsonl" else [text]:
                    json.loads(part, object_pairs_hook=once)
        except ValueError as error:
            wrong.append((name(path), getattr(error, "lineno", 1), f"{type(error).__name__}: {error}"))
    told = subprocess.run(["git", "ls-files", "--eol", "-z"], cwd=root, capture_output=True, encoding="utf-8", timeout=60, check=True).stdout
    for one in filter(None, told.split("\0")):
        facts, _, file = one.partition("\t")
        index, _, attributes = facts.split(None, 2)
        if index in {"i/crlf", "i/mixed"} and "-text" not in attributes:
            wrong.append((file, 1, "its lines end with CR LF inside Git, so a fresh checkout is dirty: `git add --renormalize`"))
    return wrong
