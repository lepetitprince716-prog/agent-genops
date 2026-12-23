"""Our values turned into the files and commands of a trainer."""
from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..values import WORDS
from . import about, knowing

if TYPE_CHECKING:
    from . import Plan

_HOLE = re.compile(r"\{(\w+)\}")
_FLAGS = "--"


@dataclass(frozen=True)
class Handed:
    """`left_out`: our words this copy does not know. `lacks`: words it must know and does not."""

    files: dict[str, Any]
    runs: list[dict[str, Any]]
    left_out: tuple[str, ...]
    lacks: tuple[str, ...]


def slashed(path: Path | str) -> str:
    return str(path).replace("\\", "/")


def hand(plan: Plan, look_only: bool = False) -> Handed:
    """`look_only`: nobody is going to train with it, so nothing is written yet."""
    told = about.read(plan.about)
    base = told.bases[plan.base]
    holes = _holes(plan, told, base)
    files = _filled(copy.deepcopy(told.writes), holes)
    flags: dict[str, Any] = {}
    came_from: dict[tuple[str, str], str] = {}
    left_out = []

    def put(target: str, value: Any, word: str = "") -> None:
        file, _, key = target.partition(":") if ":" in target else (told.settings, ":", target)
        value = _filled(value, holes)
        came_from[file if not target.startswith(_FLAGS) else _FLAGS, (key.split(".")[-1] if not target.startswith(_FLAGS) else target[2:].replace("-", "_")).removesuffix("[]")] = word
        if target.startswith(_FLAGS):
            _set(flags, [target], value)
        else:
            _set(files[file], key.split("."), value)

    for role, target in base.files.items():
        if role in plan.files and target:
            put(target, slashed(plan.files[role]))
    for target, value in base.keys.items():
        put(target, value)
    words = {**told.words, **base.words}
    text = json.dumps([told.writes, told.runs])
    for word, value in plan.values.items():
        rule = words.get(word)
        if word == "network" and value not in base.networks or rule is None and not _asks_nothing(word, value, plan.values) and f"{{{word}}}" not in text and word not in ("looks", "save_after_looks"):
            left_out.append(word)
            continue
        targets = _targets(rule, value)
        if targets is None:
            left_out.append(word)
        for target, given in targets or ():
            put(target, given, word)
    for target, value in plan.keys.items():
        put(target, value)
    if plan.resume and told.goes_on and told.goes_on.key:
        put(told.goes_on.key, slashed(plan.resume) if Path(plan.resume).is_absolute() else plan.resume)

    from . import connect

    hands = connect(told)
    if hasattr(hands, "prepare") and not look_only:
        files = hands.prepare(plan, files)
    lost = set()
    for target, places in {**told.knows, **base.knows}.items():
        file, _, key = target.partition(":")
        known = knowing.words(Path(plan.source), places, base.program) if not plan.practice else {}
        if known:
            lost |= {(file, name) for name in (_sift_flags(flags, known) if file == _FLAGS else _sift_inside(files[file], key.split("."), known) if key else _sift(files[file], known))}
    left_out += [came_from[one] for one in sorted(lost) if came_from.get(one)]
    if hasattr(hands, "leaves_out"):
        left_out += hands.leaves_out(plan)
    lacks = [need for need in told.needs if tuple(need.split(":", 1)) in lost or (_FLAGS, need[2:].replace("-", "_")) in lost and need.startswith(_FLAGS)]

    runs = [{"does": run["does"], "words": [str(_filled(word, holes)) for word in run["words"]]} for run in told.runs]
    runs[-1]["words"] += [word for flag, value in flags.items() for word in _flag(flag, value)]
    if hasattr(hands, "runs"):
        runs = hands.runs(plan, runs)
    return Handed(files, runs, tuple(dict.fromkeys(left_out)), tuple(lacks))


def filled(plan: Plan, value: Any) -> Any:
    told = about.read(plan.about)
    return _filled(value, _holes(plan, told, told.bases[plan.base]))


def takes(plan: Plan, word: str, value: Any) -> bool:
    """Whether this copy would do something with the value."""
    return word not in hand(replace(plan, values={**plan.values, word: value}), look_only=True).left_out


def _holes(plan: Plan, told: about.About, base: about.Base) -> dict[str, Any]:
    from_zero = plan.begins and told.goes_on and told.goes_on.counts_from == "zero" and told.goes_on.hands == "left"
    steps = plan.total - plan.begins if from_zero else plan.total
    names = {name: slashed(path) for name, path in (("python", plan.python), ("source", plan.source), ("run", plan.run), ("here", plan.here), ("pictures", plan.pictures), ("trainer", plan.about))}
    return {
        **{name: value for name, value in plan.values.items() if name in ("save_after_looks", "seed", "resolution", "batch", "gather")}, **{role: slashed(path) for role, path in plan.files.items()}, **names,
        "program": "trainer.py" if plan.practice else base.program, "name": "style", "title": plan.title, "steps": steps, "looks": max(1, math.ceil(steps / plan.look - 0.001)), "save_every": plan.save_every,
    }


def _filled(value: Any, holes: dict[str, Any]) -> Any:
    """A text that is one hole takes the value with its kind. Braces nobody knows stay as they are."""
    if isinstance(value, dict):
        return {name: _filled(one, holes) for name, one in value.items()}
    if isinstance(value, list):
        return [_filled(one, holes) for one in value]
    if not isinstance(value, str):
        return value
    if (whole := _HOLE.fullmatch(value)) and whole[1] in holes:
        return holes[whole[1]]
    return _HOLE.sub(lambda hole: str(holes.get(hole[1], hole[0])), value)


def _asks_nothing(word: str, value: Any, values: dict[str, Any]) -> bool:
    """A trainer that lacks the word then lacks nothing. An alpha as large as the rank changes nothing either."""
    return value == WORDS[word].plain or word == "alpha" and value == values.get("rank")


def _targets(rule: Any, value: Any) -> list[tuple[str, Any]] | None:
    """Where a value goes and what it is called there. None when the trainer has no name for it."""
    if rule is None:
        return []
    if isinstance(rule, str):
        return [(rule, value)]
    names = rule.get("as", "{value}")
    if isinstance(names, dict):
        named = str(value).lower() if isinstance(value, bool) else str(value)
        if named not in names and "*" not in names:
            return None
        names = names.get(named, names.get("*"))
        if isinstance(names, dict):
            return list(names.items())
    if value in rule.get("unless", []):
        return []
    given = value if names == "{value}" else names.replace("{value}", str(value)) if isinstance(names, str) else names
    return [(target, given) for target in ([rule["to"]] if isinstance(rule["to"], str) else rule["to"])]


def _set(node: Any, keys: list[str], value: Any) -> None:
    key, *rest = keys
    if isinstance(node, list):
        for one in node if key == "*" else [node[int(key)]]:
            _set(one, rest, value)
    elif rest:
        _set(node.setdefault(key, {}), rest, value)
    elif key.endswith("[]"):
        node.setdefault(key[:-2], []).append(value)
    else:
        node[key] = value


def _sift(node: Any, known: dict[str, knowing.Known]) -> list[str]:
    lost = []
    for name in list(node) if isinstance(node, dict) else ():
        if isinstance(node[name], dict) or isinstance(node[name], list) and any(isinstance(one, dict) for one in node[name]):
            lost += _sift(node[name], known)
        elif name not in known:
            lost.append(name)
            del node[name]
    for one in node if isinstance(node, list) else ():
        lost += _sift(one, known)
    return lost


def _sift_inside(node: Any, keys: list[str], known: dict[str, knowing.Known]) -> list[str]:
    """One part of a file: its own words, a list of "name=value", or one value. A text has to be among what the copy says, anything else is known by its name."""
    for key in keys[:-1]:
        node = node[int(key)] if isinstance(node, list) else node.get(key, {})
    texts = node.get(keys[-1], [])
    if isinstance(texts, dict) or isinstance(texts, list) and any(isinstance(one, dict) for one in texts):
        return _sift(texts, known)
    if not isinstance(texts, list):
        if (texts if isinstance(texts, str) else keys[-1]) in known:
            return []
        del node[keys[-1]]
        return [keys[-1]]
    lost = [text for text in texts if text.split("=")[0] not in known]
    if lost:
        node[keys[-1]] = [text for text in texts if text not in lost]
    return [keys[-1]] if lost else []


def _sift_flags(flags: dict[str, Any], known: dict[str, knowing.Known]) -> list[str]:
    lost = [flag for flag in flags if flag[2:].replace("-", "_") not in known]
    for flag in lost:
        del flags[flag]
    return [flag[2:].replace("-", "_") for flag in lost]


def _flag(flag: str, value: Any) -> list[str]:
    if isinstance(value, bool):
        return [flag] if value else []
    return [flag, *map(str, value)] if isinstance(value, list) else [flag, str(value)]


def written(name: str, value: Any) -> str:
    """The ending decides the form."""
    kind = name.rsplit(".", 1)[-1]
    if kind == "toml":
        return "\n".join(_toml(value, [])).strip("\n") + "\n"
    if kind == "yaml":
        return "\n".join(_yaml(value, 0)) + "\n"
    if kind == "jsonl":
        return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in value)
    if kind == "csv":
        import csv
        import io

        out = io.StringIO()
        rows = csv.DictWriter(out, list(value[0]), lineterminator="\n")
        rows.writeheader()
        rows.writerows(value)
        return out.getvalue()
    return json.dumps(value, ensure_ascii=False, indent=1) + "\n"


def _toml(node: dict[str, Any], above: list[str]) -> list[str]:
    """JSON writes strings, numbers, lists and true/false the way TOML reads them. What is null is not said."""
    lines, below = [], []
    for name, value in node.items():
        if isinstance(value, dict):
            below += ["", f"[{'.'.join([*above, name])}]", *_toml(value, [*above, name])]
        elif isinstance(value, list) and value and all(isinstance(one, dict) for one in value):
            for one in value:
                below += ["", f"[[{'.'.join([*above, name])}]]", *_toml(one, [*above, name])]
        elif value is not None:
            lines.append(f"{name} = {json.dumps(value, ensure_ascii=False)}")
    return lines + below


def _yaml(node: Any, deep: int) -> list[str]:
    lines = []
    for name, value in node.items() if isinstance(node, dict) else ((None, one) for one in node):
        head = "  " * deep + ("-" if name is None else f"{json.dumps(name, ensure_ascii=False)}:")
        if isinstance(value, (dict, list)) and value:
            lines += [head, *_yaml(value, deep + 1)]
        else:
            text = json.dumps(value, ensure_ascii=False)
            # Readers of YAML take 5e-05 for a word unless there is a point in it.
            lines.append(f"{head} " + (re.sub(r"^(-?\d+)e", r"\1.0e", text) if isinstance(value, float) else text))
    return lines
