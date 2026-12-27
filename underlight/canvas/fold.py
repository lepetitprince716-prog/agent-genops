from __future__ import annotations

import copy
import json
import uuid
from collections.abc import Callable
from functools import lru_cache
from math import ceil
from pathlib import Path
from typing import Any

from . import inside
from .arriving import UNKNOWN, Arriving
from .cwc.canvas.envelope import box_facts, envelope, title_text, title_width
from .cwc.canvas.model import Canvas, Node
from .cwc.instantiate import instantiate
from .cwc.nodedefs.derive import widget_layout
from .cwc.nodedefs.registry import NodeDefs
from .cwc.nodedefs.sizing import multiline_flags
from .cwc.nodedefs.types import NodeDef, WidgetKind
from .cwc.normalize import normalize
from .recipe import Card, Control, Recipe, RecipeError

SPACE = uuid.UUID("6f2b1a52-3c1f-4e0e-9b52-1c6f1f0a7c11")
IN, OUT = -10, -20
INSIDE = 1000
TITLE_LETTERS = 18
PREVIEW = "$$canvas-image-preview"
Say = Callable[[str], str]
CardPath = tuple[str, ...]
Wire = tuple[int, int, int, int, str]


def fold(nodes: dict[str, Any], recipe: Recipe, defs: NodeDefs, say: Say, id: str = "", inner_ids: dict[CardPath, str] | None = None) -> tuple[dict[str, Any], dict[str, str]]:
    """The document ComfyUI's editor opens, and the name of every part by the id it has while it runs."""
    plain = {name: {"class_type": node["class_type"], "inputs": node["inputs"]} for name, node in nodes.items()}
    authoring, _ = normalize(copy.deepcopy(plain), defs, portable=True)
    flat = instantiate(authoring)
    names = {int(number): name for name, number in authoring.ids.items()}
    id = id or str(uuid.uuid5(SPACE, json.dumps(plain, sort_keys=True)))
    folding = _Folding(flat, names, authoring.widget_values, authoring.defs, recipe, say, id, inner_ids or {}, Arriving(plain))
    return folding.document(), folding.parts()


class _Folding:
    """Every part lies in one card, and every card is a level of the document. A level is named by the path of its card;
    the outermost one is (). `item` is what stands on a level for a part: the part itself, or the closed card it is in."""

    def __init__(
        self, flat: Canvas, names: dict[int, str], values: dict[str, dict[str, Any]], defs: dict[str, NodeDef], recipe: Recipe, say: Say, id: str,
        inner_ids: dict[CardPath, str], arriving: Arriving,
    ) -> None:
        self.recipe, self.say, self.id, self.names, self.values, self.defs = recipe, say, id, names, values, defs
        self.inner_ids, self.arriving = inner_ids, arriving
        self.numeric = {name: str(number) for number, name in names.items()}
        self.nodes: dict[int, dict[str, Any]] = {node["id"]: copy.deepcopy(node) for node in flat.raw["nodes"]}
        self.wires: list[Wire] = [tuple(link[1:]) for link in flat.raw["links"]]
        self.fed = {(target, slot): (origin, origin_slot) for origin, origin_slot, target, slot, _ in self.wires}
        self.cards = {card.path: card for card in recipe.every()}
        self.turn = {path: index for index, path in enumerate(self.cards)}
        self.home: dict[int, CardPath] = {}
        self._share_out(recipe.cards, list(self.nodes))
        self.folded = {path for path, card in self.cards.items() if card.fold or card.inside or len(self._members(path)) > 1}
        self.number: dict[int, int] = {}
        self.host_number: dict[CardPath, int] = {}
        self.items: dict[CardPath, dict[str, Any]] = {}
        self.subgraphs: list[dict[str, Any]] = []
        self.last_link = 0
        self.ports_in: dict[tuple[CardPath, int, int], int] = {}
        self.ports_out: dict[tuple[CardPath, int, int], int] = {}
        self.shown: dict[CardPath, dict[str, int]] = {}

    def document(self) -> dict[str, Any]:
        for place, card in enumerate(self.recipe.cards, 1):
            self._count(card, place)
        for number, node in self.nodes.items():
            self._clear(number, node)
        for card in self.recipe.cards:
            self._make(card)
        links = self._between()
        self._place(links)
        return {
            "id": self.id, "revision": 0, "last_node_id": max([*self.number.values(), *self.host_number.values()]), "last_link_id": self.last_link,
            "nodes": [self.items[card.path] for card in self.recipe.cards], "links": links, "groups": [],
            "definitions": {"subgraphs": self.subgraphs}, "config": {}, "version": 0.4, "extra": {},
        }

    def parts(self) -> dict[str, str]:
        """The name every part has in the flat graph, by the id ComfyUI gives it when it runs."""
        return {self._running_id(number): name for number, name in self.names.items()}

    def _running_id(self, number: int) -> str:
        home = self.home[number]
        hosts = [self.host_number[home[:depth]] for depth in range(1, len(home) + 1) if home[:depth] in self.folded]
        return ":".join(map(str, [*hosts, self.number[number]]))

    def _count(self, card: Card, place: int) -> None:
        """Numbers are used once in the whole file: the editor loses pictures of inner cards otherwise."""
        if card.path not in self.folded:
            self.number[self._members(card.path)[0]] = place
            return
        self.host_number[card.path] = place
        members = self._members(card.path)
        self.number.update({number: place * INSIDE + index for index, number in enumerate(members, 1)})
        inner = [path for path in self.cards if path[:1] == card.path and len(path) > 1 and path in self.folded]
        for index, path in enumerate(inner, place * INSIDE + 100 * ceil((len(members) + 1) / 100) + 1):
            self.host_number[path] = index

    def _share_out(self, cards: tuple[Card, ...], numbers: list[int]) -> None:
        """A part no card names goes where its work is needed first, or inside a card where its work comes from."""
        named = {part: card.path for card in cards for part in card.parts}
        self.home.update({number: named[self.names[number]] for number in numbers if self.names[number] in named})
        settled = {number for number in numbers if self.names[number] in named}
        while waiting := [number for number in numbers if number not in settled]:
            found = {origin: self.home[target] for origin, _, target, _, _ in self.wires if origin in waiting and target in settled}
            if not found and len(cards[0].path) > 1:
                found = {target: self.home[origin] for origin, _, target, _, _ in self.wires if target in waiting and origin in settled}
            if not found:
                raise RecipeError(f"on no card: {', '.join(self.names[number] for number in waiting)}")
            self.home.update(found)
            settled |= found.keys()
        for card in cards:
            if card.inside:
                self._share_out(card.inside, [number for number in numbers if self.home[number] == card.path])

    def _members(self, level: CardPath) -> list[int]:
        return [number for number in self.nodes if self.home[number][: len(level)] == level]

    def _item(self, level: CardPath, number: int) -> dict[str, Any]:
        home = self.home[number]
        return self.nodes[number] if home == level else self.items[home[: len(level) + 1]]

    def _end_out(self, level: CardPath, number: int, slot: int) -> int:
        return self.ports_out.get((self.home[number][: len(level) + 1], number, slot), slot) if self.home[number] != level else slot

    def _end_in(self, level: CardPath, origin: int, origin_slot: int, target: int, slot: int) -> int:
        return self.ports_in.get((self.home[target][: len(level) + 1], origin, origin_slot), slot) if self.home[target] != level else slot

    def _clear(self, number: int, node: dict[str, Any]) -> None:
        name = self.names[number]
        nodedef = self.defs[self.numeric[name]]
        if name in self.recipe.steps and not (len(self.home[number]) > 1 and _has_a_name(nodedef)):
            node["title"] = self.say(self.recipe.steps[name])
        for index, slot in enumerate(node["inputs"]):
            slot["link"] = None
            slot.pop("localized_name", None)
            if "widget" in slot and (number, index) in self.fed:
                self._set(number, nodedef, slot["widget"]["name"], self._value(number, index))
        for slot in node["outputs"]:
            slot["links"] = []
            slot.pop("localized_name", None)
        for widget in widget_layout(nodedef, self.values[str(number)]):
            if widget.kind is WidgetKind.CONTROL:
                self._set(number, nodedef, widget.name, "fixed")
        node["id"] = self.number[number]
        node["properties"]["underlight"] = name
        if any(widget.kind is WidgetKind.UPLOAD for widget in nodedef.widgets):
            node["size"] = [max(node["size"][0], 320), max(node["size"][1], 380)]  # room for the picture it shows

    def _set(self, number: int, nodedef: NodeDef, name: str, value: Any) -> None:
        node = self.nodes[number]
        index = next(index for index, widget in enumerate(widget_layout(nodedef, self.values[str(number)])) if widget.name == name)
        node["widgets_values"][index] = value
        if node.get("widgets_values_named") is not None:
            node["widgets_values_named"][name] = value

    def _value(self, number: int, slot: int) -> Any:
        """What a setting is, or what will arrive there when a wire ends on it."""
        if (number, slot) in self.fed:
            origin, origin_slot = self.fed[number, slot]
            found = self.arriving.at(self.names[origin], origin_slot)
            if found is not UNKNOWN:
                return found
        return copy.deepcopy(self.values[str(number)][self.nodes[number]["inputs"][slot]["widget"]["name"]])

    def _make(self, card: Card) -> None:
        for each in card.inside:
            self._make(each)
        self.items[card.path] = self._folded(card) if card.path in self.folded else self._plain(card)

    def _plain(self, card: Card) -> dict[str, Any]:
        node = self.nodes[self._members(card.path)[0]]
        if card.title:
            node["title"] = self.say(card.title)
        labels = {**card.names, **{control.to[0].rsplit(".", 1)[1]: control.label for control in card.show}}
        for slot in [*node["inputs"], *node["outputs"]]:
            self._label(slot, labels)
        return node

    def _label(self, slot: dict[str, Any], labels: dict[str, str], place: str = "") -> None:
        key = labels.get(place) or labels.get(slot["name"]) or labels.get(slot["type"])
        if key:
            slot["label"] = self.say(key)

    def _controls(self, card: Card) -> list[Control]:
        """The settings a card offers: its own, then those of the cards around it that end somewhere in here."""
        found, here = list(card.show), {self.names[number] for number in self._members(card.path)}
        for depth in range(len(card.path) - 1, 0, -1):
            for control in self.cards[card.path[:depth]].show:
                to = tuple(place for place in control.to if place.rsplit(".", 1)[0] in here)
                for other in found:
                    if set(other.to) & set(to) and not set(other.to) <= set(to):
                        raise RecipeError(f"card {card.id}: {other.name} also drives {', '.join(sorted(set(other.to) - set(to)))}, which {control.name} further out does not")
                left = tuple(place for place in to if not any(place in other.to for other in found))
                if left:
                    found.append(Control(control.name, control.label, left))
        return found

    def _folded(self, card: Card) -> dict[str, Any]:
        level = card.path
        graph = self.inner_ids.get(level) or str(uuid.uuid5(SPACE, f"{self.id}/{'/'.join(level)}"))
        members = set(self._members(level))
        links: list[dict[str, Any]] = []
        ins: list[dict[str, Any]] = []
        outs: list[dict[str, Any]] = []
        values: list[Any] = []
        joined: set[tuple[int, int, int, int]] = set()

        def join(origin: int, origin_slot: int, target: int, target_slot: int, kind: str) -> int | None:
            if (origin, origin_slot, target, target_slot) in joined:
                return None
            joined.add((origin, origin_slot, target, target_slot))
            self.last_link += 1
            links.append({"id": self.last_link, "origin_id": origin, "origin_slot": origin_slot, "target_id": target, "target_slot": target_slot, "type": kind})
            return self.last_link

        def port(ports: list[dict[str, Any]], name: str, kind: str, labels: dict[str, str], place: str = "") -> int:
            taken = {each["name"] for each in ports}
            name = next(each for each in (name, *(f"{name}_{n}" for n in range(2, 999))) if each not in taken)
            side = "in" if ports is ins else "out"
            entry = {"id": str(uuid.uuid5(SPACE, f"{graph}/{side}:{name}")), "name": name, "type": kind, "linkIds": []}
            self._label(entry, labels, place)
            ports.append(entry)
            return len(ports) - 1

        def feed(index: int, target: dict[str, Any], slot: int) -> None:
            if number := join(IN, index, target["id"], slot, ins[index]["type"]):
                target["inputs"][slot]["link"] = number
                ins[index]["linkIds"].append(number)

        for origin, origin_slot, target, target_slot, kind in self.wires:
            if origin not in members:
                continue
            one, start = self._item(level, origin), self._end_out(level, origin, origin_slot)
            if target in members:
                other, end = self._item(level, target), self._end_in(level, origin, origin_slot, target, target_slot)
                if (one is not other or self.home[origin] == level) and (number := join(one["id"], start, other["id"], end, kind)):
                    one["outputs"][start]["links"].append(number)
                    other["inputs"][end]["link"] = number
            elif (level, origin, origin_slot) not in self.ports_out:
                name = self.nodes[origin]["outputs"][origin_slot]["name"]
                index = port(outs, name, kind, card.names, f"{self.names[origin]}.{name}")
                self.ports_out[level, origin, origin_slot] = index
                number = join(one["id"], start, OUT, index, kind)
                one["outputs"][start]["links"].append(number)
                outs[index]["linkIds"].append(number)
        # A setting that is fed by another card is still a widget of the host, so it needs its place in the values.
        fed = [wire for wire in self.wires if wire[2] in members and wire[0] not in members]

        def order(wire: Wire) -> tuple:
            return "widget" in self.nodes[wire[2]]["inputs"][wire[3]], self.turn[self.home[wire[0]][:1]], len(level) > 1 and self.turn[self.home[wire[0]]], wire[1]

        for origin, origin_slot, target, target_slot, kind in sorted(fed, key=order):
            slot = self.nodes[target]["inputs"][target_slot]
            if (level, origin, origin_slot) not in self.ports_in:
                self.ports_in[level, origin, origin_slot] = port(ins, slot["name"], kind, card.names, f"{self.names[target]}.{slot['name']}")
                if "widget" in slot:
                    values.append(self._value(target, target_slot))
                    ins[-1]["widget"] = True
            feed(self.ports_in[level, origin, origin_slot], self._item(level, target), self._end_in(level, origin, origin_slot, target, target_slot))
        self.shown[level] = {}
        for control in self._controls(card):
            ends = {place: self._end(card, place) for place in control.to}
            number, slot = ends[control.to[0]]
            index = port(ins, control.name, self.nodes[number]["inputs"][slot]["type"], {control.name: control.label})
            values.append(self._value(number, slot))
            ins[index]["widget"] = True
            for place, (number, slot) in ends.items():
                self.shown[level][place] = index
                below = self.home[number][: len(level) + 1]
                feed(index, self._item(level, number), slot if self.home[number] == level or below not in self.folded else self.shown[below][place])

        title = self.say(card.title) if card.title else card.id
        ordered = [self.items[each.path] for each in card.inside] if card.inside else sorted((self.nodes[number] for number in members), key=lambda node: node["order"])
        called = self._names_of_wires(card, ins, ordered, links)
        extra: dict[str, Any] = {}
        if card.inside:
            start, end = inside.spread(ordered, links, [(each.at, each.size) for each in card.inside], called)
            if arrows := inside.arrows(ordered, links):
                extra["underlight"] = {"arrows": arrows}
        else:
            start, end = inside.fit(ordered, links, self._tall, called)
        for node in ordered:
            for slot in node["outputs"]:
                slot["links"] = slot["links"] or None
        host = {
            "id": self.host_number[level], "type": graph, "pos": [0, 0], "size": list(self._size(card, ins, outs)), "flags": {}, "order": 0, "mode": 0, "title": title,
            "inputs": [{**_face(each), **({"widget": {"name": each["name"]}} if each.pop("widget", None) else {}), "link": None} for each in ins],
            "outputs": [{**_face(each), "links": []} for each in outs],
            "properties": {"underlight": card.id}, "widgets_values": values,
        }
        if len(level) > 1 and (shows := _developing(ordered)):
            host["properties"]["previewExposures"] = shows
        for index, each in enumerate(ins):
            each["pos"] = [start[0], start[1] + 40 + 20 * index]
        for index, each in enumerate(outs):
            each["pos"] = [end[0], end[1] + 40 + 20 * index]
        self.subgraphs.append({
            "id": graph, "version": 1, "revision": 0, "config": {}, "name": title, "widgets": [], "groups": [], "extra": extra,
            "state": {"lastGroupId": 0, "lastNodeId": max(node["id"] for node in ordered), "lastLinkId": self.last_link, "lastRerouteId": 0},
            "inputNode": {"id": IN, "bounding": [start[0] - 260, start[1] + 20, 260, 40 + 20 * len(ins)]}, "outputNode": {"id": OUT, "bounding": [end[0], end[1] + 20, 140, 40 + 20 * len(outs)]},
            "inputs": ins, "outputs": outs, "nodes": ordered, "links": links,
        })
        return host

    def _tall(self, node: dict[str, Any]) -> float:
        nodedef = self.defs[self.numeric[node["properties"]["underlight"]]]
        fed = {slot["widget"]["name"] for slot in node["inputs"] if "widget" in slot and slot["link"] is not None}
        texts = {widget.name for widget, large in zip(nodedef.widgets, multiline_flags(nodedef, nodedef.widgets)) if large}
        if texts and texts <= fed:
            node["size"][1] = 60 + 20 * len(node["inputs"])  # its words come from outside, so it needs no room for them
        node["size"][0] = max(node["size"][0], title_width(title_text(Node(node), nodedef), TITLE_LETTERS) + 60)
        return envelope(Node({**node, "pos": [0, 0]}), box_facts(Node(node), nodedef)).h - inside.TITLE

    def _names_of_wires(self, card: Card, ins: list[dict[str, Any]], nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> inside.Called:
        """What a wire that is not drawn is called at its two ends."""
        by_id, deep = {node["id"]: node for node in nodes}, len(card.path) > 1
        from_outside = {link["id"]: link for link in links if link["origin_id"] == IN}

        def called(link: dict[str, Any]) -> tuple[str, inside.Source]:
            source = link["origin_id"], link["origin_slot"]
            if link["origin_id"] == IN:
                return ins[link["origin_slot"]].get("label", ins[link["origin_slot"]]["name"]), source
            origin = by_id[link["origin_id"]]
            slot, name = origin["outputs"][link["origin_slot"]], origin["properties"]["underlight"]
            key = card.names.get(f"{name}.{slot['name']}") or card.names.get(slot["name"]) or card.names.get(slot["type"])
            if "label" in slot or key:
                return slot.get("label") or self.say(key), source
            if deep and len(origin["outputs"]) == 1 and name in self.recipe.steps:
                return self.say(self.recipe.steps[name]), source
            if deep and origin["type"].startswith("Primitive") and origin["inputs"][0]["link"] in from_outside:
                return called(from_outside[origin["inputs"][0]["link"]])
            if deep and slot["name"] == "output" and link["target_id"] in by_id:
                into = by_id[link["target_id"]]["inputs"][link["target_slot"]]
                return into.get("label", into["name"]), source
            return origin.get("title") if len(origin["outputs"]) == 1 and "title" in origin else slot["name"], source

        return called

    def _end(self, card: Card, place: str) -> tuple[int, int]:
        part, name = place.rsplit(".", 1)
        number = next(number for number, known in self.names.items() if known == part)
        for index, slot in enumerate(self.nodes[number]["inputs"]):
            if slot["name"] == name and "widget" in slot:
                if (number, index) in self.fed:
                    raise RecipeError(f"card {card.id}: {place} is fed by a wire, so nobody can set it by hand")
                return number, index
        raise RecipeError(f"card {card.id}: {self.nodes[number]['type']} has no setting {name}")

    def _size(self, card: Card, ins: list[dict[str, Any]], outs: list[dict[str, Any]]) -> tuple[float, float]:
        if card.size:
            return card.size
        wires = max(sum("widget" not in each for each in ins), len(outs))
        words = sum(1 for control in card.show if control.to[0].rsplit(".", 1)[1] in ("text", "prompt"))
        return 420, 50 + 24 * wires + 36 * (len(card.show) - words) + 190 * words

    def _between(self) -> list[list[Any]]:
        links: list[list[Any]] = []
        drawn = set()
        for origin, origin_slot, target, target_slot, kind in sorted(self.wires, key=lambda wire: (self._item((), wire[2])["id"], wire[3])):
            one, other = self._item((), origin), self._item((), target)
            if one is other:
                continue
            start, end = self._end_out((), origin, origin_slot), self._end_in((), origin, origin_slot, target, target_slot)
            if (one["id"], start, other["id"], end) in drawn:
                continue
            drawn.add((one["id"], start, other["id"], end))
            self.last_link += 1
            links.append([self.last_link, one["id"], start, other["id"], end, kind])
            one["outputs"][start]["links"].append(self.last_link)
            other["inputs"][end]["link"] = self.last_link
        return links

    def _place(self, links: list[list[Any]]) -> None:
        cards = [(card, self.items[card.path]) for card in self.recipe.cards]
        for card, item in cards:
            if card.size:
                item["size"] = list(card.size)
            elif card.picture:
                item["size"] = [760, 620]
        inside.in_columns([item for _, item in cards], [card.at for card, _ in cards], [(link[1], link[3]) for link in links])


def _face(port: dict[str, Any]) -> dict[str, Any]:
    return {key: port[key] for key in ("name", "label", "type") if key in port}


def _developing(nodes: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The picture a sampler is working on, passed up to the sheet around it, by as many levels as there are."""
    shows = []
    for node in nodes:
        takes, gives = {slot["type"] for slot in node["inputs"]}, {slot["type"] for slot in node["outputs"]}
        if "previewExposures" in node["properties"]:
            shows += [(node["id"], each["name"]) for each in node["properties"]["previewExposures"]]
        elif takes & {"MODEL", "GUIDER"} and "LATENT" in takes & gives:
            shows.append((node["id"], PREVIEW))
    return [{"name": f"developing_{number}", "sourceNodeId": str(number), "sourcePreviewName": name} for number, name in shows]


def _has_a_name(nodedef: NodeDef) -> bool:
    """ComfyUI calls its own nodes, and those with an entry in our `locales`, by a name in the reader's language."""
    return nodedef.python_module.partition(".")[0] in ("nodes", "comfy_extras", "comfy_api_nodes") or nodedef.type in _named_by_us()


@lru_cache(maxsize=1)
def _named_by_us() -> frozenset[str]:
    entries = json.loads((Path(__file__).resolve().parents[1] / "locales" / "zh" / "nodeDefs.json").read_text(encoding="utf-8"))
    return frozenset(kind for kind, entry in entries.items() if "display_name" in entry)
