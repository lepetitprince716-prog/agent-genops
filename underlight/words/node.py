from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import comfy.model_management
import comfy.utils
from comfy_api.latest import io
from comfy_execution.utils import get_executing_context

from .arriving import arrived, as_drawn
from .english import goes_on, in_english
from .reading import is_foreign

_KEPT = 200
_known: OrderedDict[str, str] = OrderedDict()


class InEnglish(io.ComfyNode):
    """Puts the person's own sentence into English with the text encoder the picture needs anyway. Once it has, the graph that runs, the sheet inside the picture
    and the sheet on the desk hold the English words, and this node is `UnderlightWords` everywhere."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightInEnglish",
            display_name="Into English",
            category="Underlight",
            inputs=[
                io.String.Input("words", force_input=True),
                io.Clip.Input("clip", tooltip="A text encoder that can write, such as Qwen3."),
                io.String.Input("sentence", default="", multiline=True, tooltip="The part of the words to put into English. Empty: all of them."),
            ],
            outputs=[io.String.Output("text", display_name="words")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo, io.Hidden.unique_id],
        )

    @classmethod
    def fingerprint_inputs(cls, **_: Any) -> float:
        return float("nan")  # taken from ComfyUI's cache it would not reach the sheet and the picture

    @classmethod
    def execute(cls, words: str, clip: Any, sentence: str = "") -> io.NodeOutput:
        said = {line: _put(line, sentence.split("\n"), clip) for line in words.split("\n")}
        english = "\n".join(said[line] for line in words.split("\n"))
        now = {**said, words: english}
        for held in (cls.hidden.prompt, cls.hidden.extra_pnginfo):
            as_drawn(held, now, str(cls.hidden.unique_id))
        if job := get_executing_context():
            arrived(job.prompt_id, now, str(cls.hidden.unique_id))
        return io.NodeOutput(english.strip())


def _put(line: str, sentences: list[str], clip: Any) -> str:
    if not is_foreign(line):
        return line
    sentence = max((one.strip() for one in sentences if one.strip() and one.strip() in line), key=len, default=line)
    if sentence not in _known:
        _known[sentence] = in_english(sentence, lambda asked, most: _answer(clip, asked, most))
        while len(_known) > _KEPT:
            _known.popitem(last=False)
    english = _known[sentence]
    return line.replace(sentence, english if line.startswith(sentence) else goes_on(english))


def _answer(clip: Any, asked: str, most: int) -> str:
    comfy.model_management.throw_exception_if_processing_interrupted()
    with _one_line(clip), _no_progress():
        return clip.decode(clip.generate(clip.tokenize(asked, skip_template=True, min_length=1), do_sample=False, max_length=most, seed=0))


@contextmanager
def _no_progress() -> Iterator[None]:
    """The first bar of a drawing would be full before the picture has begun."""
    hook = comfy.utils.PROGRESS_BAR_HOOK
    comfy.utils.PROGRESS_BAR_HOOK = None
    try:
        yield
    finally:
        comfy.utils.PROGRESS_BAR_HOOK = hook


@contextmanager
def _one_line(clip: Any) -> Iterator[None]:
    """End with the line. Left alone it goes on inventing ideas and answers until it has no room left, which takes twice as long."""
    try:
        inner = clip.cond_stage_model
        config = getattr(inner, inner.clip).transformer.model.config
        ends, stop = config.stop_tokens, _line_ends(clip)
    except (AttributeError, TypeError):
        yield
        return
    config.stop_tokens = [*ends, *stop]
    try:
        yield
    finally:
        config.stop_tokens = ends


def _line_ends(clip: Any) -> list[int]:
    ends = []
    for text in ("\n", "\n\n", ".\n", ".\n\n"):
        tokens = [token for batch in next(iter(clip.tokenize(text, skip_template=True, min_length=1).values())) for token, *_ in batch]
        if len(tokens) == 1:
            ends.append(int(tokens[0]))
    return ends
