"""One public file from the nearest place that has it. All loaders of the pack go through `fetch`."""
from __future__ import annotations

import errno
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import urlsplit

log = logging.getLogger("underlight")

_KNOWN = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
NUMBERS: dict[str, Any] = {name: value for name, value in _KNOWN.items() if name != "places"}
BLOCK = 1 << 20
_STEADY = 3
"""Seconds over which a speed is measured."""
_WORDS = 16 << 10
"""An answer below this may be somebody's words."""
_HEADERS = {"User-Agent": "Mozilla/5.0 (file downloader)", "Accept-Encoding": "identity"}

Report = Callable[[int, str], None]
"""Called several times a second with the bytes that are safely here and what is being done: download, check or copy. It may raise to stop."""
Proof = str | Callable[[Path], bool]
"""The SHA-256 of the file, or for an archive that is packed anew now and then, whether it holds what it should. What it stumbles over is not the right file."""
Note = Callable[[str, str], None]
"""Called with the key of a sentence the person should read now and the host it names: `hub.nearer` when the rest comes from another place, `hub.again` when wrong bytes were thrown away."""
SCANNER = (0.2, 0.5, 1, 2, 4, None)
"""Pauses while a virus scanner may hold a new file."""


class Broken(Exception):
    """This attempt ended early. What arrived stays."""


class Useless(Exception):
    """This place cannot give us the file: gone, behind a login, or another file under the same name."""


class _OtherLength(Useless):
    """It answers with a file, but not one of the length we know."""


class Stopped(Exception):
    """All places were tried. `damaged` when they answered with wrong bytes."""

    def __init__(self, done: int, damaged: bool) -> None:
        super().__init__(done, damaged)
        self.done, self.damaged = done, damaged


class _Over(Exception):
    """An answer of unknown length came to its end."""


def also(address: str) -> list[str]:
    """Everywhere the file of this address can be had, the address itself first."""
    found = [address]
    for place in _KNOWN["places"]:
        names = re.findall(r"{(\w+)}", place["for"])
        if hit := re.match(re.sub(r"\\{\w+\\}", "([^/]+)", re.escape(place["for"])), address):
            found += [other.format(**dict(zip(names, hit.groups()))) + address[hit.end():] for other in place["also"]]
    return list(dict.fromkeys(found))


_busy: dict[str, threading.Lock] = {}
_small: dict[int, float] = {}
_LIED = -2
_known: dict[str, tuple[float, int]] = {}
"""Hosts that did well (1), badly (-1) or gave wrong bytes (_LIED), and when."""
_compared: dict[str, float] = {}
"""Hosts nobody was faster than, and until when that is taken for granted. On a line that is slow everywhere each of many small files would pay for it again."""


def fetch(addresses: list[str], target: Path, size: int, proof: Proof, report: Report, note: Note = lambda key, host: None) -> None:
    """Load into `<name>.part` and rename once it is proven. Goes on where an earlier try stopped."""
    turn = _busy.setdefault(os.path.normcase(target), threading.Lock())
    while not turn.acquire(timeout=0.25):
        report(0, "download")
    here = False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with held(part_of(target), lambda: report(0, "download")) as part:
            if here := _is_it(target, size, proof, report) or _laid_beside(target, size, proof, report):
                return
            if size <= NUMBERS["small"]:
                _small[id(part)] = time.monotonic()
            try:
                _load(addresses, target, part, size, proof, report, note)
            finally:
                _small.pop(id(part), None)
            part.flush()
            os.fsync(part.fileno())
        try:
            settle(part_of(target), target)
        except (FileNotFoundError, PermissionError):
            # Another program that waited for the part may have given it its name.
            with held(part_of(target), lambda: report(size, "check")):
                here = _is_it(target, size, proof, report)
            if not here:
                raise
    finally:
        if here:
            try:
                part_of(target).unlink(missing_ok=True)
            except OSError:
                pass  # another program waits for it
        turn.release()


def _load(addresses: list[str], target: Path, part: BinaryIO, size: int, proof: Proof, report: Report, note: Note) -> None:
    left, apart, damaged = _nearest_first(addresses), False, False
    unlike: list[str] = []
    if size_of(part) > size:
        part.truncate(0)
    while left:
        load = _Load(left, part, size, report, note, apart=apart)
        full = load.run()
        unlike += load.unlike
        if not full:
            break
        if _proven(load, target, proof):
            return
        log.warning("%s from %s was not the right file and was thrown away", target.name, ", ".join(load.givers) or "an earlier try")
        damaged = True
        part.truncate(0)
        note("hub.again", "")
        left = [place for place in left if place not in load.out]
        if len(load.givers) == 1 and not load.older:
            unlike += load.givers
            left.remove(load.givers[0])
            _remember(load.givers[0], _LIED)
        elif load.givers:
            # Nobody knows whose bytes were wrong. From here on one place gives the whole file, first one that gave none of them.
            apart = True
            for place in load.givers:
                _remember(place, -1)
            left.sort(key=lambda place: place in load.givers)
    if callable(proof) and unlike:
        for place in dict.fromkeys(unlike):
            load = _Load([place], part, None, report, note, most=_most(size))
            if load.run():
                if _proven(load, target, proof):
                    return
                damaged = True
        part.truncate(0)
    raise Stopped(size_of(part), damaged)


def _proven(load: _Load, target: Path, proof: Proof) -> bool:
    load.part.flush()
    right = load.whole.hexdigest() == proof if isinstance(proof, str) else _holds(proof, part_of(target))
    if right and load.givers:
        _remember(load.givers[-1], 1)
    return right


def _holds(proof: Callable[[Path], bool], path: Path) -> bool:
    try:
        return proof(path)
    except Exception as error:  # a damaged archive can break its reader in any way
        log.info("%s is not the right file: %s: %s", path.name, type(error).__name__, error)
        return False


def _most(size: int) -> int:
    """No archive grows beyond this by being packed anew."""
    return 2 * size + BLOCK


def _nearest_first(addresses: list[str]) -> list[str]:
    return sorted(dict.fromkeys(addresses), key=lambda address: -_did(address))


def _did(address: str) -> int:
    at, good = _known.get(_host(address), (0, 0))
    return good if at and time.monotonic() - at < NUMBERS["remember"] else 0


def _host(address: str) -> str:
    return urlsplit(address).netloc


def _remember(address: str, good: int) -> None:
    _known[_host(address)] = (time.monotonic(), good if good > 0 else min(good, _did(address)))


class _Line:
    """One open connection. It reads ahead until `enough` lies waiting, so whoever takes nothing rests it."""

    def __init__(self, address: str, start: int, size: int | None, most: int) -> None:
        self.address, self.at, self.size, self.most = address, start, size, most
        self.began = time.monotonic()
        self.got = 0
        self.start = start
        self.end: Exception | None = None
        self._came: deque[tuple[float, int]] = deque([(self.began, 0)])
        self._blocks: deque[bytes] = deque()
        self._waiting, self._closed = 0, False
        self._turn = threading.Condition()
        threading.Thread(target=self._read, name="underlight line", daemon=True).start()

    def take(self, seconds: float) -> bytes:
        """The next bytes, or none when nothing came in time. Raises why it ended once everything was taken."""
        with self._turn:
            self._turn.wait_for(lambda: self._blocks or self.end, seconds)
            if self._blocks:
                block = self._blocks.popleft()
                self._waiting -= len(block)
                self._turn.notify_all()
                return block
            if self.end:
                raise self.end
            return b""

    def speed(self) -> float:
        now = time.monotonic()
        with self._turn:
            had = next((got for at, got in reversed(self._came) if at <= now - _STEADY), 0)
            return (self.got - had) / max(0.5, min(_STEADY, now - self._came[0][0]))

    def seconds_left(self) -> float:
        left = (self.size or 0) - self.start - self.got
        if left <= 0:
            return 0
        speed = self.speed()
        return left / speed if speed else float("inf")

    @property
    def finished(self) -> bool:
        return self.size is not None and self.start + self.got >= self.size

    def quiet(self) -> float:
        return time.monotonic() - self._came[-1][0]

    def forget(self) -> None:
        with self._turn:
            self._came = deque([(time.monotonic(), self.got)])

    def close(self) -> None:
        with self._turn:
            self._closed = True
            self._blocks.clear()
            self._turn.notify_all()

    def _read(self) -> None:
        end: Exception = Broken("not wanted any more")
        try:
            with self._ask() as answer:
                self._pass_on(answer)
        except (Broken, Useless, _Over) as reason:
            end = reason
        except (OSError, http.client.HTTPException, ValueError) as error:
            end = Broken(type(error).__name__)
        with self._turn:
            self.end = end
            self._turn.notify_all()

    def _ask(self) -> Any:
        headers = {**_HEADERS, **({"Range": f"bytes={self.start}-"} if self.start else {})}
        try:
            answer = urllib.request.urlopen(urllib.request.Request(self.address, headers=headers), timeout=NUMBERS["silence"])
        except urllib.error.HTTPError as error:
            if error.code in (408, 425, 429) or error.code >= 500:
                raise Broken(f"answers {error.code}") from None
            raise Useless(f"answers {error.code}") from None
        return answer

    def _pass_on(self, answer: Any) -> None:
        reached = answer.headers.get("Content-Range") or ""
        if self.start and answer.status != 206:
            self.start = self.at = 0
        elif self.start and not reached.startswith(f"bytes {self.start}-"):
            raise Useless("goes on at another place than asked")
        told = reached.rsplit("/", 1)[-1] if answer.status == 206 else answer.headers.get("Content-Length") or ""
        told = int(told) if told.isdigit() else None
        if told is not None and (told > self.most if self.size is None else told != self.size):
            raise _OtherLength(f"offers {told} bytes instead of {self.size or self.most}")
        if answer.headers.get_content_type() == "text/html":
            raise Useless("answers with a web page")
        if (answer.headers.get("Content-Encoding") or "identity") != "identity":
            raise Useless("packs the file differently")
        for block in self._pieces(answer, told is None and not self.start):
            if self.size is not None:
                block = block[: self.size - self.start - self.got]
            elif self.got + len(block) > self.most:
                raise _OtherLength(f"does not end after {self.most} bytes")
            with self._turn:
                self._turn.wait_for(lambda: self._closed or self._waiting < NUMBERS["enough"])
                if self._closed:
                    return
                now = time.monotonic()
                if not self.got:
                    self._came = deque([(now, 0)])
                self.got += len(block)
                self._came.append((now, self.got))
                while self._came[1][0] < now - 2 * _STEADY:
                    self._came.popleft()
                self._blocks.append(block)
                self._waiting += len(block)
                self._turn.notify_all()
        whole = told is not None and self.start + self.got >= told or told is None and getattr(answer, "chunked", False)
        if self.finished or whole and self.size is None:
            raise _Over
        raise _OtherLength(f"offers {self.start + self.got} bytes instead of {self.size}") if whole else Broken("the connection was closed early")

    def _pieces(self, answer: Any, unsure: bool) -> Iterator[bytes]:
        """An answer that does not say its length may be a few words instead of the file. They are held back until there are more."""
        early = b""
        while not self.finished and (block := answer.read1(BLOCK)):
            early += block
            if not self.start and not self.got and early[:99].lstrip(b"\xef\xbb\xbf \t\r\n")[:1] == b"<":
                raise Useless("answers with a web page")
            if not unsure or len(early) >= min(_WORDS, self.size or _WORDS):
                yield early
                early, unsure = b"", False
        if early and self.size is None:
            yield early


class _Load:
    """The way from an open part to a full one: which line gives the bytes, and when others are tried."""

    def __init__(self, places: list[str], part: BinaryIO, size: int | None, report: Report, note: Note, apart: bool = False, most: int = 0) -> None:
        self.places, self.part, self.size, self.report, self.note = places, part, size, report, note
        self.apart, self.most = apart, most
        """`apart`: no place goes on with the bytes of another."""
        self.whole = hash_from(part, lambda done: report(done, "check"))
        self.done = size_of(part)
        self.older = self.done > 0
        self.givers: list[str] = []
        self.out: set[str] = set()
        self.unlike: list[str] = []
        self.failed: Counter[str] = Counter()
        self.line: _Line | None = None
        self.rivals: list[_Line] = []
        self.last = ""
        self.watch, self.until, self.again = 0.0, 0.0, NUMBERS["again"]
        self.mark = (0.0, 0)
        self.had = 0

    def run(self) -> bool:
        """Whether the part is full now."""
        try:
            while self.size is None or self.done < self.size:
                self.report(self.done, "download")
                if self._gives_way():
                    continue
                if self.line is None and not self._open():
                    if not self.rivals and not self._others():
                        return False
                    continue
                try:
                    self._keep(self.line.take(0.25))
                    self._compare()
                except (Broken, Useless) as reason:
                    self._lost(self.line, reason)
                except _Over:
                    if self.size is None:
                        break
                    self._lost(self.line, Broken("ended early"))
            self.report(self.done, "download")
            return True
        finally:
            for line in (*self.rivals, *filter(None, [self.line])):
                line.close()

    def _keep(self, block: bytes) -> None:
        line = self.line
        past = min(len(block), max(0, self.done - line.at))
        line.at += len(block)
        if block := block[past:]:
            self.part.seek(self.done)
            self.part.write(block)
            self.whole.update(block)
            self.done += len(block)
            if line.address not in self.givers:
                self.givers.append(line.address)
        self._crawls(line)

    def _crawls(self, line: _Line) -> None:
        now, (since, had) = time.monotonic(), self.mark
        if now - since < NUMBERS["crawl_for"]:
            return
        self.mark = (now, line.got)
        needed = max(NUMBERS["crawl"], ((self.size or 0) - self.done) / NUMBERS["longest"])
        if line.got - had < needed * (now - since):
            raise Broken("too slow")

    def _others(self) -> list[str]:
        busy = {line.address for line in (*self.rivals, *filter(None, [self.line]))}
        return [place for place in self.places if place not in self.out and place not in busy and self.failed[place] < NUMBERS["tries"]]

    def _hear(self, place: str) -> _Line:
        return _Line(place, self.done if not self.apart or self.givers == [place] else 0, self.size, self.most)

    def _empty(self) -> None:
        self.part.truncate(0)
        self.done, self.whole, self.givers = 0, hashlib.sha256(), []

    def _open(self) -> bool:
        if ready := [rival for rival in self.rivals if rival.got]:
            self._take(min(ready, key=_Line.seconds_left))
            return True
        if self.rivals:
            self._sort_out()
            time.sleep(0.05)
            return False
        if not (others := self._others()):
            return False
        place = min(others, key=lambda place: (_did(place) == _LIED, self.apart and place not in self.givers and self.done > 0, self.failed[place]))
        if self.failed[place]:
            self._pause(NUMBERS["pauses"][min(self.failed[place], len(NUMBERS["pauses"])) - 1])
        if self.size is None:
            self._empty()
        self._begin(self._hear(place))
        return True

    def _begin(self, line: _Line) -> None:
        self.line = line
        host = _host(line.address)
        self.watch = max(time.monotonic() + NUMBERS["listen"], _compared.get(host, 0))
        self.mark = (time.monotonic(), line.got)
        if self.apart and self.givers != [line.address]:
            self._empty()
        elif self.last and host != self.last:
            self.note("hub.nearer", host)
        self.last, self.had = host, self.done

    def _take(self, line: _Line) -> None:
        if self.line:
            _remember(self.line.address, -1)
            self.line.close()
        self.rivals.remove(line)
        self._begin(line)
        self._end_trial()

    def _end_trial(self) -> None:
        for rival in self.rivals:
            rival.close()
        self.rivals = []
        _compared[_host(self.line.address)] = time.monotonic() + NUMBERS["again"]
        self.watch = max(self.watch, time.monotonic() + self.again)
        self.again *= 2

    def _lost(self, line: _Line, reason: Exception) -> None:
        log.info("%s ended at %d: %s", _host(line.address), self.done, reason)
        line.close()
        if isinstance(reason, Useless):
            self.out.add(line.address)
            if isinstance(reason, _OtherLength):
                self.unlike.append(line.address)
        else:
            # Only what the file gained counts: a place may begin at nothing every time, and a file of unknown length always does.
            gained = self.size is not None and line is self.line and self.done - self.had > NUMBERS["enough"]
            self.failed[line.address] = 1 if gained else self.failed[line.address] + 1
        _remember(line.address, -1)
        if line is self.line:
            self.line = None
        else:
            self.rivals.remove(line)

    def _sort_out(self) -> None:
        for rival in list(self.rivals):
            if rival.end and not rival.got:
                self._lost(rival, rival.end)

    def _compare(self) -> None:
        """While the line is slow, all others are heard for a moment, and the rest comes from the one that would be done first."""
        now, line = time.monotonic(), self.line
        if self.size is None or not self.rivals and now < self.watch and line.quiet() < NUMBERS["hush"]:
            return
        if not self.rivals:
            speed = line.speed()
            others = [place for place in self._others() if _did(place) != _LIED]
            if others and speed < NUMBERS["decent"] and self.size - self.done > NUMBERS["worth"] * speed:
                self.rivals = [self._hear(place) for place in others]
                self.until = now + NUMBERS["trial"]
            else:
                self.watch = now + 1
            return
        self._sort_out()
        if self.rivals and now < self.until and not any(rival.got >= NUMBERS["enough"] or rival.finished for rival in self.rivals):
            return
        best = min(self.rivals, key=_Line.seconds_left, default=None)
        if best and best.seconds_left() * NUMBERS["better"] < line.seconds_left():
            self._take(best)
        else:
            self._end_trial()

    def _gives_way(self) -> bool:
        """A large file rests while a small one is on its way. The line fills up, and the other side waits."""
        now = time.monotonic()
        if self.rivals or not self.size or self.size - self.done < NUMBERS["large"] or not any(now - began < NUMBERS["give_way"] for began in list(_small.values())):
            return False
        time.sleep(0.25)
        self.watch = time.monotonic() + NUMBERS["listen"]
        if self.line:
            self.line.forget()
            self.mark = (time.monotonic(), self.line.got)
        return True

    def _pause(self, seconds: float) -> None:
        until = time.monotonic() + seconds
        while (left := until - time.monotonic()) > 0:
            self.report(self.done, "download")
            time.sleep(min(left, 0.25))


def _is_it(path: Path, size: int, proof: Proof, report: Report) -> bool:
    if not path.is_file():
        return False
    if callable(proof):
        return path.stat().st_size <= _most(size) and _holds(proof, path)
    return path.stat().st_size == size and hash_of(path, lambda done: report(done, "check")) == proof


def _laid_beside(target: Path, size: int, proof: Proof, report: Report) -> bool:
    """A person may have loaded the file with their browser and put it here, under whatever name it got."""
    def readable(path: Path) -> bool:
        try:
            return _is_it(path, size, proof, report)
        except OSError as error:
            log.info("%s was passed over: %s", path.name, error)
            return False

    for path in target.parent.iterdir():
        if path not in (target, part_of(target)) and ".damaged" not in path.name and readable(path):
            target.unlink(missing_ok=True)
            try:
                os.link(path, target)
            except OSError:
                shutil.copyfile(path, part_of(target).with_suffix(".copy"))
                settle(part_of(target).with_suffix(".copy"), target)
            return True
    return False


def part_of(target: Path) -> Path:
    return target.with_name(target.name + ".part")


def settle(part: Path, target: Path) -> None:
    """Give the finished file its name. The error names the file that is in the way."""
    try:
        _when_free(lambda: os.replace(part, target))
    except PermissionError as error:
        raise PermissionError(error.errno, error.strerror, str(target if _stuck(target) else part)) from None


def _stuck(target: Path) -> bool:
    try:
        os.rename(target, target)
        return not os.access(target, os.W_OK)
    except OSError:
        return target.exists()


def _when_free(act: Callable[[], Any]) -> Any:
    for pause in SCANNER:
        try:
            return act()
        except PermissionError:
            if pause is None:
                raise
            time.sleep(pause)


def hash_of(path: Path, report: Callable[[int], None] = lambda done: None) -> str:
    with path.open("rb") as file:
        return hash_from(file, report).hexdigest()


def hash_from(file: BinaryIO, report: Callable[[int], None]) -> Any:
    whole = hashlib.sha256()
    file.seek(0)
    done = 0
    while block := file.read(8 * BLOCK):
        whole.update(block)
        done += len(block)
        report(done)
    return whole


def size_of(part: BinaryIO) -> int:
    part.flush()
    return os.fstat(part.fileno()).st_size


def _there_or_new(path: str, flags: int) -> int:
    # In one step: another program may rename the part between a look and the opening.
    return os.open(path, flags | os.O_CREAT, 0o666)


@contextmanager
def held(path: Path, ask: Callable[[], None]) -> Iterator[BinaryIO]:
    """Open the part for one download only. The lock is the system's, so it is gone when the program is, however it ended."""
    while not _locked(file := _when_free(lambda: open(path, "r+b", opener=_there_or_new))):
        # Whoever waits with the file open keeps the other from giving it its name.
        file.close()
        ask()
        time.sleep(0.25)
    try:
        yield file
    finally:
        file.close()


# far behind the end of any model, because Windows forbids others to read locked bytes
_LOCK_AT = 1 << 60

if os.name == "nt":
    import msvcrt

    def _locked(file: BinaryIO) -> bool:
        file.seek(_LOCK_AT)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EDEADLK):
                return False
            raise
        finally:
            file.seek(0)
else:
    import fcntl

    def _locked(file: BinaryIO) -> bool:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False
