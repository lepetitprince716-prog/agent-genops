"""What the page can do here. None of it is offered to a chat or a terminal."""
from __future__ import annotations

import io
import json
import re
import threading
from typing import Annotated, Any

from ...cards import timing
from ...hub import Answer, Call, Next, Trouble, jobs, operation, requests, sheets
from ...hub.sheets import Piece
from . import key, purse, service
from .card import seen, the_card
from .price import Account

_one = threading.Lock()
_KEY = re.compile(r"pst-[A-Za-z0-9_-]{20,}")
_REAL = {"steps": "steps", "scale": "cfg", "sampler": "sampler", "noise_schedule": "scheduler", "seed": "seed", "width": "width", "height": "height"}


@operation(doors=("page",))
def novelai_says(
    call: Call,
    sheet: Annotated[str, "The sheet it goes on from."] = "",
    model: Annotated[str, "Which model."] = "",
    settings: Annotated[dict[str, Any], "Values that differ from the sheet's."] = {},
) -> Answer:
    """What a picture with these values costs and what is left, from what the service said last. Nothing is asked of it."""
    card = the_card()
    choice = card.choice(model or card.choices[0].id)
    account, _ = purse.read(call)
    version = sheets.Version(id="", card=card.id, choice=choice.id, settings=card.settings(settings, choice, card.known(call, choice)))
    cost = purse.quote(call, version)
    return Answer({"key": bool(key.read(call)), "locked": key.CAN_LOCK, "cost": cost, "account": account and _told(call, account), "short": bool(account and cost > account.anlas)})


@operation(doors=("page",), writes=True)
def novelai_keep_key(call: Call, typed: Annotated[str, "The person's own."]) -> Answer:
    """Ask the service whether it knows this key, and lock it away."""
    given = typed.strip()
    if not _KEY.fullmatch(given):
        raise Trouble("novelai_not_a_key")
    account = service.account(given)
    key.keep(call, given)
    purse.remember(call, account)
    return Answer({"account": _told(call, account)})


@operation(doors=("page",), writes=True)
def novelai_forget_key(call: Call) -> Answer:
    """Take the key and what is known of the account off this computer."""
    key.forget(call)
    return Answer({"key": False})


@operation(doors=("page",), writes=True)
def novelai_ask_again(call: Call) -> Answer:
    """The person wants to know what is left now."""
    account = service.account(_key(call))
    purse.remember(call, account)
    return Answer({"account": _told(call, account)})


@operation(doors=("page",), writes=True)
def novelai_draw(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "The version that waits for the person."],
    told: Annotated[int, "What the person was told it costs."],
    about: Annotated[str, "What the person was asked about, when an AI asked."] = "",
) -> Answer:
    """One picture, because the person pressed the button that says what it costs, or said yes to the question that does."""
    with _one:
        paper = sheets.read(call, sheet)
        its = paper.version(version)
        if its.card != the_card().id or its.state != "yours":
            raise Trouble("novelai_already")
        if about and about != seen(its):
            raise Trouble("novelai_changed")
        if any(job.away for job in jobs.everywhere()):
            raise Trouble("novelai_one_at_a_time")
        secret = _key(call)
        account = service.account(secret)
        purse.remember(call, account)
        cost = purse.quote(call, its, account)
        if cost > told:
            raise Trouble("novelai_costs_more", told=told, anlas=cost, left=account.anlas)
        if cost > account.anlas:
            raise Trouble("novelai_no_anlas")
        choice = the_card().choice(its.choice)
        jobs.elsewhere(call, paper.id, its.id, lambda: _fetched(call, paper, its, secret, account), timing.expected(call, the_card(), choice, its.settings))
    result, following = {"sheet": paper.id, "version": its.id}, Next("wait", {"id": paper.id}, call.say("cards.next.wait"))
    if not call.agreed:
        _answered(call, paper.id, result, following)
    return Answer(result, following)


def _answered(call: Call, sheet: str, result: dict[str, Any], following: Next) -> None:
    """The button on the sheet is a yes to the question an AI asked about it."""
    for request in requests.waiting():
        if request.do == "novelai_draw" and request.given["sheet"] == sheet:
            requests.answer(request.id, True, lambda asked: {"ok": True, "result": result, "next": {"do": following.do, "with": following.given, "say": following.say}}, call.places)


def _fetched(call: Call, paper: sheets.Sheet, version: sheets.Version, secret: str, before: Account) -> dict[str, Any]:
    try:
        picture = service.draw(secret, service.wish(purse.model_of(version.choice), version.prompt, version.settings))
        real = _really(picture)
    except (service.LineBroke, OSError):
        raise _broken(_spent(call, version, secret, before)) from None
    name = f"underlight/{paper.id}-{version.id}.png"
    target = call.places.output / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(picture)
    spent = _spent(call, version, secret, before)
    return {"pieces": (Piece(name),), "settings": {**version.settings, **real, **({} if spent is None else {"anlas": spent})}}


def _broken(spent: int | None) -> Trouble:
    if spent is None:
        return Trouble("novelai_line_broke")
    return Trouble("novelai_line_broke_paid", anlas=spent) if spent else Trouble("novelai_line_broke_free")


def _spent(call: Call, version: sheets.Version, secret: str, before: Account) -> int | None:
    try:
        return purse.took(call, version, before, service.account(secret))
    except Trouble:
        return None


def _really(picture: bytes) -> dict[str, Any]:
    """The settings the service wrote into its picture."""
    from PIL import Image

    with Image.open(io.BytesIO(picture)) as image:
        image.load()
        size, noted = image.size, image.info.get("Comment", "")
    try:
        said = json.loads(noted)
    except (TypeError, ValueError):
        said = {}
    kinds = {"sampler": str, "noise_schedule": str}
    real = {ours: said[theirs] for theirs, ours in _REAL.items() if isinstance(said, dict) and isinstance(said.get(theirs), kinds.get(theirs, (int, float)))}
    return {**real, "width": size[0], "height": size[1]}


def _key(call: Call) -> str:
    if not (known := key.read(call)):
        raise Trouble("novelai_no_key")
    return known


def _told(call: Call, account: Account) -> dict[str, Any]:
    return {"anlas": account.anlas, "active": account.active, "allowance": account.allowance if account.active else None, "used_up": account.used_up, "at": account.at}
