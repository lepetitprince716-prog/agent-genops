"""Does ComfyUI's own editor run the same graph after it opened our sheet?

    python canvas/compare.py --out <folder> --tools <folder with puppeteer-core> graph.json ...

Needs a running ComfyUI (`--url`), Chrome and Node.js. Every graph becomes a sheet, the editor opens it, and what the
editor would run is compared with the graph, field for field. `--look` adds a picture of every sheet and of the inside
of every card. `--turn` turns one free value on every sheet of every level, one after the other, and holds what changed
against what should have. Nothing is queued and nothing is saved on the server.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parents[1]))
    __package__ = f"{HERE.parent.name}.canvas"

from ..hub import texts  # noqa: E402
from . import sheet  # noqa: E402
from .definitions import of_types  # noqa: E402
from .cwc.prompt.model import unwrap_prompt_value, values_equal  # noqa: E402
from .cwc.nodedefs.derive import widget_layout  # noqa: E402
from .cwc.nodedefs.types import WidgetKind  # noqa: E402
from .reading import Reading  # noqa: E402
from .recipe import is_link, split, text_of  # noqa: E402

CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe"


def differences(source: dict[str, Any], exported: dict[str, Any], parts: dict[str, str], definitions: dict[str, Any]) -> list[str]:
    """What the editor would run differently. An input the graph leaves out may come back with its own default."""
    named = {parts.get(id, id): node for id, node in exported.items()}
    found = [f"{name}: missing" for name in source if name not in named] + [f"{name}: added" for name in named if name not in source]
    for name in source.keys() & named.keys():
        want, got = source[name], named[name]
        if want["class_type"] != got["class_type"]:
            found.append(f"{name}: {want['class_type']} became {got['class_type']}")
        inputs = {key: _plain(value, parts) for key, value in got["inputs"].items()}
        for key in want["inputs"].keys() | inputs.keys():
            if key not in inputs:
                found.append(f"{name}.{key}: lost {want['inputs'][key]!r}")
            elif key in want["inputs"] and not values_equal(_plain(want["inputs"][key], {}), inputs[key]):
                found.append(f"{name}.{key}: {want['inputs'][key]!r} became {inputs[key]!r}")
            elif key not in want["inputs"] and not _default(definitions[want["class_type"]], key, inputs[key]):
                found.append(f"{name}.{key}: {inputs[key]!r} came from nowhere")
    return sorted(found)


def turns(document: dict[str, Any], definitions: dict[str, Any]) -> list[dict[str, Any]]:
    """One free value of every sheet and every part, at all depths: where it is, a new value, and which inputs should follow."""
    kinds = {node["type"] for nodes in [document["nodes"], *(each["nodes"] for each in document["definitions"]["subgraphs"])] for node in nodes}
    defs = of_types(definitions, kinds & definitions.keys())
    reading, found = Reading(document, defs), []
    path_of = {path: [reading.hosts[path[:depth]]["id"] for depth in range(1, len(path) + 1)] for path in [(), *reading.hosts]}
    for path, host in reading.hosts.items():
        free = [slot["name"] for slot in host["inputs"] if "widget" in slot]
        for name, value in zip(free, host["widgets_values"]):
            entry = next(index for index, slot in enumerate(host["inputs"]) if slot["name"] == name)
            follow = _ends(reading, path, entry)
            if host["inputs"][entry]["link"] is None and (new := _another(value, definitions, reading.parts[follow[0][0]]["type"], follow[0][1])) is not None:
                found.append({"at": path_of[path], "name": name, "value": new, "follow": follow})
                break
    for name, node in reading.parts.items():
        fed = {slot["widget"]["name"] for slot in node["inputs"] if "widget" in slot and slot["link"] is not None}
        for widget, value in zip(widget_layout(defs.get(node["type"]), node.get("widgets_values") or []), node.get("widgets_values") or []):
            if widget.kind is WidgetKind.VALUE and widget.name not in fed and widget.to_prompt and (new := _another(value, definitions, node["type"], widget.name)) is not None:
                found.append({"at": [*path_of[reading.home[name]], node["id"]], "name": widget.name, "value": new, "follow": [[name, widget.name]]})
                break
    return found


def _another(value: Any, definitions: dict[str, Any], kind: str, name: str) -> Any:
    """The next value the field takes, or the one before when it stands at its end."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return not value if isinstance(value, bool) else None
    options = next((group[name][1] for group in definitions[kind]["input"].values() if name in group and len(group[name]) > 1), {})
    step = options.get("step") or 1
    return round(value + step if value + step <= options.get("max", value + step) else value - step, 6)


def _ends(reading: Reading, path: tuple[str, ...], entry: int) -> list[list[str]]:
    """The inputs of parts that a setting on a sheet reaches."""
    found = []
    for link in reading.inside[reading.hosts[path]["type"]]["links"]:
        if link["origin_id"] != -10 or link["origin_slot"] != entry:
            continue
        inner = next((each for each, host in reading.hosts.items() if each[:-1] == path and host["id"] == link["target_id"]), None)
        if inner:
            found += _ends(reading, inner, link["target_slot"])
        else:
            name, node = next((name, node) for name, node in reading.parts.items() if reading.home[name] == path and node["id"] == link["target_id"])
            found.append([name, node["inputs"][link["target_slot"]]["name"]])
    return found


def _plain(value: Any, parts: dict[str, str]) -> Any:
    return [parts.get(value[0], value[0]), value[1]] if is_link(value) else unwrap_prompt_value(value)


def _default(definition: dict[str, Any], key: str, value: Any) -> bool:
    for group in definition["input"].values():
        if key in group:
            kind, options = group[key][0], group[key][1] if len(group[key]) > 1 else {}
            choices = kind if isinstance(kind, list) else options.get("options", [])
            return values_equal(value, options["default"] if "default" in options else choices[0] if choices else value)
    return False


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("graphs", nargs="+", type=Path)
    ask.add_argument("--url", default="http://127.0.0.1:8188")
    ask.add_argument("--definitions", type=Path, help="an /object_info export to use instead of the server's own")
    ask.add_argument("--tools", type=Path, required=True, help="the folder where `npm install puppeteer-core` ran")
    ask.add_argument("--chrome", default=CHROME, help="the program of Chrome or Chromium, where it is not %(default)s")
    ask.add_argument("--out", type=Path, required=True)
    ask.add_argument("--look", action="store_true")
    ask.add_argument("--turn", action="store_true")
    ask.add_argument("--plain", action="store_true", help="without the pack's own colours")
    ask.add_argument("--skin", default="", help="one of the pack's skins, by its id")
    ask.add_argument("--card", default="", help="the card whose texts label the sheet")
    ask.add_argument("--language", default="en")
    given = ask.parse_args()
    given.out.mkdir(parents=True, exist_ok=True)
    if given.definitions:
        definitions = json.loads(given.definitions.read_text(encoding="utf-8"))
    else:
        with urllib.request.urlopen(f"{given.url}/object_info") as answer:
            definitions = json.load(answer)
    look = {"language": given.language, "plain": given.plain, "skin": given.skin}
    words = texts.load(texts.nearest(given.language))
    cases, jobs = [], []

    def say(key: str) -> str:
        return words.get(text_of(given.card, key), key)

    for path in given.graphs:
        graph = json.loads(path.read_text(encoding="utf-8"))
        name = path.name.split(".")[0]
        if name in [case[0] for case in cases]:
            name = f"{path.resolve().parent.parent.name}-{name}"
        sheet(graph, definitions, say)
        began = time.perf_counter()
        document = sheet(graph, definitions, say)
        cases.append((name, graph, document, (time.perf_counter() - began) * 1000))
        file = given.out / f"{name}.sheet.json"
        file.write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
        reading = Reading(document, of_types(definitions, {node["class_type"] for node in split(graph)[0].values()}))
        views = [([], name), *(([reading.hosts[path[:depth]]["id"] for depth in range(1, len(path) + 1)], f"{name}.inside-{'-'.join(path).replace(' ', '-')}") for path in reading.hosts)]
        for inside, label in views if given.look else views[:1]:
            jobs.append({
                "name": name, "document": str(file), "found": str(given.out / f"{label}.found.json"), "look": look,
                **({"picture": str(given.out / f"{label}.png")} if given.look else {}), **({"inside": inside} if inside else {}), **({"turns": turns(document, definitions)} if given.turn and not inside else {}),
            })
    plan = given.out / "plan.json"
    plan.write_text(json.dumps({
        "url": given.url, "chrome": given.chrome, "puppeteer": given.tools.resolve().as_posix(), "profile": str(given.out / "browser"), "jobs": jobs,
        "definitions": str(given.definitions) if given.definitions else None,
    }), encoding="utf-8")
    subprocess.run(["node", str(HERE / "compare.mjs"), str(plan)], check=True)
    covered = [f"{Path(job['found']).name}: {line}" for job in jobs for line in json.loads(Path(job["found"]).read_text(encoding="utf-8"))["overlaps"]]
    wrong = len(covered)
    for name, graph, document, took in cases:
        found = json.loads((given.out / f"{name}.found.json").read_text(encoding="utf-8"))
        source = split(graph)[0]
        differs = differences(source, found["prompt"], document["extra"]["underlight"]["parts"], definitions)
        if given.turn:
            wants = json.loads(json.dumps(source))
            asked = next(job["turns"] for job in jobs if job["name"] == name)
            parts = document["extra"]["underlight"]["parts"]
            for each, prompt in zip(asked, found["turned"]):
                for part, field in each["follow"]:
                    wants[part]["inputs"][field] = each["value"]
                if lines := differences(wants, prompt, parts, definitions):
                    differs += [f"{each['name']} at {':'.join(map(str, each['at']))} turned: {line}" for line in lines]
            differs += [f"saved and opened again: {line}" for line in differences(wants, found["again"]["prompt"], parts, definitions)]
            print(f"          {name:20} {len(asked)} values turned, at depths {', '.join(map(str, sorted({len(each['at']) for each in asked})))}")
        wrong += bool(differs)
        fields = sum(len(node["inputs"]) for node in source.values())
        print(f"{'DIFFERENT' if differs else 'same     '} {name:20} {len(source):3} nodes {fields:4} fields {took:5.0f} ms" + "".join(f"\n    {line}" for line in [*differs, *found["said"]]))
    print(*covered, sep="\n", end="\n" if covered else "")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
