"""One of several pictures laid on top as a version of its own, with everything it was drawn with."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ..hub import Call, Trouble, jobs, path_of, sheets
from . import batch, holding, laying, shelf, takes, timing
from .dials import with_facts


def pictures(version: sheets.Version) -> list[sheets.Piece]:
    return [piece for piece in version.pieces if piece.kind == "picture"]


def piece_of(call: Call, paper: sheets.Sheet, many: sheets.Version, number: int) -> sheets.Piece:
    if number < 1:
        raise Trouble("unknown_picture", sheet=paper.title, given=number, count=len(pictures(many)))
    path_of(call, paper.id, many.id, number)
    return pictures(many)[number - 1]


def is_on_top(call: Call, paper: sheets.Sheet, many: sheets.Version, number: int) -> bool:
    """A press that had to wait for a file already laid it there."""
    piece, top = piece_of(call, paper, many, number), sheets.read(call, paper.id).version()
    return top.source == many.id and [its.file for its in top.pieces] == [piece.file]


def lay(call: Call, paper: sheets.Sheet, many: sheets.Version, number: int) -> sheets.Version:
    piece = piece_of(call, paper, many, number)
    facts = {name: value for name, value in piece.facts.items() if isinstance(value, (int, float, str))}
    card = shelf.card(many.card)
    choice = card.choice(many.choice)
    settings = with_facts({**card.tested(choice), **card.spelled_out(many.settings, choice)}, facts) | batch.spread_of(choice, facts)
    chosen = holding.names(card, choice, [name for name in facts if name not in batch.NO_SETTING])
    now = holding.before(paper, card, as_drawn=True)
    held = holding.names(card, choice, [*(now.held if now else many.touched), *(name for name in chosen if name != "seed")])
    words = str(facts.get("prompt", many.prompt))
    taken = takes.take(call, card.takes, paper, settings)
    laid = laying.lay(call, card, choice, words, _fitted(call, card, choice, settings, settings), taken)
    idea = card.titled(call, many.idea, settings)
    picked = sheets.add(
        call, paper.id, card=card.id, choice=choice.id, idea=idea, prompt=idea if words == many.idea else words, written_by=many.written_by, added=many.added, settings=settings,
        touched=tuple(name for name in held if name in settings or name == "model"), source=many.id, given_back=_set_since(call, card, choice, settings, now, chosen),
        state="done", picture=piece.file, pieces=(sheets.Piece(piece.file, piece.kind),), **_measured(call, piece.file), batch={name: value for name, value in many.batch.items() if name != "views"},
        begun_with={name: its for name, its in many.turned.items() if name in facts},
    )
    jobs.keep(call, laid.graph, paper.id, picked.id, timing.expected(call, card, choice, settings), laid.of(paper.id, picked))
    return picked


def _fitted(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], drawn: dict[str, Any]) -> dict[str, Any]:
    return card.settings({name: value for name, value in settings.items() if name not in card.takes}, choice, card.known(call, choice), [drawn])


def _set_since(call: Call, card: shelf.Card, choice: shelf.Choice, settings: dict[str, Any], now: holding.Before | None, chosen: Iterable[str]) -> dict[str, Any]:
    """What the person set while the pictures lay there. The picked one was drawn without it, the next one has it."""
    if now is None:
        return {}
    kept = holding.carried(now, card, choice, True)
    since = {name: value for name, value in kept.items() if name not in chosen and name in now.held}
    then = _fitted(call, card, choice, {**settings, **since}, now.settings)
    return {name: then.get(name) for name in since if then.get(name) != settings.get(name)}


def _measured(call: Call, file: str) -> dict[str, int]:
    from PIL import Image

    try:
        with Image.open(call.places.output / file) as image:
            return {"width": image.width, "height": image.height}
    except OSError:
        return {}
