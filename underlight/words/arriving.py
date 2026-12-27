"""The English a sentence was put into takes the place of the sentence wherever the picture's words stand."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from ..hub import jobs, sheets
from .clothes import bare
from .english import goes_on
from .reading import is_foreign, perhaps_foreign

BY = "this computer"
"""Who wrote such a prompt, in the place where an AI has its name."""
NODE, PLAIN = "UnderlightInEnglish", "UnderlightWords"
_PERSONS_OWN = ("idea", "title")
_KNOWN_WITHIN = 20


def lines(words: str, sentences: list[str], english: Callable[[str], str | None]) -> dict[str, str]:
    """What the words and each of their lines are from here on. A line that is English already is not in it. One that nobody understood stands for itself:
    it is drawn as it is, and the page says so."""
    now = {}
    for line in words.split("\n"):
        sentence = max((one.strip() for one in sentences if one.strip() and one.strip() in line), key=len, default=line if is_foreign(line) else "")
        if not is_foreign(line) and not perhaps_foreign(sentence):
            continue
        its = english(sentence)
        if its is None:
            now[line] = line
        elif its != sentence:
            now[line] = line.replace(sentence, its if line.startswith(sentence) else goes_on(its))
    return {**now, words: "\n".join(now.get(line, line) for line in words.split("\n"))} if now else {}


def unread(prompt: str, idea: str) -> bool:
    """Whether these words, which this computer put into English, still hold the sentence itself."""
    return is_foreign(prompt) or bool(idea.strip()) and bare(prompt).endswith(idea.strip())


def as_drawn(held: Any, now: dict[str, str], node: str) -> Any:
    """Change it in place: ComfyUI hands the same graph and the same document to every node that saves. `now` says what each text is from here on."""
    if isinstance(held, str):
        return now.get(held, held)
    if isinstance(held, list):
        held[:] = [as_drawn(one, now, node) for one in held]
    if isinstance(held, dict):
        if (its := held.get(node)) and isinstance(its, dict) and its.get("class_type") == NODE:
            its |= {"class_type": PLAIN, "inputs": {"words": its["inputs"]["words"]}}
        if "written_by" in held and any(held.get(name) in now for name in ("prompt", "words")):
            held |= {"written_by": BY, **({"wrote": ""} if "wrote" in held else {})}
        for name, value in held.items():
            if name not in _PERSONS_OWN:
                held[name] = as_drawn(value, now, node)
    return held


def arrived(prompt: str, now: dict[str, str], node: str) -> None:
    """The sheet on the desk shows the English while the picture is still being drawn."""

    def version(its: sheets.Version) -> sheets.Version:
        return replace(its, prompt=now[its.prompt], written_by=BY, wrote="") if its.prompt in now else its

    def change() -> bool:
        return jobs.reworded(prompt, lambda held: as_drawn(held, now, node), version)

    def later() -> None:
        until = time.monotonic() + _KNOWN_WITHIN
        while not change() and time.monotonic() < until:
            time.sleep(0.2)

    if not change():  # a run from the editor is on the desk a moment after it began
        threading.Thread(target=later, name="underlight words", daemon=True).start()
