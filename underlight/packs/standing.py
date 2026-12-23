"""Asks ComfyUI's registry whether the versions we offer are still in good standing. Read when somebody opens the list, at most once a day, and always before adding."""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from ..hub import places
from .offers import Offer, offers

log = logging.getLogger("underlight")
REGISTRY = "https://api.comfy.org"
A_DAY = 24 * 3600
GOOD = ("Active", "Pending")
_asking = threading.Lock()


def known(home: Path) -> dict[str, dict[str, str]]:
    """What the registry said last about each offered pack: `state` (Active, Pending, Flagged, Banned, Deleted), `why`, and when."""
    try:
        return json.loads((home / "standing.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ask(home: Path, offer: Offer) -> dict[str, Any]:
    if not offer.registry:
        return {}
    try:
        with urllib.request.urlopen(f"{REGISTRY}/nodes/{offer.registry}/versions/{offer.version}?include_status_reason=true", timeout=8) as answer:
            said = json.loads(answer.read())
        found = {"state": said["status"].removeprefix("NodeVersionStatus"), "why": _why(said.get("status_reason") or ""), "version": offer.version, "at": time.time()}
    except (OSError, ValueError, KeyError) as error:
        log.info("the registry did not answer about %s: %s", offer.id, error)
        return known(home).get(offer.id, {})
    with _asking:
        places.write(home / "standing.json", json.dumps({**known(home), offer.id: found}, ensure_ascii=False, indent=1))
    return found


def stands(home: Path, offer: Offer) -> bool:
    said = known(home).get(offer.id, {})
    return said.get("version") != offer.version or said["state"] in GOOD


def refresh(home: Path, heard: Any = lambda: None) -> None:
    """In the background, for all that were not asked about today."""
    asked = known(home)
    due = [offer for offer in offers().values() if offer.registry and (asked.get(offer.id, {}).get("version") != offer.version or asked[offer.id]["at"] < time.time() - A_DAY)]

    def work() -> None:
        for offer in due:
            ask(home, offer)
        heard()

    if due:
        threading.Thread(target=work, name="underlight registry", daemon=True).start()


def _why(reason: str) -> str:
    """`policy-v0.9: arbitrary-file-read, path-traversal` becomes the part after the colon."""
    try:
        reason = str(json.loads(reason).get("message", ""))
    except (ValueError, AttributeError):
        pass
    return reason.split(": ", 1)[-1][:120]
