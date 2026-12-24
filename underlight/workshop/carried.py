"""The workflow inside a file: saved in the editor, exported for the interface, or written into a picture, a clip or a sound."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canvas import CwcError, load_canvas
from ..hub import Trouble, parsing, pictures
from . import grouped

_MEDIA = {".mp4", ".webm", ".mkv", ".mov", ".gif", ".flac", ".mp3", ".opus", ".ogg", ".wav"}
_PICTURES = {".png", ".webp", ".jpg", ".jpeg"}
HOLD_WORDS = _PICTURES | _MEDIA
MARK = "underlight_card"


@dataclass(frozen=True)
class Carried:
    """`document` is the sheet the editor opens, `graph` the job that ran. A file holds one of them or both, and `card` when it is a card somebody gave away."""

    document: dict[str, Any] | None = None
    graph: dict[str, Any] | None = None
    title: str = ""
    card: dict[str, Any] | None = None
    picture: str = ""
    """The picture it lay in."""


def open_file(path: Path) -> Carried:
    ending = path.suffix.lower()
    if ending in _PICTURES:
        from ..drawers import picture_file

        said = picture_file.read(path).texts
    elif ending in _MEDIA:
        said = _of_media(path)
    else:
        return from_json(_parsed(path), path.stem)
    found = {name: _parsed(said[name]) for name in ("workflow", "prompt") if said.get(name)}
    if not any(isinstance(each, dict) and each for each in found.values()):
        raise Trouble("no_workflow_in_it", file=path.name)
    document = found.get("workflow")
    return Carried(_checked(document) if _is_document(document) else None, _job(found.get("prompt")), path.stem, picture=str(path) if ending in _PICTURES else "")


def from_json(given: Any, title: str) -> Carried:
    """Also what other programs wrap around it: `{"workflow": ..., "prompt": ...}` and `{"output": ...}`."""
    if isinstance(given, dict) and (card := (given.get("extra") or {}).get(MARK) or given.get(MARK)):
        return Carried(_checked(given) if _is_document(given) else None, None, title, card)
    if _is_document(given):
        return Carried(_checked(given), None, title)
    if job := _job(given):
        return Carried(None, job, title)
    if isinstance(given, dict):
        inside = {name: given[name] for name in ("workflow", "prompt", "output") if isinstance(given.get(name), dict)}
        document = inside.get("workflow")
        job = _job(inside.get("prompt")) or _job(inside.get("output"))
        if _is_document(document) or job:
            return Carried(_checked(document) if _is_document(document) else None, job, title)
    raise Trouble("no_workflow_in_it", file=title)


def _is_document(given: Any) -> bool:
    return isinstance(given, dict) and isinstance(given.get("nodes"), list) and bool(given["nodes"])


def _job(given: Any) -> dict[str, Any] | None:
    if not isinstance(given, dict):
        return None
    nodes = {str(name): node for name, node in given.items() if isinstance(node, dict) and isinstance(node.get("class_type"), str)}
    if not nodes or len(nodes) < len([value for name, value in given.items() if name not in ("version", "extra", "_sheet", "_workflow")]):
        return None
    return {name: {"class_type": node["class_type"], "inputs": dict(node.get("inputs") or {}), "_meta": {"title": str((node.get("_meta") or {}).get("title") or "")}} for name, node in nodes.items()}


def _checked(document: dict[str, Any]) -> dict[str, Any]:
    """Files of other versions leave out what the reader needs, and some hold what no editor could open."""
    try:
        links = [link for link in document.get("links") or [] if link]
        if any(isinstance(link, dict) for link in links):
            links = [[link["id"], link["origin_id"], link["origin_slot"], link["target_id"], link["target_slot"], link.get("type", "*")] if isinstance(link, dict) else link for link in links]
        nodes = [{**node, "pos": node.get("pos") or [0, 0], "size": node.get("size") or [210, 100], "mode": node.get("mode") or 0} for node in document["nodes"] if isinstance(node, dict)]
        _whole_inside(document)
        whole = {**document, "version": 0.4, "nodes": nodes, "links": links, "groups": document.get("groups") or [], "extra": document.get("extra") or {}}
        return load_canvas(json.dumps(whole, ensure_ascii=False).encode("utf-8")).raw
    except CwcError as error:
        raise Trouble("workflow_damaged", detail="; ".join(each.message for each in error.findings)[:300]) from None
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise Trouble("workflow_damaged", detail=f"{type(error).__name__}: {error}"[:300]) from None


def _whole_inside(document: dict[str, Any]) -> None:
    """The sheets inside and the group nodes are not looked at by `load_canvas`: what the reader takes from them has to be there."""
    for sheet in (document.get("definitions") or {}).get("subgraphs") or []:
        for node in sheet.get("nodes") or []:
            node["id"], node["type"]
        for link in sheet.get("links") or []:
            if isinstance(link, dict):
                link["id"], link["origin_id"], link["origin_slot"], link["target_id"], link["target_slot"]
    grouped.kinds(document)


def _parsed(said: str | Path) -> Any:
    """What a text or a file says. None for what is no JSON: there is no workflow in it."""
    try:
        return parsing.parsed_file(said) if isinstance(said, Path) else parsing.parsed(said)
    except ValueError:
        return None
    except OSError:
        raise Trouble("file_held", file=said.name, folder=str(said.parent)) from None


def _of_media(path: Path) -> dict[str, str]:
    """Clips and sounds hold it as a tag of the container. PyAV comes with ComfyUI."""
    try:
        with pictures.opened_media(path) as media:
            tags = {name.lower(): value for name, value in media.metadata.items()}
    except Exception as error:  # noqa: BLE001 - what PyAV raises for a broken file depends on its version
        raise Trouble("no_workflow_in_it", file=path.name) from error
    wrapped = _parsed(tags.get("comment", ""))
    if isinstance(wrapped, dict):
        tags = {**{name: value if isinstance(value, str) else json.dumps(value) for name, value in wrapped.items()}, **tags}
    return tags
