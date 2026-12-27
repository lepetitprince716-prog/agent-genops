"""The cards a person made: read from their own folder, on the shelf beside ours, and named in their words."""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..cards import holding, shelf
from ..hub import Answer, Call, Repair, Trouble, places, texts
from . import needs

log = logging.getLogger("underlight")
FOLDER = "cards"
_USUAL = "workshop.sheet."
_EVERY = 1.0
_KINDS = {name: name for name in ("words", "picture", "clip", "sound")}
_ALIAS = {"lora_strength": "strength"}


@dataclass(frozen=True)
class OwnChoice(shelf.Choice):
    how: str = ""

    @property
    def advice(self) -> str:
        return self.how


@dataclass(frozen=True)
class OwnCard(shelf.Card):
    """`own` is what no card of ours has: its names in the person's words, where it comes from, what lies inside."""

    own: dict[str, Any] = field(default_factory=dict)
    steps: tuple[dict[str, Any], ...] = ()
    """What it does one after the other, when that is more than its own drawing."""

    @property
    def is_own(self) -> bool:
        return True

    def ready(self, call: Call, choice: shelf.Choice) -> None:
        """Nothing is drawn while a node or a file is missing. It is said what, and how it comes."""
        graph, definitions = self.known_nodes(call)
        if strangers := sorted({node["class_type"] for node in graph.values()} - definitions.keys()):
            packs = needs.packs(None, graph, definitions, tuple(strangers))
            repairs = [Repair("add_pack", {"pack": pack.offer}) for pack in packs if pack.offer]
            raise Trouble("own_card_lacks_nodes", *repairs, card=self.own["name"], nodes=", ".join(strangers[:6]))
        if absent := [model for model in needs.models(graph, definitions, self.own.get("needs")) if not model.here]:
            model = absent[0]
            if model.bundle:
                raise Trouble("own_card_lacks_model", Repair("get_ready", {"model": model.bundle}), card=self.own["name"], file=model.file, size=model.size)
            where = {"card": self.own["name"], "file": model.file, "folder": f"models/{model.folder}".rstrip("/"), **({"page": model.page} if model.page else {})}
            if not model.like:
                raise Trouble("own_card_lacks_only", **where)
            raise Trouble("own_card_lacks_file", Repair("change_card", {"card": self.id, "models": {model.file: model.like[0]}}), **where, other=needs.plain(model.like[0]), like=", ".join(model.like))

    def settings(self, given: Mapping[str, Any], choice: shelf.Choice, *more: Any, **named: Any) -> dict[str, Any]:
        """A card may wear a style of its own. Whoever names styles, or none, has the say."""
        return super().settings({**self.own.get("wears", {}), **given}, choice, *more, **named)

    def draw(self, call: Call, given: dict[str, Any], held: Iterable[str] | None) -> Answer | None:
        from . import running, steps

        return steps.draw(self, call, given, held) if self.steps and not running.one_step.get() else None

    def timed(self, call: Call, *each: dict[str, Any]) -> float | None:
        from . import running, steps

        return steps.timed(self, call, each[0] if each else {}) if self.steps and not running.one_step.get() else None

    def painter(self, choice: shelf.Choice) -> str:
        loads = [node["inputs"].get(port) for node in self._file(choice).values() for port in ("unet_name", "ckpt_name") if "class_type" in node]
        return next((name for name in loads if isinstance(name, str)), "")

    def in_comfy(self, call: Call, choice: shelf.Choice, graph: dict[str, Any]) -> dict[str, Any]:
        definitions = needs.installed(call, {node["class_type"] for node in graph.values()})
        return needs.renamed(graph, needs.models(graph, definitions))

    def described(self, graph: dict[str, Any], definitions: dict[str, Any]) -> dict[str, Any]:
        return described(graph, definitions)

    def known_nodes(self, call: Call) -> tuple[dict[str, Any], dict[str, Any]]:
        graph = {name: node for name, node in self._file(self.choices[0]).items() if name != "_sheet"}
        return graph, needs.installed(call, {node["class_type"] for node in graph.values()})

    def _in_short(self, said: dict[str, str]) -> str:
        """What goes in, what comes out, and with which model: enough to tell it from the card beside it."""
        painter = needs.plain(self.painter(self.choices[0])).rpartition(".")[0]
        return " · ".join(filter(None, (self._ways(said), painter)))

    def _ways(self, said: dict[str, str]) -> str:
        kinds = dict.fromkeys(_KINDS.get(name.partition("_")[0], "") or what for name, what in self.takes.items())
        return " → ".join(filter(None, (", ".join(said.get(f"workshop.page.{kind}", kind) for kind in kinds), said.get(f"workshop.page.{self.gives}", ""))))

    def words(self, language: str) -> dict[str, str]:
        """Every text a card has, from what the person called things, and from the usual names for the rest."""
        own, usual = self.own, {key.removeprefix(_USUAL): text for key, text in texts.load(language).items() if key.startswith(_USUAL)}
        said = {
            **usual, "name": plain(own["name"]), "promise": plain(own.get("promise") or own["name"]), "line": plain(own.get("promise") or self._in_short(texts.load(language))), "model.own": plain(own["name"]),
            **{f"part.{part}": plain(title) for part, title in own.get("parts", {}).items()},
            **{f"stage.{number}": _stage(stage, language) for number, stage in own.get("stages", {}).items()},
        }
        for knob, called in own.get("called", {}).items():
            said[f"knob.{knob}"] = said[knob] = plain(named(called, language))
        return {f"card.{self.id}.{key}": text for key, text in said.items()}


def described(graph: dict[str, Any], definitions: dict[str, Any]) -> dict[str, Any]:
    """The nodes as this job uses them. Scripts of a pack add settings to its nodes, and lists grow longer than the one ComfyUI tells."""
    told = dict(definitions)
    for name, node in graph.items():
        if name == "_sheet":
            continue
        entry = told[node["class_type"]]
        groups = {group: dict(ports) for group, ports in entry.get("input", {}).items() if isinstance(ports, dict)}
        home = {port: group for group, ports in groups.items() for port in ports}
        for port, value in node["inputs"].items():
            if port not in home and "." not in port:
                groups.setdefault("optional", {})[port] = _kind(value)
            elif port in home and isinstance(value, str) and (longer := _longer(groups[home[port]][port], value)):
                groups[home[port]][port] = longer
        for port in [port for port in groups.get("required", {}) if port not in node["inputs"]]:
            groups.setdefault("optional", {})[port] = groups["required"].pop(port)
        told[node["class_type"]] = {**entry, "input": groups}
    return told


def _kind(value: Any) -> list[Any]:
    return ["BOOLEAN" if isinstance(value, bool) else "INT" if isinstance(value, int) else "FLOAT" if isinstance(value, float) else "STRING" if isinstance(value, str) else "*", {}]


def _longer(said: list[Any], value: str) -> list[Any] | None:
    if isinstance(said[0], list) and value not in said[0]:
        return [[*said[0], value], *said[1:]]
    if said[0] == "COMBO" and value not in (options := (said[1] if len(said) > 1 else {}).get("options") or []):
        return [said[0], {**(said[1] if len(said) > 1 else {}), "options": [*options, value]}]
    return None


def named(called: dict[str, str], language: str) -> str:
    """What a setting is called: as the person said, by its real name in their language, or as its node has it."""
    if called.get("said"):
        return called["said"]
    known, name = texts.load(language), called["is"]
    usual = next((known[key] for key in (f"cards.dial.{_ALIAS.get(name, name)}", f"workshop.knob.{name}") if key in known), name)
    return f"{usual} ({called['of']})" if called.get("of") else usual


def _stage(stage: dict[str, str], language: str) -> str:
    if stage.get("said"):
        return plain(stage["said"])
    kind, _, number = stage["usual"].partition(" ")
    return " ".join(filter(None, (texts.load(language)[f"workshop.stage.{kind}"], number)))


def plainly(data: Any, deep: int = 3) -> str:
    """JSON one reads at a glance: a line for each thing, short lists beside each other."""
    def written(value: Any, level: int) -> str:
        short = json.dumps(value, ensure_ascii=False)
        if not isinstance(value, (dict, list)) or not value or level >= deep or len(short) <= 110 and level > 0:
            return short
        pad = " " * (level + 1)
        inside = [f"{pad}{json.dumps(name, ensure_ascii=False)}: {written(each, level + 1)}" for name, each in value.items()] if isinstance(value, dict) else [f"{pad}{written(each, level + 1)}" for each in value]
        ends = "{}" if isinstance(value, dict) else "[]"
        return f"{ends[0]}\n" + ",\n".join(inside) + f"\n{' ' * level}{ends[1]}"

    return written(data, 0) + "\n"


def plain(words: str) -> str:
    """These are filled in like any text of ours, so braces in them would be taken for a gap."""
    return str(words).replace("{", "(").replace("}", ")").strip()


class Shelf:
    """The folder with the person's cards. A file that changed is read again, one that cannot be read is passed over."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._read: dict[Path, tuple[int, dict[str, Any] | None]] = {}
        self._said: dict[tuple[int, str], dict[str, str]] = {}
        self._told: dict[Path, str] = {}
        self._cards: dict[str, shelf.Card] = {}
        self._looked = 0.0

    def cards(self) -> dict[str, shelf.Card]:
        """Asked for with every text that is said, so the disk is looked at once a second at most."""
        if time.monotonic() - self._looked > _EVERY:
            self._cards, self._said, self._looked = self._found(), {}, time.monotonic()
        return self._cards

    def look_again(self) -> None:
        self._looked = 0.0

    def _found(self) -> dict[str, shelf.Card]:
        """Cards of workflows first, because the steps of another may be done by one of them."""
        from . import steps

        files = {path: data for path in sorted(self.folder.glob("*/card.json")) if (data := self._file(path))}
        found: dict[str, shelf.Card] = {}
        for path, data in sorted(files.items(), key=lambda one: one[1]["own"].get("kind") == "steps"):
            try:
                card = steps.of_file(data, path.parent, {**shelf.ours(), **found}) if data["own"].get("kind") == "steps" else read(data, path)
                found[card.id] = card
            except (OSError, ValueError, LookupError, TypeError, AttributeError, Trouble) as error:
                if self._told.get(path) != str(error):
                    self._told[path] = str(error)
                    log.warning("the card %s cannot be read: %s", path.parent.name, error)
        return found

    def _file(self, path: Path) -> dict[str, Any] | None:
        try:
            changed = path.stat().st_mtime_ns
            if self._read.get(path, (0, None))[0] != changed:
                self._read[path] = (changed, None)
                data = json.loads(path.read_text(encoding="utf-8"))
                self._read[path] = (changed, data if isinstance(data.get("own"), dict) else None)
            return self._read[path][1]
        except (OSError, ValueError, AttributeError):
            return None

    def words(self, language: str) -> dict[str, str]:
        cards = self.cards()
        key = (id(cards), language)
        if key not in self._said:
            self._said[key] = {key: text for card in cards.values() if isinstance(card, OwnCard) for key, text in card.words(language).items()}
        return self._said[key]


def read(data: dict[str, Any], path: Path) -> OwnCard:
    own = data["own"]
    data = {name: value for name, value in data.items() if name != "own"}
    card = shelf.from_json(data, path.parent)
    choices = tuple(OwnChoice(**{**vars(choice), "how": _how(own), "lead": choice.lead or _lead(card, choice)}) for choice in card.choices)
    steps = ({"card": path.parent.name, "model": "own", "settings": {}}, *own["then"]) if own.get("then") else ()
    return OwnCard(**{**vars(card), "id": path.parent.name, "choices": choices}, own=own, steps=steps)


def _lead(card: shelf.Card, choice: shelf.Choice) -> str:
    """Plain words go to a model of a workflow as they go to the same model on our own cards."""
    parts = json.loads((card.folder / "graphs" / choice.graph).read_text(encoding="utf-8")) if card.takes.get("idea") else {}
    return holding.lead_of(needs.plain(value) for name, node in parts.items() if name != "_sheet" for value in node["inputs"].values() if isinstance(value, str))


def _how(own: dict[str, Any]) -> str:
    """How to write for it: what somebody found out, and the words it came with."""
    came = own.get("came_with", "")
    return "\n".join(filter(None, (own.get("writing", ""), f"The words it came with, for their form and not for what they show: {came}" if came else "")))


_shelves: list[Shelf] = []


def open_shelf(where: places.Places) -> None:
    """One desk has one shelf of them."""
    _shelves[:] = [Shelf(where.data / FOLDER)]


def on_shelf() -> dict[str, shelf.Card]:
    return {id: card for each in _shelves for id, card in each.cards().items()}


def said(language: str) -> dict[str, str]:
    return _shelves[0].words(language) if _shelves else {}


def look_again() -> None:
    for each in _shelves:
        each.look_again()
