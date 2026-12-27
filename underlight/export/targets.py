import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

SIZES_FILE = Path(__file__).with_name("sizes.json")
MM_PER_INCH = 25.4

Orientation = Literal["auto", "portrait", "landscape"]


@dataclass(frozen=True)
class Target:
    id: str
    zh: str
    en: str
    unit: Literal["mm", "px"]
    width: float
    height: float
    bleed_mm: float
    safe_mm: float
    source: str
    checked: str
    confirmed: bool
    shape: Literal["rect", "circle"] = "rect"
    note: str = ""

    def __post_init__(self) -> None:
        if self.unit not in ("mm", "px") or self.shape not in ("rect", "circle"):
            raise ValueError(f"{self.id}: unit is mm or px, shape is rect or circle")
        if not (self.width > 0 and self.height > 0 and self.bleed_mm >= 0 and self.safe_mm >= 0):
            raise ValueError(f"{self.id}: sizes must be positive")
        if self.unit == "px" and (self.width != int(self.width) or self.height != int(self.height)):
            raise ValueError(f"{self.id}: pixel sizes are whole numbers")

    def size_for(self, picture_width: int, picture_height: int, orientation: Orientation = "auto") -> tuple[float, float]:
        """Width and height in the target's unit. "auto" turns paper to follow the picture; screens stay as listed."""
        if orientation not in ("auto", "portrait", "landscape"):
            raise ValueError("orientation is auto, portrait or landscape")
        short, long = sorted((self.width, self.height))
        if orientation == "portrait":
            return short, long
        if orientation == "landscape":
            return long, short
        if self.unit == "mm" and (picture_width > picture_height) != (self.width > self.height) and picture_width != picture_height:
            return self.height, self.width
        return self.width, self.height


def load_targets(path: str | Path = SIZES_FILE) -> dict[str, Target]:
    rows = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    targets: dict[str, Target] = {}
    for row in rows:
        target = Target(**row)
        if target.id in targets:
            raise ValueError(f"duplicate size id {target.id!r}")
        targets[target.id] = target
    return targets


def resolve(target: str | Target) -> Target:
    if isinstance(target, Target):
        return target
    targets = load_targets()
    if target not in targets:
        raise ValueError(f"unknown size {target!r}; choose one of: {', '.join(targets)}")
    return targets[target]
