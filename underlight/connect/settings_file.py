from __future__ import annotations

import codecs
import errno
import os
import shutil
import stat
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..hub import Repair, Trouble, parsing
from . import jsonc, toml
from .programs import NAME, AiProgram

_FORMATS = {"json": jsonc, "toml": toml}


def connected(program: AiProgram) -> bool:
    return entry_in(program) == program.entry


def entry_in(program: AiProgram) -> dict[str, Any] | None:
    """What stands under our name in this program's settings, whoever wrote it."""
    try:
        text = _text(_read(program.file))
        held = _FORMATS[program.format].read(text)
        if held is None:
            return program.entry if toml.put(text, program.section, NAME, program.entry) == text else None
        return (held.get(program.section) or {}).get(NAME)
    except (OSError, ValueError, AttributeError):
        return None


def connect(program: AiProgram) -> Path | None:
    """Writes our entry. Returns the dated copy of the file as it was, None when there was no file."""
    again = Repair("connect_ai", {"program": program.id})
    return _change(program, again, lambda text: _FORMATS[program.format].put(text, program.section, NAME, program.entry), program.entry)


def disconnect(program: AiProgram) -> Path | None:
    """Takes our entry out. If nothing else was changed since, the file is byte for byte what it was before."""
    again = Repair("disconnect_ai", {"program": program.id})
    raw = _patiently(program, again, lambda: _read(program.file))
    before = _before_ours(program, raw)
    if before is not None:
        return _swap(program, again, raw, before)
    if raw and raw.decode("utf-8-sig", "replace") == _FORMATS[program.format].put("", program.section, NAME, program.entry):
        return _swap(program, again, raw, None)
    return _change(program, again, lambda text: _FORMATS[program.format].take_out(text, program.section, NAME), None)


def _change(program: AiProgram, again: Repair, edit: Any, entry: dict[str, Any] | None) -> Path | None:
    raw = _patiently(program, again, lambda: _read(program.file))
    try:
        text = _text(raw)
        changed = edit(text)
        _only_ours_differs(program, text, changed, entry)
        wanted = (codecs.BOM_UTF8 if raw.startswith(codecs.BOM_UTF8) else b"") + changed.encode("utf-8")
    except (ValueError, AttributeError, TypeError) as error:
        raise Trouble("ai_settings_unreadable", name=program.name, file=str(program.file), detail=str(error)[:160]) from None
    return _swap(program, again, raw, wanted)


def _only_ours_differs(program: AiProgram, text: str, changed: str, entry: dict[str, Any] | None) -> None:
    form = _FORMATS[program.format]
    before, after = form.read(text), form.read(changed)
    if before is None:
        return
    held = dict(before.get(program.section) or {})
    held.pop(NAME, None)
    now = dict(after.get(program.section) or {})
    if now.pop(NAME, None) != entry or now != held or {**after, program.section: 0} != {**before, program.section: 0}:
        raise ValueError("another entry would have changed")


def _before_ours(program: AiProgram, raw: bytes) -> bytes | None:
    """The newest dated copy without us, if the file is still exactly that copy with our entry added."""
    now, form = raw.decode("utf-8-sig", "replace"), _FORMATS[program.format]
    for copy in sorted(program.file.parent.glob(f"{program.file.name}.*.before-{NAME}"), reverse=True):
        try:
            before = _read(copy)
            text = _text(before)
            # A copy from before an old place was corrected still holds our entry.
            if form.take_out(text, program.section, NAME) == text and form.put(text, program.section, NAME, program.entry) == now:
                return before
        except (OSError, ValueError):
            continue
    return None


def _swap(program: AiProgram, again: Repair, raw: bytes, wanted: bytes | None) -> Path | None:
    """`wanted` is None where no file was before ours."""
    if wanted == raw:
        return None
    # A settings file may be a link into a folder the person keeps elsewhere; the link stays.
    file = Path(os.path.realpath(program.file))
    draft = file.with_name(f"{file.name}.{os.getpid()}.new")
    kept = _dated(program.file) if raw or file.exists() else None

    def prepare() -> None:
        program.file.parent.mkdir(parents=True, exist_ok=True)
        if kept:
            if not os.access(file, os.W_OK):
                raise OSError(errno.EROFS, "it is write-protected")
            _lay(kept, raw, file)
        if wanted is not None:
            _lay(draft, wanted, file if kept else None)

    def write() -> None:
        if _read(file) != raw:
            raise Trouble("ai_settings_busy", again, name=program.name, file=str(file))
        file.unlink() if wanted is None else os.replace(draft, file)

    try:
        _patiently(program, again, prepare)
        _patiently(program, again, write)
    except Trouble:
        if kept:
            kept.unlink(missing_ok=True)
        raise
    finally:
        draft.unlink(missing_ok=True)
    return kept


def _lay(target: Path, content: bytes, like: Path | None) -> None:
    """A new file that belongs to the same user and has the same rights as the old one. Keys may stand in it, so nobody else can read it before."""
    target.unlink(missing_ok=True)
    with open(target, "xb", opener=lambda path, flags: os.open(path, flags, 0o600 if like else 0o666)) as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    if like:
        old, new = like.stat(), target.stat()
        if (old.st_uid, old.st_gid) != (new.st_uid, new.st_gid):
            os.chown(target, old.st_uid, old.st_gid)
        shutil.copymode(like, target)


def _patiently(program: AiProgram, again: Repair, act: Callable[[], Any]) -> Any:
    """Programs and virus scanners hold a settings file for a moment."""
    for left in range(20, -1, -1):
        try:
            return act()
        except OSError as error:
            if not left or not isinstance(error, PermissionError):
                raise Trouble("ai_settings_locked", again, name=program.name, file=str(program.file), detail=error.strerror or type(error).__name__) from None
            time.sleep(0.1)


def _dated(file: Path) -> Path:
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    return next(p for n in range(1, 100) if not (p := file.with_name(f"{file.name}.{stamp}-{n}.before-{NAME}")).exists())


def _read(file: Path) -> bytes:
    """Nothing where no file is. Whoever reads a pipe waits for it without end."""
    try:
        if not stat.S_ISREG(file.stat().st_mode):
            raise OSError(errno.EISDIR, "it is no file")
        with file.open("rb") as opened:
            return opened.read(parsing.LARGEST + 1)
    except FileNotFoundError:
        return b""


def _text(raw: bytes) -> str:
    if len(raw) > parsing.LARGEST:
        raise ValueError(f"more than {parsing.LARGEST} bytes")
    return raw.decode("utf-8-sig")
