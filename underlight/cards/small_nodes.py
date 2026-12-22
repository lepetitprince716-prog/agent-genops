from comfy_api.latest import io

from .sizes import SIZES


class Shape(io.ComfyNode):
    """One choice instead of two numbers, in sizes every model of the desk was trained for."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightShape",
            display_name="Shape of the picture",
            category="Underlight",
            inputs=[io.Combo.Input("shape", options=list(SIZES), default="wide")],
            outputs=[io.Int.Output("width", display_name="width"), io.Int.Output("height", display_name="height")],
        )

    @classmethod
    def execute(cls, shape: str) -> io.NodeOutput:
        return io.NodeOutput(*SIZES[shape])


class Words(io.ComfyNode):
    """Words that come in by a wire only. A text box fed by a wire would leave an empty field on the card."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightWords",
            display_name="Words",
            category="Underlight",
            inputs=[io.String.Input("words", force_input=True)],
            outputs=[io.String.Output("text", display_name="words")],
        )

    @classmethod
    def execute(cls, words: str) -> io.NodeOutput:
        return io.NodeOutput(words.strip())
