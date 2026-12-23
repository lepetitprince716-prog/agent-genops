from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from dataclasses import replace
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation, requests, settings, tasks
from ..models import told_size
from ..setup import starting
from . import at_start, drawing, fitting, sets, standing, storing, theirs
from .offers import Offer, offer, offers, this_python, wheels

log = logging.getLogger("underlight")
_STEPS = ("fetch", "open", "run", "page", "compare", "draw")


@operation(offline=True)
def list_packs(
    call: Call,
    find: Annotated[str, "What the person wants to do, in a few English words, or a pack's name. Leave empty for all."] = "",
) -> Answer:
    """Node packs made by others that can be added with one click, each tried by us in one exact version: what it does for the person, its licence, and whether it is here. Also what is known about packs the person installed. Look here before you tell anybody to install a node pack."""
    home, state = sets.home(call), at_start.read(sets.home(call))
    standing.refresh(home)
    own = theirs.installed(call)
    shown = [_told(call, one, state, own) for one in offers().values()]
    if find:
        words = {word for word in find.lower().split() if len(word) > 2}
        hits = {told["id"]: sum(word in f"{told['name']} {told['does']} {told['id']}".lower() for word in words) for told in shown}
        shown = sorted((told for told in shown if hits[told["id"]] or not any(hits.values())), key=lambda told: -hits[told["id"]])[:3]
    waiting = sets.wanted(state) if state["next"] != state["now"] else None
    first = next((told for told in shown if hits[told["id"]] and told["state"] in ("offered", "newer")), None) if find else None
    return Answer({
        "packs": shown,
        "yours": [told for pack in own if (told := _known(call, pack))["say"] or call.door == "page"],
        "after_restart": [pack["name"] for pack in waiting["packs"]] if waiting else None,
        "can_restart": starting.ours() is not None,
        "news": [_news(call, state, one) for one in state["news"]],
    }, first and Next("add_pack", {"pack": first["id"]}, call.say("packs.next.add", pack=first["name"])))


def _adding(call: Call, pack: str, anyway: bool = False) -> dict[str, Any]:
    chosen = offer(pack)
    # The person reads this, whichever language the asking AI speaks.
    call = replace(call, language=settings.language(call))
    return {"pack": chosen.name, "does": call.say(f"packs.does.{chosen.id}"), "terms": call.say(f"packs.terms.{chosen.id}"), "size": size_of(call, chosen)}


@operation(writes=True, asks=_adding)
def add_pack(
    call: Call,
    pack: Annotated[str, "The id from list_packs."],
    anyway: Annotated[bool, "Take it although a graph the person saved has to be mended afterwards. Only after they said so."] = False,
) -> Answer:
    """Add a node pack, or bring it to the version we tried. A second ComfyUI tries it first; if anything stops working, nothing is changed."""
    chosen = offer(pack)
    home = sets.home(call)
    state = at_start.read(home)
    _one_at_a_time()
    if any(one["id"] == chosen.id and one["version"] == chosen.version for one in sets.wanted(state)["packs"]):
        return Answer({"pack": chosen.name, "state": "here", "waits_for_restart": state["next"] != state["now"]})
    instead_of = [copy.folder.name for copy in theirs.copies_of(call, chosen)]
    new = sets.with_pack(call, sets.wanted(state), chosen, instead_of)
    task = tasks.start(call, "fit_pack", lambda progress: _fit(call, chosen, new, progress, anyway), total=len(_STEPS), unit="steps", pack=chosen.id, doing=call.say("packs.doing.fetch", pack=chosen.name, done=told_size(0), total=told_size(_bytes(call, chosen))))
    return Answer({"task": task.id, "pack": chosen.name}, Next("wait", {"id": task.id}, call.say("packs.next.wait")))


def _one_at_a_time() -> None:
    """A trial ends by writing down the set it began with. Anything changed meanwhile would be lost."""
    if running := next((task for task in tasks.recent("fit_pack") if task.state == "running"), None):
        raise Trouble("fitting_room_taken", Repair("wait", {"id": running.id}))


def _fit(call: Call, chosen: Offer, new: dict[str, Any], progress: tasks.Progress, anyway: bool) -> dict[str, Any]:
    home = sets.home(call)
    fetched, size, told, noted, place = 0, max(_bytes(call, chosen), 1), 0.0, "", ""

    def arrived(block: int) -> None:
        nonlocal fetched, told
        fetched += block
        if fetched < size and time.monotonic() - told < 0.5:
            return progress.ask()
        told = time.monotonic()
        doing = call.say("packs.doing.fetch", pack=chosen.name, done=told_size(fetched), total=told_size(size))
        progress.at(min(fetched / size, 1), doing=call.say(noted, name=doing, place=place) if noted else doing)

    def note(sentence: str, host: str) -> None:
        nonlocal noted, place
        noted, place = sentence, host

    def step(name: str) -> None:
        nonlocal reached
        reached = max(reached, _STEPS.index(name))
        progress.at(reached, doing=call.say(f"packs.doing.{_STEPS[reached]}", pack=chosen.name))

    reached = 0
    if standing.ask(home, chosen) and not standing.stands(home, chosen):
        raise Trouble("pack_flagged", Repair("list_packs"), pack=chosen.name)
    try:
        storing.keep_pack(home, chosen, arrived, note)
        for wheel in _missing(home, new, chosen):
            storing.keep_wheel(home, wheel, chosen, arrived, note)
    except OSError as error:
        if error.errno == 28:
            raise Trouble("pack_no_space", pack=chosen.name) from None
        raise
    state = at_start.read(home)
    old = sets.in_use(state)
    fits = fitting.fit(call, home, old, new, chosen, step, anyway)
    if drawing.card_has_room(call, chosen):
        fits = drawing.draw(call, home, old, new, chosen, fits, step)
    sets.begin_next(call, new)
    return {"pack": chosen.id, "say": _together(call, *_outcome(call, chosen, fits)), **fits.told(), "next": _to_restart(call)}


def _outcome(call: Call, chosen: Offer, fits: fitting.Fits) -> Iterator[str]:
    new, to_mend, before = (sorted({card.name for card in fits.cards if card.verdict == verdict}) for verdict in ("works_now", "needs_mending", "broken_before"))
    yield call.say("packs.works", pack=chosen.name) if to_mend else call.say("packs.fits", pack=chosen.name)
    if new:
        yield call.say("packs.works_now", uses=", ".join(new))
    if to_mend:
        yield call.say("packs.to_mend", uses=", ".join(to_mend))
    if before:
        yield call.say("packs.broken_before", uses=", ".join(before))
    if not fits.page_checked:
        yield call.say("packs.page_not_checked")
    yield call.say("packs.after_restart" if _restart_too(call) else "packs.next_start", pack=chosen.name)


def _together(call: Call, *sentences: str) -> str:
    return (" " if call.language in ("en", "ko") else "").join(sentences)


def _taking(call: Call, pack: str) -> dict[str, Any]:
    state = at_start.read(sets.home(call))
    here = next((one for one in sets.wanted(state)["packs"] if one["id"] == pack), None)
    if here is None:
        raise Trouble("pack_not_here", pack=pack)
    return {"pack": here["name"], "why": ""}


@operation(writes=True, offline=True, asks=_taking)
def take_back_pack(call: Call, pack: Annotated[str, "The id from list_packs."]) -> Answer:
    """Take a node pack back to how it was before it was added or brought up to date. A copy the person had installed themselves is used again."""
    _one_at_a_time()
    state = at_start.read(sets.home(call))
    name = _taking(call, pack)["pack"]
    sets.begin_next(call, sets.without_pack(call, state, pack))
    return Answer({"pack": name, "say": call.say("packs.gone_after_restart" if _restart_too(call) else "packs.gone_next_start", pack=name)}, _to_restart(call))


def _again(call: Call, pack: str) -> dict[str, Any]:
    return {"pack": offer(pack).name}


@operation(doors=("page",), writes=True, asks=_again)
def try_pack_again(call: Call, pack: Annotated[str, "The id from list_packs."]) -> Answer:
    """Try a pack again that was taken back by itself."""
    return add_pack(call, pack)


def _restart_too(call: Call) -> bool:
    """Whether Underlight can restart this ComfyUI. The desk then has a button; after an AI asked, the question is put there."""
    if starting.ours() is None:
        return False
    if call.door != "page" and not any(request.do == "restart_comfyui" for request in requests.waiting()):
        requests.file(call, "restart_comfyui", {}, {})
    return True


def _to_restart(call: Call) -> Next | None:
    return Next("restart_comfyui", {}, call.say("doctor.next.restart")) if starting.ours() else None


def _told(call: Call, one: Offer, state: dict[str, Any], own: list[theirs.Theirs]) -> dict[str, Any]:
    here = next((pack for pack in sets.wanted(state)["packs"] if pack["id"] == one.id), None)
    copies = [pack for pack in own if theirs.offer_for(pack) == one]
    their = next((pack.version for pack in copies), None)
    if here:
        how = "here" if here["version"] == one.version else "newer"
    elif copies:
        how = "yours" if their == one.version or copies[0].commit == one.version else "newer"
    else:
        how = "offered"
    if how in ("offered", "newer") and not standing.stands(sets.home(call), one):
        how = "withdrawn"
    return {
        "id": one.id, "name": one.name, "does": call.say(f"packs.does.{one.id}"), "terms": call.say(f"packs.terms.{one.id}"), "state": how, "runs": here in sets.in_use(state)["packs"],
        "version": one.version, "have": here["version"] if here else their or "", "megabytes": _megabytes(call, one), "smallest_card": one.smallest_card, "home": one.home,
        "models": [{"name": file["name"], "megabytes": round(file["bytes"] / 1e6), "from": file["from"]} for file in one.weights], "cards": one.cards,
    }


def _known(call: Call, pack: theirs.Theirs) -> dict[str, Any]:
    hole = theirs.hole_in(pack.id, pack.version)
    say = ""
    if hole:
        say = call.say(f"packs.hole.{hole.lets}", pack=hole.name)
        if hole.mended or hole.lets != "steal":
            say = _together(call, say, call.say("packs.mended_in", version=hole.mended) if hole.mended else call.say("packs.not_mended"))
    offered = theirs.offer_for(pack)
    return {"folder": pack.folder.name, "version": pack.version or pack.commit, "say": say, "source": hole.source if hole else "", "offered": offered.id if offered else ""}


def _news(call: Call, state: dict[str, Any], one: dict[str, Any]) -> dict[str, Any]:
    packs = [pack["name"] for pack in state["sets"].get(one.get("set", ""), sets.NONE)["packs"]]
    return {"code": one["code"], "at": one["at"], "say": call.say(f"packs.news.{one['code']}", packs=", ".join(packs))}


def _missing(home: Any, new: dict[str, Any], chosen: Offer) -> list[Any]:
    mine = next(pack["python"] for pack in new["packs"] if pack["id"] == chosen.id)
    return [wheel for wheel in wheels().values() if wheel.folder in mine and not (home / "python" / wheel.folder).is_dir()]


def _bytes(call: Call, chosen: Offer) -> int:
    lock = chosen.python.get(this_python())
    home = sets.home(call)
    here = [wheels()[entry["file"]] for entry in lock["wheels"]] if lock else []
    return chosen.bytes + sum(wheel.bytes for wheel in here if not (home / "python" / wheel.folder).is_dir())


def size_of(call: Call, chosen: Offer) -> str:
    """How large its download is, as a person reads it."""
    return call.say("packs.megabytes", number=_megabytes(call, chosen))


def _megabytes(call: Call, chosen: Offer) -> int:
    return max(round(_bytes(call, chosen) / 1e6), 1)
