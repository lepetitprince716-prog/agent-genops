from typing import Annotated

from ..hub import Answer, Call, operation
from .unsure import unsure


@operation(doors=("page",))
def unsure_words(call: Call, sentence: Annotated[str, "What the person wrote."]) -> Answer:
    """The words of a sentence that this computer may have put into English wrongly."""
    return Answer({"words": unsure(sentence)})
