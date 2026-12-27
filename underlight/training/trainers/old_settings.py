"""The settings file of an earlier training, whichever trainer we know it was written for, read into our words."""
from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ...hub import Repair, Trouble, paths
from .. import values
from ..recipes import shortened
from .about import About

_HOLE = re.compile(r"\{(\w+)\}")
_LARGEST = 5_000_000
_MOST = 100_000
_IN_STEPS = {"looks": "{steps}", "save_after_looks": "{save_every}"}


@dataclass(frozen=True)
class Read:
    """`taken` in our words. `refused`: ours, but a value we do not take. `strange`: what has no counterpart here.

    `changed`: what the file said, where we had to take something near it. `idle`: what stood in it and was overruled by something else in it.
    `not_there`: files with more settings that it names. `unknown`: words of ours that would stand in those. `steps`: how long that training was, 0 when it cannot be known.
    """

    trainer: str
    taken: dict[str, Any]
    refused: dict[str, str]
    strange: dict[str, Any]
    changed: dict[str, str]
    idle: dict[str, Any]
    not_there: list[str]
    unknown: set[str]
    steps: int


def read(file: Path, abouts: dict[str, About], a_look: int, repeats: int = 1, batch: int = 1) -> Read:
    """The trainer whose words leave least of the file unexplained. A second file it names, with the pictures in it, is read too.

    `a_look`: how many pictures one look takes here. `repeats`: what the folders of the pictures say, for a file that says nothing itself. `batch`: what counts when only a lost file knew it.
    """
    told = _flat(_parsed(file))
    able = [about for about in abouts.values() if about.writes]
    # A trainer that reads a list of texts names each one it does not know, with nothing behind it. Those do not count against it.
    best = max((_as(about, told, file.parent, a_look, repeats, batch) for about in able), key=lambda one: ("rank" in one.taken or "rank" in one.refused, -sum(value != "" and name in told for name, value in one.strange.items()), len(one.taken) + len(one.refused)), default=None)
    # A training of ours always says its rank. Who does not find one there reads somebody else's words.
    if best is None or "rank" not in best.taken and "rank" not in best.refused:
        again = Repair("train_recipe")
        if lists := [about.name for about in able if _lists_pictures(_written(about), told)]:
            raise Trouble("training_settings_pictures", again, file=file.name, trainer=", ".join(lists))
        raise Trouble("training_settings_unknown", again, file=file.name, known=", ".join(about.name for about in able))
    # Windows save hundreds of switches that are off. Only where we write the same one does it mean something that it was off.
    ours = {_name(target) for target in _beside_our_words(next(about for about in able if about.name == best.trainer))}
    return replace(best, strange={name: value for name, value in best.strange.items() if value not in (False, 0) or _name(name) in ours})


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

            _weigh(yaml.compose(text, yaml.SafeLoader), {})
            told = yaml.safe_load(text)
        else:
            told = json.loads(text)
        # The pictures may stand in a file that is one list of sections.
        if not isinstance(told, dict) and "" in _flat(told):
            raise ValueError("no settings in it")
        return told
    except (OSError, ValueError, ImportError) as error:
        raise Trouble("training_settings_unreadable", file=file.name, detail=str(error)[:200]) from error
    except Exception as error:  # yaml has errors of its own
        if type(error).__module__.split(".")[0] != "yaml":
            raise
        raise Trouble("training_settings_unreadable", file=file.name, detail=str(error)[:200]) from error


def _weigh(node: Any, known: dict[int, int]) -> int:
    """How much there is once every mark in a YAML file has been replaced by what it stands for. A few lines can stand for billions, or for themselves."""
    if id(node) not in known:
        known[id(node)] = _MOST + 1
        inside = getattr(node, "value", ())
        known[id(node)] = 1 + sum(_weigh(each, known) for part in inside for each in (part if isinstance(part, tuple) else (part,))) if isinstance(inside, list) else 1
    if known[id(node)] > _MOST:
        raise ValueError("too large")
    return known[id(node)]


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
    return {name: value for key, one in pairs for name, value in _flat(one, f"{above}.{key}" if above else str(key).lstrip("-")).items()}


def _written(about: About) -> dict[str, Any]:
    return {f"{file}:{key}": value for file, told in about.writes.items() for key, value in _flat(told).items()}


def _as(about: About, flat: dict[str, Any], folder: Path, a_look: int, repeats: int, batch: int) -> Read:
    from . import connect

    written = _written(about)
    flat, not_there, unknown = _with_the_list(about, written, flat, folder)
    original, idle = flat, {}
    if hasattr(hands := connect(about), "as_today"):
        try:
            flat, idle = hands.as_today(flat)
        except (TypeError, ValueError):  # a text where this trainer has a number: written for another one
            pass
    used: set[str] = set()

    def look(target: str) -> Any:
        key, value = _get(flat, target.split(":", 1)[-1].lstrip("-"))
        used.update(key)
        return value

    rules = {**{name: rule for base in about.bases.values() for name, rule in base.words.items() if rule}, **about.words}
    in_steps = {_name(target) for target, value in written.items() if value in _IN_STEPS.values()}
    raw: dict[str, Any] = {}
    steps: set[str] = set()
    for word in values.WORDS:
        # 0 means "see the other one" wherever two settings say the same, and of a length that it has none.
        said = [(_name(target), given) for target, given in _said(about, written, word, rules.get(word), look) if given not in (None, "")]
        said = [(name, given) for name, given in said if given not in (0, "0") or len(said) == 1 and word not in _IN_STEPS]
        if said:
            (name, raw[word]), *rest = said
            steps |= {word} & _IN_STEPS.keys() if name in in_steps else set()
            idle |= {other: given for other, given in rest if other and other != name and not _same(given, raw[word])}
    _look_at_the_rest(about, flat, used)
    listed = [number for name, value in flat.items() if _name(name) == "num_repeats" and (number := _number(value, None))]
    if len(set(listed)) < 2:
        used |= {name for name in flat if _name(name) == "num_repeats"}
    strange = {name: value for name, value in flat.items() if name not in used and _name(name) not in idle and value not in (None, "", [], {})}
    lists = [rule for rule in about.words.values() if isinstance(rule, dict) and str(rule.get("to", "")).endswith("[]")]
    starts = tuple(rule["as"].split("{value}")[0] for rule in lists)
    strange |= {text: "" for rule in lists for text in _get(flat, rule["to"])[1] or () if isinstance(text, str) and not text.startswith(starts)}

    each = a_look / max(1, _number(raw.get("batch"), batch if "batch" in unknown else 1) * _number(raw.get("gather"), 1))
    turns = sum(listed) / len(listed) if listed else 1 if _lists_pictures(written, flat) else repeats
    length = 0.0
    for word in _IN_STEPS:
        if number := _number(raw.get(word), 0):
            looks = number / each if word in steps else number * turns
            length, raw[word] = looks * each if word == "looks" else length, shortened(looks, each)
    sizes = _get(original, "resolution")[1] or _get(original, "resolutions")[1]
    taken, refused, changed = _ours(raw, sizes)
    return Read(about.name, taken, refused, strange, changed, idle, not_there, unknown - raw.keys(), 0 if not_there and "looks" not in steps else round(length))


def _with_the_list(about: About, written: dict[str, Any], flat: dict[str, Any], folder: Path) -> tuple[dict[str, Any], list[str], set[str]]:
    """Settings name the file with the pictures. Where it still lies, its values count as well, but not from another computer, which only a file names. Where it is gone, some of our words stay unknown."""
    gone, unknown = [], set()
    for target, value in written.items():
        other = re.fullmatch(r"\{here\}/([\w.-]+)", value) if isinstance(value, str) else None
        name = _get(flat, target.split(":", 1)[1])[1] if other and other[1] in about.writes else None
        if not isinstance(name, str) or not name:
            continue
        plain = Path(name.replace("\\", "/")).name
        if second := next((path for path in ([] if paths.elsewhere(name) else [Path(name)]) + [folder / plain] if path.is_file()), None):
            flat = {**_flat(_parsed(second)), **flat}
            continue
        gone.append(plain)
        unknown |= {hole for file, value in written.items() if file.startswith(f"{other[1]}:") for hole in _HOLE.findall(str(value))}
        unknown |= {word for word, rule in about.words.items() if f"{other[1]}:" in json.dumps(rule)}
    return flat, gone, unknown


def _said(about: About, written: dict[str, Any], word: str, rule: Any, look: Any) -> Iterator[tuple[str, Any]]:
    """All that the file says of this word, what wins first."""
    for name in about.also.get(word, []):
        given = look(name)
        yield name, given if (named := _named(rule, given)) is None else named
    if rule:
        target = rule if isinstance(rule, str) else rule.get("to", "")
        yield target if isinstance(target, str) and not target.endswith("[]") else "", _back(rule, look)
    for target, value in written.items():
        one = isinstance(value, list) and len(value) == 1
        if (value[0] if isinstance(value, list) and value else value) in (f"{{{word}}}", _IN_STEPS.get(word)):
            given = look(target)
            # Where we write a list of one, theirs are sizes to train one after the other.
            yield target, max(_numbers(given), default=given) if one else given


def _beside_our_words(about: About) -> dict[str, Any]:
    """What we write without a word of ours."""
    bases = about.bases.values()
    return {**_written(about), **{key: value for base in bases for key, value in base.keys.items()}, **{key: "" for base in bases for key in base.files.values() if key}}


def _look_at_the_rest(about: About, flat: dict[str, Any], used: set[str]) -> None:
    """A switch or a number that differs from ours is told, a path or a name is not."""
    for target, value in _beside_our_words(about).items():
        key, given = _get(flat, target.split(":", 1)[-1])
        if given is None or not isinstance(value, (bool, int, float)) or _same(value, given) or target.split(":", 1)[-1].startswith("_"):
            used.update(key)


def _lists_pictures(written: dict[str, Any], flat: dict[str, Any]) -> bool:
    return any(value == "{pictures}" and _get(flat, target.split(":", 1)[1])[0] for target, value in written.items())


def _name(target: str) -> str:
    return target.split(":")[-1].split(".")[-1].lstrip("-")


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


def _ours(raw: dict[str, Any], resolution: Any) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
    taken, refused, changed = {}, {}, {}
    for name, given in raw.items():
        word, value, said = values.WORDS[name], given, []
        if word.kind in ("whole", "number"):
            said = _numbers(resolution if name == "resolution" and resolution is not None else given)
            value = _side(given) if name == "resolution" else max(_numbers(given), default=given)
            if name in _IN_STEPS and said:
                value = min(max(word.least, value), word.most)
            value = int(value) if word.kind == "whole" and isinstance(value, float) and value.is_integer() else value
        elif word.kind == "choice":
            value = str(value).lower()
        elif word.kind == "switch" and str(value).lower() in ("true", "false"):
            value = str(value).lower() == "true"
        elif word.kind == "texts" and isinstance(value, str):
            value = value.replace('"', "").split()
        try:
            taken[name] = values.checked(name, value, str(raw.get("optimizer", "")))
        except Trouble:
            refused[name] = str(given)[:60]
            continue
        if any(abs(one - taken[name]) >= (1 if name in _IN_STEPS else 1e-9) for one in said):
            changed[name] = ", ".join(f"{one:g}" for one in said)
    return taken, refused, changed


def _side(given: Any) -> Any:
    """Two sides are width and height: the square with as many pixels, because pictures are sorted by their shape in any case."""
    sides = _numbers(given)
    return math.sqrt(sides[0] * sides[1]) if len(sides) == 2 else max(sides, default=given)


def _numbers(given: Any) -> list[float]:
    return [number for one in (given if isinstance(given, list) else str(given).split(",")) if (number := _number(one, None)) is not None]


def _number(given: Any, otherwise: Any) -> Any:
    try:
        return float(given) if not isinstance(given, bool) and math.isfinite(float(given)) else otherwise
    except (TypeError, ValueError):
        return otherwise
