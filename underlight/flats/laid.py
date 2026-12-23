from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from ..trace import files
from . import kept
from .areas import Areas
from .shading import Shade


@dataclass(frozen=True)
class Laid:
    """Flat colours under a drawing. `shaded` says whether the shadows a model painted show in the picture; the PSD has them either way."""

    drawing: files.Drawing
    areas: Areas
    shade: Shade | None = None
    shaded: bool = False

    def layers(self) -> dict[str, np.ndarray]:
        """From the bottom up, in the size of the drawing."""
        shape = self.drawing.marks.shape[:2]
        found = {"Flats": self.areas.picture(shape)}
        if self.shade is not None:
            found |= {"Shadow": sized(self.shade.shadow, shape), "Light": sized(self.shade.light, shape)}
        return found

    def picture(self, layers: dict[str, np.ndarray] | None = None) -> np.ndarray:
        layers = layers or self.layers()
        body = layers["Flats"]
        if self.shaded and "Shadow" in layers:
            body = 1 - (1 - body * layers["Shadow"]) * (1 - layers["Light"])
        cover = self.drawing.marks[..., 3:]
        return body * (1 - cover) + self.drawing.marks[..., :3] * cover

    def save(self, path: Path, texts: dict[str, str] | None = None) -> list[Path]:
        from ..layers import Layer, write_psd

        layers = self.layers()
        files.write(path, self.picture(layers), self.drawing, texts)
        files.write(files.clear_beside(path), self.drawing.marks, self.drawing)
        solid = np.ones(self.drawing.marks.shape[:2] + (1,), np.float32)
        blends = {"Flats": "normal", "Shadow": "multiply", "Light": "screen"}
        stack = [Layer(name, np.concatenate([pixels, solid], 2), blend=blends[name], visible=name == "Flats" or self.shaded) for name, pixels in layers.items()]
        write_psd(path.with_suffix(".psd"), self.drawing.size, [*stack, Layer("Lines", self.drawing.marks)], dpi=(self.drawing.dots or (300,))[0])
        return [path, files.clear_beside(path), path.with_suffix(".psd"), *kept.write(path, self.areas, self.shade)]


def sized(layer: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    if layer.shape[:2] == shape:
        return layer
    image = Image.fromarray(np.rint(layer * 255).astype(np.uint8)).resize(shape[::-1], Image.Resampling.BILINEAR)
    return np.asarray(image, np.float32) / 255
