"""Run the tests of every part at once: `python underlight/check.py [--share 1/2] [part ...]`.

A part's `test_*.py` files are found in its packages. A `tests` folder with a `__main__.py` brings its own runner.
`--share 1/2` takes every second suite, so that two computers do the work of one.
"""
import argparse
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
APART = ("cards/tour",)
# The longest begin first, and two computers get as much of them each.
LONGEST = ("desk", "cards", "training", "canvas/cwc", "drawings", "poster")


def suites(part: str) -> list[tuple[str, Path, list[str]]]:
    runners = [path.parent for path in sorted((HERE / part).glob("**/tests/__main__.py"))]
    found = [(f"{part}/{folder.parent.relative_to(HERE / part).as_posix()}".removesuffix("/."), folder.parent, [str(folder)]) for folder in runners]
    loose = {part: [], **{name: [] for name in APART if name.startswith(f"{part}/")}}
    for path in sorted((HERE / part).glob("**/test_*.py")):
        if not any(path.is_relative_to(folder) for folder in runners):
            loose[next((name for name in loose if name != part and path.is_relative_to(HERE / name)), part)].append(path)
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


def longest_first(found: list[tuple[str, Path, list[str]]]) -> list[tuple[str, Path, list[str]]]:
    return sorted(found, key=lambda suite: LONGEST.index(suite[0]) if suite[0] in LONGEST else len(LONGEST))


def run(suite: tuple[str, Path, list[str]]) -> tuple[str, float, bool, str]:
    name, folder, words = suite
    began = time.monotonic()
    # A file instead of a pipe: a program that a test left behind would keep a pipe open for ever.
    with tempfile.TemporaryFile() as told:
        try:
            code = subprocess.run([sys.executable, "-B", *words], cwd=folder, stdout=told, stderr=subprocess.STDOUT, env={**THREADS, **os.environ, "PYTHONUTF8": "1"}, timeout=LIMIT + 30).returncode
        except subprocess.TimeoutExpired:
            code = None
        told.seek(0)
        text = told.read().decode("utf-8", "replace").replace("\r\n", "\n")
    if code is None:
        text += f"\nstopped after {LIMIT + 30} s"
    # unittest calls zero tests a success before Python 3.12
    return name, time.monotonic() - began, code == 0 and not re.search(r"^Ran 0 tests", text, re.MULTILINE), text


def share(text: str) -> slice:
    mine, of = (int(number) for number in text.split("/"))
    if not 1 <= mine <= of:
        raise ValueError(text)
    return slice(mine - 1, None, of)


def main() -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("parts", nargs="*", metavar="part")
    asked.add_argument("--share", type=share, default=slice(None), metavar="1/2")
    asked = asked.parse_args()
    parts = asked.parts or sorted({p.relative_to(HERE).parts[0] for p in HERE.glob("*/**/test_*.py")})
    failed = []
    with called_underlight(), ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as pool:
        for name, seconds, good, text in pool.map(run, longest_first([suite for part in parts for suite in suites(part)])[asked.share]):
            print(f"{'ok  ' if good else 'FAIL'} {name:12} {seconds:5.1f} s  {(text.strip().splitlines() or [''])[-1]}", flush=True)
            if not good:
                failed.append(name)
                print(text)
    if failed:
        print("failed:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
