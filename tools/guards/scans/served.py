"""types/served.d.ts says what the desk's dataclasses and operations say."""
from pathlib import Path


def found(root: Path) -> list[tuple[str, int, str]]:
    import served

    kept, now = served.FILE.read_text(encoding="utf-8").splitlines(), served.written().splitlines()
    if kept == now:
        return []
    line = next((n for n, pair in enumerate(zip(kept, now), 1) if pair[0] != pair[1]), min(len(kept), len(now)))
    return [(served.FILE.relative_to(root).as_posix(), line, "an operation or a dataclass changed: run `python tools/guards/served.py`, then mend what page_types says")]
