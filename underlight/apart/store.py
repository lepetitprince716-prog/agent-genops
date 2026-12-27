"""The things of a picture are found once and kept beside the sheets, where the page reads them too."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .things import Found

_MOST = 80


def key_of(file: Path, things: str, marks: list[Path]) -> str:
    from .things import RULE

    whole = hashlib.sha256(f"{RULE} {things}".encode())
    for one in (file, *marks):
        whole.update(one.read_bytes())
    return whole.hexdigest()[:24]


def path_of(data: Path, key: str) -> Path:
    return data / "things" / f"{key}.npz"


def write(data: Path, key: str, found: list[Found]) -> None:
    import numpy as np

    path = path_of(data, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{key}.{time.monotonic_ns()}.new")
    with draft.open("wb") as file:
        np.savez_compressed(file, things=json.dumps([one.thing.told() for one in found]), **{f"cover{number}": np.rint(one.cover * 255).astype(np.uint8) for number, one in enumerate(found)})
    draft.replace(path)
    for old in sorted(path.parent.glob("*.npz"), key=lambda kept: kept.stat().st_mtime, reverse=True)[_MOST:]:
        old.unlink(missing_ok=True)


def read(data: Path, key: str) -> list[Found] | None:
    import zipfile

    import numpy as np

    from . import things

    try:
        with np.load(path_of(data, key), allow_pickle=False) as kept:
            told = json.loads(str(kept["things"]))
            return [things.Found(_thing(one), kept[f"cover{number}"].astype(np.float32) / 255) for number, one in enumerate(told)]
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return None


def _thing(told: dict) -> object:
    from . import things

    return things.read([told])[0]
