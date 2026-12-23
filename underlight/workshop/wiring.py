"""What the parts of a job are for: where words, pictures and numbers go in, what draws, and what comes out."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from .job import Graph, sources

Definitions = dict[str, Any]
Place = tuple[str, str]
BASIC = {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO"}
_STEERS = {"NOISE", "SAMPLER", "SIGMAS", "GUIDER"}
_MEDIA = {
    "picture": ("image_upload", ".png", ".jpg", ".jpeg", ".webp"), "clip": ("video_upload", ".mp4", ".webm", ".mov", ".mkv", ".gif"),
    "sound": ("audio_upload", ".wav", ".mp3", ".flac", ".ogg", ".opus"), "model": ("", ".glb", ".gltf", ".obj", ".ply", ".fbx", ".stl"),
}


@dataclass(frozen=True)
class Port:
    """One input as the node describes it. `options` are the choices of a list, `more` everything else that is said about it."""

    kind: str
    options: tuple[Any, ...] = ()
    more: dict[str, Any] = field(default_factory=dict)


class Wiring:
    def __init__(self, graph: Graph, definitions: Definitions) -> None:
        self.graph, self.definitions = graph, definitions
        self.used_by: dict[str, list[Place]] = {}
        for name, node in graph.items():
            for port, value in node["inputs"].items():
                if is_link(value, graph):
                    self.used_by.setdefault(value[0], []).append((name, port))

    def port(self, name: str, port: str) -> Port:
        known = self.definitions.get(self.graph[name]["class_type"], {}).get("input", {})
        said = next((group[port] for group in known.values() if isinstance(group, dict) and port in group), None)
        if not said:
            return Port(_kind_of(self.graph[name]["inputs"].get(port)))
        more = said[1] if len(said) > 1 and isinstance(said[1], dict) else {}
        return Port("COMBO", tuple(said[0]), more) if isinstance(said[0], list) else Port(str(said[0]), tuple(more.get("options") or ()), more)

    def gives(self, name: str, slot: int) -> str:
        kinds = self.definitions.get(self.graph[name]["class_type"], {}).get("output") or []
        return str(kinds[slot]) if slot < len(kinds) and isinstance(kinds[slot], str) else "COMBO"

    def title(self, name: str) -> str:
        """What its author calls a part, or nothing when they left ComfyUI's name."""
        said, node = str(self.graph[name].get("_meta", {}).get("title") or ""), self.graph[name]
        return "" if said in (node["class_type"], self.definitions.get(node["class_type"], {}).get("display_name")) else said

    def shown(self, name: str) -> str:
        node = self.graph[name]
        return self.title(name) or self.definitions.get(node["class_type"], {}).get("display_name") or node["class_type"]

    def above(self, names: Iterable[str]) -> set[str]:
        """These parts and everything they hang on."""
        found, waiting = set(), [*names]
        while waiting:
            name = waiting.pop()
            if name in self.graph and name not in found:
                found.add(name)
                waiting += sources(self.graph[name])
        return found

    @cached_property
    def depth(self) -> dict[str, int]:
        found: dict[str, int] = {}
        for start in self.graph:
            stack = [(start, False)]
            while stack:
                name, ready = stack.pop()
                if name in found:
                    continue
                before = [source for source in sources(self.graph[name]) if source in self.graph]
                if ready:
                    found[name] = 1 + max((found.get(source, 0) for source in before), default=-1)
                else:
                    stack += [(name, True), *((source, False) for source in before if source not in found)]
        return found

    @cached_property
    def outputs(self) -> list[str]:
        """What saves, before what only shows."""
        ends = [name for name, node in self.graph.items() if self.definitions.get(node["class_type"], {}).get("output_node")]
        return sorted(ends, key=lambda name: (not self.saves(name), -self.depth[name]))

    def saves(self, name: str) -> bool:
        node = self.graph[name]
        return "filename_prefix" in node["inputs"] and node["inputs"].get("save_output") is not False or node["class_type"].startswith("Save")

    def made(self, name: str) -> str:
        """The kind of thing an output makes."""
        kinds = [self.port(name, port).kind for port, value in self.graph[name]["inputs"].items() if is_link(value, self.graph)]
        shows = self.definitions.get(self.graph[name]["class_type"], {}).get("output") or []
        said = " ".join([*kinds, self.graph[name]["class_type"], *(str(kind) for kind in shows if isinstance(kind, str))]).lower()
        if "vhs_videocombine" in said or "saveanimated" in said:
            return "clip"
        return next((kind for word, kind in (("video", "clip"), ("audio", "sound"), ("mesh", "model"), ("3d", "model"), ("splat", "model"), ("image", "picture"), ("mask", "picture")) if word in said), "other")

    @cached_property
    def samplers(self) -> list[str]:
        """The parts that draw, in the order they work."""
        def draws(name: str) -> bool:
            ports = self.graph[name]["inputs"].keys()
            return {"guider", "sigmas"} <= ports or {"positive", "negative"} <= ports and bool(ports & {"steps", "sigmas"}) or {"model", "steps"} <= ports and bool(ports & {"seed", "noise_seed"})

        return sorted((name for name in self.graph if draws(name)), key=lambda name: self.depth[name])

    def steered_by(self, sampler: str) -> list[str]:
        """The small parts whose only work is to tell a sampler how: its seed, its steps, its guide."""
        found, waiting = [sampler], [sampler]
        while waiting:
            name = waiting.pop(0)
            for value in self.graph[name]["inputs"].values():
                if is_link(value, self.graph) and value[0] not in found and self.gives(*value) in _STEERS:
                    found.append(value[0])
                    waiting.append(value[0])
        return found

    def origin(self, name: str, port: str) -> Place | None:
        """Where the value of an input is written: there, or in the small part a wire brings it from. None when it is worked out."""
        seen = set()
        while (name, port) not in seen:
            seen.add((name, port))
            value = self.graph[name]["inputs"].get(port)
            if value is None:
                return None
            if not is_link(value, self.graph):
                return name, port
            name = value[0]
            inputs = self.graph[name]["inputs"]
            if self.gives(name, value[1]) not in BASIC:
                return None
            wires, written = [each for each, given in inputs.items() if is_link(given, self.graph)], [each for each, given in inputs.items() if not is_link(given, self.graph)]
            if len(wires) == 1 and not written:
                port = wires[0]
            elif len(written) == 1 and not wires:
                port = written[0]
            else:
                return None
        return None

    def words(self) -> tuple[list[Place], list[Place]]:
        """The places of the words that say what to draw, and of those that say what to leave out."""
        wanted, avoided = [], []
        for sampler in self.samplers:
            for part in self.steered_by(sampler):
                for port, value in self.graph[part]["inputs"].items():
                    if is_link(value, self.graph) and self.port(part, port).kind == "CONDITIONING":
                        (avoided if "neg" in port else wanted).extend(self._texts([value[0]]))
        if not wanted:
            texts = self._texts(self.outputs)
            avoided = [place for place in texts if "neg" in place[1]]
            wanted = [place for place in texts if place not in avoided]
        wanted = [*dict.fromkeys(wanted)]
        return wanted, [place for place in dict.fromkeys(avoided) if place not in wanted]

    def _texts(self, starts: list[str]) -> list[Place]:
        """Written texts above these parts, the nearest first. Another drawing above them has words of its own."""
        found, waiting, seen = [], [*dict.fromkeys(starts)], set()
        while waiting:
            name = waiting.pop(0)
            if name in seen or name in self.samplers:
                continue
            seen.add(name)
            for port, value in self.graph[name]["inputs"].items():
                if is_link(value, self.graph):
                    waiting.append(value[0])
                elif isinstance(value, str) and self.is_text(name, port):
                    found.append((name, port))
        return found

    def is_text(self, name: str, port: str) -> bool:
        said = self.port(name, port)
        return said.kind == "STRING" and (bool(said.more.get("multiline")) or port in ("text", "prompt", "string", "positive", "negative", "clip_l", "t5xxl"))

    def media(self) -> Iterator[tuple[str, str, str]]:
        """Files of the person that go in: the part, its input, and the kind of file."""
        for name, node in self.graph.items():
            for port, value in node["inputs"].items():
                said = self.port(name, port)
                if isinstance(value, str) and (said.kind in ("COMBO", "STRING")):
                    kind = next((kind for kind, (upload, *endings) in _MEDIA.items() if said.more.get(upload) or value.lower().removesuffix(" [output]").removesuffix(" [input]").endswith(tuple(endings))), "")
                    if kind and not self.definitions.get(node["class_type"], {}).get("output_node"):
                        yield name, port, kind


def is_link(value: Any, graph: Graph) -> bool:
    return isinstance(value, list) and len(value) == 2 and isinstance(value[0], str) and value[0] in graph


def _kind_of(value: Any) -> str:
    return "BOOLEAN" if isinstance(value, bool) else "INT" if isinstance(value, int) else "FLOAT" if isinstance(value, float) else "STRING" if isinstance(value, str) else "*"
