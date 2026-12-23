"""Put a newer version in the place of a file on the list, there and in every graph that names it:
`python -m underlight.models.exchange moss-turbo-int8 facts.json`, where facts.json holds the new `name`, `bytes`, `sha256` and `sources`.
Where the new version wants to be drawn with otherwise, facts.json also holds `steps`, `cfg`, `sampler`, `scheduler` or `shift`.
With `--from <the new file>`, `name`, `bytes` and `sha256` are read from the file itself, and facts.json holds what is left."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from .check import errors
from .model_list import LIST

CARDS = Path(__file__).parents[1] / "cards"
Graph = dict[str, dict[str, Any]]
SENT = CARDS / "captured" / "sent_by_the_editor.json"
NODES = CARDS / "captured" / "object_info.json"
"""ComfyUI's own nodes with their lists, as it told them."""
FACTS = {"name", "bytes", "sha256", "sources"}
PORTS = {"steps": ("steps",), "cfg": ("cfg",), "sampler": ("sampler_name", "sampler"), "scheduler": ("scheduler",), "shift": ("shift",)}
_FIRST = "text_to_picture"
"""The card a model is tested in. A graph that has another value there has it on purpose."""
_DRAWS = {"diffusion_models", "checkpoints", "loras"}


@dataclass
class Exchange:
    """`changed` is every file with its new text, `kept` what a graph has for itself, `lacks` what a graph has no field for, `untimed` the drawings whose seconds went."""

    changed: dict[Path, str]
    kept: list[str] = field(default_factory=list)
    lacks: list[str] = field(default_factory=list)
    untimed: list[str] = field(default_factory=list)


def graphs() -> list[Path]:
    return sorted([*CARDS.glob("*/graphs/*.json"), SENT])


def exchanged(file: str, facts: dict[str, Any], everywhere: bool = False) -> Exchange:
    """Nothing is written. `everywhere` also gives the new values to the graphs that have others on purpose."""
    data = json.loads(LIST.read_text(encoding="utf-8"))
    entry = next((one for one in data["files"] if one["id"] == file), None)
    if entry is None:
        raise ValueError(f"no file {file} on the list")
    if not FACTS <= {*facts} <= FACTS | {*PORTS}:
        raise ValueError(f"the facts are {', '.join(sorted(FACTS))}, all of them, and where the new version wants it {', '.join(PORTS)}")
    wanted = {name: facts[name] for name in PORTS if name in facts}
    if wrong := [name for name, value in wanted.items() if not _fits(name, value)]:
        raise ValueError(f"{', '.join(wrong)}: steps is a whole number above 0, cfg and shift are numbers above 0, sampler and scheduler are words of ComfyUI")
    for name in wanted.keys() & {"sampler", "scheduler"}:
        if wanted[name] not in (known := of_comfyui(name)):
            raise ValueError(f"ComfyUI has no {name} {wanted[name]}. Near it: {', '.join(get_close_matches(wanted[name], known, 3, 0)) or 'none'}")
    if wanted and entry["folder"] not in _DRAWS:
        raise ValueError(f"{file} does not draw, so it has no {', '.join(wanted)}")
    before, other = entry["name"], facts["sha256"] != entry["sha256"]
    entry.update({name: facts[name] for name in FACTS})
    if wrong := errors(data):
        raise ValueError("\n".join(wrong))
    done = Exchange({LIST: json.dumps(data, indent=1, ensure_ascii=False) + "\n"})
    old, new = json.dumps(before, ensure_ascii=False), json.dumps(facts["name"], ensure_ascii=False)
    named = {path: json.loads(text.replace(old, new)) for path in graphs() if old in (text := path.read_text(encoding="utf-8"))}
    usual = _usual(named, facts["name"], wanted)
    for path, inside in named.items():
        for graph in _each(path, inside):
            _draw_with(path, graph, facts["name"], wanted, usual, everywhere, done)
        _write(path, inside, done)
    for path in sorted({graph.parents[1] / "card.json" for graph in named if graph != SENT}):
        card = json.loads(path.read_text(encoding="utf-8"))
        for choice in card["choices"]:
            if (graph := path.parent / "graphs" / choice["graph"]) in named:
                _offer(card["id"], choice, _standing(_flat(named[graph]), facts["name"], wanted), done)
                if other and choice.get("seconds"):
                    choice["seconds"] = {}
                    done.untimed.append(f"{card['id']} {choice['id']}")
        _write(path, card, done)
    return done


def of_comfyui(name: str) -> list[str]:
    return json.loads(NODES.read_text(encoding="utf-8"))["KSampler"]["input"]["required"][PORTS[name][0]][0]


def read_from(file: Path) -> dict[str, Any]:
    whole = hashlib.sha256()
    with file.open("rb") as lies:
        while part := lies.read(1 << 22):
            whole.update(part)
    return {"name": file.name, "bytes": file.stat().st_size, "sha256": whole.hexdigest()}


def _fits(name: str, value: Any) -> bool:
    if name in ("sampler", "scheduler"):
        return isinstance(value, str)
    return isinstance(value, int if name == "steps" else (int, float)) and not isinstance(value, bool) and value > 0


def _write(path: Path, data: Any, done: Exchange) -> None:
    if data != json.loads(path.read_text(encoding="utf-8")):
        done.changed[path] = json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def _flat(graph: Graph) -> Graph:
    return {name: node for name, node in graph.items() if name != "_sheet"}


def _each(path: Path, inside: dict[str, Any]) -> list[Graph]:
    return [*inside.values()] if path == SENT else [_flat(inside)]


def _drawing(graph: Graph, file: str) -> dict[str, dict[str, Any]]:
    """The nodes that draw with this file: those its model goes through up to the sampler, and those that tell that sampler how."""
    reached = [name for name, node in graph.items() if file in node["inputs"].values()]
    told = []
    for name in reached:
        inputs = graph[name]["inputs"]
        orders = [inputs[port][0] for port in ("sigmas", "sampler") if _is_wire(inputs.get(port))]
        if orders or "latent_image" in inputs:
            told += orders
        else:
            reached += [other for other, node in graph.items() if other not in reached and any(_is_wire(value) and value[0] == name for value in node["inputs"].values())]
    return {name: graph[name] for name in dict.fromkeys([*reached, *told])}


def _is_wire(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 2 and isinstance(value[0], str)


def _standing(graph: Graph, file: str, wanted: dict[str, Any]) -> dict[str, list[tuple[str, str, Any]]]:
    nodes = _drawing(graph, file)
    return {name: [(node, port, its["inputs"][port]) for node, its in nodes.items() for port in PORTS[name] if port in its["inputs"] and not _is_wire(its["inputs"][port])] for name in wanted}


def _usual(named: dict[Path, Any], file: str, wanted: dict[str, Any]) -> dict[str, Any]:
    """The value a model was tested with: the one of the card that only draws, or else the one most graphs have."""
    ours = {path: _standing(_flat(graph), file, wanted) for path, graph in named.items() if path != SENT}
    first = [places for path, places in ours.items() if path.parents[1].name == _FIRST]
    counted = {name: Counter(value for places in first or ours.values() for *_, value in places[name]) for name in wanted}
    return {name: values.most_common(1)[0][0] for name, values in counted.items() if values}


def _draw_with(path: Path, graph: Graph, file: str, wanted: dict[str, Any], usual: dict[str, Any], everywhere: bool, done: Exchange) -> None:
    ours, called = path != SENT, f"{path.parents[1].name}/{path.name}"
    for name, places in _standing(graph, file, wanted).items():
        if ours and not places:
            done.lacks.append(f"{called}: {name}")
        for node, port, value in places:
            if value == usual.get(name) or everywhere and ours:
                graph[node]["inputs"][port] = wanted[name]
            elif ours:
                done.kept.append(f"{called}: {name} {value}")
    if ours and wanted:
        done.kept += [f"{called}: {port} {value}" for node in graph.values() for port, value in node["inputs"].items() if port.startswith("strength") and not _is_wire(value) and value != 1]


def _offer(card: str, choice: dict[str, Any], standing: dict[str, list[tuple[str, str, Any]]], done: Exchange) -> None:
    """A ruler has to reach the value that is tested now."""
    for dial in choice.get("dials", ()):
        for *_, value in standing.get(dial["id"], ()):
            if "tried" in dial and value not in dial["tried"]:
                dial["tried"] = [value, *dial["tried"]]
            elif "low" in dial:
                dial["low"], dial["high"] = min(dial["low"], value), max(dial["high"], value)
    for control, options in choice.get("once", {}).items():
        done.kept += [f"{card} {choice['id']}: {control} {option} has {name} {values[name]}" for option, values in options.items() for name in standing if name in values]


def main() -> int:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("file")
    asked.add_argument("facts", type=Path)
    asked.add_argument("--everywhere", action="store_true", help="also where a card has another value on purpose")
    asked.add_argument("--from", dest="new", type=Path, help="the new file on this computer")
    args = asked.parse_args()
    try:
        done = exchanged(args.file, {**(read_from(args.new) if args.new else {}), **json.loads(args.facts.read_text(encoding="utf-8"))}, args.everywhere)
    except ValueError as wrong:
        print(wrong)
        return 1
    for place, text in done.changed.items():
        place.write_text(text, encoding="utf-8", newline="\n")
        print("changed:", place.relative_to(CARDS.parent).as_posix())
    for head, lines in (("left alone, set on purpose or tested with the old version", done.kept), ("no field for it in", done.lacks), ("seconds removed", done.untimed)):
        for line in lines:
            print(f"{head}: {line}")
    if done.untimed:
        print("measure them anew with ComfyUI running, the page it leaves ends with the new seconds: python -m underlight.cards.tour --all --anew", *dict.fromkeys(line.split()[0] for line in done.untimed))
    print(f"now ask its sources: python -m underlight.models.check --online {args.file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
