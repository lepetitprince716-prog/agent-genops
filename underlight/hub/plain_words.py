"""Three words everybody meets beside a picture, each in one sentence a person understands."""
from __future__ import annotations

from typing import Annotated, Literal, get_args

from .call import Answer, Call
from .operations import operation

Word = Literal["cfg", "sampler", "lora"]
WORDS = get_args(Word)


@operation(offline=True)
def explain(call: Call, word: Annotated[Word, "The word they asked about."]) -> Answer:
    """What CFG, a sampler or a LoRA is, in one sentence for the person."""
    return Answer({"tell_the_person": call.say(f"hub.word.{word}")})
