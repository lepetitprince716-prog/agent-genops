"""From a workflow that was read to a card: `card.json` with its graph beside it, both plain JSON."""
from __future__ import annotations

import copy
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, replace
from typing import Any

from ..cards import shelf
from ..hub import Trouble, near
from . import needs, stages
from .knobs import Knob, kept
from .wiring import Place, Wiring
from .work import Work

MOST = 5
_WORTH_SHOWING = 40
_SIZE = ("width", "height")
_SHAPES = {"wide": 1.5, "square": 1.0, "tall": 2 / 3, "16:9": 16 / 9, "9:16": 9 / 16}


def build(work: Work, id: str, name: str, promise: str, lies_in: str, outside: list[str], called: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The card and its graph. Nothing is written yet."""
    graph, work = _saving(work)
    wiring = work.wiring
    part = _names(wiring)
    chosen = pick(work.knobs, outside)
    left = [knob for knob in work.knobs if knob not in chosen]
    words = [place for place in work.words[0] if _value(work, place) == _value(work, work.words[0][0])] if work.words[0] else []
    takes, files = _takes(work, bool(words))
    bind = {
        **({"prompt": [f"{part[name]}.{port}" for name, port in words]} if words else {}), **{name: [f"{part[node]}.{port}"] for name, (node, port) in files.items()},
        **{knob.id: [_moved(place, part) for place in knob.to] for knob in chosen}, **({"seed": [f"{part[node]}.{port}" for node, port in rolled]} if (rolled := work.seeds[0]) else {}),
    }
    graph = {part[node]: _node(work, node, part) for node in work.graph}
    laid = _sheet(work, part, chosen, bind, files)
    card = {
        "id": id, "envelope": lies_in if lies_in in shelf.ENVELOPES else envelope(work), "takes": takes, "gives": work.gives,
        "controls": controls(chosen, bool(rolled)),
        "choices": [{"id": "own", "graph": "graph.json", "model": "", "writing": "own" if words else "", "dials": dials(chosen)}],
        "own": {
            "format": 1, "kind": "workflow", "name": name, "promise": promise, "from": {key: value for key, value in asdict(work.source).items() if value},
            "called": {**{knob.id: {"is": knob.base, **({"of": knob.of} if knob.of else {})} for knob in work.knobs}, **{key: {"said": value} for key, value in called.items()}},
            "inside": [kept(replace(knob, to=tuple(_moved(place, part) for place in knob.to), options=tuple(_tried(knob)) if knob.kind == "choice" else ())) for knob in left], "parts": laid.pop("titles"), "stages": laid.pop("stages"),
            "needs": {"nodes": sorted({node["class_type"] for node in graph.values() if not _is_core(work, node["class_type"])}), "packs": list(work.needs.here), **({"models": pages} if (pages := needs.with_pages(work.needs.models, work.document)) else {})},
            "came_as": {part[node]: node for node in work.graph},
        },
    }
    return card, {"_sheet": laid, **graph}


def pick(known: list[Knob], wanted: list[str]) -> list[Knob]:
    """The settings on the outside: the chosen ones, or the most telling. Width and height are one to a person."""
    if not wanted:
        wanted = []
        for knob in known:
            if knob.worth >= _WORTH_SHOWING and knob.id not in wanted and count(wanted) + (knob.id not in _SIZE or not {*_SIZE} & {*wanted}) <= MOST:
                wanted += [each for each in _SIZE if any(one.id == each for one in known)] if knob.id in _SIZE else [knob.id]
    names = [each for name in wanted for each in (_SIZE if name in ("size", *_SIZE) else (name,)) if each != "seed"]
    by_id = {knob.id: knob for knob in known}
    for name in names:
        if name not in by_id:
            raise Trouble("no_such_knob", given=name, nearest=", ".join(near(name, by_id)) if by_id else "-")
    names = [*dict.fromkeys(names)]
    if count(names) > MOST:
        raise Trouble("too_many_knobs", most=MOST, given=count(names))
    return [by_id[name] for name in names]


def count(names: Iterable[str]) -> int:
    return len({"size" if name in _SIZE else name for name in names})


def dials(chosen: list[Knob]) -> list[dict[str, Any]]:
    def told(knob: Knob) -> dict[str, Any]:
        return {"id": knob.id, "low": knob.low, "high": knob.high, "step": knob.step} if knob.kind == "number" else {"id": knob.id, "tried": _tried(knob)}

    return [told(knob) for knob in chosen if knob.kind in ("number", "choice")]


def _tried(knob: Knob) -> list[str]:
    """Nobody has looked at these yet. The value it came with is first, a few common ones follow."""
    common = {"sampler": ("euler", "euler_ancestral", "dpmpp_2m", "dpmpp_2m_sde", "res_multistep"), "scheduler": ("simple", "normal", "karras", "beta", "sgm_uniform")}.get(knob.base, knob.options)
    return [*dict.fromkeys([str(knob.value), *(option for option in common if option in knob.options)])][:5]


def controls(chosen: list[Knob], rolls: bool) -> list[dict[str, Any]]:
    by_id = {knob.id: knob for knob in chosen}
    shape = [{"id": "shape", "kind": "choice", "options": _shapes(by_id["width"], by_id["height"])}] if {*_SIZE} <= by_id.keys() else []
    own = [{"id": knob.id, "kind": knob.kind, "default": knob.value} for knob in chosen if knob.kind in ("switch", "words")]
    return [*shape, *own, *([{"id": "seed", "kind": "seed"}] if rolls else [])]


def _shapes(width: Knob, height: Knob) -> dict[str, dict[str, int]]:
    """The usual shapes with as many pixels as it was tried with."""
    pixels, step = width.value * height.value, max(int(width.step), int(height.step), 8)

    def side(length: float, knob: Knob) -> int:
        start = int(knob.low)
        return int(min(max(start + round((length - start) / step) * step, start), knob.high))

    return {name: {"width": side((pixels * ratio) ** 0.5, width), "height": side((pixels / ratio) ** 0.5, height)} for name, ratio in _SHAPES.items()}


def _takes(work: Work, words: bool) -> tuple[dict[str, str], dict[str, Place]]:
    """The first picture is the one on the sheet. Any other file keeps the one it came with until somebody gives another."""
    takes: dict[str, str] = {"idea": "words"} if words else {}
    files: dict[str, Place] = {}
    for node, port, kind in work.media:
        uploads = kind == "picture" and work.wiring.port(node, port).more.get("image_upload")
        name = "picture" if uploads and "picture" not in takes else next(each for each in (kind, *(f"{kind}_{number}" for number in range(2, 99))) if each not in takes and each != "picture")
        takes[name] = "picture" if name == "picture" else "file"
        files[name] = (node, port)
    return takes, files


def envelope(work: Work) -> str:
    """Where a card like this would be looked for."""
    takes, _ = _takes(work, bool(work.words[0]))
    if work.gives == "clip":
        return "move"
    if work.gives == "model":
        return "solid"
    if "picture" not in takes:
        return "draw"
    return "change" if work.wiring.samplers and "idea" in takes else "use"


def _saving(work: Work) -> tuple[dict[str, Any], Work]:
    """A workflow that only shows its picture leaves nothing on the sheet, so a part that saves is hung beside what shows."""
    wiring = work.wiring
    if any(wiring.saves(name) for name in wiring.outputs):
        return work.graph, work
    if quiet := next((name for name in wiring.outputs if work.graph[name]["inputs"].get("save_output") is False), None):
        graph = copy.deepcopy(work.graph)
        graph[quiet]["inputs"]["save_output"] = True
        return graph, replace(work, graph=graph)
    shown = next(((name, value) for name in wiring.outputs for port, value in work.graph[name]["inputs"].items() if isinstance(value, list) and wiring.port(name, port).kind == "IMAGE"), None)
    if shown is None:
        shown = next(((name, [name, slot]) for name in wiring.outputs for slot, kind in enumerate(work.definitions[work.graph[name]["class_type"]].get("output") or []) if kind == "IMAGE"), None)
    if shown is None:
        raise Trouble("saves_nothing", title=work.source.title)
    graph = copy.deepcopy(work.graph)
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": shown[1], "filename_prefix": "underlight/sheet"}, "_meta": {"title": ""}}
    return graph, replace(work, graph=graph)


def _names(wiring: Wiring) -> dict[str, str]:
    """A readable name for every part. The numbers of the workflow stay in `came_as`."""
    used: dict[str, int] = {}
    named = {}
    for node in sorted(wiring.graph, key=lambda name: (wiring.depth[name], [int(each) if each.isdigit() else 0 for each in name.split(":")], name)):
        plain = re.sub(r"[^a-z0-9]+", "_", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", wiring.graph[node]["class_type"]).lower()).strip("_") or "part"
        plain = plain if not plain.isdigit() else f"part_{plain}"
        used[plain] = used.get(plain, 0) + 1
        named[node] = plain if used[plain] == 1 else f"{plain}_{used[plain]}"
    return named


def _node(work: Work, name: str, part: dict[str, str]) -> dict[str, Any]:
    node = needs.renamed({name: work.graph[name]}, work.needs.models)[name]
    return {"class_type": node["class_type"], "inputs": {port: [part[value[0]], value[1]] if isinstance(value, list) and len(value) == 2 and value[0] in part else value for port, value in node["inputs"].items()}}


def _moved(place: str, part: dict[str, str]) -> str:
    node, _, port = place.partition(".")
    return f"{part[node]}.{port}"


def _value(work: Work, place: Place) -> Any:
    return work.graph[place[0]]["inputs"][place[1]]


def _is_core(work: Work, kind: str) -> bool:
    return not str(work.definitions.get(kind, {}).get("python_module", "")).startswith("custom_nodes")


def _room(wiring: Wiring, parts: Iterable[str], part: dict[str, str], outside: dict[str, list[str]]) -> list[int]:
    """As high as what stands on it: a line for every wire, one for every setting, and the words."""
    mine, its = {*parts}, {part[name] for name in parts}
    into = {tuple(value) for name in mine for value in wiring.graph[name]["inputs"].values() if isinstance(value, list) and len(value) == 2 and value[0] in wiring.graph and value[0] not in mine}
    out = {(name, port) for name in mine for user, port in wiring.used_by.get(name, []) if user not in mine}
    here = [name for name, places in outside.items() if any(place.rpartition(".")[0] in its for place in places)]
    return [360, 70 + 22 * max(len(into), len(out), 1) + 34 * len([name for name in here if name != "prompt"]) + 150 * ("prompt" in here)]


def _sheet(work: Work, part: dict[str, str], chosen: list[Knob], bind: dict[str, list[str]], files: dict[str, Place]) -> dict[str, Any]:
    wiring = work.wiring
    end = next(name for name in wiring.outputs if wiring.saves(name))
    first = files["picture"][0] if "picture" in files and wiring.used_by.get(files["picture"][0]) and files["picture"][0] != end else ""
    later = [name for name in work.graph if name != end and end in wiring.above([name])]
    middle = [name for name in work.graph if name not in (end, first, *later)] or [end]
    its = {part[name] for name in middle}
    named = {"prompt": "words", "seed": "seed", **{knob.id: f"knob.{knob.id}" for knob in chosen}}
    outside = [name for name in ("prompt", *(knob.id for knob in chosen), "seed") if name in bind and all(place.rpartition(".")[0] in its for place in bind[name])]
    late = [name for name in named if name in bind and all(place.rpartition(".")[0] == part[end] for place in bind[name])] if end not in middle else []
    wires = {kind: f"wire.{kind}" for kind in ("IMAGE", "LATENT", "CONDITIONING", "MODEL", "CLIP", "VAE", "MASK", "VIDEO", "AUDIO")}
    titles_of: dict[str, dict[str, str]] = {}

    def folded(found: Iterable[stages.Stage]) -> dict[str, Any]:
        cards, called = {}, Counter()
        for stage in found:
            number = str(len(titles_of) + 1)
            called[stage.home.said] += 1
            turn = f" {called[stage.home.said]}" if called[stage.home.said] > 1 else ""
            titles_of[number] = {"said": stage.home.said + turn} if stage.home.said else {"usual": stage.home.usual}
            cards[f"stage_{number}"] = {"parts": [part[name] for name in stage.parts], "title": f"stage.{number}", "names": wires, "size": _room(wiring, stage.parts, part, {name: bind[name] for name in outside}), **({"inside": folded(stage.inside)} if stage.inside else {})}
        return cards

    inside = folded(stages.sort(wiring, middle, work.document))
    cards = {
        **({"picture": {"parts": [part[first]], "title": "card.picture", "at": [0, 0], "size": [330, 420], "names": {"IMAGE": "wire.IMAGE", "MASK": "wire.MASK"}}} if first else {}),
        "draw": {
            "parts": [part[name] for name in middle], "title": "name", "size": [440, 600], "names": wires, "fold": True,
            "show": [{"control": name, "label": named[name]} for name in outside], **({"inside": inside} if inside else {}),
        },
        **({"result": {"parts": [part[end]], "title": "card.result", "names": {"images": "wire.IMAGE", "IMAGE": "wire.IMAGE"}, "picture": True, **({"show": [{"control": name, "label": named[name]} for name in late]} if late else {})}} if end not in middle else {}),
    }
    if later and end not in middle:
        cards["after"] = {"parts": [part[name] for name in later], "title": "card.after", "names": wires, "fold": len(later) > 1}
    titles = {part[name]: title for name in work.graph if (title := wiring.title(name)[:60])}
    return {
        "format": 1, "bind": bind, "cards": cards, "steps": {name: f"part.{name}" for name in titles}, "titles": titles,
        "stages": titles_of,
    }
