"""The workflows: every action and tool is pinned, no token stays in a checkout, every job has an end, and a suite runs whenever a file changes that its tests read."""
import ast
import re
import tomllib
from fnmatch import fnmatch
from functools import cache
from pathlib import Path

from source import ROOT, files, name, tree


@cache
def places(path: Path) -> dict[str, tuple[Path, int]]:
    """Where in the repository the file looks, starting from its own place: `Path(__file__).parents[2] / "data" / "errors.json"`."""
    known: dict[str, Path] = {}
    found: dict[str, tuple[Path, int]] = {}

    def lead(node: ast.AST) -> Path | None:
        match node:
            case ast.Name(id=own):
                return known.get(own)
            case ast.Call(func=ast.Name(id="Path"), args=[ast.Name(id="__file__")]):
                return path
            case ast.Call(func=ast.Name(id="str" | "Path"), args=[inside, *_]):
                return lead(inside)
            case ast.Call(func=ast.Attribute(value=inside, attr="resolve" | "absolute"), args=[]):
                return lead(inside)
            case ast.Attribute(value=inside, attr="parent"):
                return up.parent if (up := lead(inside)) else None
            case ast.Subscript(value=ast.Attribute(value=inside, attr="parents"), slice=ast.Constant(value=int(much))):
                return up.parents[much] if (up := lead(inside)) and much < len(up.parents) else None
            case ast.BinOp(left=left, op=ast.Div(), right=ast.Constant(value=str(word))):
                return up / word if (up := lead(left)) else None
        return None

    for one in ast.walk(tree(path)):
        if isinstance(one, ast.Assign) and isinstance(one.targets[0], ast.Name) and (to := lead(one.value)):
            known[one.targets[0].id] = to
    for one in ast.walk(tree(path)):
        if isinstance(one, ast.BinOp) and (to := lead(one)) and to.exists() and to.is_relative_to(ROOT):
            found[to.relative_to(ROOT).as_posix()] = (to, one.lineno)
    return found


def covers(filters: list[str], file: str) -> bool:
    hit = False
    for one in filters:
        pattern = one.removeprefix("!")
        if file == pattern or fnmatch(file, pattern.replace("**", "*")) or pattern.endswith("/**") and file.startswith(pattern[:-2]):
            hit = not one.startswith("!")
    return hit


SINCE = {"license-files": 77, "license-expression": 77}
"""The first setuptools that knows a key of [project]."""


def packages() -> list[tuple[str, int, str]]:
    wrong = []
    for path in files("*pyproject.toml"):
        told = tomllib.loads(path.read_text(encoding="utf-8"))
        project = told.get("project", {})
        keys = {*project} | ({"license-expression"} if isinstance(project.get("license"), str) else set())
        for need in told.get("build-system", {}).get("requires", []):
            least = re.fullmatch(r"setuptools\s*>=\s*(\d+).*", need)
            for key in keys & SINCE.keys():
                if least and int(least[1]) < SINCE[key]:
                    wrong.append((name(path), 2, f"{need} cannot read {key}, which came with {SINCE[key]}"))
    return wrong


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = packages()
    for path in files(".github/workflows/*.yml"):
        text, file = path.read_text(encoding="utf-8"), name(path)
        lines = text.splitlines()
        for number, line in enumerate(lines, 1):
            if (used := re.search(r"uses:\s*(\S+)", line)) and not used[1].startswith("./") and not re.search(r"@[0-9a-f]{40}$", used[1]):
                wrong.append((file, number, f"{used[1]} can change from one day to the next: name the commit"))
            if "actions/checkout@" in line and "persist-credentials: false" not in "\n".join(lines[number - 1:number + 8]):
                wrong.append((file, number, "the checkout keeps the job's token: persist-credentials: false"))
            if (gets := re.search(r"pip install (.*)", line)) and "-r " not in gets[1] and "--no-index" not in gets[1]:
                loose = [word for word in re.sub(r"[\"']", "", gets[1]).split() if re.fullmatch(r"[A-Za-z][\w\-\[\]]*(?:[<>~].*)?", word) and "$" not in word]
                if loose:
                    wrong.append((file, number, f"{', '.join(loose)} is whatever is newest that day: pin it"))
            if re.search(r"pip wheel|-m build\b", line) and "isolation" not in line:
                wrong.append((file, number, "the package is built with whatever build tool is newest that day: --no-build-isolation, with a pinned one"))
            if re.search(r"cancel-in-progress:\s*true", line):
                wrong.append((file, number, "on a busy branch no run ever ends: cancel only on pull_request"))
            if re.match(r"\s*(?:- )?(?:run: )?\s*cargo (?:build|test|clippy|install)\b", line) and "--locked" not in line:
                wrong.append((file, number, "cargo without --locked takes other versions than the lock file"))
        jobs = re.split(r"^  (?=[\w-]+:\s*$)", text.partition("\njobs:\n")[2], flags=re.M)
        for job in jobs[1:]:
            if "timeout-minutes:" not in job and "uses: ./" not in job:
                wrong.append((file, text.count("\n", 0, text.index(job)) + 1, f"the job {job.split(':')[0]} has no timeout-minutes"))
        filters = re.findall(r"^\s+- \"([^\"]+)\"$", text.partition("\njobs:")[0].partition("pull_request:")[2], re.M) or re.findall(r"\"([^\"]+)\"", (re.search(r"pull_request:\s*\n\s*paths: \[(.*)\]", text) or ["", ""])[1])
        if not filters:
            continue
        own = [one.removesuffix("/**") for one in filters if one.endswith("/**") and not one.startswith("!")]
        for module in own[:1] + (["addons"] if "addons" in own else []):
            for script in files(f"{module}/**/*.py", f"{module}/*.py"):
                if not covers(filters, name(script)):
                    continue
                for read, (to, line) in places(script).items():
                    inside = [read] if to.is_file() else []
                    if any(not covers(filters, one) for one in inside):
                        wrong.append((name(script), line, f"it reads {read}, and {file} does not run when that changes"))
    return wrong
