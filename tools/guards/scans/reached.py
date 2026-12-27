"""Code that nothing ever reaches: after a return, a raise or sys.exit in the same block, and tests written below the line that runs them."""
import ast
from collections.abc import Iterator

from source import dotted, name, python

ENDS = (ast.Return, ast.Raise, ast.Continue, ast.Break)


def leaves(one: ast.stmt) -> bool:
    return isinstance(one, ENDS) or isinstance(one, ast.Expr) and isinstance(one.value, ast.Call) and dotted(one.value.func) in {"sys.exit", "os._exit", "unittest.main"}


def is_main(one: ast.stmt) -> bool:
    return isinstance(one, ast.If) and isinstance(one.test, ast.Compare) and dotted(one.test.left) == "__name__"


def found(_: object) -> Iterator[tuple[str, int, str]]:
    for path, module in python():
        for node in ast.walk(module):
            for block in (getattr(node, part, None) for part in ("body", "orelse", "finalbody")):
                if not isinstance(block, list):
                    continue
                for one, after in zip(block, block[1:]):
                    # A generator that yields nothing says so with a yield behind its return.
                    bare = isinstance(after, ast.Expr) and isinstance(after.value, ast.Yield)
                    if leaves(one) and not bare:
                        yield name(path), after.lineno, "nothing ever gets here"
        for one, after in zip(module.body, module.body[1:]):
            if is_main(one):
                yield name(path), after.lineno, "this is below the line that starts the file, so it is not there yet when the file runs"
