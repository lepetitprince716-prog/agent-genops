"""A name that is only written as a text has to be there: what `__all__` offers, and what a test replaces with `mock.patch("a.b.c")`."""
import ast
from functools import cache
from pathlib import Path

from source import ROOT, calls, dotted, name, python, tree


@cache
def given(path: Path) -> set[str]:
    """What a module can be asked for. A star or a `__getattr__` can give anything."""
    found: set[str] = set()
    for one in ast.walk(tree(path)):
        match one:
            case ast.FunctionDef(name=own) | ast.AsyncFunctionDef(name=own) | ast.ClassDef(name=own):
                found.add("*" if own == "__getattr__" else own)
            case ast.Import(names=names) | ast.ImportFrom(names=names):
                found |= {(alias.asname or alias.name).split(".")[0] for alias in names}
            case ast.Name(id=own, ctx=ast.Store()) | ast.ExceptHandler(name=str(own)):
                found.add(own)
            case ast.Global(names=own) | ast.Nonlocal(names=own):
                found |= {*own}
    return found


def there(parts: list[str]) -> bool | None:
    """Whether `parts` leads to something. None for modules that are not ours."""
    for much in range(len(parts), 0, -1):
        for path in (ROOT.joinpath(*parts[:much]).with_suffix(".py"), ROOT.joinpath(*parts[:much], "__init__.py")):
            if path.is_file():
                return much == len(parts) or bool({"*", parts[much]} & given(path)) or ROOT.joinpath(*parts[: much + 1]).is_dir()
    return None


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = []
    for path, module in python():
        for one in module.body:
            if isinstance(one, ast.Assign) and dotted(one.targets[0]) == "__all__" and isinstance(one.value, (ast.List, ast.Tuple)):
                has = given(path)
                wrong += [(name(path), each.lineno, f"`{each.value}` stands in __all__ and is not there") for each in one.value.elts
                          if isinstance(each, ast.Constant) and not {"*", each.value} & has and not (path.parent / f"{each.value}.py").exists() and not (path.parent / str(each.value)).is_dir()]
        for call in calls(module):
            if dotted(call.func) in {"mock.patch", "patch", "unittest.mock.patch"} and call.args and isinstance(target := call.args[0], ast.Constant) and isinstance(target.value, str):
                if there(target.value.split(".")) is False and not any(key.arg == "create" for key in call.keywords):
                    wrong.append((name(path), call.lineno, f"the test replaces `{target.value}`, which is not there"))
    return wrong
