"""Switching an add-on on and off while ComfyUI runs."""
from __future__ import annotations

import importlib.util
import logging
import sys
import threading
import time
from dataclasses import dataclass, replace
from typing import Any

from ..cards import shelf
from ..hub import Trouble, operations, requests, texts
from .finding import AddOn, found
from .outside import OutsideCard

log = logging.getLogger("underlight")
_lock = threading.RLock()
A_MOMENT = 0.5
"""Whoever looked at the shelf just before still wants to name the cards that lay there, so the words go last."""


@dataclass(frozen=True)
class Loaded:
    addon: AddOn
    words: dict[str, dict[str, str]]
    cards: dict[str, shelf.Card]


_on: dict[str, Loaded] = {}


def turn_on(addon: AddOn) -> None:
    """Its code becomes a module inside this one, so `from ...hub import Answer` in it means the pack's own."""
    with _lock:
        if addon.id in _on:
            return
        name = _module(addon.id)
        spec = importlib.util.spec_from_file_location(name, addon.folder / "__init__.py", submodule_search_locations=[str(addon.folder)])
        module = sys.modules[name] = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
            words, cards = {language: addon.words(language) for language in texts.LANGUAGES}, {card.id: card for card in module.cards()}
            if lacking := [key for card in cards.values() for key in _needed(card) if key not in words["en"]]:
                raise LookupError(f"no words for {', '.join(lacking)}")
            _on[addon.id] = Loaded(addon, words, cards)
        except Exception as error:
            log.exception("the add-on %s does not load", addon.id)
            turn_off(addon.id)
            raise Trouble("addon_broken", detail=f"{type(error).__name__}: {error}") from None


def turn_off(id: str) -> None:
    with _lock:
        name = _module(id)
        gone = operations.withdraw(name)
        for asked in requests.waiting():
            if asked.do in gone:
                requests.answer(asked.id, False, lambda _: {})
        for module in [module for module in sys.modules if f"{module}.".startswith(f"{name}.")]:
            del sys.modules[module]
        vars(sys.modules[__package__]).pop(id, None)
        if id in _on:
            _on[id] = replace(_on[id], cards={})
            time.sleep(A_MOMENT)
            del _on[id]


def is_on(id: str) -> bool:
    return id in _on


def begin(wanted: list[Any]) -> None:
    """At the start of ComfyUI: what the person left on. One that does not load any more is passed over."""
    here = found()
    for id in wanted:
        if id in here:
            try:
                turn_on(here[id])
            except Trouble:
                continue


def cards_of(id: str) -> list[str]:
    return [*_on[id].cards] if id in _on else []


def folder_of(id: str) -> AddOn | None:
    return _on[id].addon if id in _on else None


def _module(id: str) -> str:
    return f"{__package__}.{id}"


def _needed(card: shelf.Card) -> list[str]:
    """The texts of a card that the page, the list of cards and `make` cannot do without."""
    settings = [name for control in card.controls for name in (control.id, *(f"{control.id}.{option}" for option in control.options))]
    dials = dict.fromkeys(f"knob.{dial.id}" for choice in card.choices for dial in choice.dials if not texts.has(f"cards.dial.{dial.id}"))
    return [f"card.{card.id}.{name}" for name in ("name", "line", *(["asks"] if isinstance(card, OutsideCard) else []), *settings, *dials, *(f"model.{choice.id}" for choice in card.choices))]


def _cards() -> dict[str, shelf.Card]:
    return {id: card for loaded in [*_on.values()] for id, card in loaded.cards.items()}


def _said(language: str) -> dict[str, str]:
    return {key: text for loaded in [*_on.values()] for key, text in loaded.words[language].items()}


shelf.bring(_cards)
texts.bring(_said)
