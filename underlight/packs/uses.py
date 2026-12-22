"""What the person has that uses nodes: the desk's cards, and the graphs they saved in ComfyUI."""
from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal

from ..cards import shelf
from ..hub import Call

log = logging.getLogger("underlight")
MOST_WORKFLOWS = 300
LARGEST_WORKFLOW = 20 << 20


@dataclass(frozen=True)
class UsedNode:
    """`given` are inputs with a value of their own, None where only its place in the list is known. `linked` come from another node.
    `taken` are the outputs that go on, with the type they had."""

    type: str
    given: dict[str, Any] = field(default_factory=dict)
    linked: tuple[str, ...] = ()
    taken: dict[int, str] = field(default_factory=dict)
    by_place: bool = False


@dataclass(frozen=True)
class Use:
    kind: Literal["card", "workflow"]
    name: str
    nodes: tuple[UsedNode, ...]
    graph: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def types(self) -> set[str]:
        return {node.type for node in self.nodes}


def all_uses(call: Call) -> list[Use]:
    return [*_cards(call), *_workflows(call)]


def of_graph(name: str, graph: dict[str, Any]) -> Use:
    """A graph as ComfyUI runs it: every input by name."""
    taken: dict[str, dict[int, str]] = {}
    for node in graph.values():
        for value in node["inputs"].values():
            if _is_link(value, graph):
                taken.setdefault(value[0], {})[value[1]] = ""
    nodes = tuple(
        UsedNode(node["class_type"], {k: v for k, v in node["inputs"].items() if not _is_link(v, graph)}, tuple(k for k, v in node["inputs"].items() if _is_link(v, graph)), taken.get(id, {}))
        for id, node in graph.items())
    return Use("card", name, nodes, graph)


def of_workflow(name: str, workflow: dict[str, Any]) -> Use:
    """A graph as the editor saves it: the values of a node lie in a row, by place."""
    nodes = []
    for graph in (workflow, *((workflow.get("definitions") or {}).get("subgraphs") or [])):
        for node in graph.get("nodes") or []:
            if not isinstance(node, dict) or node.get("mode") in (2, 4) or not isinstance(node.get("type"), str):
                continue
            values, named = node.get("widgets_values"), node.get("widgets_values_named")
            given = named if isinstance(named, dict) else values if isinstance(values, dict) else {}
            inputs, outputs = node.get("inputs") or [], node.get("outputs") or []
            nodes.append(UsedNode(
                node["type"], given, tuple(i["name"] for i in inputs if i.get("link") is not None),
                {n: str(o.get("type", "")) for n, o in enumerate(outputs) if o.get("links")}, isinstance(values, list) and bool(values)))
    return Use("workflow", name, tuple(nodes))


def _cards(call: Call) -> Iterator[Use]:
    for card in shelf.cards().values():
        for choice in card.choices:
            name = call.say(f"card.{card.id}.name")
            yield of_graph(name, card.graph(choice, {}))


def _workflows(call: Call) -> Iterator[Use]:
    folder = call.places.user / "default" / "workflows"
    found = sorted((path for path in folder.glob("**/*.json") if path.stat().st_size < LARGEST_WORKFLOW), key=lambda path: path.stat().st_mtime, reverse=True)
    for path in found[:MOST_WORKFLOWS]:
        try:
            workflow = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(workflow, dict) and isinstance(workflow.get("nodes"), list):
                yield of_workflow(path.stem, workflow)
        except Exception as error:
            log.warning("the workflow %s could not be read: %s", path.name, error)


def _is_link(value: Any, graph: dict[str, Any]) -> bool:
    return isinstance(value, list) and len(value) == 2 and value[0] in graph and isinstance(value[1], int)
