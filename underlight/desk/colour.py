"""Colours as the eye takes them: lightness, strength and hue (OKLCH), and how well one can be read on another (WCAG)."""
from __future__ import annotations

import math
import re
from collections.abc import Iterable

HEX = re.compile(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})")


def written(given: str) -> str:
    """`#ABCDEF`, or nothing when this is no colour."""
    found = HEX.fullmatch(given.strip())
    return "" if not found else "#" + (found[1] if len(found[1]) == 6 else "".join(letter * 2 for letter in found[1])).upper()


def parts(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def triple(colour: str) -> str:
    """As CSS takes it where an opacity follows: `200 236 226`."""
    return " ".join(map(str, parts(colour)))


def _linear(colour: str) -> tuple[float, ...]:
    return tuple(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in (part / 255 for part in parts(colour)))


def _light(colour: str) -> float:
    red, green, blue = _linear(colour)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one: str, other: str) -> float:
    low, high = sorted((_light(one), _light(other)))
    return (high + 0.05) / (low + 0.05)


def seen(colour: str) -> tuple[float, float, float]:
    """Lightness 0 to 1, strength 0 to about 0.3, hue in degrees."""
    red, green, blue = _linear(colour)
    long, middle, short = ((a * red + b * green + c * blue) ** (1 / 3) for a, b, c in ((0.4122214708, 0.5363325363, 0.0514459929), (0.2119034982, 0.6806995451, 0.1073969566), (0.0883024619, 0.2817188376, 0.6299787005)))
    light = 0.2104542553 * long + 0.7936177850 * middle - 0.0040720468 * short
    a = 1.9779984951 * long - 2.4285922050 * middle + 0.4505937099 * short
    b = 0.0259040371 * long + 0.7827717662 * middle - 0.8086757660 * short
    return light, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def made(light: float, strength: float, hue: float) -> str:
    """The colour a screen can show that comes nearest: it lets go of strength, never of lightness."""
    light = min(max(light, 0), 1)
    while True:
        a, b = strength * math.cos(math.radians(hue)), strength * math.sin(math.radians(hue))
        long, middle, short = ((light + x * a + y * b) ** 3 for x, y in ((0.3963377774, 0.2158037573), (-0.1055613458, -0.0638541728), (-0.0894841775, -1.2914855480)))
        linear = (4.0767416621 * long - 3.3077115913 * middle + 0.2309699292 * short, -1.2684380046 * long + 2.6097574011 * middle - 0.3413193965 * short, -0.0041960863 * long - 0.7034186147 * middle + 1.7076147010 * short)
        if strength < 0.002 or all(-0.0005 <= value <= 1.0005 for value in linear):
            clear = (min(max(value, 0), 1) for value in linear)
            return "#" + "".join(f"{round(255 * (12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055)):02X}" for value in clear)
        strength *= 0.94


def mixed(one: str, other: str, share: float) -> str:
    """`color-mix(in srgb, one share, other)`."""
    return "#" + "".join(f"{round(a * share + b * (1 - share)):02X}" for a, b in zip(parts(one), parts(other)))


def readable(colour: str, on: Iterable[str], least: float) -> str:
    """The same colour, as much lighter or darker as it takes to be read on all of these."""
    on = tuple(on)
    if min(contrast(colour, ground) for ground in on) >= least:
        return colour
    light, strength, hue = seen(colour)
    steps = [candidate for step in range(1, 101) for way in (1, -1) if 0 <= light + way * step / 100 <= 1 for candidate in (made(light + way * step / 100, strength, hue),)]
    steps += ["#FFFFFF", "#000000"]
    return next((candidate for candidate in steps if min(contrast(candidate, ground) for ground in on) >= least), max(steps, key=lambda candidate: min(contrast(candidate, ground) for ground in on)))


def far_from(one: str, other: str) -> float:
    """How different two colours look: 0.02 is hardly seen, 0.1 is another colour."""
    (l1, c1, h1), (l2, c2, h2) = seen(one), seen(other)
    return math.sqrt((l1 - l2) ** 2 + c1 * c1 + c2 * c2 - 2 * c1 * c2 * math.cos(math.radians(h1 - h2)))
