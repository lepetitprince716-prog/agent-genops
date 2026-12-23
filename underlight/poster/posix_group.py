from __future__ import annotations

import fcntl
import os
import signal
import subprocess

_ENVIRONMENT = {"DBUS_SESSION_BUS_ADDRESS": "disabled:"}
"""Without a desktop Chrome waits seconds for this bus."""
_ON_3_AND_4 = 'exec 3<"/dev/fd/$1" 4>"/dev/fd/$2"; shift 2; exec "$@"'
"""Chrome reads its orders from 3 and answers on 4. A function run between fork and exec could hang in a program with threads."""


class Group:
    """The browser and every process it started."""

    def __init__(self, process: subprocess.Popen) -> None:
        self._process = process

    def kill(self) -> None:
        try:
            os.killpg(self._process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def close(self) -> None:
        """Nothing is held. When Python dies the pipe ends, and Chrome with it."""


def start(command: list[str], child_in: int, child_out: int) -> tuple[subprocess.Popen, Group]:
    ends = [fcntl.fcntl(end, fcntl.F_DUPFD_CLOEXEC, 10) for end in (child_in, child_out)]  # never 3 or 4 themselves
    try:
        process = subprocess.Popen(
            ["/bin/sh", "-c", _ON_3_AND_4, "sh", *map(str, ends), *command],
            pass_fds=ends, start_new_session=True, env={**os.environ, **_ENVIRONMENT},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    finally:
        for end in ends:
            os.close(end)
    return process, Group(process)
