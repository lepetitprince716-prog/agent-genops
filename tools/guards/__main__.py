"""Everything a machine can find without running the desk: `python tools/guards [check ...]`.

`--setup` fetches the pinned developer tools into this folder once (Python 3.12 and Node.js are needed). Without them the
checks that need none still run and the others say so. `--count` writes the lower numbers into counts.json after findings were mended:
what stood in the code when a check came is counted there by file, and a count may only fall. `--count --new <check>` writes them for a check that is new.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COUNTS = HERE / "counts.json"
SCANS = sorted(path.stem for path in (HERE / "scans").glob("*.py") if path.stem != "__init__")
BIN = HERE / ".venv" / ("Scripts" if os.name == "nt" else "bin")

Found = list[tuple[str, int, str, str]]
"""File, line, rule and what is wrong."""

NEVER = re.compile(r"TS(1\d{3}|2304|2305|2307|2552|2614|2724|18004)|F82[12]|reportUndefinedVariable|no-undef|syntax|invalid-syntax|syntax-check")
"""Rules that are never right: a name or a module that does not exist, a file that cannot be read. No count forgives them."""


class Missing(Exception):
    pass


def run(words: list[str], good: tuple[int, ...] = (0, 1)) -> str:
    done = subprocess.run(words, cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace", timeout=600, check=False)
    if done.returncode not in good:
        raise RuntimeError(f"{Path(words[0]).name} ended with {done.returncode}\n{done.stderr[-2000:]}{done.stdout[-2000:]}")
    return done.stdout


def tool(name: str) -> str:
    path = BIN / (f"{name}.exe" if os.name == "nt" else name)
    if not path.is_file():
        raise Missing
    return str(path)


def node(entry: str) -> list[str]:
    path = HERE / "node_modules" / entry
    if not path.is_file():
        raise Missing
    return ["node", str(path)]


def here(path: str | Path) -> str:
    path = Path(path)
    return (path.resolve().relative_to(ROOT) if path.is_absolute() else path).as_posix()


def ruff() -> Found:
    told = json.loads(run([tool("ruff"), "check", "--no-cache", "--config", str(HERE / "ruff.toml"), "--output-format", "json", "."]))
    return [(here(one["filename"]), one["location"]["row"], one["code"] or "syntax", one["message"]) for one in told]


def types() -> Found:
    told = json.loads(run([*node("pyright/index.js"), "-p", str(HERE / "pyright.json"), "--pythonpath", tool("python"), "--outputjson"]))
    return [(here(one["file"]), one["range"]["start"]["line"] + 1, one.get("rule", "syntax"), one["message"].split("\n")[0]) for one in told["generalDiagnostics"] if one["severity"] == "error"]


def page_types() -> Found:
    found = []
    for line in run([*node("typescript/lib/tsc.js"), "-p", str(HERE / "tsconfig.json"), "--pretty", "false"], (0, 1, 2)).splitlines():
        if ": error TS" not in line:
            continue
        where, _, what = line.partition(": error ")
        file, _, at = where.rpartition("(")
        rule, _, said = what.partition(": ")
        found.append((here(HERE / file if not Path(file).is_absolute() and not (ROOT / file).is_file() else ROOT / file), int(at.split(",")[0]), rule, said))
    return found


def eslint() -> Found:
    told = json.loads(run([*node("eslint/bin/eslint.js"), "--config", str(HERE / "eslint.config.js"), "--format", "json", "underlight", "addons"]))
    return [(here(one["filePath"]), said["line"], said["ruleId"] or "syntax", said["message"]) for one in told for said in one["messages"]]


def workflows() -> Found:
    told = json.loads(run([tool("actionlint"), "-shellcheck=", "-format", "{{json .}}"]) or "[]")
    return [(here(one["filepath"]), one["line"], one["kind"], one["message"]) for one in told or []]


def reasoned(file: str, line: int) -> bool:
    """`# guards: why` at the end of a line lets it pass the scans. The reason has to be there."""
    lines = (ROOT / file).read_text(encoding="utf-8", errors="replace").splitlines() if (ROOT / file).is_file() else []
    return 0 < line <= len(lines) and bool(re.search(r"(?:#|//|/\*|<!--) guards: \w+ \w+", lines[line - 1]))


def scan(name: str) -> Callable[[], Found]:
    return lambda: [(file, line, name, said) for file, line, said in importlib.import_module(f"scans.{name}").found(ROOT) if not reasoned(file, line)]


CHECKS: dict[str, Callable[[], Found]] = {"ruff": ruff, "types": types, "page_types": page_types, "eslint": eslint, "workflows": workflows, **{name: scan(name) for name in SCANS}}


def over(found: Found, known: dict[str, int]) -> tuple[Found, list[str]]:
    """What is more than was counted, and what is less. Which one of several alike is the new one nobody can say, so all are shown."""
    now = Counter(f"{file} {rule}" for file, _, rule, _ in found)
    more = [one for one in found if NEVER.fullmatch(one[2]) or now[f"{one[0]} {one[2]}"] > known.get(f"{one[0]} {one[2]}", 0)]
    return more, [key for key, count in known.items() if now[key] < count]


def setup() -> None:
    subprocess.run([sys.executable, "-m", "venv", str(HERE / ".venv")], check=True, timeout=300)
    subprocess.run([str(BIN / "python"), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(HERE / "requirements.txt")], check=True, timeout=600)
    subprocess.run(["npm.cmd" if os.name == "nt" else "npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=HERE, check=True, timeout=600)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")  # type: ignore[union-attr]
    sys.path.insert(0, str(HERE))
    asked = argparse.ArgumentParser(prog="python tools/guards", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("checks", nargs="*", choices=[*CHECKS, []], metavar="check", help=" ".join(CHECKS))
    asked.add_argument("--setup", action="store_true")
    asked.add_argument("--count", action="store_true")
    asked.add_argument("--new", action="append", default=[], metavar="check", help="a check that is counted for the first time")
    given = asked.parse_args()
    if given.setup:
        setup()
        return 0
    if (own := BIN / ("python.exe" if os.name == "nt" else "python")).is_file() and Path(sys.prefix).resolve() != (HERE / ".venv").resolve():
        return subprocess.run([str(own), "-B", str(HERE), *sys.argv[1:]], check=False, timeout=900).returncode
    counts: dict[str, dict[str, int]] = json.loads(COUNTS.read_text(encoding="utf-8")) if COUNTS.is_file() else {}
    in_ci, red, away = bool(os.environ.get("CI")), [], []

    def one(name: str) -> tuple[str, float, Found | Exception]:
        began = time.monotonic()
        try:
            return name, time.monotonic() - began, CHECKS[name]()
        except ModuleNotFoundError:
            return name, time.monotonic() - began, Missing()
        except Exception as error:
            return name, time.monotonic() - began, error

    began = time.monotonic()
    with ThreadPoolExecutor(6) as pool:
        for name, _, found in pool.map(one, given.checks or CHECKS):
            if isinstance(found, Missing):
                away.append(name)
                continue
            if isinstance(found, Exception):
                red.append(name)
                print(f"RED  {name}: {type(found).__name__}: {found}")
                continue
            more, less = over(found, counts.get(name, {}))
            if given.count and (name in given.new or all(NEVER.fullmatch(one[2]) for one in more)):
                counts[name] = dict(sorted(Counter(f"{file} {rule}" for file, _, rule, _ in found if not NEVER.fullmatch(rule)).items()))
                more, less = [one for one in more if NEVER.fullmatch(one[2])], []
                if not more:
                    continue
            for file, line, rule, said in more:
                print(f"{file}:{line}: {rule}: {said}")
            if less:
                print(f"{name}: fewer findings than counts.json says, which is good. Write the lower numbers down with `python tools/guards --count {name}`:", *less[:10], sep="\n  ")
            if more or less:
                red.append(name)
            print(f"{'RED ' if more or less else 'ok  '} {name}")
    if given.count:
        COUNTS.write_text(json.dumps({name: counted for name, counted in sorted(counts.items()) if counted}, indent=1) + "\n", encoding="utf-8", newline="\n")
    if away:
        print(f"{'RED ' if in_ci else 'NOT RUN'} {', '.join(away)}: the tools are not here. `python tools/guards --setup` fetches them.")
    print(f"{time.monotonic() - began:.0f} s", "red: " + ", ".join(red) if red else "")
    return 1 if red or away and in_ci else 0


if __name__ == "__main__":
    sys.exit(main())
