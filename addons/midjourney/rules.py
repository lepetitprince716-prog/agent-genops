"""What a prompt for Midjourney may say. The first part is `validatePrompt` and `lint` of `midjourney/scripts/mj.ts` once more, rule for rule, and a test
holds the two against each other. What the site itself says about its parameters is added below."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

TERMS = {"full-bleed": "borderless", "knob": "fader or dial", "ahoge": "stray hair curl", "breastplate": "cuirass"}
_QUALITY = re.compile(r"\b(masterpiece|best quality|8k|ultra hd|award-winning|highly detailed)\b", re.I | re.A)
_PEOPLE = re.compile(r"\b(character|portrait|woman|man|girl|boy|face)\b", re.I | re.A)

# https://docs.midjourney.com/hc/en-us/articles/32859204029709-Parameter-List, read on 2026-12-22, with what the old versions knew
KNOWN = {
    **dict.fromkeys(("ar", "aspect", "chaos", "c", "stylize", "s", "weird", "w", "seed", "version", "v", "niji", "sref", "sw", "sv", "iw", "quality", "q", "exp", "repeat", "r", "stop", "style", "no", "edit", "ow", "oref", "cref", "cw", "dref", "motion", "bs", "end"), True),
    **dict.fromkeys(("raw", "tile", "draft", "sd", "hd", "thinking", "fast", "relax", "turbo", "stealth", "public", "video", "loop", "profile", "p"), False),
}
"""Every parameter, and whether it needs a value."""
SHORT = {"aspect": "ar", "s": "stylize", "c": "chaos", "w": "weird", "version": "v", "q": "quality", "r": "repeat", "p": "profile"}
_REACH = {"stylize": (0, 1000), "chaos": (0, 100), "weird": (0, 3000), "seed": (0, 4294967295), "iw": (0, 3), "sw": (0, 1000), "exp": (0, 100)}
_PARAMETER = re.compile(r"(?<!\S)(--|—|–)\s?([A-Za-z]+)(?:(?:\s+|=)(?!(?:--|—|–)[A-Za-z]|\s)((?:(?!\s(?:--|—|–)[A-Za-z]).)*))?", re.S)
_ONE_WORD = {"stylize", "chaos", "weird", "seed", "iw", "sw", "exp", "ar", "v", "niji", "raw", "draft", "sd", "hd", "fast", "relax", "turbo", "stealth", "public"}


@dataclass(frozen=True)
class Found:
    """Something wrong, or worth a look. `code` has words in every language. `better` is the prompt without it."""

    code: str
    facts: dict[str, Any] = field(default_factory=dict)
    wrong: bool = True
    better: str = ""


def workshop(prompt: str) -> tuple[Found | None, list[Found]]:
    """What the workshop's own check says: the first thing that is wrong, and what is worth a look."""
    return next(_faults(prompt, house=True), None), [*_remarks(prompt)]


def check(prompt: str) -> list[Found]:
    """What the desk says. The person sends it themselves, so the two rules of the workshop for sending many are left out:
    that the speed is always named, and that Turbo is never used."""
    found = [*_faults(prompt, house=False), *_parameters(prompt), *_remarks(prompt)]
    seen: dict[tuple[str, str], Found] = {}
    for one in found:
        seen.setdefault((str(one.facts.get("parameter") or one.code), str(one.facts.get("word", ""))), one)
    return [Found(one.code, one.facts, one.wrong, one.better or _without(prompt, one.facts.get("parameter", ""))) for one in seen.values()]


def _faults(prompt: str, house: bool) -> Iterator[Found]:
    p = re.sub(r"--version\b", "--v", prompt.lower(), flags=re.A)
    speeds = re.findall(r"(?:^|\s)--(?:relax|fast)(?=\s|$)", p)
    if house and len(speeds) != 1:
        yield Found("speed")
    elif len(speeds) > 1:
        yield Found("two_speeds", {"parameter": "--fast"})
    if re.search(r"--niji\s+8\b", p, re.A):
        for bad in re.finditer(r"(?:^|\s)(--(?:q|quality|draft|exp|cref|cw|oref|dref|turbo))(?=\s|=|$)", p):
            yield Found("not_with", {"parameter": bad[1], "model": "Niji 8"})
        if "::" in p:
            yield Found("no_weights", {"model": "Niji 8"})
    if house and re.search(r"--turbo\b", p, re.A):
        yield Found("turbo")
    niji, seven, six = "--niji" in re.findall(r"--niji\b", p, re.A), re.search(r"--v\s+7\b", p, re.A), re.search(r"--v\s+6(\.1)?\b", p, re.A)
    number = re.search(r"--niji\s+(\d+)", p, re.A) if niji else re.search(r"--v\s+([\d.]+)", p, re.A)
    model = f"{'Niji ' if niji else 'V'}{number[1] if number else 'undefined' if niji else '9'}"
    if not six and "::" in p:
        yield Found("no_weights", {"model": model})
    if not six and re.search(r"--stop\b", p, re.A):
        yield Found("not_with", {"parameter": "--stop", "model": model})
    if not six and not seven and not niji:
        for bad in re.finditer(r"(?:^|\s)(--(?:[oc]ref|sv\s+4|quality|q))\b", p, re.A):
            yield Found("not_with", {"parameter": bad[1], "model": model})
    if re.search(r"--niji\s+[4567]\b", p, re.A) and re.search(r"--draft\b", p, re.A):
        yield Found("not_with", {"parameter": "--draft", "model": "Niji 7 and earlier"})
    if not house and re.search(r"--turbo\b", p, re.A) and not seven and not six:
        yield Found("not_with", {"parameter": "--turbo", "model": model})


def _remarks(prompt: str) -> Iterator[Found]:
    for tag in _QUALITY.findall(prompt):
        yield Found("empty_praise", {"word": tag}, False)
    for word, other in TERMS.items():
        if re.search(rf"\b{re.escape(word)}\b", prompt, re.I | re.A):
            yield Found("ambiguous", {"word": word, "other": other}, False, re.sub(rf"\b{re.escape(word)}\b", other.split(" or ")[0], prompt, flags=re.I | re.A))
    if re.search(r"--no\s+(?:(?!\s--).)*\bclothing\b", prompt, re.I | re.A):
        yield Found("no_splits", {}, False)
    weird = re.search(r"--w(?:eird)?\s+(\d+(?:\.\d+)?)", prompt, re.I | re.A)
    if _PEOPLE.search(prompt) and weird and float(weird[1]) > 100:
        yield Found("weird_faces", {}, False)


def _parameters(prompt: str) -> Iterator[Found]:
    """What does not exist, what lacks a value or has one it cannot have, and words that Midjourney would never read."""
    for dash, name, value in _PARAMETER.findall(prompt):
        value, plain = value.strip().rstrip(","), SHORT.get(name.lower(), name.lower())
        said = f"--{name}"
        if name.lower() not in KNOWN:
            yield Found("unknown", {"parameter": said})
            continue
        if dash != "--":
            yield Found("long_dash", {"parameter": said}, True, prompt.replace(f"{dash}{name}", said))
        if KNOWN[name.lower()] and not value:
            yield Found("no_value", {"parameter": said})
        elif plain == "ar" and value and not re.fullmatch(r"[1-9]\d*:[1-9]\d*", value.split()[0]):
            yield Found("bad_shape", {"parameter": said, "value": value.split()[0]})
        elif plain in _REACH and value and not _within(value.split()[0], *_REACH[plain]):
            yield Found("out_of_reach", {"parameter": said, "value": value.split()[0], "low": _REACH[plain][0], "high": _REACH[plain][1]})
        if plain in _ONE_WORD and len(value.split()) > (1 if KNOWN[name.lower()] else 0):
            yield Found("words_behind", {"parameter": said, "word": " ".join(value.split()[1 if KNOWN[name.lower()] else 0:])[:40]}, True, _to_the_front(prompt))


def _within(value: str, low: float, high: float) -> bool:
    return bool(re.fullmatch(r"\d+(\.\d+)?", value)) and low <= float(value) <= high


def _without(prompt: str, parameter: str) -> str:
    """The same prompt with one parameter and its value taken out."""
    if not parameter:
        return ""
    name = parameter.split()[0].lstrip("-").lower()
    return _tidy(_PARAMETER.sub(lambda it: " " if it[2].lower() == name else it[0], prompt))


def _to_the_front(prompt: str) -> str:
    """Parameters stand at the end, and what was written behind them moves before them."""
    words, tail = apart(prompt)
    behind, kept = [], []
    for name, value in tail:
        plain = SHORT.get(name.lower(), name.lower())
        parts = value.split()
        most = 1 if KNOWN.get(name.lower()) else 0
        if plain in _ONE_WORD and len(parts) > most:
            behind.append(" ".join(parts[most:]))
            value = " ".join(parts[:most])
        kept.append((name, value))
    return together(" ".join([words.rstrip(","), *behind]), kept)


def apart(prompt: str) -> tuple[str, list[tuple[str, str]]]:
    """The words, and every parameter behind them with its value."""
    first = _PARAMETER.search(prompt)
    if not first:
        return _tidy(prompt), []
    return _tidy(prompt[: first.start()]), [(name, _tidy(value).rstrip(",")) for _, name, value in _PARAMETER.findall(prompt[first.start():])]


def together(words: str, parameters: list[tuple[str, str]]) -> str:
    return " ".join([words.strip(), *(f"--{name} {value}".strip() for name, value in parameters)]).strip()


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
