"""A function that a page shows with its arguments and what it gives back takes exactly those."""
import ast
import re
from collections import defaultdict
from collections.abc import Iterator

from source import ROOT, files, name, python

SPAN = re.compile(r"(?<!`)`((?:[\w]+\.)*\w+)\(([^`]*?)\) -> [^`]+`(?!`)", re.S)


def takes(function: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, str | None]:
    its = function.args
    every = [*its.posonlyargs, *its.args]
    given: dict[str, str | None] = {one.arg: None for one in every}
    given |= {one.arg: ast.unparse(value) for one, value in zip(every[len(every) - len(its.defaults):], its.defaults, strict=True)}
    given |= {one.arg: ast.unparse(value) if value else None for one, value in zip(its.kwonlyargs, its.kw_defaults, strict=True)}
    given |= {one.arg: None for one in (its.vararg, its.kwarg) if one}
    return {one: value for one, value in given.items() if one not in {"self", "cls"}}


def shown(text: str) -> dict[str, str | None] | None:
    try:
        return takes(ast.parse(f"def shown({text.replace('...', '**etc') if text.rstrip().endswith('...') and '=...' not in text else text}): ...").body[0])  # type: ignore[arg-type]
    except SyntaxError:
        return None


def functions(folder: str) -> dict[str, list[tuple[str, dict[str, str | None]]]]:
    known = defaultdict(list)
    for path, tree in python(tests=False):
        if name(path).startswith(folder):
            for node in ast.walk(tree):
                for inner in ast.iter_child_nodes(node):
                    if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        module = name(path).removesuffix(".py").replace("/", ".")
                        known[inner.name].append((f"{module}.{node.name}" if isinstance(node, ast.ClassDef) else module, takes(inner)))
    return known


def found(_: object) -> Iterator[tuple[str, int, str]]:
    for page in files("*.md"):
        text = page.read_text(encoding="utf-8")
        spans = [(at, given) for at in SPAN.finditer(text) if (given := shown(at[2])) is not None]
        if not spans:
            continue
        home = next(up for up in page.parents if up == ROOT or (up / "pyproject.toml").is_file() or (up / "__init__.py").is_file())
        known = functions("" if home == ROOT else name(home) + "/")
        for at, given in spans:
            *way, last = at[1].split(".")
            ones = [(where, real) for where, real in known.get(last, []) if not way or where.split(".")[-1] == way[-1]]
            line = text.count("\n", 0, at.start()) + 1
            if not ones:
                if way or last in known:
                    yield name(page), line, f"there is no `{at[1]}`"
                continue
            if not any(same(given, real) for _, real in ones):
                yield name(page), line, f"`{at[1]}` takes ({', '.join(one + (f'={value}' if value else '') for one, value in ones[0][1].items())})"


def same(given: dict[str, str | None], real: dict[str, str | None]) -> bool:
    if "etc" in given:
        return all(one in real for one in given if one != "etc")
    return list(given) == list(real) and all(value in (None, "...", real[one]) for one, value in given.items())
