"""Run the tests side by side: `python -B underlight/canvas/cwc/tests [name ...]`, for example `ingest layout_stack`."""
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONE = "--one"


def run_one(name: str) -> int:
    sys.path.insert(0, str(HERE.parents[1]))
    suite = unittest.defaultTestLoader.loadTestsFromName(f"cwc.tests.{name}")
    result = unittest.TextTestRunner().run(suite)
    return 0 if result.wasSuccessful() and (result.testsRun or result.skipped) else 1


def run_all(names: list[str]) -> int:
    began, failed, ran, skipped = time.monotonic(), 0, 0, 0

    def run(name: str) -> tuple[str, subprocess.CompletedProcess]:
        command = [sys.executable, "-B", str(HERE), ONE, name]
        return name, subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})

    cores = os.cpu_count() or 2
    # Somebody may be working on this computer. A CI runner has nothing else to do.
    with ThreadPoolExecutor(max_workers=cores if os.environ.get("CI") else max(1, cores // 2)) as pool:
        for name, done in pool.map(run, names):
            lines = done.stderr.splitlines()
            ran += next((int(line.split()[1]) for line in reversed(lines) if line.startswith("Ran ")), 0)
            skipped += next((int(line.rsplit("skipped=", 1)[1].rstrip(")")) for line in reversed(lines) if "skipped=" in line), 0)
            if done.returncode:
                failed += 1
                print(f"FAIL {name}\n{done.stderr}", flush=True)
    print(f"{ran} tests, {skipped} skipped, {failed} of {len(names)} files failed, {time.monotonic() - began:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == [ONE]:
        sys.exit(run_one(sys.argv[2]))
    wanted = [f"test_{name.removeprefix('test_').removesuffix('.py')}" for name in sys.argv[1:]]
    sys.exit(run_all(wanted or sorted(path.stem for path in HERE.glob("test_*.py"))))
