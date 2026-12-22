from __future__ import annotations

import copy
import json
import uuid
from collections.abc import Callable
from typing import Any

from . import inside
from .cwc.canvas.envelope import box_facts, envelope, title_text, title_width
from .cwc.canvas.model import Canvas, Node
from .cwc.instantiate import instantiate
from .cwc.nodedefs.registry import NodeDefs
from .cwc.nodedefs.sizing import multiline_flags
from .cwc.nodedefs.types import NodeDef, WidgetKind
from .cwc.normalize import normalize
from .recipe import Card, Recipe, RecipeError

SPACE = uuid.UUID("6f2b1a52-3c1f-4e0e-9b52-1c6f1f0a7c11")
IN, OUT = -10, -20
INSIDE = 1000
TITLE_LETTERS = 18
Say = Callable[[str], str]


def fold(nodes: dict[str, Any], recipe: Recipe, defs: NodeDefs, say: Say, id: str = "", inner_ids: dict[str, str] | None = None) -> tuple[dict[str, Any], dict[str, str]]:
    """The document ComfyUI's editor opens, and the name of every part by the id it has while it runs."""
    plain = {name: {"class_type": node["class_type"], "inputs": node["inputs"]} for name, node in nodes.items()}
    authoring, _ = normalize(copy.deepcopy(plain), defs, portable=True)
    flat = instantiate(authoring)
    names = {int(number): name for name, number in authoring.ids.items()}
    id = id or str(uuid.uuid5(SPACE, json.dumps(plain, sort_keys=True)))
    folding = _Folding(flat, names, authoring.widget_values, authoring.defs, recipe, say, id, inner_ids or {})
    return folding.document(), folding.parts()


class _Folding:
    def __init__(self, flat: Canvas, names: dict[int, str], values: dict[str, dict[str, Any]], defs: dict[str, NodeDef], recipe: Recipe, say: Say, id: str, inner_ids: dict[str, str]) -> None:
        self.recipe, self.say, self.id, self.names, self.values, self.defs = recipe, say, id, names, values, defs
        self.inner_ids = inner_ids
        self.nodes: dict[int, dict[str, Any]] = {node["id"]: copy.deepcopy(node) for node in flat.raw["nodes"]}
        self.wires = [tuple(link[1:]) for link in flat.raw["links"]]
        self.card_of = self._shared_out()
        self.folded = {card.id for card in recipe.cards if card.fold or len(self._members(card)) > 1}
        self.number: dict[int, int] = {}
        self.numeric = {name: str(number) for number, name in names.items()}
        self.host: dict[str, dict[str, Any]] = {}
        self.subgraphs: list[dict[str, Any]] = []
        self.last_link = 0
        self.ports_in: dict[tuple[str, int, int], int] = {}
        self.ports_out: dict[tuple[int, int], int] = {}

    def document(self) -> dict[str, Any]:
        for place, card in enumerate(self.recipe.cards, 1):
            for index, node in enumerate(self._members(card), 1):
                self.number[node["id"]] = place * INSIDE + index if card.id in self.folded else place
        for node in self.nodes.values():
            self._clear(node)
        for place, card in enumerate(self.recipe.cards, 1):
            self.host[card.id] = self._folded(card, place) if card.id in self.folded else self._plain(card, place)
        links = self._between()
        self._place(links)
        root = list(self.host.values())
        return {
            "id": self.id, "revision": 0, "last_node_id": max(self.number.values()), "last_link_id": self.last_link,
            "nodes": root, "links": links, "groups": [], "definitions": {"subgraphs": self.subgraphs}, "config": {}, "version": 0.4,
            "extra": {},
        }

    def parts(self) -> dict[str, str]:
        """The name every part has in the flat graph, by the id ComfyUI gives it when it runs."""
        return {self._running_id(number): name for number, name in self.names.items()}

    def _running_id(self, number: int) -> str:
        card = self.card_of[number]
        return f"{self.host[card]['id']}:{self.number[number]}" if card in self.folded else str(self.number[number])

    def _shared_out(self) -> dict[int, str]:
        """A part no card names goes where its work is needed first."""
        named = {part: card.id for card in self.recipe.cards for part in card.parts}
        card_of = {number: named[name] for number, name in self.names.items() if name in named}
        waiting = [number for number in self.nodes if number not in card_of]
        while waiting:
            settled = {number: card_of[target] for number in waiting for origin, _, target, _, _ in self.wires if origin == number and target in card_of}
            if not settled:
                raise RecipeError(f"on no card: {', '.join(self.names[number] for number in waiting)}")
            card_of.update(settled)
            waiting = [number for number in waiting if number not in settled]
        return card_of

    def _members(self, card: Card) -> list[dict[str, Any]]:
        return [node for number, node in self.nodes.items() if self.card_of[number] == card.id]

    def _clear(self, node: dict[str, Any]) -> None:
        name = self.names[node["id"]]
        if name in self.recipe.steps:
            node["title"] = self.say(self.recipe.steps[name])
        for slot in node["inputs"]:
            slot["link"] = None
            slot.pop("localized_name", None)
        for slot in node["outputs"]:
            slot["links"] = []
            slot.pop("localized_name", None)
        node["properties"]["underlight"] = name
        if any(widget.kind is WidgetKind.UPLOAD for widget in self.defs[self.numeric[name]].widgets):
            node["size"] = [max(node["size"][0], 320), max(node["size"][1], 380)]  # room for the picture it shows

    def _plain(self, card: Card, place: int) -> dict[str, Any]:
        (node,) = self._members(card)
        node = copy.deepcopy(node)
        node["id"] = place
        if card.title:
            node["title"] = self.say(card.title)
        labels = {**card.names, **{control.to[0].rsplit(".", 1)[1]: control.label for control in card.show}}
        for slot in [*node["inputs"], *node["outputs"]]:
            self._label(slot, labels)
        return node

    def _label(self, slot: dict[str, Any], labels: dict[str, str]) -> None:
        key = labels.get(slot["name"]) or labels.get(slot["type"])
        if key:
            slot["label"] = self.say(key)

    def _folded(self, card: Card, place: int) -> dict[str, Any]:
        graph = self.inner_ids.get(card.id) or str(uuid.uuid5(SPACE, f"{self.id}/{card.id}"))
        members = {node["id"]: copy.deepcopy(node) for node in self._members(card)}
        links: list[dict[str, Any]] = []
        ins: list[dict[str, Any]] = []
        outs: list[dict[str, Any]] = []
        values: list[Any] = []

        def link(origin: int, origin_slot: int, target: int, target_slot: int, kind: str) -> int:
            self.last_link += 1
            links.append({"id": self.last_link, "origin_id": origin, "origin_slot": origin_slot, "target_id": target, "target_slot": target_slot, "type": kind})
            return self.last_link

        def port(ports: list[dict[str, Any]], name: str, kind: str, labels: dict[str, str]) -> int:
            taken = {each["name"] for each in ports}
            name = next(each for each in (name, *(f"{name}_{n}" for n in range(2, 999))) if each not in taken)
            side = "in" if ports is ins else "out"
            entry = {"id": str(uuid.uuid5(SPACE, f"{graph}/{side}:{name}")), "name": name, "type": kind, "linkIds": []}
            self._label(entry, labels)
            ports.append(entry)
            return len(ports) - 1

        def feed(index: int, target: int, target_slot: int) -> None:
            slot = members[target]["inputs"][target_slot]
            slot["link"] = link(IN, index, self.number[target], target_slot, ins[index]["type"])
            ins[index]["linkIds"].append(slot["link"])

        def value(target: int, target_slot: int) -> Any:
            return copy.deepcopy(self.values[str(target)][members[target]["inputs"][target_slot]["widget"]["name"]])

        for origin, origin_slot, target, target_slot, kind in self.wires:
            if origin in members and target in members:
                number = link(self.number[origin], origin_slot, self.number[target], target_slot, kind)
                members[origin]["outputs"][origin_slot]["links"].append(number)
                members[target]["inputs"][target_slot]["link"] = number
            elif origin in members and (origin, origin_slot) not in self.ports_out:
                index = port(outs, members[origin]["outputs"][origin_slot]["name"], kind, card.names)
                self.ports_out[origin, origin_slot] = index
                number = link(self.number[origin], origin_slot, OUT, index, kind)
                members[origin]["outputs"][origin_slot]["links"].append(number)
                outs[index]["linkIds"].append(number)
        # A setting that is fed by another card is still a widget of the host, so it needs its place in the values.
        fed = [wire for wire in self.wires if wire[2] in members and wire[0] not in members]
        places = [each.id for each in self.recipe.cards]

        def order(wire: tuple) -> tuple:
            return "widget" in members[wire[2]]["inputs"][wire[3]], places.index(self.card_of[wire[0]]), wire[1]

        for origin, origin_slot, target, target_slot, kind in sorted(fed, key=order):
            slot = members[target]["inputs"][target_slot]
            if (card.id, origin, origin_slot) not in self.ports_in:
                self.ports_in[card.id, origin, origin_slot] = port(ins, slot["name"], kind, card.names)
                if "widget" in slot:
                    values.append(value(target, target_slot))
                    ins[-1]["widget"] = True
            feed(self.ports_in[card.id, origin, origin_slot], target, target_slot)
        for control in card.show:
            ends = [self._end(card, place, members) for place in control.to]
            first = members[ends[0][0]]["inputs"][ends[0][1]]
            index = port(ins, control.name, first["type"], {control.name: control.label})
            values.append(value(*ends[0]))
            ins[index]["widget"] = True
            for end in ends:
                feed(index, *end)
        for number, node in members.items():
            node["id"] = self.number[number]
            for slot in node["outputs"]:
                slot["links"] = slot["links"] or None
        title = self.say(card.title) if card.title else card.id
        ordered = sorted(members.values(), key=lambda node: node["order"])
        start, end = inside.arrange(ordered, links, self._tall, lambda link: self._called(card, link, ins, members))
        host = {
            "id": place, "type": graph, "pos": [0, 0], "size": list(self._size(card, ins, outs)), "flags": {}, "order": 0, "mode": 0, "title": title,
            "inputs": [{**_face(each), **({"widget": {"name": each["name"]}} if each.pop("widget", None) else {}), "link": None} for each in ins],
            "outputs": [{**_face(each), "links": []} for each in outs],
            "properties": {"underlight": card.id}, "widgets_values": values,
        }
        for index, each in enumerate(ins):
            each["pos"] = [start, 40 + 20 * index]
        for index, each in enumerate(outs):
            each["pos"] = [end, 40 + 20 * index]
        self.subgraphs.append({
            "id": graph, "version": 1, "revision": 0, "config": {}, "name": title, "widgets": [], "groups": [], "extra": {},
            "state": {"lastGroupId": 0, "lastNodeId": max(node["id"] for node in ordered), "lastLinkId": self.last_link, "lastRerouteId": 0},
            "inputNode": {"id": IN, "bounding": [start - 260, 20, 260, 40 + 20 * len(ins)]}, "outputNode": {"id": OUT, "bounding": [end, 20, 140, 40 + 20 * len(outs)]},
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

    def _called(self, card: Card, link: dict[str, Any], ins: list[dict[str, Any]], members: dict[int, dict[str, Any]]) -> str:
        """What a wire that is not drawn is called at its two ends."""
        if link["origin_id"] == IN:
            return ins[link["origin_slot"]].get("label", ins[link["origin_slot"]]["name"])
        origin = next(node for node in members.values() if node["id"] == link["origin_id"])
        slot = origin["outputs"][link["origin_slot"]]
        key = card.names.get(slot["name"]) or card.names.get(slot["type"])
        return self.say(key) if key else origin.get("title") if len(origin["outputs"]) == 1 and "title" in origin else slot["name"]

    def _end(self, card: Card, place: str, members: dict[int, dict[str, Any]]) -> tuple[int, int]:
        part, name = place.rsplit(".", 1)
        number = next(number for number in members if self.names[number] == part)
        for index, slot in enumerate(members[number]["inputs"]):
            if slot["name"] == name and "widget" in slot:
                if slot["link"] is not None:
                    raise RecipeError(f"card {card.id}: {place} is fed by a wire, so nobody can set it by hand")
                return number, index
        raise RecipeError(f"card {card.id}: {members[number]['type']} has no setting {name}")

    def _size(self, card: Card, ins: list[dict[str, Any]], outs: list[dict[str, Any]]) -> tuple[float, float]:
        if card.size:
            return card.size
        wires = max(sum("widget" not in each for each in ins), len(outs))
        words = sum(1 for control in card.show if control.to[0].rsplit(".", 1)[1] in ("text", "prompt"))
        return 420, 50 + 24 * wires + 36 * (len(card.show) - words) + 190 * words

    def _between(self) -> list[list[Any]]:
        links: list[list[Any]] = []
        drawn = set()
        ordered = sorted(self.wires, key=lambda wire: (self.host[self.card_of[wire[2]]]["id"], wire[3]))
        for origin, origin_slot, target, target_slot, kind in ordered:
            one, other = self.card_of[origin], self.card_of[target]
            if one == other:
                continue
            start = self.ports_out[origin, origin_slot] if one in self.folded else origin_slot
            end = self.ports_in[other, origin, origin_slot] if other in self.folded else target_slot
            if (one, start, other, end) in drawn:
                continue
            drawn.add((one, start, other, end))
            self.last_link += 1
            links.append([self.last_link, self.host[one]["id"], start, self.host[other]["id"], end, kind])
            self.host[one]["outputs"][start]["links"].append(self.last_link)
            self.host[other]["inputs"][end]["link"] = self.last_link
        return links

    def _place(self, links: list[list[Any]]) -> None:
        column = self._order(links)
        x = 0.0
        for level in range(max(column.values()) + 1):
            y, wide = 0.0, 0.0
            for card in self.recipe.cards:
                host = self.host[card.id]
                if column[host["id"]] != level:
                    continue
                if card.size:
                    host["size"] = list(card.size)
                elif card.picture:
                    host["size"] = [760, 620]
                host["pos"] = list(card.at) if card.at else [x, y]
                y += host["size"][1] + 90
                wide = max(wide, host["size"][0])
            x += wide + 110
        for order, host in enumerate(sorted(self.host.values(), key=lambda host: (column[host["id"]], host["id"]))):
            host["order"] = order

    def _order(self, links: list[list[Any]]) -> dict[int, int]:
        column = {host["id"]: 0 for host in self.host.values()}
        for _ in column:
            for link in links:
                column[link[3]] = max(column[link[3]], column[link[1]] + 1)
        if any(column[link[3]] <= column[link[1]] for link in links):
            raise RecipeError("the cards feed each other in a circle")
        return column


def _face(port: dict[str, Any]) -> dict[str, Any]:
    return {key: port[key] for key in ("name", "label", "type") if key in port}
