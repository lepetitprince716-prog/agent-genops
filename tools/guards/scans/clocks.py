"""A test must not hang on how fast a computer is: no measured time in an assertion, no short limit, no sleep instead of a condition."""
import ast
from pathlib import Path

from source import calls, dotted, given, name, python

CLOCKS = {"time.time", "time.monotonic", "time.perf_counter", "perf_counter", "monotonic"}
"""Not time.process_time: that counts the work of this program alone."""
WAITS = {"wait", "join", "get", "wait_for", "communicate", "result", "run", "urlopen", "create_connection", "ClientTimeout", "acquire", "timeout"}
SHORT = 5


def clock(node: ast.AST) -> bool:
    return any(dotted(call.func) in CLOCKS for call in calls(node))


def number(node: ast.AST | None) -> float | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool) else None


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = []
    for path, module in python(tests=True):
        for work in (one for one in ast.walk(module) if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))):
            timed = {dotted(target) for one in ast.walk(work) if isinstance(one, ast.Assign) and clock(one.value) for target in one.targets}
            for call in (one for one in calls(work) if dotted(one.func).startswith("self.assert") or dotted(one.func) in {"assertLess", "assertGreater"}):
                parts = {dotted(one) for argument in call.args[:2] for one in ast.walk(argument)} & timed - {""}
                if any(clock(argument) for argument in call.args[:2]) or parts:
                    wrong.append((name(path), call.lineno, "the assertion compares time that passed on this computer: count the work, or give the code a clock"))
            for one in ast.walk(work):
                if isinstance(one, ast.Assert) and clock(one.test):
                    wrong.append((name(path), one.lineno, "the assertion compares time that passed on this computer: count the work, or give the code a clock"))
        for one in ast.walk(module):
            if isinstance(one, ast.BinOp) and isinstance(one.op, ast.Sub) and isinstance(one.left, ast.Call) and dotted(one.left.func) in CLOCKS and (name(path), one.lineno) not in {(file, line) for file, line, _ in wrong}:
                wrong.append((name(path), one.lineno, "what else the computer does is measured too: count the work, or take time.process_time"))
        for call in calls(module):
            called = dotted(call.func)
            limit = number(given(call, "timeout"))
            if called.split(".")[-1] in WAITS and limit is not None and 0 < limit < SHORT:
                wrong.append((name(path), call.lineno, f"{limit:g} s is too short a limit for a busy computer: a test that passes never waits for it, so give it {SHORT} s or more"))
            if called in {"time.sleep", "sleep"} or called == "asyncio.sleep" and number(call.args[0] if call.args else None):
                wrong.append((name(path), call.lineno, "the test sleeps: wait for the condition it needs"))
    return wrong
