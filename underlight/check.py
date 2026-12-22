"""Run the tests of every part at once: `python underlight/check.py [part ...]`."""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(part: str) -> tuple[str, float, subprocess.CompletedProcess]:
    began = time.monotonic()
    command = [sys.executable, "-B", "-m", "unittest", "discover", "-s", f"{HERE.name}/{part}", "-p", "test_*.py", "-t", "."]
    done = subprocess.run(command, cwd=HERE.parent, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
    return part, time.monotonic() - began, done


def main() -> int:
    parts = sys.argv[1:] or sorted({p.relative_to(HERE).parts[0] for p in HERE.glob("*/**/test_*.py")})
    failed = 0
    with ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as pool:
        for part, seconds, done in pool.map(run, parts):
            tail = done.stderr.strip().splitlines()
            print(f"{'ok  ' if done.returncode == 0 else 'FAIL'} {part:12} {seconds:5.1f} s  {tail[-1] if tail else ''}", flush=True)
            if done.returncode:
                failed += 1
                print(done.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
