"""How far is a workflow in ComfyUI's editor from the look we want?

    python underlight/editor/ruler/ruler.py --tools <folder with puppeteer-core> --out <folder> <workflow> ...

A workflow is a file (`film.json`) or a card of ours (`text_to_picture:anima`, `text_to_picture:moss:quick`). Every level
of it is opened, measured and photographed. Needs a running ComfyUI with this pack (`--url`), Chrome and Node.js. Nothing
is queued and nothing is saved on the server. The goals stand at the top of `judge.py`.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parents[2]))
    __package__ = "underlight.editor.ruler"

from ...canvas.compare import CHROME, differences  # noqa: E402
from ...hub import texts  # noqa: E402
from ...hub.comfy import Comfy  # noqa: E402
from . import judge, prepare  # noqa: E402
from .judge import FREE, Value  # noqa: E402

WORDS = "A grey cat asleep on the windowsill, rain on the glass, one warm lamp in the room"


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("workflows", nargs="+")
    ask.add_argument("--url", default="http://127.0.0.1:8188")
    ask.add_argument("--tools", type=Path, required=True)
    ask.add_argument("--chrome", default=CHROME)
    ask.add_argument("--out", type=Path, required=True)
    ask.add_argument("--picture", type=Path, help="a PNG for every place that shows one: the workflow as it looks after a run")
    ask.add_argument("--beside", action="append", default=[], metavar="LEVEL=PICTURE", help="put the picture of a level, such as film or film.make-it-move, beside this one")
    ask.add_argument("--language", default="en", help="as ComfyUI names it: en, zh, zh-TW, ja, ko")
    ask.add_argument("--words", default=WORDS, help="what is written on a card")
    ask.add_argument("--skin", default="")
    ask.add_argument("--window", default="1680x960", help="width x height, such as 760x920")
    given = ask.parse_args()
    targets = dict(each.split("=", 1) for each in given.beside)
    width, height = map(int, given.window.split("x"))
    out = given.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sys.stdout.reconfigure(errors="backslashreplace")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        temporary = Path(folder)
        definitions = Comfy(given.url).get("/object_info", timeout=60)
        jobs = [_job(temporary / str(number), wanted, given, definitions) for number, wanted in enumerate(given.workflows)]
        names = [job["name"] for job in jobs]
        if len(set(names)) < len(names):
            ask.error(f"two workflows have the same name: {', '.join(names)}")
        shots = temporary / "shots"
        shots.mkdir()
        plan = temporary / "plan.json"
        plan.write_text(json.dumps({
            "url": given.url, "chrome": given.chrome, "puppeteer": given.tools.resolve().as_posix(), "profile": str(temporary / "browser"), "out": out.as_posix(), "shots": shots.as_posix(),
            "language": given.language, "skin": given.skin, "width": width, "height": height, "picture": str(given.picture.resolve()) if given.picture else None, "jobs": jobs,
        }), encoding="utf-8")
        subprocess.run(["node", str(HERE / "open.mjs"), str(plan)], check=True)
        missed = 0
        for job in jobs:
            result, table = report(job["name"], json.loads(Path(job["found"]).read_text(encoding="utf-8")), definitions)
            (out / f"{job['name']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            (out / f"{job['name']}.md").write_text(table, encoding="utf-8")
            missed += table.count("(no)")
            print(table)
    for name, target in targets.items():
        beside(out / f"{name}.png", Path(target), out / f"{name}.beside.png")
    print(f"{missed} goals not reached. Pictures and numbers: {out}")
    return 0


def _job(home: Path, wanted: str, given: argparse.Namespace, definitions: dict[str, Any]) -> dict[str, Any]:
    home.mkdir()
    job: dict[str, Any] = {"found": str(home / "found.json"), "document": str(home / "document.json"), "definitions": str(home / "definitions.json")}
    if wanted.endswith(".json"):
        document = json.loads(Path(wanted).read_text(encoding="utf-8"))
        job |= {"name": Path(wanted).name.split(".")[0], "files": {}}
    else:
        laid = prepare.lay(home, given.url, wanted, given.words, texts.nearest(given.language), given.picture)
        document = laid["document"]
        (home / "answer.json").write_text(json.dumps({"result": laid}), encoding="utf-8")
        job |= {"name": wanted.replace(":", "-"), "answer": str(home / "answer.json"), "sheet": laid["sheet"], "files": prepare.files(home)}
    Path(job["document"]).write_text(json.dumps(document), encoding="utf-8")
    known = with_pictures(definitions, document) if given.picture or job["files"] else definitions
    Path(job["definitions"]).write_text(json.dumps(known), encoding="utf-8")
    return job


def with_pictures(definitions: dict[str, Any], document: dict[str, Any]) -> dict[str, Any]:
    """The server has never seen the pictures of the workflow. Its list of files gets their names, or the page would call them missing."""
    nodes = [*document["nodes"], *(node for each in document.get("definitions", {}).get("subgraphs", []) for node in each["nodes"])]
    known = json.loads(json.dumps(definitions))
    for node in nodes:
        values = node.get("widgets_values")
        entry = known.get(node["type"], {}).get("input", {}).get("required", {}).get("image")
        if isinstance(values, list) and values and isinstance(values[0], str) and entry:
            options = entry[0] if isinstance(entry[0], list) else entry[1].setdefault("options", [])
            options.append(values[0])
    return known


def report(name: str, found: dict[str, Any], definitions: dict[str, Any]) -> tuple[dict[str, Any], str]:
    levels = []
    for index, read in enumerate(found["levels"]):
        shots = [Image.open(path).convert("RGB") for path in read["shots"]]
        levels.append((read["name"], *judge.level(read, shots, outside=index == 0)))
    before, now, later = ({id: node for id, node in found[when].items() if node.get("class_type") in definitions} for when in ("before", "now", "later"))
    unknown = len(found["before"]) - len(before)
    differs, later = differences(before, now, {}, definitions), differences(now, later, {}, definitions)
    said = [*found["said"], *([f"{unknown} nodes are unknown to this ComfyUI and were not compared"] if unknown else [])]
    whole = judge.whole({
        "changed": int(found["opened"]["changed"]), "undo": found["opened"]["undo"], "changed_inside": int(found["after"]["changed"]),
        "job": len(differs) + len(later), "seconds": round(found["milliseconds"] / 1000, 1),
    })
    result = {
        "workflow": name, "whole": {value.name: value.told() for value in whole}, "changed_in_the_file": found["opened"]["where"], "changed_in_the_file_after_a_look_inside": found["after"]["where"],
        "job_differences": differs, "job_differences_after_a_look_inside": later, "said": said,
        "levels": [{"name": level, "values": {value.name: value.told() for value in values}, "places": places} for level, values, places in levels],
    }
    changed = list(dict.fromkeys([*found["opened"]["where"], *found["after"]["where"]]))
    told = [f"changed in the file: {line}" for line in changed[:3]] + ([f"and {len(changed) - 3} more in the file"] if len(changed) > 3 else [])
    return result, _table(name, whole, levels, [*told, *differs, *later, *said])


def _table(name: str, whole: list[Value], levels: list[tuple[str, list[Value], dict[str, Any]]], said: list[str]) -> str:
    short = ["outside", *(level.removeprefix(f"{name}.") for level, _, _ in levels[1:])]
    lines = [f"# {name}", "", "| | goal |" + "".join(f" {each} |" for each in short), "|---|---|" + "---|" * len(short)]
    lines += [f"| {value.says} | {_goal(value)} | {_shown(value)} |" + " |" * (len(short) - 1) for value in whole]
    for index, value in enumerate(levels[0][1]):
        row = [values[index] for _, values, _ in levels]
        goals = list(dict.fromkeys(_goal(each) for each in row))
        lines.append(f"| {value.says} | {', inside '.join(goals)} |" + "".join(f" {_shown(each)} |" for each in row))
    for title, (_, _, places) in zip(short, levels):
        lines += ["", f"{title}:"]
        for key in ("text_smallest", "contrast"):
            lines.append(f"- {'smallest text' if key == 'text_smallest' else 'lowest contrast'}: " + "; ".join(f"\"{text['text']}\" {text['px' if key == 'text_smallest' else key]}" for text in places[key]))
        for key in ("hidden", "overlaps", "lines_over", "red", "notices"):
            if places[key]:
                lines.append(f"- {judge.GOALS[key][0]}: " + "; ".join(places[key][:5]) + (f"; and {len(places[key]) - 5} more" if len(places[key]) > 5 else ""))
    return "\n".join([*lines, *([""] + [f"- {line}" for line in said] if said else [])]) + "\n"


def _goal(value: Value) -> str:
    low, high = value.goal
    if value.goal == FREE:
        return "none"
    if low == high:
        return f"{low:g}"
    return f"{low:g} or more" if high == float("inf") else f"{low:g} to {high:g}"


def _shown(value: Value) -> str:
    return "nothing there" if value.value is None else f"{value.value:g}" + {True: "", False: " (no)", None: ""}[value.reached]


def beside(ours: Path, target: Path, out: Path) -> None:
    """Ours on the left, the target on the right, equally high."""
    left, right = Image.open(ours).convert("RGB"), Image.open(target).convert("RGB")
    right = right.resize((round(right.width * left.height / right.height), left.height), Image.LANCZOS)
    both = Image.new("RGB", (left.width + 20 + right.width, left.height), "white")
    both.paste(left, (0, 0))
    both.paste(right, (left.width + 20, 0))
    both.save(out)


if __name__ == "__main__":
    sys.exit(main())
