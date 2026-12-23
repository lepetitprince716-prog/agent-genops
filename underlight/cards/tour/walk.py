"""Every card once on the desk that runs now, through the chat, the page and ComfyUI's editor.

    python -m underlight.cards.tour [card ...]      or, from inside ComfyUI: python custom_nodes/<this pack>/cards/tour

Leaves one line for each visit in tour.jsonl and everything to look at in index.html. Broken off, it goes on where it was.
"""
from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ...hub import places
from . import given, notes, report, seen
from .chat import ChatDoor, Drawn
from .desk import Desk, Failed, PersonDraws

STAND_IN = "UnderlightStandIn"


def main() -> int:
    asked = _asked()
    start = places.last_start()
    desk = start and Desk(start, (asked.out or start.places.output / "underlight" / "tour").resolve())
    if not desk or not desk.comfy.has_underlight():
        print("No desk is running. Start ComfyUI first.")
        return 2
    desk.out.mkdir(parents=True, exist_ok=True)
    desk.put_away()
    try:
        with desk:
            return _walk(desk, asked)
    except PersonDraws:
        print("Somebody is drawing, so the tour stops here. The same call goes on where it was.")
        return 3
    except KeyboardInterrupt:
        print("Broken off. The same call goes on where it was.")
        return 3
    finally:
        desk.put_away()
        print(report.write(desk.out, desk.cards(), notes.read(desk.out)))


def _asked() -> argparse.Namespace:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("cards", nargs="*", help="only these")
    ask.add_argument("--all", action="store_true", help="every choice whose models are here, not only the one that is offered first")
    ask.add_argument("--anew", action="store_true", help="also what was visited before")
    ask.add_argument("--out", type=Path, help="where the notes and pictures go; else output/underlight/tour in ComfyUI")
    return ask.parse_args()


def _walk(desk: Desk, asked: argparse.Namespace) -> int:
    cards = desk.cards()
    if unknown := set(asked.cards) - {card["id"] for card in cards}:
        print(f"no such card: {', '.join(sorted(unknown))}. There are {', '.join(card['id'] for card in cards)}")
        return 2
    chosen = [card for card in cards if card["id"] in (asked.cards or [card["id"]]) and given.has(card["id"])]
    before = {} if asked.anew else notes.read(desk.out)
    stood_in = bool(desk.comfy.get(f"/object_info/{STAND_IN}"))
    red, chat = 0, ChatDoor(desk)
    try:
        for card, model in _visits(chosen, asked.all):
            name = model["id"] if model else ""
            if before.get((card["id"], name, "chat"), {}).get("state") == "done":
                continue
            desk.heed()
            note = {"card": card["id"], "choice": name, "door": "chat", "draws": card.get("opens") or card["id"], "on": desk.card, "on_gb": desk.card_gb, "when": time.strftime("%Y-%m-%d %H:%M"), **({"stood_in": True} if stood_in else {})}
            note |= {"state": "missing", "lacks": model["fetch"] or model["lacks"]} if model and model["lacks"] else _by_chat(desk, chat, card, name)
            notes.write(desk.out, note)
            red += note["state"] == "failed"
            print(_line(note), flush=True)
            desk.put_away()
    finally:
        chat.close()
    return 1 if red else 0


def _visits(cards: list[dict[str, Any]], every: bool) -> Iterator[tuple[dict[str, Any], dict[str, Any] | None]]:
    for card in cards:
        models = [model for model in card["models"] if every or model["id"] == card["model"]]
        yield from ((card, model) for model in models or [None])


def _by_chat(desk: Desk, chat: ChatDoor, card: dict[str, Any], choice: str) -> dict[str, Any]:
    gets = given.of(card["id"])
    name = "-".join(filter(None, (card["id"], choice)))
    note: dict[str, Any] = {"idea": gets.make.get("idea", ""), "words": gets.make.get("prompt", ""), "brought": list(gets.brings)}
    try:
        sheet, begun, known = chat.prepare(gets)
        if gets.do:
            drawn = chat.save(gets, known)
            return {**note, "state": "done", "first": drawn.seconds, "order": drawn.order, **_looked_at(desk, drawn, name, gets)}
        drawn = chat.draw(chat.order(card, choice, gets, sheet, begun, known))
        note |= {"first": drawn.seconds, "card_gb": drawn.card_gb, "order": drawn.order, **_looked_at(desk, drawn, name, gets)}
        if any(setting["kind"] == "seed" for setting in card["settings"]):
            again = chat.draw({**drawn.order, "sheet": drawn.sheet})
        else:  # without a seed the same order is the same picture, which ComfyUI does not draw twice
            sheet, begun, known = chat.prepare(gets)
            again = chat.draw(chat.order(card, choice, gets, sheet, begun, known))
        return {**note, "state": "done", "next": again.seconds, "next_card_gb": again.card_gb, "next_pictures": desk.pieces(again.version, f"{name}-next")}
    except Failed as failed:
        # A node pack that is not there is no fault. Like a model, it is named and not fetched.
        return {**note, "state": "missing" if failed.wants("add_pack") else "failed", "trouble": failed.trouble}


def _looked_at(desk: Desk, drawn: Drawn, name: str, gets: given.Given) -> dict[str, Any]:
    version = drawn.version
    files = [_beside(desk, Path(drawn.file))] if drawn.file else desk.pieces(version, name)
    lying = given.CARDS / gets.brings[0] if gets.brings else None
    results = [seen.facts(desk.out / file, lying) for file in files]
    settings = version["settings"]
    asked = {"asked": [settings["width"], settings["height"]]} if {"width", "height"} <= settings.keys() else {}
    return {"pictures": files, "seen": results, **asked, "wrong": sorted({fault for one in results for fault in ("empty", "same_as_input", "stands_still") if one.get(fault)})}


def _beside(desk: Desk, file: Path) -> str:
    return file.relative_to(desk.out).as_posix()


def _line(note: dict[str, Any]) -> str:
    what = f"{note['card']} {note['choice']}".strip()
    if note["state"] == "missing":
        return f"-     {what}: {report.lacks(note)}"
    if note["state"] == "failed":
        return f"FAIL  {what}: {note['trouble'].get('say') or note['trouble']['code']}"
    times = f"{note['first']} s" + (f", then {note['next']} s" if "next" in note else "")
    return f"{'LOOK ' if note['wrong'] else 'ok   '} {what}: {times}{', ' + ', '.join(note['wrong']) if note['wrong'] else ''}"


if __name__ == "__main__":
    sys.exit(main())
