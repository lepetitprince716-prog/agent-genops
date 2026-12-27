"""The five hands: how a drawing is made, in the words each kind of model reads. A person's sentence only says what is to be seen."""
from __future__ import annotations

HANDS = ("pencil", "pen", "brush", "even", "one")
WAYS = {
    "tags": {
        "pencil": "safe, pencil line drawing, graphite (medium), sketch, monochrome, lineart, plain white background, ",
        "pen": "safe, fine pen and ink line drawing, ink (medium), monochrome, lineart, thin lines, plain white background, ",
        "brush": "safe, brush ink line drawing, ink (medium), brush pen lineart, thick and thin strokes, monochrome, plain white background, ",
        "even": "safe, coloring book page, clean lineart, thick even outlines, closed outlines, monochrome, no shading, plain white background, ",
        "one": "safe, continuous line drawing, single unbroken line, minimalist lineart, monochrome, plain white background, ",
    },
    "sentences": {
        "pencil": "A pencil line drawing on a pure white ground that fills the whole frame: firm graphite lines, pressed harder here and lighter there, "
        "a little loose hatching in one or two places, no tone, no colour, most of the ground left bare. ",
        "pen": "A fine pen and black ink line drawing on a pure white ground that fills the whole frame: thin crisp lines, no shading, no grey, no colour, most of the ground left bare. ",
        "brush": "A brush and black ink line drawing on a pure white ground that fills the whole frame: few swelling strokes that go from thick to thin, "
        "no wash, no grey, no colour, most of the ground left bare. ",
        "even": "A page of a colouring book, black lines on a pure white ground that fills the whole frame: every outline of the same thickness, smooth and closed, "
        "every shape left empty and white inside, no shading, no black areas, no colour. ",
        "one": "A continuous line drawing on a pure white ground that fills the whole frame: one single thin black line of even width that never leaves the ground and never breaks, "
        "loops over itself and leaves almost everything out, no shading, no colour. ",
    },
}
"""Why `ground` and not `paper`: a model that knows photographs shows a sheet of paper lying on a table."""


def opened(words: str, hand: str, way: str) -> str:
    said = words.strip()
    if way == "tags":
        said = said.removeprefix("safe,").strip()
    return (WAYS[way][hand] + said).rstrip(", ")
