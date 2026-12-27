from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import comfy.model_management
import comfy.utils
from comfy_api.latest import io
from comfy_execution.utils import get_executing_context

from ..hub import texts
from .arriving import arrived, as_drawn, lines
from .clothes import SOMEBODY, ClothesNotNamed, dressed, to_be_dressed_by_hand
from .english import NotUnderstood, in_english

_KEPT = 200
_known: OrderedDict[str, str | None] = OrderedDict()
"""What each sentence is in English, or nothing when it was not understood."""


class InEnglish(io.ComfyNode):
    """Puts the person's own sentence into English with the text encoder the picture needs anyway. Once it has, the graph that runs, the sheet inside the picture
    and the sheet on the desk hold the English words, and this node is `UnderlightWords` everywhere."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightInEnglish",
            display_name="Into English",
            category="Underlight",
            description="Puts words in another language into English, for a picture model that reads only English. A text encoder writes the English. What is English already stays as it is.",
            inputs=[
                io.String.Input("words", force_input=True, tooltip="A sentence or a whole prompt, in any language. Every line is put into English by itself."),
                io.Clip.Input("clip", tooltip="A text encoder that can write, such as Qwen3. CLIP-L, CLIP-G and T5 can only read."),
                io.String.Input("sentence", default="", multiline=True, tooltip="Only this part of the words is put into English, for example a sentence between tags. Empty: all of it."),
                io.Boolean.Input("clothes", default=False, tooltip="For a model that leaves clothes out where the words name none: adds everyday clothes when the sentence names none, and draws no children and nobody bathing that way."),
            ],
            outputs=[io.String.Output("text", display_name="words", tooltip="The same words in English. What the encoder could not make out comes through unchanged.")],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo, io.Hidden.unique_id],
        )

    @classmethod
    def fingerprint_inputs(cls, **_: Any) -> float:
        return float("nan")  # taken from ComfyUI's cache it would not reach the sheet and the picture

    @classmethod
    def execute(cls, words: str, clip: Any, sentence: str = "", clothes: bool = False) -> io.NodeOutput:
        now = lines(words, sentence.split("\n"), lambda said: _worn(said, _english(said, clip)) if clothes else _english(said, clip))
        for held in (cls.hidden.prompt, cls.hidden.extra_pnginfo):
            as_drawn(held, now, str(cls.hidden.unique_id))
        if job := get_executing_context():
            arrived(job.prompt_id, now, str(cls.hidden.unique_id))
        return io.NodeOutput(now.get(words, words).strip())


def _worn(sentence: str, english: str | None) -> str:
    if to_be_dressed_by_hand(sentence) or to_be_dressed_by_hand(english or ""):
        raise ClothesNotNamed(texts.say(texts.nearest(texts.computers()), "trouble.clothes_not_named"))
    return dressed(english) if english else f"{sentence}, {SOMEBODY}"


def _english(sentence: str, clip: Any) -> str | None:
    if sentence not in _known:
        try:
            _known[sentence] = in_english(sentence, lambda asked, most: _answer(clip, asked, most))
        except NotUnderstood:
            _known[sentence] = None
        while len(_known) > _KEPT:
            _known.popitem(last=False)
    return _known[sentence]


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
