from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

Form = Literal["tags", "prose"]

_QUALITY = r"masterpiece|(?:best|high|worst|low|amazing) quality|highres|absurdres|8k|4k|score_?\d+|ultra[- ]detailed|award[- ]winning|beautiful(?:ly)?|stunning|gorgeous|breathtaking"
_MANNER = (
    r"watercolou?rs?|oil painting|acrylic|gouache|pastel drawing|ink drawing|pen and ink|line ?art|lineart|cel[- ]shad(?:ed|ing)|flat colou?rs?|digital (?:art|painting|illustration)"
    r"|pixel art|3d render(?:ing)?|anime style|manga style|cartoon style|art style|in the style of|drawn in|painted in|halftone|cross[- ]?hatching|screentone|thick outlines?|bold outlines?"
    r"|minimalist|soft shading|hard shading|limited palette|muted palette|vibrant colou?rs|illustration of|painting of|drawing of|sketch of|image of|picture of|photo of"
)
_ONLY_WHEN_UNUSUAL = {"monochrome", "sketch", "greyscale", "grayscale", "traditional media"}
_NAMES_IT = re.compile(rf"\b(?:{_QUALITY})\b", re.I), re.compile(rf"\b(?:{_MANNER})\b", re.I)


def guide(name: str) -> str:
    return (Path(__file__).with_name("guides") / f"{name}.md").read_text(encoding="utf-8")


def tidy(text: str, form: Form) -> str:
    text = " ".join(text.replace("\r", " ").split())
    if form == "prose":
        return text
    seen: dict[str, None] = {}
    for tag in text.rstrip(".").split(","):
        tag = " ".join(re.sub(r"(?<=\w)_(?=\w)", " ", tag).split()).lower()
        if tag:
            seen.setdefault(tag)
    return ", ".join(seen)


def in_their_language(line: object) -> str:
    """What an AI wrote for the person. AIs join Chinese and Japanese tags with the comma of English ones."""
    text = " ".join(str(line).split())
    letter = r"[\u3040-\u30ff\u3400-\u9fff]"
    return re.sub(rf"(?<={letter}), ?|, ?(?={letter})", "、" if re.search(r"[\u3040-\u30ff]", text) else "，", text)


def faults(text: str, form: Form, aim: str = "style", trigger: str = "") -> list[tuple[str, str]]:
    """What keeps a description from teaching well: a code with the text `training.words.<code>`, and the words meant."""
    found = []
    if quality := _NAMES_IT[0].search(text):
        found.append(("quality", quality.group()))
    if manner := _NAMES_IT[1].search(text):
        found.append(("manner", manner.group()))
    if form == "tags" and aim == "style" and (tag := next((t for t in text.split(", ") if t in _ONLY_WHEN_UNUSUAL), "")):
        found.append(("manner", tag))
    if trigger and re.search(rf"(?<!\w){re.escape(trigger.lstrip('@'))}(?!\w)", text, re.I):
        found.append(("trigger", trigger))
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", re.sub(r"[\"“「『].*?[\"”」』]", "", text)):
        found.append(("language", ""))
    parts = text.split(", ")
    if form == "tags":
        if len(parts) < 4:
            found.append(("few", str(len(parts))))
        elif max(len(part.split()) for part in parts) > 9:
            found.append(("not_tags", ""))
    elif len(text.split()) < 10:
        found.append(("short", str(len(text.split()))))
    elif len(parts) > 6 and len(parts) > len(text.split()) / 3:
        found.append(("not_prose", ""))
    return found


def openings(texts: Iterable[str], form: Form) -> tuple[str, int] | None:
    """An opening that more than a fifth of at least ten prose descriptions share, and how many do."""
    texts = list(texts)
    if form == "tags" or len(texts) < 10:
        return None
    (opening, count), = Counter(" ".join(text.split()[:3]).lower() for text in texts).most_common(1)
    return (opening, count) if count > len(texts) / 5 else None


def repeated(texts: Iterable[str]) -> int:
    """How many descriptions are word for word like another one."""
    return sum(count for count in Counter(texts).values() if count > 1)


def finished(text: str, form: Form, trigger: str) -> str:
    """The line the trainer reads. In tags the trigger comes first."""
    return f"{trigger}, {text}" if trigger and form == "tags" else f"{trigger} {text}".strip()
