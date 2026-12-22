"""Run the tests of every part at once: `python underlight/check.py [part ...]`.

A part's `test_*.py` files are found in its packages. A `tests` folder with a `__main__.py` brings its own runner.
"""
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def suites(part: str) -> list[tuple[str, Path, list[str]]]:
    runners = [path.parent for path in sorted((HERE / part).glob("**/tests/__main__.py"))]
    found = [(f"{part}/{folder.parent.relative_to(HERE / part).as_posix()}".removesuffix("/."), folder.parent, [str(folder)]) for folder in runners]
    loose = [path for path in (HERE / part).glob("**/test_*.py") if not any(path.is_relative_to(folder) for folder in runners)]
    if loose or not runners:
        found.append((part, HERE.parent, ["-m", "unittest", "discover", "-s", f"{HERE.name}/{part}", "-p", "test_*.py", "-t", "."]))
    return found


def run(suite: tuple[str, Path, list[str]]) -> tuple[str, float, bool, subprocess.CompletedProcess]:
    name, folder, words = suite
    began = time.monotonic()
    done = subprocess.run([sys.executable, "-B", *words], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
    # unittest calls zero tests a success before Python 3.12
    good = done.returncode == 0 and not re.search(r"^Ran 0 tests", done.stderr, re.MULTILINE)
    return name, time.monotonic() - began, good, done


def main() -> int:
    parts = sys.argv[1:] or sorted({p.relative_to(HERE).parts[0] for p in HERE.glob("*/**/test_*.py")})
    failed = []
    with ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as pool:
        for name, seconds, good, done in pool.map(run, [suite for part in parts for suite in suites(part)]):
            tail = (done.stderr.strip() or done.stdout.strip()).splitlines()
            print(f"{'ok  ' if good else 'FAIL'} {name:12} {seconds:5.1f} s  {tail[-1] if tail else ''}", flush=True)
            if not good:
                failed.append(name)
                print(done.stdout, done.stderr, sep="\n")
    if failed:
        print("failed:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
