"""The drawing half of a fitting: small pictures on the graphics card, old set against new. It runs only while nobody else needs the card."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..hub import Call, Repair, Trouble
from . import trying
from .fitting import Fits, Step, proof_of
from .offers import Offer
from .room import DoesNotStart, Room, opened
from .uses import Use, all_uses, of_graph

LONGEST = 600
SPARE = 2 << 30


def drawable(offer: Offer, uses: list[Use]) -> list[Use]:
    """One graph for each card that uses the pack, and the pack's own."""
    mine = {use.name: use for use in uses if use.kind == "card" and use.types & set(offer.nodes)}
    proof = proof_of(offer)
    own = [of_graph(offer.name, proof["graph"])] if proof and proof["on"] == "card" else []
    return [*mine.values(), *own]


def card_has_room(call: Call, offer: Offer) -> bool:
    queue = call.running().get("/queue")
    if queue["queue_running"] or queue["queue_pending"]:
        return False
    cards = [device for device in call.running().get("/system_stats")["devices"] if device["type"] == "cuda"]
    return bool(cards) and cards[0]["vram_free"] > (offer.smallest_card << 30) * 0.8 - SPARE


def draw(call: Call, home: Path, old: dict[str, Any], new: dict[str, Any], offer: Offer, fits: Fits, step: Step, on_card: bool = True) -> Fits:
    """Adds what the pictures showed. A graph whose model files are not here is left out."""
    graphs = drawable(offer, all_uses(call))
    if not graphs:
        return fits
    with opened(call, home, new, "new", on_card, lambda seconds: step("draw")) as room:
        ready = [use for use in graphs if _has_files(room, use)]
        made = {use.name: trying.run(room, trying.small(use.graph), LONGEST, lambda: step("draw")) for use in ready}
    if not ready:
        return fits
    before: dict[str, trying.Tried] = {}
    if any(pack["id"] == offer.id for pack in old["packs"]) or any(tried.said for tried in made.values()):
        try:
            with opened(call, home, old, "old", on_card, lambda seconds: step("draw")) as room:
                known = room.nodes()
                before = {use.name: trying.run(room, trying.small(use.graph), LONGEST, lambda: step("draw")) for use in ready if use.types <= set(known)}
        except DoesNotStart:
            pass
    for name, tried in made.items():
        was = before.get(name)
        if tried.said and not (was and was.said):
            raise Trouble("pack_breaks_use", Repair("list_packs"), pack=offer.name, use=name, why=tried.said)
        if not tried.said:
            fits.drawn.append(_told(call, offer, name, was, tried))
    return fits


def _told(call: Call, offer: Offer, name: str, was: trying.Tried | None, now: trying.Tried) -> dict[str, Any]:
    """Both pictures lie in ComfyUI's temp folder, where its own `/view` finds them."""
    from folder_paths import get_temp_directory

    folder = Path(get_temp_directory()) / "underlight"
    folder.mkdir(parents=True, exist_ok=True)
    told: dict[str, Any] = {"name": name, "seconds": now.seconds}
    for which, tried in (("before", was), ("now", now)):
        if tried and tried.picture:
            file = f"{offer.id}-{name}-{which}.png".replace(" ", "-")
            (folder / file).write_bytes(tried.picture)
            told[which] = f"/view?type=temp&subfolder=underlight&filename={file}"
    told["alike"] = trying.alike(was.picture, now.picture) if was and was.picture else None
    return told


def _has_files(room: Room, use: Use) -> bool:
    known = room.nodes()
    for node in use.nodes:
        definition = known.get(node.type)
        if definition is None:
            return False
        for port, value in node.given.items():
            for part in ("required", "optional"):
                spec = (definition["input"].get(part) or {}).get(port)
                options = spec and (spec[0] if isinstance(spec[0], list) else spec[1].get("options") if spec[0] == "COMBO" and len(spec) > 1 else None)
                if options and value not in options:
                    return False
    return True
