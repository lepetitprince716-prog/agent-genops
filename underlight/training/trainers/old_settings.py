"""The settings file of an earlier training, whichever trainer we know it was written for, read into our words."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...hub import Trouble
from .. import values
from .about import About

_HOLE = re.compile(r"\{(\w+)\}")
_LARGEST = 5_000_000


@dataclass(frozen=True)
class Read:
    """`taken` in our words. `refused`: ours, but a value we do not take. `strange`: what has no counterpart here."""

    trainer: str
    taken: dict[str, Any]
    refused: dict[str, str]
    strange: dict[str, Any]


def read(file: Path, abouts: dict[str, About], a_look: int) -> Read:
    """The trainer whose words leave least of the file unexplained. A second file it names, with the pictures in it, is read too."""
    told = _parsed(file)
    found = [_as(about, _flat({**told}), file.parent, a_look) for about in abouts.values() if not about.apart]
    best = max(found, key=lambda one: ("rank" in one.taken, -len(one.strange), len(one.taken)), default=None)
    # A training of ours always says its rank. Who does not find one there reads somebody else's words.
    if best is None or "rank" not in best.taken:
        raise Trouble("training_settings_unknown", file=file.name, known=", ".join(abouts))
    return best


def _parsed(file: Path) -> dict[str, Any]:
    try:
        if file.stat().st_size > _LARGEST:
            raise ValueError("too large")
        text = file.read_text(encoding="utf-8-sig")
        kind = file.suffix.lower()
        if kind == ".toml":
            told = _toml(text)
        elif kind in (".yaml", ".yml"):
            import yaml

            told = yaml.safe_load(text)
        else:
            told = json.loads(text)
        if not isinstance(told, dict):
            raise ValueError("no settings in it")
        return told
    except (OSError, ValueError, ImportError) as error:
        raise Trouble("training_settings_unreadable", file=str(file), detail=str(error)[:200]) from error
    except Exception as error:  # yaml has errors of its own
        if type(error).__module__.split(".")[0] != "yaml":
            raise
        raise Trouble("training_settings_unreadable", file=str(file), detail=str(error)[:200]) from error


def _toml(text: str) -> dict[str, Any]:
    try:
        import tomllib
    except ImportError:  # Python 3.10
        from pip._vendor import tomli as tomllib
    return tomllib.loads(text)


def _flat(node: Any, above: str = "") -> dict[str, Any]:
    if isinstance(node, dict):
        pairs = node.items()
    elif isinstance(node, list) and any(isinstance(one, dict) for one in node):
        pairs = ((str(number), one) for number, one in enumerate(node))
    else:
        return {above: node}
    return {name: value for key, one in pairs for name, value in _flat(one, f"{above}.{key}" if above else str(key)).items()}


def _as(about: About, flat: dict[str, Any], folder: Path, a_look: int) -> Read:
    written = {f"{file}:{key}": value for file, told in about.writes.items() for key, value in _flat(told).items()}
    for key, value in written.items():
        # Settings name the file with the pictures; where it still lies, its values count as well.
        if isinstance(value, str) and (other := re.fullmatch(r"\{here\}/([\w.-]+)", value)) and other[1] in about.writes and isinstance(name := _get(flat, key.split(":", 1)[1])[1], str):
            second = next((path for path in (Path(name), folder / Path(name.replace("\\", "/")).name) if path.is_file()), None)
            if second:
                flat = {**_flat(_parsed(second)), **flat}
    used: set[str] = set()
    raw: dict[str, Any] = {}

    def look(target: str) -> Any:
        key, value = _get(flat, target.split(":", 1)[-1].lstrip("-"))
        used.update(key)
        return value

    for target, value in written.items():
        value = value[0] if isinstance(value, list) and value else value
        if isinstance(value, str) and (hole := _HOLE.fullmatch(value)) and hole[1] in {*values.WORDS, "steps", "save_every"} and (given := look(target)) is not None:
            raw[hole[1]] = given
        elif value is not None and not isinstance(value, dict):
            look(target)
    for base in about.bases.values():
        for target in (*base.files.values(), *base.keys):
            look(target)
    for word, rule in {**{name: rule for base in about.bases.values() for name, rule in base.words.items() if rule}, **about.words}.items():
        if (given := _back(rule, look)) is not None:
            raw[word] = given
    for name, word in about.also.items():
        if (given := look(name)) is not None and word not in raw:
            named = _named(about.words.get(word), given)
            raw[word] = given if named is None else named
    starts = tuple(rule["as"].split("{value}")[0] for rule in about.words.values() if isinstance(rule, dict) and str(rule.get("to", "")).endswith("[]"))
    strange = {name: value for name, value in flat.items() if name not in used and value not in (None, "", [], {})}
    strange |= {text: "" for rule in about.words.values() if isinstance(rule, dict) and str(rule.get("to", "")).endswith("[]") for text in _get(flat, rule["to"])[1] or () if isinstance(text, str) and not text.startswith(starts)}
    return _ours(about, raw, strange, a_look)


def _get(flat: dict[str, Any], key: str) -> tuple[list[str], Any]:
    """By its whole path, else by its own name wherever it stands: sections are only there for people."""
    key = key.replace("*", "0").removesuffix("[]")
    if key in flat:
        return [key], flat[key]
    if "." in key and key.split(".")[0] not in ("datasets", "general"):
        return [], None
    same = [name for name in flat if name.split(".")[-1] == key.split(".")[-1]]
    return same, flat[same[0]] if same else None


def _back(rule: Any, look: Any) -> Any:
    """The value of ours that would have been written like this."""
    if isinstance(rule, str):
        return look(rule)
    if not isinstance(rule, dict):
        return None
    names = rule.get("as", "{value}")
    if "to" not in rule:
        choices = {name: {target: look(target) for target in keys} for name, keys in names.items() if isinstance(keys, dict)}
        fits = {name: sum(_same(names[name][target], given) for target, given in there.items()) for name, there in choices.items()}
        best = max(fits, key=lambda name: fits[name], default=None)
        if best is not None and fits[best]:
            return best
        there = any(given is not None for given in (value for found in choices.values() for value in found.values()))
        return next((name for name, keys in choices.items() if not keys), None) if there else None
    target = rule["to"] if isinstance(rule["to"], str) else rule["to"][0]
    given = look(target)
    if given is None:
        return None
    if target.endswith("[]") and isinstance(names, str):
        start = names.split("{value}")[0]
        return next((text[len(start):] for text in given if isinstance(text, str) and text.startswith(start)), None) if isinstance(given, list) else None
    named = _named(rule, given)
    return given if named is None else named


def _named(rule: Any, given: Any) -> str | None:
    names = rule.get("as") if isinstance(rule, dict) else None
    return next((name for name, theirs in names.items() if name != "*" and _same(theirs, given)), None) if isinstance(names, dict) else None


def _same(one: Any, other: Any) -> bool:
    return str(one).lower() == str(other).lower()


def _ours(about: About, raw: dict[str, Any], strange: dict[str, Any], a_look: int) -> Read:
    taken, refused = {}, {}
    each = a_look / max(1, _number(raw.get("batch"), 1) * _number(raw.get("gather"), 1))
    for steps, looks in (("steps", "looks"), ("save_every", "save_after_looks")):
        if (given := _number(raw.pop(steps, None), 0)) and looks not in raw:
            raw[looks] = min(max(1, round(given / each)), values.WORDS[looks].most)
    for name, value in raw.items():
        word = values.WORDS[name]
        if word.kind in ("whole", "number"):
            sides = [number for one in (value if isinstance(value, list) else str(value).split(",")) if (number := _number(one, None)) is not None]
            value = max(sides, default=value)
            value = int(value) if word.kind == "whole" and isinstance(value, float) and value.is_integer() else value
        elif word.kind == "choice":
            value = str(value).lower()
        elif word.kind == "switch" and str(value).lower() in ("true", "false"):
            value = str(value).lower() == "true"
        elif word.kind == "texts" and isinstance(value, str):
            value = value.split()
        try:
            taken[name] = values.checked(name, value, str(raw.get("optimizer", "")))
        except Trouble:
            refused[name] = str(value)[:60]
    return Read(about.name, taken, refused, strange)


def _number(given: Any, otherwise: Any) -> Any:
    try:
        return float(given) if not isinstance(given, bool) else otherwise
    except (TypeError, ValueError):
        return otherwise
