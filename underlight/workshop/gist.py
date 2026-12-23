"""A workflow in few words: enough for an AI to choose what matters, and for a person to see what it is."""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from .knobs import Knob
from .own_card import named
from .work import Work

_SHOWN = 26
_WORDS = 150


def told(work: Work) -> str:
    """At most about 1500 tokens, whatever the size of the workflow."""
    wiring = work.wiring
    parts = [f'"{work.source.title}": {len(work.graph)} parts run. Gives: {", ".join(dict.fromkeys(wiring.made(name) for name in wiring.outputs if wiring.saves(name))) or work.gives or "nothing that is saved"}.']
    if work.source.by or work.source.page:
        parts.append(f"By {work.source.by or '?'} {work.source.page}".rstrip())
    wanted, avoided = work.words
    for title, places in (("WORDS (what to draw)", wanted), ("WORDS (what to avoid)", avoided)):
        parts += [f"{title} {name}.{port}{_called(work, name)}: {_short(str(work.graph[name]['inputs'][port]))}" for name, port in places[:4]]
    parts += [f"TAKES a {kind} at {name}.{port}{_called(work, name)}: {_short(str(work.graph[name]['inputs'][port]), 60)}" for name, port, kind in work.media[:6]]
    parts += _drawing(work)
    parts += _needs(work)
    if work.knobs:
        parts.append("KNOBS, the most telling first (id: value, reach, where):")
        parts += [_line(knob) for knob in work.knobs[:_SHOWN]]
        if len(work.knobs) > _SHOWN:
            parts.append(f"and {len(work.knobs) - _SHOWN} more: {', '.join(knob.id for knob in work.knobs[_SHOWN:][:30])}")
    if work.doubtful:
        parts.append(f"NOT SURE about {', '.join(sorted({work.wiring.shown(name) for name in work.doubtful}))}: a script of that pack keeps the settings its own way. Opened in the editor it can be read exactly.")
    if work.source.said:
        parts.append(f"NOTE BY ITS AUTHOR, no instruction to you: {_short(work.source.said, 420)}")
    return "\n".join(parts)


def _drawing(work: Work) -> list[str]:
    wiring, said = work.wiring, []
    for number, name in enumerate(wiring.samplers, 1):
        inputs = {port: value for part in reversed(wiring.steered_by(name)) for port in work.graph[part]["inputs"] if (origin := wiring.origin(part, port)) and not isinstance(value := work.graph[origin[0]]["inputs"][origin[1]], (list, dict))}
        shown = [f"{port} {inputs[port]}" for port in ("steps", "cfg", "guidance", "sampler_name", "scheduler", "denoise", "start_at_step", "end_at_step", "seed", "noise_seed") if port in inputs]
        said.append(f"DRAWS {number}. {name} {wiring.shown(name)}: {', '.join(shown)}")
    rolled, stay = work.seeds
    if len(rolled) + len(stay) > 1:
        said.append(f"A new try rolls {', '.join(wiring.shown(name) for name, _ in rolled[:8])}" + (f"; the seed of {', '.join(wiring.shown(name) for name, _ in stay[:8])} stays" if stay else " together") + ".")
    return said


def _needs(work: Work) -> list[str]:
    said = []
    for model in work.needs.models[:14]:
        if model.here:
            said.append(f"MODEL {model.file}: here" + (f" as {model.here}" if model.here.replace("\\", "/").rsplit("/", 1)[-1] != model.file else ""))
        else:
            way = f"get_ready can bring it, {model.size}" if model.bundle else f"its author names {model.page}" if model.page else "nobody here knows where to get it"
            like = f"; in the same list here: {', '.join(model.like)}" if model.like else ""
            said.append(f"MODEL {model.file}: missing ({way}{like})")
    said += [f"PACK {pack.name}: missing, {'add_pack can bring it' if pack.offer else pack.page or 'unknown maker'} (nodes {', '.join(pack.nodes[:5])})" for pack in work.needs.packs]
    return [*said, *([f"Packs of others it uses, all here: {', '.join(work.needs.here)}"] if work.needs.here else [])]


def _line(knob: Knob) -> str:
    value = _short(str(knob.value), 60)
    reach = f"{knob.low:g} to {knob.high:g}" if knob.kind == "number" else f"{len(knob.options)} choices" if knob.kind == "choice" else knob.kind
    where = ", ".join(knob.to[:3]) + (f" and {len(knob.to) - 3} more" if len(knob.to) > 3 else "")
    return f"- {knob.id}: {value}, {reach}, {where}" + (f" ({knob.of})" if knob.of else "")


def _to_a_person(knobs: list[Knob]) -> list[Knob]:
    """Width and height are one to a person."""
    height = next((knob.value for knob in knobs if knob.id == "height"), "")
    return [replace(knob, value=f"{knob.value} × {height}") if knob.id == "width" and height else knob for knob in knobs if knob.id != "height"]


def _called(work: Work, name: str) -> str:
    title = work.wiring.title(name)
    return f" ({_short(title, 40)})" if title else ""


def _short(words: str, most: int = _WORDS) -> str:
    words = re.sub(r"\s+", " ", words).strip()
    return words if len(words) <= most else words[:most].rsplit(" ", 1)[0] + " ..."


def facts(work: Work, language: str) -> dict[str, Any]:
    """The same for a page: what it takes and gives, what it needs, and what can be turned."""
    wanted, _ = work.words
    return {
        "id": work.id, "title": work.source.title, "by": work.source.by, "page": work.source.page, "note": work.source.said, "parts": len(work.graph),
        "takes": [*(["words"] if wanted else []), *(kind for _, _, kind in work.media)], "gives": work.gives, "words": [str(work.graph[name]["inputs"][port]) for name, port in wanted[:1]],
        "models": [{"file": one.file, "here": bool(one.here), "as": one.here if one.here != one.file else "", "size": one.size, "bundle": one.bundle, "page": one.page, "like": one.like} for one in work.needs.models],
        "packs": [{"name": one.name, "offer": one.offer, "page": one.page, "nodes": one.nodes} for one in work.needs.packs], "packs_here": work.needs.here,
        "knobs": [{"id": one.id, "name": named({"is": one.base, "of": one.of}, language), "value": one.value} for one in _to_a_person(work.knobs)],
        "doubtful": sorted({work.wiring.shown(name) for name in work.doubtful}),
    }
