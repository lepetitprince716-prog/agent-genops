"""A program we start has an end and says in which encoding it speaks."""
from pathlib import Path

from source import calls, dotted, given, is_test, name, python

ENDS = {"subprocess.run", "subprocess.check_output", "subprocess.check_call", "subprocess.call"}


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong = []
    for path, module in python():
        for call in calls(module):
            called = dotted(call.func)
            spread = any(key.arg is None for key in call.keywords)
            if called in ENDS and not spread and given(call, "timeout") is None:
                wrong.append((name(path), call.lineno, f"{called} without timeout= waits for ever when the program hangs"))
            if called in {*ENDS, "subprocess.Popen"} and not spread and (given(call, "text") or given(call, "universal_newlines")) and given(call, "encoding") is None:
                wrong.append((name(path), call.lineno, f"{called} with text= and no encoding= reads what a Windows of another language makes of it"))
            if not is_test(path) and called.endswith((".communicate", ".wait")) and not call.args and given(call, "timeout") is None and called.split(".")[-2] in {"process", "program", "ran", "running", "child", "proc"}:
                wrong.append((name(path), call.lineno, f"{called}() without a timeout waits for ever when the program hangs"))
            if called in {"urlopen", "urllib.request.urlopen", "request.urlopen", "socket.create_connection", "requests.get", "requests.post"} and given(call, "timeout") is None and len(call.args) < 2 and not spread:
                wrong.append((name(path), call.lineno, f"{called} without timeout= waits for ever for a silent place"))
    return wrong
