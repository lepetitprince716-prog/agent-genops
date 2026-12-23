from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import numpy as np
from PIL import Image

from . import files
from . import kept
from ..flats.areas import Areas
from ..flats.shading import Shade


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
        """The picture and the PSD. What a later change of colour needs is laid beside them."""
        layers = self.layers()
        files.write(path, self.picture(layers), self.drawing, texts)
        files.write(files.clear_beside(path), self.drawing.marks, self.drawing)
        kept.write(path, self.areas, self.shade, self.drawing.marks)
        return [path, files.clear_beside(path), self.save_layers(path, layers)]

    def save_layers(self, path: Path, layers: dict[str, np.ndarray] | None = None) -> Path:
        from ..layers import Layer, write_psd

        solid = np.ones(self.drawing.marks.shape[:2] + (1,), np.float32)
        blends = {"Flats": "normal", "Shadow": "multiply", "Light": "screen"}
        stack = [Layer(name, np.concatenate([pixels, solid], 2), blend=blends[name], visible=name == "Flats" or self.shaded) for name, pixels in (layers or self.layers()).items()]
        target = path.with_suffix(".psd")
        draft = target.with_name(f"{target.name}.{uuid4().hex}.new")
        write_psd(draft, self.drawing.size, [*stack, Layer("Lines", self.drawing.marks)], dpi=(self.drawing.dots or (300,))[0], icc=self.drawing.profile or None)
        draft.replace(target)
        return target


def sized(layer: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Smaller or larger. Whatever is smaller is averaged, so thin lines stay."""
    if layer.shape[:2] == shape:
        return layer
    image = Image.fromarray(np.rint(layer * 255).astype(np.uint8)).resize(shape[::-1], Image.Resampling.BILINEAR)
    return np.asarray(image, np.float32) / 255
