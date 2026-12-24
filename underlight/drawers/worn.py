from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..cards import shelf, wearing
from ..hub import Call, Repair, Trouble, near, sheets
from .hand import Hand, of_choice
from .files import Kind
from . import own
from .library import Library, Thing, library
from .search import plain

_LOADERS = {"UNETLoader": "unet_name", "CheckpointLoaderSimple": "ckpt_name", "UnderlightBase": "base"}
_FITS = ("fits", "unsure", "other")
_ENDED = r"""[.!?…]["”’)]*"""


class Wardrobe:
    """How a picture on the desk wears styles, and another base model of the kind its card draws with."""

    def fitted(self, call: Call, choice: shelf.Choice, worn: wearing.Worn, given: dict[str, Any]) -> wearing.Worn:
        lib = library(call)
        card = shelf.card(given["card"])
        if call.door == "page":
            # The page draws again from what the person said; words written for the model lie on the sheet already.
            given = {name: given[name] for name in ("idea", "card", "model", "settings", "sheet")}
        fitted: wearing.Worn = {}
        base = ""
        if worn.get("base"):
            base = fitted["base"] = self._base(call, lib, card, choice, str(worn["base"]), given)
        hand = of_choice(call, card, choice, base)
        styles = []
        for one in self._styles(worn.get("styles") or []):
            thing = lib.find(call, "style", one["style"], lambda thing: _FITS.index(hand.fit(lib, thing).state))
            without = self._without(given, one["style"], thing)
            if thing is None:
                raise Trouble("style_gone", Repair("make", without), style=own.called(call, one["style"]) or one["style"], nearest=", ".join(like(call, lib, one["style"], hand)))
            fit = hand.fit(lib, thing)
            if fit.state == "other":
                raise Trouble("style_does_not_fit", Repair("make", without), style=thing.title, needs=fit.needs or {"text": "drawers.another_model"}, model=hand.kind)
            if thing.file.name in {style["name"] for style in styles}:
                continue
            styles.append({"name": thing.file.name, **({} if thing.words_for else {"strength": strength(one.get("strength"), thing)}), "trigger": trigger(thing)})
        return {**fitted, **({"styles": styles} if styles else {})}

    def said(self, call: Call, words: str, worn: wearing.Worn, sheet: str) -> str:
        now = [style["trigger"] for style in worn.get("styles", ()) if style.get("trigger")]
        before = _before(call, sheet)
        for style in before:
            if (word := style.get("trigger")) and word not in now:
                words = without(words, word, only_words(style))
        changed = {style["trigger"] for style in before if only_words(style) and _some(words, style["trigger"])}
        for word in now:
            if not _says(words, word) and word not in changed:
                words = f"{words} {word}" if re.search(f"{_ENDED}$", words) else f"{words}, {word}"
        return words

    def put_on(self, graph: wearing.Graph, worn: wearing.Worn) -> wearing.Graph:
        return put_on(graph, worn.get("styles", ()), worn.get("base", ""))

    def known(self, call: Call, style: str) -> tuple[str, float | None]:
        thing = library(call).find(call, "style", style)
        return (thing.title, thing.facts.strength) if thing else (own.called(call, style) or Path(style.replace("\\", "/")).stem, None)

    def is_here(self, call: Call, kind: Kind, name: str) -> bool:
        return library(call).find(call, kind, name) is not None

    def _styles(self, given: Any) -> list[dict[str, Any]]:
        """An AI may name a style by its id alone, or by the name ComfyUI has for it."""
        styles = []
        for one in given if isinstance(given, list) else [given]:
            one = {"style": one} if isinstance(one, str) else dict(one) if isinstance(one, dict) else {}
            name = str(one.get("name") or one.get("id") or one.get("style") or "")
            if not name:
                raise Trouble("wrong_argument", argument="styles", wanted="list of {id, strength}", given=str(given)[:80])
            if name not in {style["style"] for style in styles}:
                styles.append({"style": name, "strength": one.get("strength")})
        return styles

    def _without(self, given: dict[str, Any], name: str, thing: Thing | None) -> dict[str, Any]:
        out = {name, *((thing.file.name, thing.file.id) if thing else ())}
        styles = [one for one in given["settings"].get("styles", []) if not out & ({one} if isinstance(one, str) else set(map(str, one.values())))]
        return {**given, "settings": {**given["settings"], "styles": styles}}

    def _base(self, call: Call, lib: Library, card: shelf.Card, choice: shelf.Choice, name: str, given: dict[str, Any]) -> str:
        thing = lib.find(call, "base", name)
        plainly = Repair("make", {**given, "settings": {key: value for key, value in given["settings"].items() if key != "base"}})
        if thing is None:
            raise Trouble("base_gone", plainly, base=name)
        hand = of_choice(call, card, choice)
        if lib.family(thing) is not hand.family or thing.file.shelf != "diffusion_models":
            raise Trouble("base_does_not_fit", plainly, base=thing.title, model=hand.name)
        return thing.file.name


def put_on(graph: dict[str, Any], styles: Any, base: str = "") -> dict[str, Any]:
    """Hang the styles one behind the other between the loader of the base model and everything it feeds."""
    graph = {name: {**node, "inputs": dict(node["inputs"])} for name, node in graph.items()}
    loaders = [name for name, node in graph.items() if node["class_type"] in _LOADERS]
    for loader in loaders:
        if base:
            graph[loader]["inputs"][_LOADERS[graph[loader]["class_type"]]] = base
        end: list[Any] = [loader, 0]
        added = {}
        for number, style in enumerate((style for style in styles if not only_words(style)), 1):
            name = f"style_{number}" if len(loaders) == 1 else f"style_{number}_{loader}"
            added[name] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": end, "lora_name": style["name"], "strength_model": style["strength"]}}
            end = [name, 0]
        for node in graph.values():
            node["inputs"] = {port: end if value == [loader, 0] else value for port, value in node["inputs"].items()}
        graph.update(added)
    return graph


def only_words(style: dict[str, Any]) -> bool:
    return "strength" not in style


def without(words: str, added: str, piece_by_piece: bool) -> str:
    """The prompt as it was before a style brought its words. The person may have changed some of a style that is only words."""
    sentences, items = _behind(words)
    if not {*items} & {*added.split(", ")}:
        sentences, items = "", words.split(", ")
    own, first = added.split(", "), 0 if sentences else 1
    for start in range(len(items) - len(own), first - 1, -1):
        if items[start : start + len(own)] == own:
            return (sentences + ", ".join(items[:start] + items[start + len(own) :])).rstrip()
    if piece_by_piece:
        for item in own:
            if item in items[first:]:
                del items[len(items) - 1 - items[::-1].index(item)]
    return (sentences + ", ".join(items)).rstrip()


def _behind(words: str) -> tuple[str, list[str]]:
    """The sentences of a prompt, and one by one what stands behind the last of them."""
    ended = re.match(f".*{_ENDED} ", words, re.S)
    return (ended[0], words[ended.end() :].split(", ")) if ended else ("", words.split(", "))


def _says(words: str, word: str) -> bool:
    """Whether a prompt says this by itself: `sks` is not said by `masks`. Chinese and Japanese have no spaces to look for."""
    return bool(re.search(f"(?<![a-z0-9]){re.escape(plain(word))}(?![a-z0-9])", plain(words)))


def _some(words: str, added: str) -> bool:
    return bool({*words.split(", "), *_behind(words)[1]} & {*added.split(", ")})


def strength(given: Any, thing: Thing) -> float:
    try:
        return float(wearing.STRENGTH.fitted(given))
    except Trouble:
        return thing.facts.strength or 1.0


def trigger(thing: Thing) -> str:
    """The words this style waits for. A maker may list several sets of them; the first is the main one."""
    said = thing.facts.triggers
    return (said[0] if thing.facts.triggers_sure else ", ".join(said)) if said else ""


def _before(call: Call, sheet: str) -> list[dict[str, Any]]:
    if not sheet:
        return []
    paper = sheets.read(call, sheet)
    return list(paper.version().settings.get("styles", ())) if paper.now else []


def like(call: Call, lib: Library, name: str, hand: Hand | None = None) -> list[str]:
    """The styles called nearly so. In somebody's `hand` only those that its model can wear."""
    things, _ = lib.look(call, "style")
    titles = {thing.title: thing for thing in things if not hand or hand.fit(lib, thing).state != "other"}
    return near(name.rsplit("\\", 1)[-1].rsplit(".", 1)[0], titles) if titles else ["-"]
