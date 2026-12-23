"""What the service last said about the person's plan, and what pictures really took. Kept beside the key and taken away with it."""
from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from ...hub import Call, places, sheets
from .. import outside
from .price import Account, Learnt, learn, quote as reckon


def read(call: Call) -> tuple[Account | None, dict[str, Learnt]]:
    try:
        kept = json.loads(_path(call).read_text(encoding="utf-8"))
        return Account(**kept["account"]), {model: Learnt(**its) for model, its in kept["learnt"].items()}
    except (OSError, ValueError, LookupError, TypeError):
        return None, {}


def remember(call: Call, account: Account, learnt: dict[str, Learnt] | None = None) -> None:
    kept = read(call)[1] if learnt is None else learnt
    places.write(_path(call), json.dumps({"account": asdict(account), "learnt": {model: asdict(its) for model, its in kept.items()}}, indent=1))


def quote(call: Call, version: sheets.Version, account: Account | None = None) -> int:
    known, learnt = read(call)
    model, its = model_of(version.choice), version.settings
    return reckon(model, its["width"], its["height"], its["steps"], account or known or Account(), learnt.get(model, Learnt()))


def took(call: Call, version: sheets.Version, before: Account, after: Account) -> int:
    """What a picture cost, from the two balances around it."""
    spent = max(before.anlas - after.anlas, 0)
    model, its = model_of(version.choice), version.settings
    learnt = read(call)[1]
    remember(call, after, {**learnt, model: learn(model, its["width"], its["height"], its["steps"], before, spent)})
    return spent


def cost_told(cost: int) -> dict[str, Any]:
    return {"text": "novelai.cost.some", "anlas": cost} if cost else {"text": "novelai.cost.none"}


def left_told(call: Call) -> Any:
    account, _ = read(call)
    return {"text": "novelai.left", "anlas": account.anlas} if account else ""


def model_of(choice: str) -> str:
    from .card import the_card

    return the_card().choice(choice).graph


def _path(call: Call) -> Any:
    return outside.place(call, "novelai") / "purse.json"
