"""The five hands: how a drawing is made, in the words each kind of model reads. A person's sentence only says what is to be seen."""
from __future__ import annotations

HANDS = ("pencil", "pen", "brush", "even", "one")
TAGS = {
    "pencil": "safe, pencil line drawing, graphite (medium), sketch, monochrome, lineart, plain white background",
    "pen": "safe, fine pen and ink line drawing, ink (medium), monochrome, lineart, thin lines, plain white background",
    "brush": "safe, brush ink line drawing, ink (medium), brush pen lineart, thick and thin strokes, monochrome, plain white background",
    "even": "safe, coloring book page, clean lineart, thick even outlines, closed outlines, monochrome, no shading, plain white background",
    "one": "safe, continuous line drawing, single unbroken line, minimalist lineart, monochrome, plain white background",
}


def opened(words: str, hand: str) -> str:
    said = words.strip().removeprefix("safe,").strip()
    return f"{TAGS[hand]}, {said}" if said else TAGS[hand]
