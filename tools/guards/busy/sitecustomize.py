"""A computer that is `BUSY` times slower, for every Python program that is started with this folder on PYTHONPATH.

All clocks run that much faster while all waiting takes as long as ever by them. So work seems to take longer and nothing
else changes: a test that hangs on how fast a computer is fails here every time, and not on the one busy morning."""
import os

if TIMES := float(os.environ.get("BUSY") or 0):
    import selectors
    import socket
    import threading
    import time

    def fast(name: str) -> None:
        clock = getattr(time, name)
        began = clock()
        whole = type(began)
        setattr(time, name, lambda: began + whole((clock() - began) * TIMES))

    for name in ("monotonic", "perf_counter", "monotonic_ns", "perf_counter_ns"):  # Not time.time, which is compared with the times of files.
        fast(name)

    def shorter(owner: type, name: str, at: int, word: str = "timeout") -> None:
        """The limit is the argument number `at`, or called `word`."""
        given = getattr(owner, name)

        def waits(*asked, **named):
            if len(asked) > at and isinstance(asked[at], (int, float)):
                asked = (*asked[:at], asked[at] / TIMES if asked[at] > 0 else asked[at], *asked[at + 1:])
            elif isinstance(named.get(word), (int, float)) and named[word] > 0:
                named[word] /= TIMES
            return given(*asked, **named)

        setattr(owner, name, waits)

    sleep = time.sleep
    time.sleep = lambda seconds: sleep(float(seconds) / TIMES)
    threading._time = time.monotonic  # type: ignore[attr-defined]
    shorter(threading.Condition, "wait", 1)
    shorter(threading.Thread, "join", 1)
    shorter(socket.socket, "settimeout", 1, "value")
    shorter(selectors.DefaultSelector, "select", 1)
