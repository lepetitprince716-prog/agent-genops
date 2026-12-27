"""Run the tests of every part at once: `python underlight/check.py [--share 1/2] [part ...]`.

In the whole repository the types, lint rules and scans of `tools/guards` come first.
A part's `test_*.py` files are found in its packages. A `tests` folder with a `__main__.py` brings its own runner.
`--share 1/5` takes a fifth of the work, so that five computers do what one would. Together they run every suite once.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIMIT = 480
# Suites run side by side, so none of them may take every core for its arithmetic.
THREADS = dict.fromkeys(("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"), "2")
# A test that needs a certain computer pretends it itself. All others see one of these, and one that passes on the small one alone is found by the large one.
COMPUTERS = {name: json.dumps({"card": f"a {name} card", "card_gb": card, "memory_gb": memory, "model_folders": []}) for name, card, memory in (("small", 3, 4), ("large", 24, 64))}
SLOWER: dict[str, str] = {}
WATCHED = """
import faulthandler, os, sys, unittest
faulthandler.dump_traceback_later(int(sys.argv.pop(1)), exit=True)
# The Python that comes with ComfyUI's portable leaves out this folder and PYTHONPATH.
sys.path[:0] = ["", *filter(None, os.environ.get("PYTHONPATH", "").split(os.pathsep))]
class Loader(unittest.TestLoader):
    # A file that needs ComfyUI says so while it is imported. Named one by one, unittest would take that for a fault.
    def loadTestsFromName(self, name, module=None):
        try:
            return super().loadTestsFromName(name, module)
        except unittest.SkipTest as why:
            return self.suiteClass([type("Skipped", (unittest.TestCase,), {"test_file": unittest.skip(f"{name}: {why}")(lambda self: None)})("test_file")])
unittest.main(module=None, testLoader=Loader())
"""
# These take minutes and run beside their part instead of in it.
APART = ("cards/tour/sweep", "cards/tour")
# Too long for one suite: each of their files is one.
BY_FILE = ("training",)
SECONDS = {
    "canvas/cwc": 255, "training/test_training": 205, "setup": 200, "poster": 170, "stage": 135, "drawings": 125, "change": 120, "trace": 115, "hub": 110, "export": 100,
    "grade": 95, "cards": 80, "keep": 80, "doctor": 70, "cards/tour": 70, "cards/tour/sweep": 200, "flats": 70, "desk": 65, "editor": 60, "connect": 55, "light": 55, "ink": 40, "models": 40,
    "workshop": 40, "solid": 35, "circle": 35, "drawers": 30, "training/test_outside": 30, "beyond": 25,
}
"""About what a suite takes on GitHub's Windows. The others take less than twenty-five seconds. A wrong number costs time and no test."""


def suites(part: str) -> list[tuple[str, Path, list[str]]]:
    runners = [path.parent for path in sorted((HERE / part).glob("**/tests/__main__.py"))]
    found = [(f"{part}/{folder.parent.relative_to(HERE / part).as_posix()}".removesuffix("/."), folder.parent, [str(folder)]) for folder in runners]
    loose = {part: [], **{name: [] for name in APART if name.startswith(f"{part}/")}}
    for path in sorted((HERE / part).glob("**/test_*.py")):
        if not any(path.is_relative_to(folder) for folder in runners):
            loose[next((name for name in loose if name != part and path.is_relative_to(HERE / name)), part)].append(path)
    if part in BY_FILE:
        loose = {f"{part}/{path.stem}": [path] for path in loose[part]}
    for name, tests in loose.items():
        if tests or (name == part and not runners):
            found.append((name, HERE.parent, ["-c", WATCHED, str(LIMIT), *(".".join(("underlight", *path.relative_to(HERE).with_suffix("").parts)) for path in tests or [HERE / part])]))
    return found


@contextmanager
def called_underlight() -> Iterator[None]:
    """The tests say `underlight`. A piece of the pack lies in a folder of another name, and a package of that one name leads there."""
    if HERE.name == "underlight":
        yield
        return
    with tempfile.TemporaryDirectory() as folder:
        leads = Path(folder, "underlight")
        leads.mkdir()
        (leads / "__init__.py").write_text(f"__path__, __file__ = [{str(HERE)!r}], {str(HERE / '__init__.py')!r}\nexec(compile(open(__file__, encoding='utf-8').read(), __file__, 'exec'))\n", encoding="utf-8")
        os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, (folder, os.environ.get("PYTHONPATH"))))
        yield


def dealt(found: list[tuple[str, Path, list[str]]], mine: int = 1, of: int = 1) -> list[tuple[str, Path, list[str]]]:
    """The suites of one computer out of several, the longest first. Each goes to the computer that has the least to do so far."""
    hands: list[list[tuple[str, Path, list[str]]]] = [[] for _ in range(of)]
    busy = [0] * of
    for suite in sorted(found, key=lambda suite: (-SECONDS.get(suite[0], 15), suite[0])):
        least = busy.index(min(busy))
        hands[least].append(suite)
        busy[least] += SECONDS.get(suite[0], 15)
    return hands[mine - 1]


def run(suite: tuple[str, Path, list[str]]) -> tuple[str, float, bool, str]:
    name, folder, words = suite
    began = time.monotonic()
    # A file instead of a pipe: a program that a test left behind would keep a pipe open for ever.
    with tempfile.TemporaryFile() as told:
        try:
            code = subprocess.run([sys.executable, "-B", *words], cwd=folder, stdout=told, stderr=subprocess.STDOUT, env={**THREADS, "UNDERLIGHT_TESTS": "1", "UNDERLIGHT_PRETEND": COMPUTERS["small"], **os.environ, **SLOWER, "PYTHONUTF8": "1"}, timeout=LIMIT + 30).returncode
        except subprocess.TimeoutExpired:
            code = None
        told.seek(0)
        text = told.read().decode("utf-8", "replace").replace("\r\n", "\n")
    if code is None:
        text += f"\nstopped after {LIMIT + 30} s"
    # unittest calls zero tests a success before Python 3.12
    return name, time.monotonic() - began, code == 0 and not re.search(r"^Ran 0 tests", text, re.MULTILINE), text


def share(text: str) -> tuple[int, int]:
    mine, of = (int(number) for number in text.split("/"))
    if not 1 <= mine <= of:
        raise ValueError(text)
    return mine, of


def main() -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("parts", nargs="*", metavar="part")
    asked.add_argument("--share", type=share, default=(1, 1), metavar="1/5")
    asked.add_argument("--computer", choices=[*COMPUTERS], default="small", help="what the tests take this computer for")
    asked.add_argument("--slower", type=int, default=0, metavar="6", help="run them on a computer that is so many times slower: a test that hangs on its speed fails every time, and not on a busy morning")
    asked.add_argument("--no-guards", action="store_true", help="leave out tools/guards, which looks at the whole repository")
    asked = asked.parse_args()
    os.environ["UNDERLIGHT_PRETEND"] = COMPUTERS[asked.computer]
    if asked.slower:
        SLOWER.update(BUSY=str(asked.slower), PYTHONPATH=os.pathsep.join(filter(None, [str(HERE.parent / "tools" / "guards" / "busy"), os.environ.get("PYTHONPATH", "")])))
    parts = asked.parts or sorted({p.relative_to(HERE).parts[0] for p in HERE.glob("*/**/test_*.py")})
    failed = []
    guards = HERE.parent / "tools" / "guards"
    if guards.is_dir() and not (asked.parts or asked.no_guards or os.environ.get("CI")):
        if subprocess.run([sys.executable, "-B", str(guards)], cwd=HERE.parent, timeout=900, check=False).returncode:
            failed.append("guards")
    with called_underlight(), ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as pool:
        for name, seconds, good, text in pool.map(run, dealt([suite for part in parts for suite in suites(part)], *asked.share)):
            print(f"{'ok  ' if good else 'FAIL'} {name:12} {seconds:5.1f} s  {(text.strip().splitlines() or [''])[-1]}", flush=True)
            if not good:
                failed.append(name)
                print(text)
    if failed:
        print("failed:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
