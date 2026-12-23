from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import quote

from ..hub import Answer, Call, operation
from ..hub.comfy import Refused
from .rebuild import rebuild
from .recipe import text_of
from .sheet import MARK


@operation(doors=("page",))
def lay_again(call: Call, document: Annotated[dict[str, Any], "A sheet as ComfyUI's editor saved it."]) -> Answer:
    """Lay a saved sheet for this computer and in this language. An empty document means: leave it as it is."""
    card = ((document.get("extra") or {}).get(MARK) or {}).get("card", "")
    laid = rebuild(document, _known(call, document), lambda key: call.say(text_of(card, key)))
    if laid:
        laid["extra"][MARK]["language"] = call.language
    return Answer({"document": laid})


def _known(call: Call, document: dict[str, Any]) -> dict[str, Any]:
    cards = {each["id"]: each["nodes"] for each in (document.get("definitions") or {}).get("subgraphs", [])}
    kinds = {node["type"] for nodes in [document.get("nodes", []), *cards.values()] for node in nodes} - cards.keys()
    known: dict[str, Any] = {}
    for kind in sorted(kinds):
        try:
            known |= call.running().get(f"/object_info/{quote(kind, safe='')}")
        except Refused:
            continue
    return known
