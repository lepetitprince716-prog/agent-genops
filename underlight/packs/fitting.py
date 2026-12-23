"""Tries a set before anything is switched: the old one beside the new one, so that nothing gets blamed that was broken already."""
from __future__ import annotations

import hashlib
import json
import logging
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..hub import Call, Repair, Trouble
from ..hub.places import write
from . import changes, page, theirs, trying
from .offers import HERE, Offer
from .room import DoesNotStart, Room, opened
from .uses import Use, all_uses, of_graph

log = logging.getLogger("underlight")
ROOM_FOR_TWO = 8 << 30
Step = Callable[[str], None]
"""Called often with what is being done. It may raise to stop."""


@dataclass
class Look:
    """What one set showed in the fitting room."""

    nodes: dict[str, Any]
    failed: dict[str, str] = field(default_factory=dict)
    page: page.Seen | None = None
    seconds: float = 0


@dataclass(frozen=True)
class Card:
    """How one card or saved graph came out: `same`, `works_now` (this pack brought the node it lacked), `needs_mending`, or `broken_before` and still so."""

    name: str
    kind: str
    verdict: str
    why: str = ""


@dataclass
class Fits:
    cards: list[Card]
    page_checked: bool
    ran: bool
    drawn: list[str]
    seconds: dict[str, float]

    def told(self) -> dict[str, Any]:
        return asdict(self)


def fit(call: Call, home: Path, old: dict[str, Any], new: dict[str, Any], offer: Offer, step: Step, anyway: bool = False) -> Fits:
    import psutil

    uses = all_uses(call)
    step("open")
    with ThreadPoolExecutor(1) as pool:
        before = pool.submit(_reference, call, home, old, uses, step)
        if psutil.virtual_memory().available < ROOM_FOR_TWO:
            wait([before])
        try:
            after = _look(call, home, new, "new", uses, step, offer)
        except DoesNotStart as stopped:
            before.result()
            raise Trouble("pack_does_not_start", *_ELSE, pack=offer.name, said=stopped.said) from None
        was = before.result()
    look, proof = after
    step("compare")
    _loads(offer, was, look, new)
    cards = _judge(call, uses, was, look, offer, anyway)
    _page_stands(offer, was, look)
    if proof and proof.said:
        raise Trouble("pack_does_not_work", *_ELSE, pack=offer.name, said=proof.said)
    return Fits(cards, bool(look.page and was.page), bool(proof), [], {"old": was.seconds, "new": look.seconds})


_ELSE = (Repair("list_packs"),)


def _reference(call: Call, home: Path, old: dict[str, Any], uses: list[Use], step: Step) -> Look:
    """The set in use, looked at once and kept until it, ComfyUI or the person's own packs change."""
    mine = [(pack.folder.name, pack.version, pack.commit, (pack.folder / "__init__.py").stat().st_mtime) for pack in theirs.installed(call)]
    engine = (call.places.comfy / "comfyui_version.py").read_text(encoding="utf-8")
    types = sorted({name for use in uses for name in use.types})
    mark = hashlib.sha256(json.dumps([[(p["id"], p["version"]) for p in old["packs"]], mine, engine, sys.version, types, bool(page.browser())]).encode()).hexdigest()[:16]
    kept = home / "trial" / "reference.json"
    try:
        found = json.loads(kept.read_text(encoding="utf-8"))
        if found.pop("mark") == mark:
            seen = found.pop("page")
            return Look(**found, page=seen and page.Seen(seen["opened"], set(seen["errors"]), seen["failed"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        look, _ = _look(call, home, old, "old", uses, step)
    except DoesNotStart as stopped:
        raise Trouble("cannot_try_packs_now", Repair("check_computer"), said=stopped.said) from None
    seen = look.page and {"opened": look.page.opened, "errors": sorted(look.page.errors), "failed": look.page.failed}
    write(kept, json.dumps({"mark": mark, "nodes": look.nodes, "failed": look.failed, "page": seen, "seconds": look.seconds}, ensure_ascii=False))
    return look


def _look(call: Call, home: Path, chosen: dict[str, Any], name: str, uses: list[Use], step: Step, offer: Offer | None = None) -> tuple[Look, trying.Tried | None]:
    with opened(call, home, chosen, name, waiting=lambda seconds: step("open")) as room:
        nodes = room.nodes()
        proof = None
        if offer and not any(id not in nodes for id in offer.nodes) and (graph := proof_of(offer)) and graph["on"] == "processor":
            step("run")
            proof = trying.run(room, graph["graph"], 60, lambda: step("run"))
        seen = None
        if program := page.browser():
            step("page")
            types = {type for use in uses for type in use.types if type in nodes} | set(offer.nodes if offer else ()) & set(nodes)
            try:
                seen = page.look(program, room.comfy.url, types)
            except Exception as error:
                log.warning("the page was not checked: %s: %s", type(error).__name__, error)
        return Look(nodes, room.failed, seen, room.seconds), proof


def proof_of(offer: Offer) -> dict[str, Any] | None:
    return json.loads((HERE / "proofs" / offer.proof).read_text(encoding="utf-8")) if offer.proof else None


def _loads(offer: Offer, was: Look, look: Look, new: dict[str, Any]) -> None:
    ours = offer.path.rsplit("/", 1)[-1]
    if ours in look.failed:
        raise Trouble("pack_does_not_load", *_ELSE, pack=offer.name, said=look.failed[ours])
    missing = [name for name in offer.nodes if name not in look.nodes]
    if missing:
        raise Trouble("pack_does_not_load", *_ELSE, pack=offer.name, said=", ".join(missing[:3]))
    aside = {name for pack in new["packs"] for name in pack["instead_of"]}
    replaced = {pack["path"].rsplit("/", 1)[-1] for pack in new["packs"]} | aside | {ours}
    for name in look.failed:
        if name not in was.failed and name not in aside:
            raise Trouble("pack_breaks_pack", *_ELSE, pack=offer.name, other=name.split("@")[0], said=look.failed[name])
    for name, node in was.nodes.items():
        owner = str(node.get("python_module", "")).removeprefix("custom_nodes.")
        if name not in look.nodes and owner not in replaced and not _same_pack(owner, offer):
            raise Trouble("pack_breaks_pack", *_ELSE, pack=offer.name, other=owner.split("@")[0], said=name)


def _same_pack(owner: str, offer: Offer) -> bool:
    return owner.split("@")[0] == offer.folder


def _judge(call: Call, uses: list[Use], was: Look, look: Look, offer: Offer, anyway: bool) -> list[Card]:
    cards = []
    for use in uses:
        if changes.lacks_a_node(use, was.nodes):
            cards.append(Card(use.name, use.kind, "broken_before" if changes.lacks_a_node(use, look.nodes) else "works_now"))
            continue
        wrong = changes.broken(use, was.nodes, look.nodes)
        why = call.say(f"packs.why.{wrong[0].kind}", node=wrong[0].node, what=wrong[0].what) if wrong else ""
        if wrong and not (anyway and use.kind == "workflow"):
            again = (Repair("add_pack", {"pack": offer.id, "anyway": True}),) if use.kind == "workflow" else ()
            raise Trouble("pack_breaks_use", *again, *_ELSE, pack=offer.name, use=use.name, why=why)
        if wrong:
            cards.append(Card(use.name, use.kind, "needs_mending", why))
        elif any(str(look.nodes.get(type, {}).get("python_module", "")).startswith(f"custom_nodes.{offer.folder}@") for type in use.types):
            cards.append(Card(use.name, use.kind, "same"))
    return cards


def _page_stands(offer: Offer, was: Look, look: Look) -> None:
    if not look.page or not was.page or not was.page.opened:
        return
    if not look.page.opened:
        raise Trouble("pack_breaks_page", *_ELSE, pack=offer.name, said="-")
    fresh = [f"{name}: {said}".removeprefix(": ") for name, said in look.page.failed.items() if name not in was.page.failed] + sorted(look.page.errors - was.page.errors)
    if fresh:
        raise Trouble("pack_breaks_page", *_ELSE, pack=offer.name, said=fresh[0][:200])
