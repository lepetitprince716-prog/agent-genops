from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace
from typing import Annotated, Any, TypeVar

from ..hub import Answer, Call, Next, Repair, Trouble, jobs, operation, settings, sheets, turned
from . import batch, bringing, drawing, holding, shelf, takes, timing, wearing

AT_ONCE = 5
"""Seconds a picture may take for letting go of a ruler to be enough."""
OUTSIDE = 5
"""So many rulers and lists can be seen and turned at once. A size counts as one, each worn style as one, the seed not at all."""
_LAST = "Empty: the last one."
_QUIET = 0.25
_GIVES_WAY = 60
Laid = TypeVar("Laid")


@operation(writes=True, far=True)
def turn_values(
    call: Call,
    settings: Annotated[dict[str, Any], "Settings and dials by name."] = {},
    why: Annotated[str, "What this does to the picture, in a few words in the person's language. It stands beside the value."] = "",
    rulers: Annotated[list[str], 'The settings the person wants to turn now, two or three, five at most. Exactly these lie on the sheet. ["usual"] brings back those of the card.'] = [],
    prompt: Annotated[str, "Other words for the model."] = "",
    asked_for: Annotated[list[str], "Names of settings the person asked for. They hold those from now on."] = [],
    sheet: Annotated[str, _LAST] = "",
    written_by: Annotated[str, "Your name."] = "",
) -> Answer:
    """For a person who wants to turn values themselves: set them where you would begin and lay out their rulers, undrawn. The person sees them move at once and goes on by hand; make with the sheet draws it as it then is. In any other case let make draw what you set, so that no picture is older than its numbers."""
    given = {**settings, **({"prompt": prompt} if prompt else {})}
    words = {name: given.pop(name) for name in turned.WORDS if given.get(name)}
    model = str(given.pop("model", ""))

    if "/" in sheet:  # what a hand turns has to lie on top
        sheet = sheets.update(call, sheet, lambda paper: paper).id

    def lay() -> tuple[sheets.Sheet, shelf.Card, shelf.Choice, holding.Before, dict[str, Any]]:
        paper, card, before = _ground(call, sheet)
        choice = card.choice(model or before.model or before.choice.id)
        many, own = batch.apart(card, given)
        wanted = {**_fitted(call, paper.id, card, choice, before, own), **many}
        asked = {*holding.names(card, choice, [name for name in asked_for if name not in turned.WORDS]), *(name for name in asked_for if name in turned.WORDS)}
        new = {**wanted, **words, **({"model": model} if model else {})}
        _ask_first(call, card, before, new, asked, {"settings": settings, "why": why, "rulers": rulers, "prompt": prompt, "asked_for": asked_for, "sheet": paper.id})
        outside = _outside(card, choice, rulers) if rulers else "same"
        if isinstance(outside, tuple) and (lies := _count(outside, {**before.settings, **new})) > OUTSIDE:
            raise Trouble("too_many_rulers", count=lies, most=OUTSIDE)
        start = _start(call, card, before)

        def turn(now: turned.Turned) -> turned.Turned:
            if any(now.get(name) != before.turned.get(name) for name in {*new, *(["idea"] if "prompt" in new else [])} - asked):
                raise sheets.Moved  # another hand was on it since, and the person is asked before theirs is turned
            for name, value in new.items():
                now = turned.turn(now, {name: value}, start, written_by or call.ai or "AI", why, name in asked)
            return now

        return sheets.turn(call, paper.id, before.version.id, turn, outside, top=paper.now), card, choice, before, wanted

    paper, card, choice, before, wanted = _on_what_lies_there(lay)
    now = paper.version(before.version.id).turned
    told = {"sheet": paper.id, "turned_and_not_drawn_yet": turned.line(now), "rulers": list(paper.outside or ()), **bringing.told(call, card, bringing.between(card, choice, card.spelled_out(batch.apart(card, given)[1], choice), wanted))}
    turned.tells(call.who, paper.id, turned.state(paper))
    return Answer(told, Next("wait", {"id": paper.id}, call.say("cards.next.hand")))


@operation(doors=("page",), writes=True, far=True)
def turn_by_hand(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    settings: Annotated[dict[str, Any], "What the hand is on, by name; also idea, prompt and model."] = {},
    card: Annotated[str, "The card whose values these are. Empty takes the one that drew last."] = "",
    still: Annotated[bool, "The hand has not let go yet."] = False,
    hand: Annotated[str, "The name of this page, which comes back in the message."] = "",
    exactly: Annotated[bool, "Take numbers as they are, from a field of ComfyUI that knows no range of ours."] = False,
    rulers: Annotated[list[str], 'What lies on the sheet to be turned. ["usual"] for what the card brings.'] = [],
) -> Answer:
    """The person turns something. Every open page and the AI see it before anything is drawn."""
    given = dict(settings)
    words = {name: str(given.pop(name)) for name in turned.WORDS if name in given}
    model = str(given.pop("model", ""))

    def lay() -> tuple[sheets.Sheet, shelf.Card, holding.Before, dict[str, Any]]:
        paper, its, before = _ground(call, sheet, card)
        choice = its.choice(model or before.model or before.choice.id)
        many, own = batch.apart(its, given)
        new = {**_fitted(call, paper.id, its, choice, before, own, exactly), **many, **words, **({"model": model} if model else {})}
        start = _start(call, its, before)
        turned.moves(paper.id, still)
        outside = _outside(its, choice, rulers) if rulers else "same"
        return sheets.turn(call, paper.id, before.version.id, lambda now: turned.turn(now, new, start), outside, top=paper.now, still=still, hand=hand), its, before, new

    paper, its, before, new = _on_what_lies_there(lay)
    if not still and {*new} - {*batch.NAMES} and not words:
        draw_soon(call, paper.id, its.id)
    return Answer({"sheet": paper.id, "version": before.version.id, "turned": paper.version(before.version.id).turned, "outside": paper.outside, "turns": paper.turns})


@operation(writes=True, far=True)
def give_back(
    call: Call,
    settings: Annotated[list[str], "Names of settings the person lets go of. Empty: everything they hold."] = [],
    sheet: Annotated[str, "Empty means the sheet last worked on."] = "",
) -> Answer:
    """The person no longer minds about a setting they held: it stays as it was drawn, and may be turned again. Nothing is drawn."""
    paper = sheets.read(call, sheet)
    drew = holding.of_every_card(paper)
    given_back: list[str] = []
    still_held: list[str] = []
    now: dict[str, Any] = {}
    tested: dict[str, Any] = {}
    for (card, its), wanted in zip(drew, _wanted(drew, settings)):
        free = [name for name in its.held if not settings or name in wanted]
        version = _let_go(call, paper.id, its.version.id, free) if free else its.version
        given_back += free
        still_held += [name for name in its.held if name not in free]
        drawn, was = card.tested(its.choice), {**its.drew, **turned.values(version.turned)}
        now = {**{name: was[name] for name in free if name in was}, **now}
        tested = {**{name: drawn[name] for name in free if name in drawn}, **tested}
    told = {"sheet": paper.id, "given_back": sheets.plainly_named(given_back), "now": now, "tested": tested, "still_held": sheets.plainly_named(still_held)}
    return Answer(told, Next("make", {"sheet": paper.id}, call.say("cards.next.go_on")))


def _let_go(call: Call, sheet: str, version: str, free: list[str]) -> sheets.Version:
    """From what lies there at this moment: a hand may be turning something else."""

    def without(paper: sheets.Sheet) -> sheets.Sheet:
        its = paper.version(version)
        its = replace(its, touched=tuple(name for name in its.touched if name not in free), given_back={name: value for name, value in its.given_back.items() if name not in free}, turned=turned.let_go(its.turned, free))
        return replace(paper, versions=tuple(its if one.id == version else one for one in paper.versions), turns=paper.turns + 1)

    return sheets.update(call, sheet, without).version(version)


def _wanted(drew: list[tuple[shelf.Card, holding.Before]], settings: list[str]) -> list[tuple[str, ...]]:
    """What the names mean to each card. A name that none of them knows is a trouble."""
    known: list[tuple[str, ...]] = [() for _ in drew]
    for name in settings:
        refused = []
        for number, (card, its) in enumerate(drew):
            try:
                known[number] += (name,) if batch.is_for(card) and name in batch.USUAL else holding.said(card, its.choice, [name])
            except Trouble as trouble:
                refused.append(trouble)
        if refused and len(refused) == len(drew):
            raise refused[0]
    return known


@operation(doors=("page",), writes=True)
def draw_at_once(call: Call, on: Annotated[bool, "True: letting go is enough. False: only the button draws."]) -> Answer:
    """Whether letting go of a value draws by itself, on a computer that is quick enough."""
    settings.change(call, "cards", at_once=on)
    return Answer({"at_once": on})


def _on_what_lies_there(lay: Callable[[], Laid]) -> Laid:
    """A picture that is begun or given up in the same moment brings another version on top. What was turned belongs to that one then."""
    while True:
        try:
            return lay()
        except sheets.Moved:
            continue


def _ground(call: Call, sheet: str, card: str = "") -> tuple[sheets.Sheet, shelf.Card, holding.Before]:
    """The version whose values are turned: the newest one that a card drew."""
    paper = sheets.read(call, sheet)
    chosen = shelf.card(card or holding.card_of(paper, False))
    before = holding.before(paper, chosen)
    if before is None:
        raise Trouble("nothing_to_vary", sheet=paper.title)
    return paper, chosen, before


def _fitted(call: Call, sheet: str, card: shelf.Card, choice: shelf.Choice, before: holding.Before, given: dict[str, Any], exactly: bool = False) -> dict[str, Any]:
    """The values a hand or an AI means, brought to what the model can do unless `exactly` they are wanted."""
    if not given:
        return {}
    given = card.joined(given, before.settings)
    own = given if card.own_dial("strength") else drawing.with_strength(given, before.settings)
    own = card.spelled_out(own, choice)
    kept, lists = holding.carried(before, card, choice, True), {dial.id for dial in choice.dials if not dial.is_number}
    known = card.known(call, choice) if lists & {*own} else {name: [kept[name]] for name in lists & {*kept}}  # what lies there was taken already
    kept, _, _ = bringing.usable(card, choice, kept, known)
    set_to = card.settings({**kept, **own}, choice, known, [before.settings, *([{**before.settings, **own}] if exactly else [])])
    set_to |= takes.fitted(card.takes, own)
    set_to |= wearing.fitted(call, choice, {name: own[name] for name in wearing.NAMES if name in own}, {"idea": before.idea, "sheet": sheet, "card": card.id, "model": choice.id, "settings": given})
    names = {*own, *(shelf.SIZE if {*shelf.SIZE} & {*own} else ())}
    return {name: set_to.get(name, own.get(name)) for name in set_to | own if name in names}


def _start(call: Call, card: shelf.Card, before: holding.Before) -> dict[str, Any]:
    """What the next picture begins with when nothing is turned."""
    its = before.version
    many = batch.resolved(call, {}, its).told() if batch.is_for(card) else {}
    return {**before.drew, **many, **its.given_back, "model": its.choice, "idea": its.idea, "prompt": its.prompt}


def _ask_first(call: Call, card: shelf.Card, before: holding.Before, new: dict[str, Any], asked: set[str], again: dict[str, Any]) -> None:
    now = {**before.settings, **{name: its["to"] for name, its in batch.turned_on(before).items()}, "model": before.model or before.choice.id, "idea": before.idea, "prompt": before.prompt}
    held = {*before.held, *(name for name in turned.WORDS if before.turned.get(name, {}).get("held"))}
    taken = [name for name, value in new.items() if name in held and name not in asked and drawing.differs(now.get(name), value)]
    if "prompt" in taken or ("prompt" in new and "idea" in held and "prompt" not in asked):
        raise Trouble("person_wrote", Repair("turn_values", _said(again, [*again["asked_for"], "prompt"], prompt="...")), words=before.prompt or before.idea)
    if taken:
        raise Trouble("person_holds", Repair("turn_values", _said(again, [*dict.fromkeys([*again["asked_for"], *taken])])), held=holding.told(call, card, now, taken), names=", ".join(taken))


def _said(given: dict[str, Any], asked_for: list[str], **other: Any) -> dict[str, Any]:
    return {name: value for name, value in {**given, **other, "asked_for": asked_for}.items() if value}


def _outside(card: shelf.Card, choice: shelf.Choice, rulers: list[str]) -> tuple[str, ...] | None:
    if [*rulers] == ["usual"]:
        return None
    names = holding.names(card, choice, rulers)
    card.settings({name: None for name in names if name != "model"}, choice)
    return names


def _count(outside: tuple[str, ...], settings: dict[str, Any]) -> int:
    """A size is one thing to turn, and each worn style is one. The seed always lies there."""
    styles = sum("strength" in style for style in settings.get("styles") or ()) if "styles" in outside else 0
    return styles + len({"size" if name in shelf.SIZE else name for name in outside} - {"styles", "seed"})


_soon: dict[str, threading.Timer] = {}
_begun: dict[str, tuple[str, turned.Turned]] = {}
_one_by_one: dict[str, threading.Lock] = {}


def wants_at_once(call: Call) -> bool:
    """Until the person chooses, letting go is enough."""
    return bool(settings.read(call).get("cards", {}).get("at_once", True))


def is_quick(call: Call, card: shelf.Card, choice: shelf.Choice, wanted: dict[str, Any], size: tuple[int, int] = (0, 0), count: int = 1) -> bool:
    """Whether this very computer has drawn this card fast enough. What another one like it took is no proof."""
    return not card.page and card.gives != "drafts" and 0 < timing.at_best(call, card, choice, wanted, size) * count <= AT_ONCE


def draw_soon(call: Call, sheet: str, card: str) -> None:
    """Letting go draws, unless the person wants the button and where this computer is quick. Several quick turns are one picture."""
    if not wants_at_once(call):
        return
    if waiting := _soon.pop(sheet, None):
        waiting.cancel()
    timer = _soon[sheet] = threading.Timer(_QUIET, _draw_now, (call, sheet, card))
    timer.daemon = True
    timer.start()


def _draw_now(call: Call, sheet: str, card: str) -> None:
    its = shelf.card(card)
    with _one_by_one.setdefault(sheet, threading.Lock()):
        try:
            # Several turns may have waited for one picture. The first of them drew what all of them turned.
            if not _turned_on(sheets.read(call, sheet), its) or not _give_up(call, sheet):
                return
            paper = sheets.read(call, sheet)
            before = _turned_on(paper, its)
            if turned.rests(sheet, 0) or before is None or not _is_quick(call, paper, its, before):
                return
            if lay_drawn(call, sheet, its, before):
                return
            answer = drawing.draw(call, {"sheet": sheet, "card": card, "settings": _instead(call, its, before)}, before.held, as_usual=batch.is_several(before.version))
            _begun[sheet] = answer.result["version"], before.turned
        except Trouble as trouble:
            jobs.log.info("nothing was drawn on letting go: %s", trouble.code)
            return
    threading.Thread(target=_clear_away, args=(call, sheet, _begun[sheet]), name="underlight at once", daemon=True).start()


def _turned_on(paper: sheets.Sheet, card: shelf.Card) -> holding.Before | None:
    """What a value was turned on that is not drawn yet."""
    before = holding.before(paper, card)
    return before if before and {*before.turned} - {*turned.WORDS, *batch.NAMES} else None


def _instead(call: Call, card: shelf.Card, before: holding.Before) -> dict[str, Any]:
    """The tested value for what this ComfyUI does not know. Nobody is there to be asked when a hand lets go."""
    choice = card.choice(before.model or before.choice.id)
    taken, _, swapped = bringing.usable(card, choice, holding.carried(before, card, choice, True), card.known(call, choice))
    return {name: taken[name] for name in swapped}


def _is_quick(call: Call, paper: sheets.Sheet, card: shelf.Card, before: holding.Before) -> bool:
    choice = card.choice(before.model or before.choice.id)
    wanted, _ = bringing.settled(card, choice, holding.carried(before, card, choice, True), card.known(call, choice), [before.settings])
    return is_quick(call, card, choice, wanted, timing.size_of_source(paper, before.version), len(before.version.pieces) if batch.is_several(before.version) else 1)


def _give_up(call: Call, sheet: str) -> bool:
    """A picture begun by the last turn makes room for this one. Any other is waited for. False when it does not end."""
    begun = _begun.get(sheet)
    if begun and any(job.version == begun[0] for job in jobs.on(sheet)):
        if stopped := jobs.stop(sheet, _GIVES_WAY):  # one that loads its model ends only after that
            _take_out(call, sheet, begun)
        return stopped
    return jobs.wait(sheet, _GIVES_WAY) is None


def _clear_away(call: Call, sheet: str, begun: tuple[str, turned.Turned]) -> None:
    """The person may also stop it themselves."""
    while any(job.version == begun[0] for job in jobs.on(sheet)):
        jobs.wait(sheet, 5)
    with _one_by_one[sheet]:
        _take_out(call, sheet, begun)


def _take_out(call: Call, sheet: str, begun: tuple[str, turned.Turned]) -> None:
    if _begun.get(sheet) != begun:
        return
    del _begun[sheet]
    if any(version.id == begun[0] and version.state == "stopped" and not version.picture for version in sheets.read(call, sheet).versions):
        sheets.take_out(call, sheet, *begun)


def lay_drawn(call: Call, sheet: str, card: shelf.Card, before: holding.Before) -> bool:
    """A picture with these very values lies in the stack already: it comes on top and nothing is drawn."""
    if before.model or {*before.turned} & {*turned.WORDS}:
        return False
    paper = sheets.read(call, sheet)
    wanted = {**before.drew, **before.settings}
    same = next((v for v in reversed(paper.versions) if v.state == "done" and v.picture and len(v.pieces) == 1 and v is not before.version and (v.card, v.choice, v.prompt) == (card.id, before.choice.id, before.version.prompt)
                 and {**card.tested(before.choice), **card.spelled_out(v.settings, before.choice)} == wanted), None)
    if same is None:
        return False
    sheets.lay_on_top(call, sheet, same.id, before.version.id, before.held, before.turned)
    return True
