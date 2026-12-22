from comfy_api.latest import io

SIZES = {"wide": (1216, 832), "square": (1024, 1024), "tall": (832, 1216)}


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
