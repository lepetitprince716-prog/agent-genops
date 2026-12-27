"""Model files that are cut short, are no model at all, lie in the wrong folder, have another name, or are not there."""
from __future__ import annotations

import hashlib
import json
import struct
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..hub import Next, Repair, Trouble, operations, places
from ..machine import shown
from ..models import advised, called, catalogue, only_the_newest, terms, told_part, told_size
from . import aside
from .around import Around
from .checks import Wrong, check, mendable
from .mending import Done, mends

_READ_HEADERS = 400


@check("models")
def models(around: Around) -> Iterator[Wrong]:
    known = by_name()
    several = [path for path in around.files if path.suffix in (".safetensors", ".sft")]
    # Files of our own list come first, then the newest: a download that broke off is one of those.
    several.sort(key=lambda path: (path.name not in known, -path.stat().st_mtime))
    with ThreadPoolExecutor(max_workers=8) as pool:
        yield from filter(None, pool.map(lambda path: fault_of(around, path), several[:_READ_HEADERS]))


def fault_of(around: Around, path: Path) -> Wrong | None:
    ours = by_name().get(path.name)
    whole, size = whole_size(path), around.files.get(path, 0)
    if whole is None:
        return _wrong("model_is_no_model" if ours else "other_is_no_model", path, ours)
    whole = max(whole, ours["bytes"] if ours else 0)
    if size < whole:
        return _wrong("model_cut_short", path, ours, model=called(bundle_with(path.name)), **told_part(size, whole)) if ours else _wrong("other_cut_short", path, ours, **told_part(size, whole))
    if ours and around.kind_of(path) != ours["folder"]:
        elsewhere = [other for other in around.files if other.name == path.name and around.kind_of(other) == ours["folder"]]
        if not elsewhere:
            return _wrong("model_in_wrong_folder", path, ours, folder=around.kind_of(path), right=ours["folder"])
    return None


@check("needed_models")
def needed(around: Around) -> Iterator[Wrong]:
    here = {path.name for path in around.files}
    absent = {bundle: [f for f in _files(bundle) if f["name"] not in here] for bundle in wanted_bundles()}
    ready = any(not files for files in absent.values())
    known = by_name()
    strangers = {size: path for path, size in around.files.items() if path.name not in known and path.suffix == ".safetensors"}
    for bundle, files in absent.items():
        if not files or not _begun(bundle, here) and (ready or bundle != next(iter(absent))):
            continue
        renamed = [(file, strangers[file["bytes"]]) for file in files if file["bytes"] in strangers]
        # A model nobody has fetched yet is an offer. Whatever is broken comes before it.
        weight = "spoils" if ready else "stops" if renamed or len(files) < len(_files(bundle)) else "watch"
        for file, path in renamed:
            yield mendable("model_has_another_name", weight, path.name, file=path.name, right=file["name"])
        if not renamed:
            yield Wrong(Trouble("model_missing", Repair("get_ready", {"model": bundle}), model=called(bundle), files=", ".join(f["name"] for f in files), size=told_size(sum(f["bytes"] for f in files)), terms=advised(around.call, bundle, terms(bundle))), weight, bundle)


@mends("model_cut_short", "model_is_no_model", "other_cut_short", "other_is_no_model", "model_unreadable", asks=True)
def fetch_again(around: Around, wrong: Wrong) -> Done:
    path = _path(around, wrong.about)
    bundle = bundle_with(path.name)
    with aside.changing(around.call, wrong.id) as hand:
        _let_go(around)
        lies = hand.off(path, ".damaged")
        only_the_newest(around.call, lies, path.name, hand.move)
        told = {"file": path.name, "kept": lies.name, "folder": shown(lies.parent)}
        if bundle is None:
            return Done("model_put_aside", told)
        answer = operations.run("get_ready", {"model": bundle}, replace(around.call, agreed=True))
        if not answer["ok"]:
            raise Trouble.again(answer["trouble"])
    return Done("model_comes_again", told, _next(answer), "downloading", {"download": answer["result"]})


@mends("model_in_wrong_folder")
def put_in_its_folder(around: Around, wrong: Wrong) -> Done:
    path, right = _path(around, wrong.about), wrong.trouble.facts["right"]
    target = next((f for f in around.call.places.models[right] if f.name == right), around.call.places.models[right][0])
    with aside.changing(around.call, wrong.id) as hand:
        _let_go(around)
        hand.move(path, target / path.name)
    return Done("model_moved", {"file": path.name, "folder": right})


@mends("model_has_another_name")
def give_its_name(around: Around, wrong: Wrong) -> Done:
    path = _path(around, wrong.about)
    same_size = {f["sha256"]: f for f in catalogue()["files"].values() if f["bytes"] == around.files[path]}
    ours = same_size.get(_hash(path))
    if ours is None:
        bundle = bundle_with(wrong.trouble.facts["right"])
        raise Trouble("model_is_another", Repair("get_ready", {"model": bundle}), file=path.name, right=wrong.trouble.facts["right"])
    with aside.changing(around.call, wrong.id) as hand:
        _let_go(around)
        hand.move(path, path.with_name(ours["name"]))
    return Done("model_named", {"file": path.name, "right": ours["name"]})


def whole_size(path: Path) -> int | None:
    """How large the file has to be by its own table of contents. None: it is no model file. 0: it cannot be read now."""
    try:
        with path.open("rb") as file:
            head = file.read(8)
            if len(head) < 8:
                return None
            (length,) = struct.unpack("<Q", head)
            if not 0 < length < 200_000_000:
                return None
            raw = file.read(length)
    except OSError:
        return 0
    if len(raw) < length:
        return 8 + length
    try:
        table = json.loads(raw)
        return 8 + length + max((entry["data_offsets"][1] for name, entry in table.items() if name != "__metadata__"), default=0)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


@lru_cache(maxsize=None)
def wanted_bundles() -> tuple[str, ...]:
    """The bundles our cards draw with. Words to picture comes first: without a model for it nothing can be drawn."""
    found = sorted(places.PACK.glob("cards/*/card.json"), key=lambda path: (path.parent.name != "text_to_picture", path.parent.name))
    cards = [json.loads(path.read_text(encoding="utf-8")) for path in found]
    return tuple(dict.fromkeys(choice["model"] for card in cards for choice in card["choices"] if choice["model"]))


def _files(bundle: str) -> list[dict[str, Any]]:
    data = catalogue()
    return [data["files"][id] for id in {**data["bundles"], **data["styles"]}[bundle]["files"]]


def _begun(bundle: str, here: set[str]) -> bool:
    """Whether a file that only this bundle needs is already there."""
    others = {f["name"] for other in wanted_bundles() if other != bundle for f in _files(other)}
    return any(f["name"] in here and f["name"] not in others for f in _files(bundle))


@lru_cache(maxsize=None)
def by_name() -> dict[str, dict[str, Any]]:
    return {file["name"]: file for file in catalogue()["files"].values()}


def bundle_with(name: str) -> str | None:
    listed = [*wanted_bundles(), *catalogue()["bundles"], *catalogue()["styles"]]
    return next((bundle for bundle in listed if any(f["name"] == name for f in _files(bundle))), None)


def _wrong(code: str, path: Path, ours: dict[str, Any] | None, **facts: str | dict[str, str]) -> Wrong:
    return mendable(code, "stops" if ours else "spoils", path.name, file=path.name, **facts)


def _path(around: Around, name: str) -> Path:
    return next(path for path in around.files if path.name == name)


def _let_go(around: Around) -> None:
    """ComfyUI keeps the files of loaded models open, and Windows does not move an open file."""
    if around.running:
        around.call.running().post("/free", {"unload_models": True, "free_memory": True})


def _hash(path: Path) -> str:
    known = hashlib.sha256()
    with path.open("rb") as file:
        while piece := file.read(1 << 22):
            known.update(piece)
    return known.hexdigest()


def _next(answer: dict[str, Any]) -> Next | None:
    following = answer["next"]
    return following and Next(following["do"], following["with"], following["say"])
