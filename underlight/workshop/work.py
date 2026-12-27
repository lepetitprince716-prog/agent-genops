"""A workflow somebody found, read once and kept until a card is made of it."""
from __future__ import annotations

import json
import secrets
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from ..hub import Call, Trouble, places
from . import giving, grouped, job, knobs, needs
from .carried import Carried
from .job import Graph
from .wiring import Definitions, Place, Wiring

_KEPT = 30


@dataclass(frozen=True)
class Source:
    """Where a workflow comes from. `by` and `terms` are what its author wrote, nothing more."""

    title: str = ""
    by: str = ""
    terms: str = ""
    page: str = ""
    said: str = ""


@dataclass(frozen=True)
class Work:
    """`graph` is the job as ComfyUI would run it. `strangers` are nodes this ComfyUI lacks, `doubtful` parts that only the open editor can read."""

    id: str
    source: Source
    document: dict[str, Any] | None
    graph: Graph
    definitions: Definitions = field(repr=False)
    strangers: tuple[str, ...] = ()
    doubtful: tuple[str, ...] = ()
    rolls: tuple[str, ...] = ()
    card: dict[str, Any] | None = None
    picture: str = ""

    @cached_property
    def wiring(self) -> Wiring:
        return Wiring(self.graph, self.definitions)

    @cached_property
    def knobs(self) -> list[knobs.Knob]:
        return knobs.find(self.wiring)

    @cached_property
    def seeds(self) -> tuple[list[Place], list[Place]]:
        """The seeds a new try rolls, and those that stay. Where nobody said which roll, it is the one of the first drawing."""
        every = knobs.seeds(self.wiring)
        said = [place for place in every if f"{place[0]}.{place[1]}" in self.rolls]
        first = [place for place in every if self.graph[place[0]]["inputs"][place[1]] == self.graph[every[0][0]]["inputs"][every[0][1]]] if every else []
        rolled = said or first
        return rolled, [place for place in every if place not in rolled]

    @cached_property
    def needs(self) -> needs.Needs:
        return needs.Needs(needs.models(self.graph, self.definitions, self.document), needs.packs(self.document, self.graph, self.definitions, self.strangers), needs.of_others(self.graph, self.definitions))

    @cached_property
    def words(self) -> tuple[list[Place], list[Place]]:
        return self.wiring.words()

    @cached_property
    def media(self) -> list[tuple[str, str, str]]:
        return sorted(self.wiring.media(), key=lambda one: (one[2] != "picture", self.wiring.depth[one[0]], one[0]))

    @property
    def gives(self) -> str:
        return self.wiring.made(self.wiring.outputs[0]) if self.wiring.outputs else ""


def read(call: Call, carried: Carried, source: Source | None = None, id: str = "") -> Work:
    if carried.card:
        work = Work(id or f"w-{secrets.token_hex(2)}", source or Source(carried.title), None, {}, {}, card=giving.read(carried.card))
        _keep(call, work, carried)
        return work
    kinds = {node["type"] for each in _levels(carried.document) for node in each} | grouped.kinds(carried.document or {}) | {node["class_type"] for node in (carried.graph or {}).values()}
    definitions = needs.installed(call, kinds | {"SaveImage"})
    strangers: Iterable[str] = {node["class_type"] for node in (carried.graph or {}).values()} - definitions.keys()
    doubtful: tuple[str, ...] = ()
    graph, rolls = carried.graph or {}, ()
    if graph and carried.document:
        rolls = job.read(carried.document, definitions).rolls
    if not graph and carried.document:
        found = job.read(carried.document, definitions)
        graph, strangers, doubtful, rolls = found.graph, found.strangers, found.doubtful, found.rolls
    graph = graph if strangers else job.in_use(graph, definitions)
    if not graph:
        raise Trouble("nothing_runs_in_it", file=carried.title)
    work = Work(id or f"w-{secrets.token_hex(2)}", source or Source(**_said(carried)), carried.document, graph, definitions, tuple(sorted(strangers)), tuple(name for name in doubtful if name in graph), rolls, picture=carried.picture)
    _keep(call, work, carried)
    return work


def again(call: Call, id: str = "") -> Work:
    """The one with this id, or the last that was read. Nodes that have arrived since then are known now."""
    folder = _folder(call)
    path = folder / f"{id}.json" if id else max(folder.glob("w-*.json"), key=lambda path: path.stat().st_mtime, default=folder / "none")
    if not path.is_file() or not path.resolve().is_relative_to(folder.resolve()):
        raise Trouble("unknown_workflow", given=id or "-")
    kept = places.read(path)
    return read(call, Carried(kept["document"], kept["ran"], kept["source"]["title"], kept.get("card"), kept.get("picture", "")), Source(**kept["source"]), path.stem)


def newest(call: Call) -> tuple[str, int]:
    """The number of what was read last, and when."""
    path = max(_folder(call).glob("w-*.json"), key=lambda path: path.stat().st_mtime_ns, default=None)
    return (path.stem, path.stat().st_mtime_ns) if path else ("", 0)


def _keep(call: Call, work: Work, carried: Carried) -> None:
    """`ran` is only there when somebody saw this very job run. Otherwise it is read from the document each time."""
    folder = _folder(call)
    places.write(folder / f"{work.id}.json", json.dumps({"source": asdict(work.source), "document": carried.document, "ran": carried.graph, "card": carried.card, "picture": carried.picture}, ensure_ascii=False))
    for old in sorted(folder.glob("w-*.json"), key=lambda path: -path.stat().st_mtime)[_KEPT:]:
        old.replace(old.with_suffix(".old"))


def _levels(document: dict[str, Any] | None) -> list[list[dict[str, Any]]]:
    return [(document or {}).get("nodes") or [], *(each.get("nodes") or [] for each in ((document or {}).get("definitions") or {}).get("subgraphs") or [])]


def _said(carried: Carried) -> dict[str, str]:
    """What the author wrote on the sheet: a note is where most of them put their name and their terms."""
    notes = [_text(node) for level in _levels(carried.document) for node in level if node.get("type") in ("Note", "MarkdownNote")]
    info = ((carried.document or {}).get("extra") or {}).get("info") or {}
    told = {name: str(info.get(key) or "")[:200] for name, key in (("title", "name"), ("by", "author"), ("page", "source")) if isinstance(info, dict)}
    return {"title": told.get("title") or carried.title[:80], "by": told.get("by", ""), "page": told.get("page", ""), "said": "\n".join(note for note in notes if note)[:1500]}


def _text(node: dict[str, Any]) -> str:
    values = node.get("widgets_values")
    values = [*values.values()] if isinstance(values, dict) else values or []
    return next((value.strip() for value in values if isinstance(value, str)), "")


def _folder(call: Call) -> Path:
    folder = call.places.data / "workshop"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
