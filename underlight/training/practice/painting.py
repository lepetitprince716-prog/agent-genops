"""Simple drawings in one invented manner, thick ink, flat tints and dotted shadows, so that a training can be tried with pictures nobody else owns.

    python underlight/training/practice/painting.py <folder> [how many] [--odd]

writes a set and, beside it in `<folder>.words.json`, a true description of each picture. `--odd` adds copies, tiny, long, broken and see-through ones.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SAND, ROT, BLUE, SUN, GREEN, ROSE = (238, 226, 200), (226, 120, 84), (74, 110, 130), (240, 190, 90), (120, 150, 110), (200, 150, 160)
NAMES = {SAND: "beige", ROT: "orange", BLUE: "blue", SUN: "yellow", GREEN: "green", ROSE: "pink"}
INK, SKIN = (40, 34, 48), (244, 214, 190)
THINGS = ("house", "tree", "cat", "boat", "cup", "person", "fish")
SIZES = ((1024, 1024), (832, 1216), (1216, 832))
_MEANT = {"fox": "cat", "girl": "person", "boy": "person", "harbor": "boat", "harbour": "boat", "bicycle": "house", "character": "person", "solo": "person", "woman": "person", "women": "person"}


@dataclass(frozen=True)
class Scene:
    things: tuple[str, ...]
    sky: tuple[int, int, int]
    ground: tuple[int, int, int]
    tint: tuple[int, int, int]
    sun: bool
    level: float
    size: float

    def words(self) -> str:
        who = "1girl" if self.things[0] == "person" else "no humans"
        kind = {"person": "short black hair, dress", "cat": "cat, sitting", "house": "house, door, roof", "cup": "cup, handle", "boat": "boat, sail", "fish": "fish, from side", "tree": "tree"}[self.things[0]]
        colour = f"{NAMES[self.tint]} {'dress' if self.things[0] == 'person' else self.things[0]}"
        return ", ".join(filter(None, [who, kind, colour, f"{NAMES[self.sky]} sky", f"{NAMES[self.ground]} ground", "sun" if self.sun else "empty sky", "close-up" if self.size > 0.23 else "wide shot"]))


def scene(chance: random.Random, things: tuple[str, ...] = ()) -> Scene:
    sky = chance.choice((SAND, SAND, BLUE, SUN, GREEN, ROSE))
    ground = chance.choice([c for c in NAMES if c != sky])
    things = things or (chance.choice(THINGS),)
    tint = GREEN if things == ("tree",) else chance.choice([c for c in NAMES if c not in (sky, ground)])
    return Scene(things, sky, ground, tint, chance.random() < 0.6, chance.uniform(0.62, 0.8), chance.uniform(0.15, 0.26))


def draw(seen: Scene, chance: random.Random, width: int, height: int, ink: float = 1) -> Image.Image:
    """`ink` is how much of the manner is there: at 0 soft shapes without a line, at 1 all of it."""
    image = Image.new("RGB", (width, height), seen.sky)
    pen = ImageDraw.Draw(image)
    unit = min(width, height) / 1024
    line = {"outline": INK, "width": max(1, round(14 * ink * unit))} if ink > 0.05 else {}
    ground = int(height * seen.level)
    pen.rectangle((0, ground, width, height), fill=seen.ground)
    if line:
        pen.line((0, ground, width, ground), fill=INK, width=line["width"])
    if seen.sun:
        r = round(chance.uniform(50, 100) * unit)
        x, y = chance.randint(r, width - r), chance.randint(r, max(r + 1, ground // 2))
        pen.ellipse((x - r, y - r, x + r, y + r), fill=SUN if seen.sky != SUN else ROT, **line)
    for place, thing in enumerate(seen.things):
        middle = round(width * (place + 1) / (len(seen.things) + 1) + chance.uniform(-0.1, 0.1) * width / len(seen.things))
        _THINGS[thing](pen, middle, ground + round(40 * unit), round(seen.size * min(width, height)), seen.tint, line, lambda box: _dots(pen, box, ink, unit))
    return image.filter(ImageFilter.GaussianBlur(12 * unit * (1 - ink))) if ink < 0.95 else image


def paint(words: str, seed: int, width: int, height: int, ink: float) -> Image.Image:
    """What a model would draw for these words, for a computer that has none."""
    asked = [_MEANT.get(word, word) for word in words.lower().replace(",", " ").replace("1", "").replace("2", "").replace("girls", "girl girl").split()]
    things = tuple(word for word in asked if word in THINGS)[:2] or ("house",)
    chance = random.Random(int(hashlib.sha256(f"{words}{seed}".encode()).hexdigest(), 16))
    return draw(scene(chance, things), chance, width, height, max(0.0, min(1.0, ink)))


def _dots(pen: ImageDraw.ImageDraw, box: tuple[float, ...], ink: float, unit: float) -> None:
    left, top, right, bottom = map(round, box)
    apart, r = max(4, round(18 * unit)), 2.6 * unit * ink
    if ink < 0.3:
        return
    for row, y in enumerate(range(top, bottom, apart)):
        for x in range(left + row % 2 * apart // 2, right, apart):
            pen.ellipse((x - r, y - r, x + r, y + r), fill=INK)


def _house(pen, x, y, s, tint, line, dots):
    pen.rectangle((x - s, y - s, x + s, y), fill=tint, **line)
    pen.polygon([(x - s * 1.2, y - s), (x, y - s * 1.8), (x + s * 1.2, y - s)], fill=ROT, **line)
    pen.rectangle((x - s * 0.2, y - s * 0.55, x + s * 0.2, y), fill=INK)
    dots((x + s * 0.5, y - s * 0.9, x + s * 0.93, y - s * 0.08))


def _tree(pen, x, y, s, tint, line, dots):
    pen.rectangle((x - s * 0.15, y - s, x + s * 0.15, y), fill=ROT, **line)
    pen.ellipse((x - s, y - s * 2.2, x + s, y - s * 0.5), fill=GREEN, **line)
    dots((x + s * 0.25, y - s * 1.5, x + s * 0.75, y - s))


def _cat(pen, x, y, s, tint, line, dots):
    pen.ellipse((x - s, y - s, x + s, y + s * 0.1), fill=tint, **line)
    hx, hy, r = x - s * 0.5, y - s * 1.2, s * 0.5
    for side in (-1, 1):
        pen.polygon([(hx + side * r, hy - r * 0.4), (hx + side * r * 0.6, hy - r * 1.7), (hx + side * r * 0.05, hy - r)], fill=tint, **line)
    pen.ellipse((hx - r, hy - r, hx + r, hy + r), fill=tint, **line)
    for side in (-0.45, 0.45):
        pen.ellipse((hx + side * r - s * 0.05, hy - s * 0.05, hx + side * r + s * 0.05, hy + s * 0.05), fill=INK)
    dots((x + s * 0.25, y - s * 0.5, x + s * 0.7, y - s * 0.05))


def _boat(pen, x, y, s, tint, line, dots):
    pen.polygon([(x - s, y - s * 0.4), (x + s, y - s * 0.4), (x + s * 0.5, y + s * 0.2), (x - s * 0.5, y + s * 0.2)], fill=tint, **line)
    pen.polygon([(x, y - s * 0.5), (x, y - s * 1.9), (x + s, y - s * 0.5)], fill=SAND, **line)
    dots((x + s * 0.1, y - s, x + s * 0.35, y - s * 0.6))


def _cup(pen, x, y, s, tint, line, dots):
    pen.ellipse((x + s * 0.5, y - s, x + s * 1.2, y - s * 0.25), outline=INK if line else tint, width=max(6, line.get("width", 0) * 2))
    pen.rectangle((x - s * 0.7, y - s * 1.2, x + s * 0.7, y), fill=tint, **line)
    dots((x + s * 0.25, y - s, x + s * 0.65, y - s * 0.07))


def _person(pen, x, y, s, tint, line, dots):
    pen.polygon([(x - s * 0.55, y), (x + s * 0.55, y), (x, y - s * 1.5)], fill=tint, **line)
    r, top = s * 0.36, y - s * 1.5
    pen.ellipse((x - r, top - r, x + r, top + r), fill=SKIN, **line)
    pen.pieslice((x - r, top - r, x + r, top + r), 180, 360, fill=INK)
    for side in (-0.35, 0.35):
        pen.ellipse((x + side * r - s * 0.035, top + s * 0.05, x + side * r + s * 0.035, top + s * 0.12), fill=INK)
    dots((x + s * 0.03, y - s * 0.5, x + s * 0.28, y - s * 0.07))


def _fish(pen, x, y, s, tint, line, dots):
    pen.ellipse((x - s, y - s, x + s, y), fill=tint, **line)
    pen.polygon([(x + s * 0.9, y - s * 0.5), (x + s * 1.5, y - s), (x + s * 1.5, y)], fill=tint, **line)
    pen.ellipse((x - s * 0.6, y - s * 0.65, x - s * 0.47, y - s * 0.52), fill=INK)
    dots((x, y - s * 0.5, x + s * 0.7, y - s * 0.2))


_THINGS = {"house": _house, "tree": _tree, "cat": _cat, "boat": _boat, "cup": _cup, "person": _person, "fish": _fish}


def a_set(folder: Path, count: int = 60, odd: bool = False) -> dict[str, str]:
    folder.mkdir(parents=True, exist_ok=True)
    chance, written = random.Random(7), {}
    for number in range(1, count + 1):
        seen, name = scene(chance), f"{number:03d}.png"
        draw(seen, chance, *chance.choice(SIZES)).save(folder / name)
        written[name] = seen.words()
    if odd:
        with Image.open(folder / "001.png") as opened:
            first = opened.convert("RGB")
        (folder / "003 copy.png").write_bytes((folder / "003.png").read_bytes())
        (folder / "008 copy.png").write_bytes((folder / "008.png").read_bytes())
        first.save(folder / "001 sent.jpg", quality=60)
        with Image.open(folder / "005.png") as opened:
            opened.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(folder / "005 mirrored.png")
        first.resize((256, 256)).save(folder / "tiny.png")
        draw(scene(chance, ("house", "tree")), chance, 2400, 640).save(folder / "strip.png")
        Image.effect_noise((1024, 1024), 120).convert("RGB").save(folder / "noise.jpg")
        cut = draw(scene(chance), chance, 1024, 1024).convert("RGBA")
        hole = Image.new("L", cut.size, 0)
        ImageDraw.Draw(hole).ellipse((100, 100, 924, 924), fill=255)
        cut.putalpha(hole)
        cut.save(folder / "see-through.png")
        (folder / "broken.png").write_bytes(b"\x89PNG\r\n\x1a\nxxxx")
        (folder / "notes.txt").write_text("not a picture", encoding="utf-8")
    folder.with_name(folder.name + ".words.json").write_text(json.dumps(written, indent=1), encoding="utf-8")
    return written


if __name__ == "__main__":
    given = [word for word in sys.argv[1:] if word != "--odd"]
    print(len(a_set(Path(given[0]), int(given[1]) if len(given) > 1 else 60, "--odd" in sys.argv)), "pictures")
