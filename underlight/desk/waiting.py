from __future__ import annotations

import threading
import time
from dataclasses import replace
from typing import Annotated, Any, Literal

from ..hub import Answer, Call, events, operation, operations, settings

NOT_HERE = ("model_missing", "model_half_here", "model_incomplete", "model_elsewhere")
_LOOK_AGAIN = 3
_waiter = threading.Lock()


@operation(doors=("page",), writes=True)
def draw_when_ready(
    call: Call,
    do: Annotated[Literal["draw", "take_answer"], "What the person pressed."],
    given: Annotated[dict[str, Any], "What it was given."],
) -> Answer:
    """Keep the person's idea and draw it as soon as its model has arrived."""
    _remember(call, {"do": do, "given": given})
    go_on(call)
    return Answer({"waiting": kept(call)})


@operation(doors=("page",), writes=True)
def forget_waiting(call: Call) -> Answer:
    """The person changed their mind about the idea that waits for its model."""
    _remember(call, None)
    return Answer({"waiting": None})


def kept(call: Call) -> dict[str, Any] | None:
    return settings.read(call).get("desk", {}).get("waiting")


def go_on(call: Call) -> None:
    """The idea was given at this computer, whichever device has the page open now."""
    if kept(call) and _waiter.acquire(blocking=False):
        threading.Thread(target=_wait_for_model, args=(replace(call, far=False),), name="underlight waiting idea", daemon=True).start()


def _wait_for_model(call: Call) -> None:
    try:
        while idea := kept(call):
            answer = operations.run(idea["do"], idea["given"], call)
            if not answer["ok"]:
                if answer["trouble"]["code"] in NOT_HERE:
                    time.sleep(_LOOK_AGAIN)
                    continue
                events.tell("trouble", trouble=answer["trouble"])
            if kept(call) == idea:
                _remember(call, None)
    finally:
        _waiter.release()
    go_on(call)


def _remember(call: Call, idea: dict[str, Any] | None) -> None:
    settings.change(call, "desk", waiting=idea)
