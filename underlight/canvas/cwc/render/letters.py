"""The typeface of the drawn pictures. An SVG in a README reaches no style sheet, so it carries the letters it is set in."""

from __future__ import annotations

from base64 import b64encode
from functools import lru_cache
from pathlib import Path

FONT = (
    "'Desk Digits', 'Desk Pen', 'Segoe UI', 'Helvetica Neue', Arial, 'Microsoft YaHei UI', 'PingFang SC', 'Yu Gothic UI', "
    "'Hiragino Sans', 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans CJK SC', sans-serif"
)
"""Han, kana and Hangul stand in the face of the system: a whole one would weigh more than the picture."""
HEAVY = 600

_FILES = Path(__file__).resolve().parents[3] / "fonts" / "files"
_DIGITS = "unicode-range: U+2B, U+2D-2E, U+30-39, U+D7, U+2212"
_FACES = (
    ("Desk Pen", "pen-latin", "100 550", ""),
    ("Desk Pen", "heavy-latin", "551 900", ""),
    ("Desk Digits", "figures", "100 550", _DIGITS),
    ("Desk Digits", "figures-heavy", "551 900", _DIGITS),
)


@lru_cache(maxsize=1)
def faces() -> str:
    """The faces as CSS, or nothing where the compiler stands without them."""
    if not all((_FILES / f"{file}.woff2").is_file() for _, file, _, _ in _FACES):
        return ""
    return "\n".join(
        f"@font-face {{ font-family: '{name}'; font-weight: {weight}; {span and span + '; '}"
        f"src: url(data:font/woff2;base64,{b64encode((_FILES / f'{file}.woff2').read_bytes()).decode()}) format('woff2') }}"
        for name, file, weight, span in _FACES
    )


def style() -> str:
    """The faces as an element of the picture."""
    return f"<style>{faces()}\ntext {{ font-weight: 500 }}</style>" if faces() else ""
