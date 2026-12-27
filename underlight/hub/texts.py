from __future__ import annotations

import json
import locale
import os
import sys
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

LANGUAGES = ("en", "zh-Hans", "zh-Hant", "ja", "ko")
PACK = Path(__file__).resolve().parents[1]


def nearest(tag: str) -> str:
    parts = tag.split(",")[0].split(";")[0].strip().lower().replace("_", "-").split("-")
    if parts[0] == "zh":
        return "zh-Hant" if {"hant", "tw", "hk", "mo"} & set(parts) else "zh-Hans"
    return parts[0] if parts[0] in LANGUAGES else "en"


@lru_cache(maxsize=None)
def load(language: str) -> dict[str, str]:
    merged: dict[str, str] = {}
    for path in sorted(PACK.glob(f"**/texts/{language}.json")):
        for key, text in json.loads(path.read_text(encoding="utf-8")).items():
            if key in merged:
                raise ValueError(f"{key} is written twice, the second time in {path}")
            merged[key] = text
    return merged


_more: list[Callable[[str], dict[str, str]]] = []


def bring(words: Callable[[str], dict[str, str]]) -> None:
    """Texts that a person gave: the names of their own cards. They may change at any time."""
    _more.append(words)


def everything(language: str) -> dict[str, str]:
    return {**{key: text for words in _more for key, text in words(language).items()}, **load(language)}


def has(key: str) -> bool:
    return key in load("en") or any(key in words("en") for words in _more)


def say(language: str, key: str, **facts: Any) -> str:
    known = load(language)
    if key not in known:
        known = load("en") if key in load("en") else next((given for words in _more if key in (given := words(language))), known)
    return known[key].format(**{name: worded(language, fact) for name, fact in facts.items()})


def worded(language: str, fact: Any) -> Any:
    """A fact that is itself a text travels as `{"text": key, ...its facts}`, so that whoever shows it later can do so in another language. A whole number is said whole,
    and a row of things is joined as the language does it."""
    if isinstance(fact, (list, tuple)):
        return ("、" if language.startswith(("zh", "ja")) else ", ").join(str(worded(language, one)) for one in fact)
    if isinstance(fact, float) and fact.is_integer():
        return int(fact)
    return say(language, **{"key" if name == "text" else name: value for name, value in fact.items()}) if isinstance(fact, dict) and "text" in fact else fact


def computers() -> str:
    """The language tag this computer is set to."""
    if sys.platform == "win32":
        import ctypes

        return locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "en")
    return os.environ.get("LC_ALL") or os.environ.get("LANG") or "en"
