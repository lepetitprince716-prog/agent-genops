from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Literal, Protocol, TypeVar

from ..hub import Call, settings, texts
from ..machine import Unknown, comfyui_version, computer
from .model_list import bundle, files
from .folders import Index, index, missing

Fit = Literal["good", "tight", "unknown", "comfyui", "card", "memory"]
RUNS = ("good", "tight", "unknown")


class Choice(Protocol):
    model: str


C = TypeVar("C", bound=Choice)

_ran: list[Callable[[str], list[int]]] = []


def ran(function: Callable[[str], list[int]]) -> Callable[[str], list[int]]:
    """Offer a function that knows on graphics cards of which memory a model was really run: the smallest one for each thing it does. `needs` in the list only decides what is offered."""
    _ran.append(function)
    return function


def suits(call: Call, choices: Sequence[C]) -> C:
    """The choice that fits this computer best. It changes only when the person chooses, or when a model arrives or goes."""
    return _picked(call, choices)[0]


def why(call: Call, choices: Sequence[Choice]) -> str:
    """One sentence for what `suits` answers."""
    choice, reason = _picked(call, choices)
    return call.say(f"models.why.{reason}", name=bundle(choice.model)["name"]) if choice.model else ""


def fit(call: Call, model: str) -> Fit:
    needs, here = bundle(model)["needs"], computer()
    if (least := bundle(model).get("comfyui")) and not isinstance(version := comfyui_version(call.places.comfy), Unknown) and _number(version) < _number(least):
        return "comfyui"
    if here.card_gb is not None and here.card_gb < needs["card_gb"]:
        return "card"
    if here.memory_gb is not None and _short(here.memory_gb, needs["memory_gb"]):
        return "memory"
    if here.card_gb is None:
        return "unknown"
    return "tight" if here.memory_gb is not None and _short(here.memory_gb, needs["easy_memory_gb"]) else "good"


def fit_said(call: Call, model: str) -> str:
    told = fit_told(call, model)
    said = [texts.worded(call.language, told)]
    if fit(call, model) == "tight" and told["text"] != "models.fits.tight":
        said.append(call.say("models.fits.memory_tight", memory=told["memory"]))
    return ("" if call.language in ("zh-Hans", "zh-Hant", "ja") else " ").join(said)


def fit_told(call: Call, model: str) -> dict[str, Any]:
    """Whether it runs here and why, as a fact for a text. That it does is only said where it was run on a card as small as this one."""
    needs, here, found = bundle(model)["needs"], computer(), fit(call, model)
    needed = {"card": needs["card_gb"], "memory": needs["memory_gb"], "comfyui": bundle(model).get("comfyui")}.get(found)
    tried = sorted(size for function in _ran for size in function(model))
    said = "no_card" if found == "card" and not here.card_gb else found
    if found in ("good", "tight"):
        said = "untried" if not tried else "smaller" if here.card_gb < tried[0] else "partly" if here.card_gb < tried[-1] else found
    return {"text": f"models.fits.{said}", "needed": needed, **({"least": tried[0], "most": tried[-1]} if tried else {}), "card": here.card_gb, "memory": here.memory_gb, "version": str(comfyui_version(call.places.comfy))}


def hardly(call: Call, model: str) -> bool:
    """Whether this computer has no graphics card for it, or less memory than it needs. A style needs what its model needs."""
    return "needs" in bundle(model) and fit(call, model) not in RUNS


def advised(call: Call, model: str, then: dict[str, Any]) -> dict[str, Any]:
    """What is said of a download, after what speaks against it."""
    return {"text": "models.hardly", "why": fit_told(call, model), "then": then} if hardly(call, model) else then


def offered(call: Call, choices: Sequence[C], known: Index | None = None) -> list[C]:
    """Of two models that do the same work only the one with fewer files left to load. Somebody who has one is not made to load the other."""
    models = {choice.model for choice in choices}
    pairs = [(model, other) for model in models if model and (other := bundle(model).get("instead")) in models]
    away = {model if len(missing(call, other, known)) < len(missing(call, model, known)) else other for model, other in pairs}
    return [choice for choice in choices if choice.model not in away]


def chosen_base(call: Call) -> str:
    return settings.read(call).get("models", {}).get("base", "")


def standing_in(call: Call, model: str) -> str:
    """The model the person took because this one could not be fetched from here, until this one arrives."""
    other = settings.read(call).get("models", {}).get("standing_in", {}).get(model, "")
    return other if other and missing(call, model) and not missing(call, other) else ""


def _picked(call: Call, choices: Sequence[C]) -> tuple[C, str]:
    known = [choice for choice in choices if choice.model]
    if not known or not choices[0].model:  # a card whose first way needs no model never waits for one
        return choices[0], "fits"
    fits = {c.model: fit(call, c.model) for c in known}
    able = [c for c in known if fits.get(c.model) in RUNS] or [min(known, key=lambda c: _bytes(c.model))]
    base = chosen_base(call)
    base = standing_in(call, base) or base if base else ""
    if chosen := next((c for c in able if c.model == base), None):
        return chosen, "chosen"
    seen = index(call, {file["folder"] for c in able for file in files(c.model)})
    able = offered(call, able, seen)
    here = [c for c in able if not missing(call, c.model, seen)]
    pool = sorted(here, key=lambda c: not getattr(c, "when_here", False)) or able
    best = next((c for c in pool if fits.get(c.model) != "tight"), pool[0])
    if here and best is not known[0]:
        return best, "here"
    return best, "fits" if best is known[0] or known[0] in able else "smaller"


def _bytes(model: str) -> int:
    return sum(file["bytes"] for file in files(model))


def _short(has: int, needs: int) -> bool:
    # a part of the memory may be set aside for built-in graphics
    return has < needs * 0.9


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split(".")[:3] if part.isdigit())
