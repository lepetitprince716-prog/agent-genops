"""The forms of a picture are worked out once and kept beside the sheets, where the page reads them too."""
from __future__ import annotations

import hashlib
import struct
import time
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .forms import Forms

_HEAD = struct.Struct("<4sIII")
_MARK = b"ULF1"
_MOST = 60


def key_of(file: Path) -> str:
    from .forms import RULE

    return hashlib.sha256(file.read_bytes() + str(RULE).encode()).hexdigest()[:24]


def path_of(data: Path, key: str) -> Path:
    return data / "forms" / f"{key}.forms"


def write(data: Path, key: str, forms: Forms) -> None:
    """A head with width and height, then two blocks of half floats: lean, height and near for every point, and then rim."""
    import numpy as np

    path = path_of(data, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    height, width = forms.near.shape
    blocks = (np.dstack([forms.lean, forms.height, forms.near]), forms.rim)
    draft = path.with_suffix(f".{time.monotonic_ns()}.new")
    draft.write_bytes(zlib.compress(_HEAD.pack(_MARK, width, height, 0) + b"".join(np.ascontiguousarray(block, "<f2").tobytes() for block in blocks), 1))
    draft.replace(path)
    for old in sorted(path.parent.glob("*.forms"), key=lambda kept: kept.stat().st_mtime, reverse=True)[_MOST:]:
        old.unlink(missing_ok=True)


def read(data: Path, key: str) -> Forms | None:
    import numpy as np

    from .forms import Forms

    try:
        raw = zlib.decompress(path_of(data, key).read_bytes())
        mark, width, height, _ = _HEAD.unpack_from(raw)
        values = np.frombuffer(raw, "<f2", offset=_HEAD.size).astype(np.float32)
        surface, rim = values[: width * height * 4].reshape(height, width, 4), values[width * height * 4 :].reshape(height, width, 2)
    except (OSError, ValueError, zlib.error, struct.error):
        return None
    return Forms(surface[..., :2], surface[..., 2], surface[..., 3], rim) if mark == _MARK else None
